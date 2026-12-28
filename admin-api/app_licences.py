"""OPS ROOM app licence service (round 0.45.0).

Licence keys (OR-XXXX-XXXX-XXXX-XXXX), six seats per new key, each seat bound to one
device.  The device proves possession of its P-256 private key by signing a
one-time nonce; the server stores only a salted SHA-256 hash of the device
public key.  A successful activate/verify returns an Ed25519-signed token
(ORL1.<payload>.<sig>) that the desktop app checks with the public key only.

GDPR: the tables hold the licence key, plan, flags, seat number, the salted
device hash, the one-time nonce and dates.  No e-mail, no IP address, no
telemetry is stored (the rate limiter keeps IPs in memory only).

Endpoints (mounted under /api/licence, reached only through HTTPS nginx):
  POST /activate    {key, device_public_key, app_version?}
  POST /verify      {key, device_public_key, nonce, signature}
  POST /deactivate  {key, device_public_key}
  GET  /flags       headers X-Licence-Key, X-Device-Public-Key

device_public_key: base64url (no padding) of the DER SubjectPublicKeyInfo of a
P-256 key.  nonce: base64url of 32 random bytes.  signature: base64url of the
DER-encoded ECDSA P-256 SHA-256 signature over the raw nonce bytes (the same
bytes .NET ECDsa.SignData(data, SHA256) produces).

Hardening (round 0.57.0):
  * Signing key rotation.  Every token carries "kid" (first 16 chars of the
    base64url SHA-256 of the raw 32-byte Ed25519 public key).  To rotate:
      1. put the new Ed25519 private key at LICENCE_SIGNING_KEY
      2. add the OLD public keys to LICENCE_OLD_VERIFY_KEYS (comma separated,
         raw 32-byte key in base64url or base64, optional "@<unix|ISO date>"
         verify_until; without it the window is LICENCE_OLD_VERIFY_DAYS,
         default 30 days from service start)
      3. restart the service.  GET /api/licence/public-keys publishes the
         active key plus old keys still inside their verify window, so the
         app keyring can accept both until the window ends.
  * Nonce TTL: a nonce older than LICENCE_NONCE_TTL_MINUTES (default 30) is
    refused with 409 bad_nonce (the app re-activates with the stored key).
  * Rate limits: per IP (LICENCE_RATE_LIMIT_IP_PER_MIN, 60), per key
    (LICENCE_RATE_LIMIT_KEY_PER_MIN, 20) and a failure limiter
    (LICENCE_FAIL_LIMIT_10MIN, 20 failures in 10 minutes) that blocks an IP
    or key with 429 even when the next request is valid.  In memory only.
  * Entitlement helpers for the Pro endpoints: entitlement_for() and
    verify_device_proof(), see their docstrings.  The device proof signs
    "OR-Pro\\n<KEY>\\n<device_public_key>\\n<timestamp>\\n<nonce>" with the
    device P-256 key; timestamp skew +/-300 s, nonce single use for 600 s.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import sqlite3
import threading
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

DB_PATH = Path(os.environ.get("LICENCE_DB_PATH", "/opt/opsroom-licences/licences.sqlite3"))
SIGNING_KEY_PATH = Path(os.environ.get("LICENCE_SIGNING_KEY", "/opt/opsroom-licences/keys/signing.key"))
NEXT_CHECK_HOURS = int(os.environ.get("LICENCE_NEXT_CHECK_HOURS", "72"))
GRACE_DAYS = 14
# Crockford base32 alphabet (no I, L, O, U): 5 bits per character.
KEY_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
# Round DRM hardening: new keys carry 28 characters = 140 bits of CSPRNG entropy
# (OR-XXXX-XXXX-XXXX-XXXX-XXXX-XXXX).  Legacy 16-character keys (80 bits) are
# still accepted so existing paid keys keep working.
KEY_CHARS = 28
KEY_ENTROPY_BITS = 140
_LEGACY_KEY_RE = re.compile(r"^OR-(?:[0-9A-Z]{4}-){3}[0-9A-Z]{4}$")
_NEW_KEY_RE = re.compile(r"^OR-(?:[0-9A-Z]{4}-){6}[0-9A-Z]{4}$")
KEY_RE = re.compile(r"^OR-(?:[0-9A-Z]{4}-){3,6}[0-9A-Z]{4}$")
MAX_BODY = 8192
PROOF_SKEW_SECONDS = 300
PROOF_REPLAY_SECONDS = 600
PROOF_NONCE_RE = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
REJECT_DELAY_MS = 50
_DEVICE_BURST_WINDOW_SECONDS = int(os.environ.get("LICENCE_DEVICE_BURST_WINDOW_SECONDS", "600"))

_log = logging.getLogger("opsroom.licence")
router = APIRouter(prefix="/api/licence", tags=["licence"])

_db_lock = threading.Lock()
_signing_key: Optional[ed25519.Ed25519PrivateKey] = None
_signing_key_failed = False
_signing_key_id: Optional[str] = None
_old_verify_cache: Optional[tuple[str, list[dict]]] = None
_PROCESS_STARTED: Optional[int] = None
_PROOF_LOCK = threading.Lock()
_PROOF_SEEN: dict[tuple[str, str], float] = {}
_DEVICE_LOCK = threading.Lock()
_DEVICE_WATCH: dict[str, list[tuple[float, str]]] = {}


def generate_key() -> str:
    """New licence key from the OS CSPRNG only: 28 Crockford chars = 140 bits.

    Every character comes from a fresh random byte (256 % 32 == 0, so no bias).
    Nothing in the key is derived from a client value, a counter or a pattern.
    """
    raw = "".join(KEY_ALPHABET[b % 32] for b in secrets.token_bytes(KEY_CHARS))
    return "OR-" + "-".join(raw[i:i + 4] for i in range(0, KEY_CHARS, 4))


def mask_key(key: Any) -> str:
    text = str(key or "").strip().upper()
    if len(text) < 4:
        return "(none)"
    return "OR-****-****-****-" + text[-4:]


def is_legacy_key(key: Any) -> bool:
    return bool(isinstance(key, str) and _LEGACY_KEY_RE.match(key.strip().upper()))


def _reject_delay() -> float:
    try:
        return max(0, min(1000, REJECT_DELAY_MS)) / 1000.0
    except Exception:  # noqa: BLE001
        return 0.0


async def _deny(request: Request, key: str, code: str, endpoint: str, status: int = 403) -> JSONResponse:
    """Uniform rejection: failure limiter + masked log, no IP, small timing pad."""
    delay = _reject_delay()
    if delay:
        await asyncio.sleep(delay)
    _note_failure(request, key)
    try:
        _log.warning("licence.%s rejected key=%s code=%s", endpoint, mask_key(key), code)
    except Exception:  # noqa: BLE001
        pass
    return _err(status, code)


# --------------------------------------------------------------------------- helpers

def _now() -> int:
    return int(time.time())


def _iso(ts: Optional[int]) -> Optional[str]:
    if not ts:
        return None
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(int(ts)))


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64u_dec(text: str) -> bytes:
    if not isinstance(text, str) or len(text) > 4096:
        raise ValueError("bad base64url")
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


def normalize_key(raw: Any) -> str:
    if not isinstance(raw, str):
        return ""
    key = raw.strip().upper().replace(" ", "")
    if re.fullmatch(r"OR[0-9A-Z]{16}", key):
        body = key[2:]
        key = "OR-" + "-".join(body[i:i + 4] for i in range(0, 16, 4))
    elif re.fullmatch(r"OR[0-9A-Z]{28}", key):
        body = key[2:]
        key = "OR-" + "-".join(body[i:i + 4] for i in range(0, 28, 4))
    return key if KEY_RE.match(key) else ""


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=15000")
    try:
        conn.execute("PRAGMA journal_mode=WAL")
    except sqlite3.Error:
        pass
    return conn


def init_db(db_path: Optional[Path] = None) -> None:
    """Create the licence tables when missing (no-op when they exist)."""
    global DB_PATH
    path = db_path or DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=15)
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS licences (
                licence_key TEXT PRIMARY KEY,
                licence_id  TEXT NOT NULL UNIQUE,
                plan        TEXT NOT NULL DEFAULT 'pro',
                flags       TEXT NOT NULL DEFAULT '[]',
                seats       INTEGER NOT NULL DEFAULT 6,
                status      TEXT NOT NULL DEFAULT 'active',
                created_at  INTEGER NOT NULL,
                expires_at  INTEGER NOT NULL,
                note        TEXT
            );
            CREATE TABLE IF NOT EXISTS activations (
                licence_key    TEXT NOT NULL,
                seat_index     INTEGER NOT NULL,
                device_salt    TEXT NOT NULL,
                device_hash    TEXT NOT NULL,
                activated_at   INTEGER NOT NULL,
                last_check_at  INTEGER,
                nonce          TEXT,
                nonce_issued_at INTEGER,
                revoked_at     INTEGER,
                PRIMARY KEY (licence_key, seat_index)
            );
            CREATE TABLE IF NOT EXISTS store_serials (
                store       TEXT NOT NULL,
                serial      TEXT NOT NULL,
                licence_key TEXT NOT NULL,
                created_at  INTEGER NOT NULL,
                PRIMARY KEY (store, serial)
            );
            CREATE TABLE IF NOT EXISTS schema_meta (key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE IF NOT EXISTS licence_alerts (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                licence_key  TEXT NOT NULL,
                kind         TEXT NOT NULL,
                detail       TEXT NOT NULL DEFAULT '',
                created_at   INTEGER NOT NULL
            );
            """
        )
        conn.execute("INSERT OR IGNORE INTO schema_meta(key, value) VALUES ('schema_version', '1')")
        conn.commit()
    finally:
        conn.close()
    # Round 0.79.0: existing active Pro licences receive the new Pro flags
    # (pro.fleet, pro.taxi_guidance, pro.diversion) on startup/import. Local
    # migration only, idempotent; keeps stored rows and signed tokens in sync.
    try:
        import app_stripe as _app_stripe
        _app_stripe.backfill_pro_flags(str(path))
    except Exception:  # noqa: BLE001
        pass


def _env_int(name: str, default: int) -> int:
    try:
        value = int(str(os.environ.get(name, "")).strip())
        return value if value > 0 else default
    except (TypeError, ValueError):
        return default


def _kid_from_raw(raw: bytes) -> str:
    """Short public key id: first 16 chars of base64url(SHA-256(raw 32-byte key))."""
    return _b64u(hashlib.sha256(raw).digest())[:16]


def _raw_public_bytes(key: ed25519.Ed25519PrivateKey) -> bytes:
    return key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def _std_b64_dec(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.b64decode(text + pad)


def _raw_pubkey_from_text(text: str) -> Optional[bytes]:
    text = (text or "").strip()
    if not text or len(text) > 256:
        return None
    for decoder in (_b64u_dec, _std_b64_dec):
        try:
            raw = decoder(text)
        except Exception:  # noqa: BLE001
            continue
        if len(raw) == 32:
            return raw
    return None


def _parse_until(text: str) -> Optional[int]:
    text = (text or "").strip()
    if not text:
        return None
    if re.fullmatch(r"\d{9,12}", text):
        return int(text)
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            dt = datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            return int(dt.timestamp()) + 86399
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return int(dt.timestamp())
    except ValueError:
        return None


def _load_signing_key() -> Optional[ed25519.Ed25519PrivateKey]:
    global _signing_key, _signing_key_failed, _signing_key_id
    if _signing_key is not None:
        return _signing_key
    if _signing_key_failed:
        return None
    try:
        data = SIGNING_KEY_PATH.read_bytes()
        key = serialization.load_pem_private_key(data, password=None)
        if not isinstance(key, ed25519.Ed25519PrivateKey):
            raise ValueError("signing key is not Ed25519")
        _signing_key = key
        _signing_key_id = _kid_from_raw(_raw_public_bytes(key))
        return key
    except Exception as exc:  # noqa: BLE001
        _signing_key_failed = True
        print(f"licence: signing key unavailable ({exc})", flush=True)
        return None


def _active_public_key() -> Optional[dict]:
    """Active verification key for clients: {kid, public_key} (base64url raw 32 bytes)."""
    key = _load_signing_key()
    if key is None:
        return None
    raw = _raw_public_bytes(key)
    return {"kid": _kid_from_raw(raw), "public_key": _b64u(raw)}


def _load_old_verify_keys(now: Optional[int] = None) -> list[dict]:
    """Old public keys still inside their verify window (no private material)."""
    global _old_verify_cache, _PROCESS_STARTED
    if _PROCESS_STARTED is None:
        _PROCESS_STARTED = _now()
    raw_env = os.environ.get("LICENCE_OLD_VERIFY_KEYS", "").strip()
    if _old_verify_cache is not None and _old_verify_cache[0] == raw_env:
        entries = _old_verify_cache[1]
    else:
        days = _env_int("LICENCE_OLD_VERIFY_DAYS", 30)
        default_until = _PROCESS_STARTED + days * 86400
        entries = []
        for part in raw_env.split(","):
            part = part.strip()
            if not part:
                continue
            key_text, _, until_text = part.partition("@")
            raw = _raw_pubkey_from_text(key_text)
            if raw is None:
                continue
            until = _parse_until(until_text) if until_text.strip() else default_until
            if until is None:
                continue
            entries.append({"kid": _kid_from_raw(raw), "public_key": _b64u(raw), "verify_until_ts": int(until)})
        _old_verify_cache = (raw_env, entries)
    ts = _now() if now is None else int(now)
    return [
        {
            "kid": item["kid"],
            "public_key": item["public_key"],
            "verify_until": _iso(item["verify_until_ts"]),
            "verify_until_ts": item["verify_until_ts"],
        }
        for item in entries
        if item["verify_until_ts"] > ts
    ]


def reset_for_tests() -> None:
    """Clear in-memory caches, limiters and the proof replay cache (tests)."""
    global _signing_key, _signing_key_failed, _signing_key_id, _old_verify_cache, _PROCESS_STARTED
    _signing_key = None
    _signing_key_failed = False
    _signing_key_id = None
    _old_verify_cache = None
    _PROCESS_STARTED = None
    _reset_limiters()
    _reset_proof_cache()
    with _DEVICE_LOCK:
        _DEVICE_WATCH.clear()


def _err(status: int, code: str, **extra: Any) -> JSONResponse:
    body = {"ok": False, "error": code}
    body.update(extra)
    return JSONResponse(status_code=status, content=body)


def _require_https(request: Request) -> Optional[JSONResponse]:
    proto = request.headers.get("x-forwarded-proto")
    if proto and proto.lower() != "https":
        return _err(403, "https_required")
    return None


class _Limiter:
    """Small in-memory sliding-window limiter (no IP is written to disk)."""

    def __init__(self, limit: int, window: float = 60.0) -> None:
        self.limit = limit
        self.window = window
        self._hits: dict[str, deque] = {}
        self._lock = threading.Lock()

    def _trim(self, q: deque, now: float) -> None:
        while q and now - q[0] > self.window:
            q.popleft()

    def _bound(self) -> None:
        if len(self._hits) > 50000:  # bound memory
            for old in [k for k, v in list(self._hits.items()) if not v]:
                self._hits.pop(old, None)

    def allow(self, key: str) -> bool:
        if not key:
            return True
        now = time.monotonic()
        with self._lock:
            q = self._hits.setdefault(key, deque())
            self._trim(q, now)
            if len(q) >= self.limit:
                return False
            q.append(now)
            self._bound()
            return True

    def blocked(self, key: str) -> bool:
        if not key:
            return False
        now = time.monotonic()
        with self._lock:
            q = self._hits.get(key)
            if q is None:
                return False
            self._trim(q, now)
            return len(q) >= self.limit

    def hit(self, key: str) -> None:
        if not key:
            return
        now = time.monotonic()
        with self._lock:
            q = self._hits.setdefault(key, deque())
            self._trim(q, now)
            q.append(now)
            self._bound()

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


_ip_limiter: _Limiter
_key_limiter: _Limiter
_fail_limiter: _Limiter
_public_limiter: _Limiter


def _reset_limiters() -> None:
    global _ip_limiter, _key_limiter, _fail_limiter, _public_limiter
    _ip_limiter = _Limiter(_env_int("LICENCE_RATE_LIMIT_IP_PER_MIN", 60))
    _key_limiter = _Limiter(_env_int("LICENCE_RATE_LIMIT_KEY_PER_MIN", 20))
    _fail_limiter = _Limiter(_env_int("LICENCE_FAIL_LIMIT_10MIN", 20), 600.0)
    _public_limiter = _Limiter(_env_int("LICENCE_RATE_LIMIT_PUBLIC_PER_MIN", 120))


_reset_limiters()


def _client_ip(request: Request) -> str:
    real = request.headers.get("x-real-ip")
    if real:
        return real.strip()[:64]
    return (request.client.host if request.client else "")[:64]


def _rate_limited() -> JSONResponse:
    return JSONResponse(status_code=429, content={"ok": False, "error": "rate_limited"}, headers={"Retry-After": "60"})


def _limit(request: Request, key: str = "") -> Optional[JSONResponse]:
    ip = _client_ip(request)
    if _fail_limiter.blocked("ip:" + ip) or (key and _fail_limiter.blocked("key:" + key)):
        return _rate_limited()
    if not _ip_limiter.allow("ip:" + ip) or (key and not _key_limiter.allow("key:" + key)):
        return _rate_limited()
    return None


def _note_failure(request: Request, key: str = "") -> None:
    """Count an auth failure against the IP and the licence key (memory only)."""
    ip = _client_ip(request)
    if ip:
        _fail_limiter.hit("ip:" + ip)
    if key:
        _fail_limiter.hit("key:" + key)


async def _json_body(request: Request) -> Optional[dict]:
    try:
        raw = await request.body()
        if len(raw) > MAX_BODY:
            return None
        data = json.loads(raw.decode("utf-8") or "{}")
        return data if isinstance(data, dict) else None
    except Exception:  # noqa: BLE001
        return None


def _device_pubkey(text: Any) -> Optional[bytes]:
    """Validate a P-256 SPKI public key given as base64url DER; return the DER bytes."""
    try:
        der = _b64u_dec(text)
        if len(der) > 512:
            return None
        key = serialization.load_der_public_key(der)
        if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
            return None
        return der
    except Exception:  # noqa: BLE001
        return None


def _device_hash(salt_hex: str, der: bytes) -> str:
    return hashlib.sha256(bytes.fromhex(salt_hex) + der).hexdigest()


def _token_for(lic: sqlite3.Row, seat: int, der: bytes) -> str:
    key = _load_signing_key()
    if key is None:
        raise RuntimeError("signing key unavailable")
    now = _now()
    licence_exp = int(lic["expires_at"])
    # Offline grace: one signed token is valid for at most 14 days (LICENCE_TOKEN_TTL_DAYS)
    # and never longer than the licence itself.
    exp = min(licence_exp, now + _ttl())
    payload = {
        "dk": _b64u(hashlib.sha256(der).digest()),
        "exp": int(exp),
        "flags": json.loads(lic["flags"]),
        "iat": now,
        "kid": _signing_key_id,
        "lid": lic["licence_id"],
        "lexp": licence_exp,
        "plan": lic["plan"],
        "seat": int(seat),
        "seats": int(lic["seats"]),
        "v": 1,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    part = _b64u(canonical)
    sig = _b64u(key.sign(part.encode("ascii")))
    return "ORL1." + part + "." + sig


def _licence_view(lic: sqlite3.Row, seat: int) -> dict:
    return {
        "licence_id": lic["licence_id"],
        "plan": lic["plan"],
        "flags": json.loads(lic["flags"]),
        "seat": int(seat),
        "seats": int(lic["seats"]),
        "expires_at": _iso(lic["expires_at"]),
    }


def _licence_state_error(lic: Optional[sqlite3.Row]) -> Optional[JSONResponse]:
    """One answer for missing, revoked and expired keys (no key existence leak).

    The desktop app clears its token on "revoked", so a missing, revoked or
    expired key all lock it out the same way.
    """
    if lic is None:
        return _err(403, "revoked")
    if lic["status"] != "active":
        return _err(403, "revoked")
    if int(lic["expires_at"]) <= _now():
        return _err(403, "revoked")
    return None


def _watch_device(licence_key: str, device_hash: str, seats: int) -> bool:
    """True when more distinct devices than seats activate one key in the burst window."""
    now = time.monotonic()
    window = max(30, _DEVICE_BURST_WINDOW_SECONDS)
    with _DEVICE_LOCK:
        events = [e for e in _DEVICE_WATCH.get(licence_key, []) if now - e[0] <= window]
        events.append((now, device_hash))
        _DEVICE_WATCH[licence_key] = events
        if len(_DEVICE_WATCH) > 20000:
            for stale in [k for k, v in list(_DEVICE_WATCH.items()) if not v]:
                _DEVICE_WATCH.pop(stale, None)
        distinct = len({d for _, d in events})
    return distinct > max(1, seats)


def _record_alert(conn: sqlite3.Connection, licence_key: str, kind: str, detail: str) -> None:
    """Flag a licence for admin review (one alert per kind per hour)."""
    now = _now()
    try:
        recent = conn.execute(
            "SELECT 1 FROM licence_alerts WHERE licence_key=? AND kind=? AND created_at>? LIMIT 1",
            (licence_key, kind, now - 3600),
        ).fetchone()
        if recent is None:
            conn.execute(
                "INSERT INTO licence_alerts(licence_key, kind, detail, created_at) VALUES (?,?,?,?)",
                (licence_key, kind, detail[:200], now),
            )
            try:
                _log.warning("licence.alert key=%s kind=%s", mask_key(licence_key), kind)
            except Exception:  # noqa: BLE001
                pass
    except sqlite3.Error:
        pass


def _find_activation(conn: sqlite3.Connection, licence_key: str, der: bytes) -> Optional[sqlite3.Row]:
    rows = conn.execute(
        "SELECT * FROM activations WHERE licence_key=? AND revoked_at IS NULL ORDER BY seat_index", (licence_key,)
    ).fetchall()
    for row in rows:
        if hmac.compare_digest(_device_hash(row["device_salt"], der), row["device_hash"]):
            return row
    return None


def _issue_nonce() -> str:
    return _b64u(secrets.token_bytes(32))


def _reset_proof_cache() -> None:
    with _PROOF_LOCK:
        _PROOF_SEEN.clear()


def _flags_of_row(raw: Any) -> list[str]:
    try:
        flags = json.loads(raw) if isinstance(raw, str) else raw
    except Exception:  # noqa: BLE001
        flags = []
    if not isinstance(flags, list):
        return []
    return [str(item) for item in flags]


def _licence_dict(row: sqlite3.Row, seats_in_use: int = 0) -> dict:
    return {
        "licence_key": row["licence_key"],
        "licence_id": row["licence_id"],
        "plan": row["plan"],
        "flags": _flags_of_row(row["flags"]),
        "seats": int(row["seats"]),
        "seats_in_use": int(seats_in_use),
        "status": row["status"],
        "expires_at": int(row["expires_at"]),
    }


_ENTITLEMENT_STATUS = {
    "bad_request": 400,
    "bad_signature": 401,
    "invalid_key": 404,
    "revoked": 403,
    "expired": 403,
    "flag_off": 403,
    "no_active_seat": 403,
    "not_activated": 404,
    "replayed": 409,
    "stale_timestamp": 409,
}


def entitlement_error_status(code: Optional[str]) -> int:
    """HTTP status for an entitlement / proof error code (403 when unknown)."""
    return _ENTITLEMENT_STATUS.get(str(code or ""), 403)


def entitlement_for(
    licence_key: Any, required_flags: Optional[list[str]] = None
) -> tuple[Optional[dict], Optional[str]]:
    """Server-side entitlement check for a licence key.

    Returns (licence dict, None) or (None, error code).  The key must be well
    formed, the licence active and not expired, at least one of required_flags
    present (any-of when several are given), and at least one active device
    activation (a used seat) must exist.  Reads only the licence SQLite file.
    """
    key = normalize_key(licence_key)
    if not key:
        return None, "invalid_key"
    conn = _connect()
    try:
        with _db_lock:
            lic = conn.execute("SELECT * FROM licences WHERE licence_key=?", (key,)).fetchone()
            if lic is None:
                return None, "invalid_key"
            if str(lic["status"]) != "active":
                return None, "revoked"
            if int(lic["expires_at"]) <= _now():
                return None, "expired"
            if required_flags:
                flags = set(_flags_of_row(lic["flags"]))
                if not any(str(flag) in flags for flag in required_flags):
                    return None, "flag_off"
            in_use = conn.execute(
                "SELECT COUNT(*) AS n FROM activations WHERE licence_key=? AND revoked_at IS NULL", (key,)
            ).fetchone()["n"]
            if int(in_use) < 1:
                return None, "no_active_seat"
            return _licence_dict(lic, int(in_use)), None
    finally:
        conn.close()


def _proof_message(key: str, device_public_key: str, timestamp_text: str, nonce: str) -> bytes:
    return ("OR-Pro\n" + key + "\n" + device_public_key + "\n" + timestamp_text + "\n" + nonce).encode("ascii")


def verify_device_proof(
    licence_key: Any,
    device_public_key: Any,
    timestamp: Any,
    nonce: Any,
    signature: Any,
    now: Optional[int] = None,
) -> tuple[Optional[dict], Optional[str]]:
    """Verify a per-request device proof (X-Licence-* headers on Pro endpoints).

    Signed text (ASCII): "OR-Pro\\n" + UPPER(key) + "\\n" + device_public_key +
    "\\n" + timestamp_decimal + "\\n" + nonce.  signature: base64url DER ECDSA
    P-256 SHA-256 over that text.  timestamp: unix seconds, within +/-300 s.
    nonce: base64url 16..64 chars, one use per 600 s (in-memory replay cache).
    The device key must match an active activation row of the licence.
    Returns (licence dict + seat + device_key_hash, None) or (None, error code).
    """
    key = normalize_key(licence_key)
    if not key:
        return None, "invalid_key"
    if not isinstance(device_public_key, str):
        return None, "bad_request"
    der = _device_pubkey(device_public_key)
    if der is None:
        return None, "bad_request"
    device_key_text = device_public_key.strip()
    if not isinstance(nonce, str) or not PROOF_NONCE_RE.match(nonce):
        return None, "bad_request"
    if isinstance(timestamp, bool) or not isinstance(timestamp, (str, int)):
        return None, "bad_request"
    timestamp_text = str(timestamp).strip()
    if not re.fullmatch(r"\d{1,12}", timestamp_text):
        return None, "bad_request"
    ts = int(timestamp_text)
    current = _now() if now is None else int(now)
    if abs(current - ts) > PROOF_SKEW_SECONDS:
        return None, "stale_timestamp"
    if not isinstance(signature, str) or not signature:
        return None, "bad_request"
    try:
        sig_bytes = _b64u_dec(signature)
    except Exception:  # noqa: BLE001
        return None, "bad_signature"
    conn = _connect()
    try:
        with _db_lock:
            lic = conn.execute("SELECT * FROM licences WHERE licence_key=?", (key,)).fetchone()
            if lic is None:
                return None, "invalid_key"
            if str(lic["status"]) != "active":
                return None, "revoked"
            if int(lic["expires_at"]) <= current:
                return None, "expired"
            row = _find_activation(conn, key, der)
            if row is None:
                return None, "not_activated"
            try:
                pub = serialization.load_der_public_key(der)
                pub.verify(
                    sig_bytes,
                    _proof_message(key, device_key_text, timestamp_text, nonce),
                    ec.ECDSA(hashes.SHA256()),
                )
            except InvalidSignature:
                return None, "bad_signature"
            except Exception:  # noqa: BLE001
                return None, "bad_signature"
            device_hash = str(row["device_hash"])
            mono = time.monotonic()
            replay_key = (device_hash, nonce)
            with _PROOF_LOCK:
                for old in [k for k, exp in _PROOF_SEEN.items() if exp <= mono]:
                    _PROOF_SEEN.pop(old, None)
                if replay_key in _PROOF_SEEN:
                    return None, "replayed"
                _PROOF_SEEN[replay_key] = mono + PROOF_REPLAY_SECONDS
            in_use = conn.execute(
                "SELECT COUNT(*) AS n FROM activations WHERE licence_key=? AND revoked_at IS NULL", (key,)
            ).fetchone()["n"]
            result = _licence_dict(lic, int(in_use))
            result["seat"] = int(row["seat_index"])
            result["device_key_hash"] = device_hash
            return result, None
    finally:
        conn.close()


def revoke_licence(licence_key: Any, revoke_activations: bool = True) -> bool:
    """Mark a licence revoked (admin side) and revoke its active seats."""
    key = normalize_key(licence_key)
    if not key:
        return False
    conn = _connect()
    try:
        with _db_lock:
            cur = conn.execute("UPDATE licences SET status='revoked' WHERE licence_key=?", (key,))
            if cur.rowcount == 0:
                return False
            if revoke_activations:
                conn.execute(
                    "UPDATE activations SET revoked_at=?, nonce=NULL, nonce_issued_at=NULL "
                    "WHERE licence_key=? AND revoked_at IS NULL",
                    (_now(), key),
                )
            conn.commit()
            return True
    finally:
        conn.close()


# --------------------------------------------------------------------------- endpoints

def _ttl() -> int:
    return int(os.environ.get("LICENCE_TOKEN_TTL_DAYS", "14")) * 86400


@router.post("/activate")
async def activate(request: Request):
    https = _require_https(request)
    if https:
        return https
    body = await _json_body(request)
    if body is None:
        return await _deny(request, "", "bad_request", "activate", 400)
    key = normalize_key(body.get("key"))
    der = _device_pubkey(body.get("device_public_key"))
    limited = _limit(request, key)
    if limited:
        return limited
    if not key or der is None:
        return await _deny(request, key, "bad_request", "activate", 400)
    if _load_signing_key() is None:
        return _err(503, "signing_key_missing")
    conn = _connect()
    deny: Optional[tuple[str, int]] = None
    result: Optional[dict] = None
    try:
        with _db_lock:
            # Atomic seat allocation: the write lock is taken before the free
            # seat is chosen, so parallel activations can never exceed the cap.
            conn.execute("BEGIN IMMEDIATE")
            lic = conn.execute("SELECT * FROM licences WHERE licence_key=?", (key,)).fetchone()
            state = _licence_state_error(lic)
            if state is not None or lic is None:
                conn.rollback()
                deny = ("revoked", 403)
            else:
                existing = _find_activation(conn, key, der)
                nonce = _issue_nonce()
                if existing is not None:
                    conn.execute(
                        "UPDATE activations SET nonce=?, nonce_issued_at=? WHERE licence_key=? AND seat_index=?",
                        (nonce, _now(), key, existing["seat_index"]),
                    )
                    conn.commit()
                    seat = int(existing["seat_index"])
                else:
                    used = {
                        int(r["seat_index"])
                        for r in conn.execute(
                            "SELECT seat_index FROM activations WHERE licence_key=? AND revoked_at IS NULL", (key,)
                        ).fetchall()
                    }
                    free = [s for s in range(1, int(lic["seats"]) + 1) if s not in used]
                    if not free:
                        conn.rollback()
                        deny = ("seats_exhausted", 409)
                    else:
                        seat = free[0]
                        salt = secrets.token_hex(16)
                        device_hash = _device_hash(salt, der)
                        now = _now()
                        conn.execute(
                            "INSERT OR REPLACE INTO activations(licence_key, seat_index, device_salt, device_hash, activated_at, last_check_at, nonce, nonce_issued_at, revoked_at) VALUES (?,?,?,?,?,?,?,?,NULL)",
                            (key, seat, salt, device_hash, now, now, nonce, now),
                        )
                        # Watch the raw device key fingerprint, not the salted
                        # activation hash, so one PC reactivating never counts twice.
                        device_fp = hashlib.sha256(der).hexdigest()
                        if _watch_device(key, device_fp, int(lic["seats"])):
                            _record_alert(
                                conn, key, "many_devices",
                                "more distinct devices than seats activated in the burst window",
                            )
                        conn.commit()
                if deny is None:
                    result = {
                        "ok": True,
                        "token": _token_for(lic, seat, der),
                        "licence": _licence_view(lic, seat),
                        "next_nonce": nonce,
                        "next_check_hours": NEXT_CHECK_HOURS,
                        "grace_days": GRACE_DAYS,
                    }
    finally:
        conn.close()
    if deny is not None:
        return await _deny(request, key, deny[0], "activate", deny[1])
    assert result is not None
    return result


@router.post("/verify")
async def verify(request: Request):
    https = _require_https(request)
    if https:
        return https
    body = await _json_body(request)
    if body is None:
        return await _deny(request, "", "bad_request", "verify", 400)
    key = normalize_key(body.get("key"))
    der = _device_pubkey(body.get("device_public_key"))
    limited = _limit(request, key)
    if limited:
        return limited
    if not key or der is None:
        return await _deny(request, key, "bad_request", "verify", 400)
    nonce = body.get("nonce")
    signature = body.get("signature")
    if not isinstance(nonce, str) or not isinstance(signature, str):
        return await _deny(request, key, "bad_request", "verify", 400)
    if _load_signing_key() is None:
        return _err(503, "signing_key_missing")
    conn = _connect()
    deny: Optional[tuple[str, int]] = None
    result: Optional[dict] = None
    try:
        with _db_lock:
            conn.execute("BEGIN IMMEDIATE")
            lic = conn.execute("SELECT * FROM licences WHERE licence_key=?", (key,)).fetchone()
            state = _licence_state_error(lic)
            if state is not None or lic is None:
                conn.rollback()
                deny = ("revoked", 403)
            else:
                row = _find_activation(conn, key, der)
                if row is None:
                    conn.rollback()
                    deny = ("not_activated", 403)
                elif not row["nonce"] or not hmac.compare_digest(str(row["nonce"]), nonce):
                    conn.rollback()
                    deny = ("bad_nonce", 409)
                else:
                    ttl = _env_int("LICENCE_NONCE_TTL_MINUTES", 30) * 60
                    issued_at = row["nonce_issued_at"]
                    if issued_at is None or (_now() - int(issued_at)) > ttl:
                        conn.rollback()
                        deny = ("bad_nonce", 409)
                    else:
                        try:
                            nonce_bytes = _b64u_dec(nonce)
                            sig_bytes = _b64u_dec(signature)
                            pub = serialization.load_der_public_key(der)
                            pub.verify(sig_bytes, nonce_bytes, ec.ECDSA(hashes.SHA256()))
                        except (InvalidSignature, ValueError, Exception):  # noqa: BLE001
                            conn.rollback()
                            deny = ("bad_signature", 401)
                        if deny is None:
                            new_nonce = _issue_nonce()
                            now = _now()
                            conn.execute(
                                "UPDATE activations SET last_check_at=?, nonce=?, nonce_issued_at=? WHERE licence_key=? AND seat_index=?",
                                (now, new_nonce, now, key, row["seat_index"]),
                            )
                            conn.commit()
                            result = {
                                "ok": True,
                                "token": _token_for(lic, int(row["seat_index"]), der),
                                "licence": _licence_view(lic, int(row["seat_index"])),
                                "next_nonce": new_nonce,
                                "next_check_hours": NEXT_CHECK_HOURS,
                                "grace_days": GRACE_DAYS,
                            }
    finally:
        conn.close()
    if deny is not None:
        return await _deny(request, key, deny[0], "verify", deny[1])
    assert result is not None
    return result


@router.post("/deactivate")
async def deactivate(request: Request):
    https = _require_https(request)
    if https:
        return https
    body = await _json_body(request)
    if body is None:
        return await _deny(request, "", "bad_request", "deactivate", 400)
    key = normalize_key(body.get("key"))
    der = _device_pubkey(body.get("device_public_key"))
    limited = _limit(request, key)
    if limited:
        return limited
    if not key or der is None:
        return await _deny(request, key, "bad_request", "deactivate", 400)
    conn = _connect()
    released: Optional[int] = None
    try:
        with _db_lock:
            conn.execute("BEGIN IMMEDIATE")
            lic = conn.execute("SELECT * FROM licences WHERE licence_key=?", (key,)).fetchone()
            row = _find_activation(conn, key, der) if lic is not None else None
            if lic is None or row is None:
                conn.rollback()
            else:
                conn.execute("DELETE FROM activations WHERE licence_key=? AND seat_index=?", (key, row["seat_index"]))
                conn.commit()
                released = int(row["seat_index"])
    finally:
        conn.close()
    if released is None:
        # Same answer for an unknown key and an unknown device: no existence leak.
        return await _deny(request, key, "revoked", "deactivate", 403)
    return {"ok": True, "released_seat": released}


@router.get("/flags")
async def flags(request: Request):
    https = _require_https(request)
    if https:
        return https
    key = normalize_key(request.headers.get("x-licence-key"))
    der = _device_pubkey(request.headers.get("x-device-public-key"))
    limited = _limit(request, key)
    if limited:
        return limited
    if not key or der is None:
        return await _deny(request, key, "bad_request", "flags", 400)
    conn = _connect()
    try:
        lic = conn.execute("SELECT * FROM licences WHERE licence_key=?", (key,)).fetchone()
        state = _licence_state_error(lic)
        if state is not None or lic is None:
            return await _deny(request, key, "revoked", "flags", 403)
        row = _find_activation(conn, key, der)
        if row is None:
            return await _deny(request, key, "revoked", "flags", 403)
        view = _licence_view(lic, int(row["seat_index"]))
        view["ok"] = True
        return view
    finally:
        conn.close()


@router.get("/public-keys")
async def public_keys(request: Request):
    """Active verification key + old keys inside their verify window (public info)."""
    https = _require_https(request)
    if https:
        return https
    if not _public_limiter.allow("ip:" + _client_ip(request)):
        return _rate_limited()
    active = _active_public_key()
    if active is None:
        return _err(503, "signing_key_missing")
    return {"ok": True, "active": active, "old": _load_old_verify_keys()}


@router.get("/ping")
async def ping():
    active = _active_public_key()
    return {
        "ok": True,
        "service": "opsroom-licence",
        "schema": 1,
        "kid": active["kid"] if active else None,
        "old_keys": len(_load_old_verify_keys()),
    }


try:
    init_db()
except Exception as exc:  # noqa: BLE001
    print(f"licence: init_db failed ({exc})", flush=True)
