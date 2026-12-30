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

DRM round 2 (2026-12-29):
  * Short-lived signed Pro grants: issue_grant() / verify_grant() produce and
    check "ORP1.<payload>.<sig>" (Ed25519, same keys as ORL1, domain prefix
    "ORP1").  POST /grant returns a grant for a device proof ("OR-Grant\\n"
    message, same shape as the OR-Pro proof, nonce single use).  Grants live
    LICENCE_GRANT_TTL_SECONDS (300 s, clamp 60..900) and end no later than the
    licence.  The Pro route guard checks them and then still checks the live
    licence row and seat.
  * Device attestation: POST /attest/challenge returns a signed one-time
    challenge ("ORC1.<payload>.<sig>") kept in licence_challenges; POST
    /attest verifies the device signature "OR-Attest\\n<jti>\\n<KEY>\\n
    <device_public_key>\\n<counter>" and requires a strictly increasing
    counter per activation (monotonic clock, rollback refused with
    counter_rollback).  Signed receipt in ORC1 format.
  * Abuse detection: distinct IPs (HMAC-hashed in memory only, never stored),
    seat churn, verify storms and distinct devices per key raise
    licence_alerts rows; hard thresholds auto-revoke with a reason in
    licences.revoke_reason (kill switch LICENCE_ABUSE_AUTO_REVOKE=0).
  * Minimal tamper/crash telemetry: POST /telemetry stores aggregate counts
    only (licence key, kind, code, app_version, count, dates).  No IP, no
    device name, no free text.  telemetry_summary() feeds the admin view.

New tables: licence_challenges, licence_telemetry. New columns: licences.
revoke_reason, licences.revoked_at, activations.device_fp,
activations.attest_counter, activations.last_attest_at.  All added with
guarded ALTER TABLE so an existing database upgrades in place.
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
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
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

# DRM round 2 constants.
GRANT_PREFIX = "OR-Grant\n"
GRANT_TOKEN_PREFIX = "ORP1"
CHALLENGE_TOKEN_PREFIX = "ORC1"
ATTEST_PREFIX = "OR-Attest\n"
GRANT_TTL_DEFAULT = 300
ATTEST_CHALLENGE_TTL_DEFAULT = 120
ATTEST_RECEIPT_TTL = 900
TELEMETRY_MAX_EVENTS = 16
TELEMETRY_MAX_BYTES = 4096
TELEMETRY_TYPES = ("tamper", "integrity", "hook", "debugger", "clock", "crash", "other")
TELEMETRY_ALERT_TYPES = ("tamper", "integrity", "hook", "debugger")
_TELEMETRY_CODE_RE = re.compile(r"^[A-Za-z0-9_.-]{1,48}$")

# DRM round 3 (round 0.99.0): server-checked integrity reports and the sealed
# Pro data vault.  Both carry a device-signed body; the vault also requires a
# valid short-lived ORP1 grant (X-Opsroom-Grant) and returns AES-256-GCM sealed
# datasets whose key is derived from that grant token.
INTEGRITY_PREFIX = "OR-Integrity\n"
DATA_PREFIX = "OR-Data\n"
INTEGRITY_MAX_AGE_DEFAULT = 600
INTEGRITY_PREFIX_VER = "0.99.0"
PRO_DATA_FLAGS = (
    ("packs", "pro.theme_packs"),
    ("career_profiles", "pro.career"),
    ("logbook", "pro.cloud_logbook"),
)
PRO_DATA_DATASETS = dict(PRO_DATA_FLAGS)
ADMIN_DIR = Path(__file__).resolve().parent
PRO_DATA_DIR = ADMIN_DIR / "pro_data"
BUILDS_FILE = ADMIN_DIR / "pro_builds.json"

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
_DEVICE_WATCH_24H: dict[str, list[tuple[float, str]]] = {}
_IP_LOCK = threading.Lock()
_IP_SEEN: dict[str, list[tuple[float, str]]] = {}
_CHURN_LOCK = threading.Lock()
_CHURN: dict[str, deque] = {}
_VFAIL_LOCK = threading.Lock()
_VFAIL: dict[str, deque] = {}
_FALLBACK_ABUSE_SALT = secrets.token_bytes(32)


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
    if key and endpoint in _VERIFY_ENDPOINTS and code in _VERIFY_FAIL_CODES:
        _register_verify_storm(key)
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


def _activation_enabled() -> bool:
    """Public activation switch. Default false: only existing seats may refresh."""
    return os.environ.get("LICENCE_ACTIVATION_ENABLED", "false").strip().lower() in (
        "1", "true", "yes", "on"
    )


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
            CREATE TABLE IF NOT EXISTS licence_challenges (
                jti          TEXT PRIMARY KEY,
                licence_key  TEXT NOT NULL,
                device_salt  TEXT NOT NULL DEFAULT '',
                device_hash  TEXT NOT NULL DEFAULT '',
                challenge    TEXT NOT NULL,
                expires_at   INTEGER NOT NULL,
                used_at      INTEGER,
                created_at   INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS licence_telemetry (
                licence_key  TEXT NOT NULL,
                kind         TEXT NOT NULL,
                code         TEXT NOT NULL,
                app_version  TEXT NOT NULL,
                count        INTEGER NOT NULL DEFAULT 0,
                first_at     INTEGER NOT NULL,
                last_at      INTEGER NOT NULL,
                PRIMARY KEY (licence_key, kind, code, app_version)
            );
            """
        )
        # Guarded in-place migrations for databases created before round 2.
        _ensure_column(conn, "licences", "revoke_reason", "TEXT")
        _ensure_column(conn, "licences", "revoked_at", "INTEGER")
        _ensure_column(conn, "activations", "device_fp", "TEXT")
        _ensure_column(conn, "activations", "attest_counter", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "activations", "last_attest_at", "INTEGER")
        # Round 0.99.0: server-checked build integrity state per activation.
        _ensure_column(conn, "activations", "integrity_ok", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "activations", "integrity_at", "INTEGER")
        _ensure_column(conn, "activations", "integrity_build", "TEXT")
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


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, decl: str) -> None:
    """Add a column when it is missing (SQLite has no ADD COLUMN IF NOT EXISTS)."""
    try:
        cols = {str(r[1]) for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    except sqlite3.Error:
        return
    if column not in cols:
        try:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")
        except sqlite3.Error:
            pass


def _env_int(name: str, default: int) -> int:
    try:
        value = int(str(os.environ.get(name, "")).strip())
        return value if value > 0 else default
    except (TypeError, ValueError):
        return default


def _env_int_range(name: str, default: int, low: int, high: int = 1_000_000) -> int:
    try:
        value = int(str(os.environ.get(name, "")).strip() or default)
    except (TypeError, ValueError):
        value = default
    return max(low, min(high, value))


def _env_float_range(name: str, default: float, low: float, high: float) -> float:
    try:
        value = float(str(os.environ.get(name, "")).strip() or default)
    except (TypeError, ValueError):
        value = default
    if value != value or value in (float("inf"), float("-inf")):
        value = default
    return max(low, min(high, value))


def _auto_revoke_enabled() -> bool:
    raw = os.environ.get("LICENCE_ABUSE_AUTO_REVOKE", "1").strip().lower()
    return raw not in ("0", "false", "no", "off")


def _abuse_ip_limit() -> int:
    return _env_int_range("LICENCE_ABUSE_IP_LIMIT_10MIN", 8, 2, 10000)


def _abuse_devices_limit() -> int:
    # Must stay above the 6-seat cap so a real household never trips it.
    return _env_int_range("LICENCE_ABUSE_DEVICES_24H", 12, 7, 10000)


def _abuse_churn_limit() -> int:
    return _env_int_range("LICENCE_ABUSE_CHURN_LIMIT_10MIN", 20, 5, 10000)


def _abuse_vfail_limit() -> int:
    return _env_int_range("LICENCE_ABUSE_VFAIL_LIMIT_5MIN", 40, 5, 10000)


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
        _DEVICE_WATCH_24H.clear()
    with _IP_LOCK:
        _IP_SEEN.clear()
    with _CHURN_LOCK:
        _CHURN.clear()
    with _VFAIL_LOCK:
        _VFAIL.clear()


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
    _key_limiter = _Limiter(_env_int("LICENCE_RATE_LIMIT_KEY_PER_MIN", 30))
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
    blocked = _fail_limiter.blocked("ip:" + ip) or (key and _fail_limiter.blocked("key:" + key))
    if not blocked:
        blocked = not _ip_limiter.allow("ip:" + ip) or (key and not _key_limiter.allow("key:" + key))
    if not blocked:
        return None
    # Round 3: a limiter-rejected request that carries a well-formed licence key
    # still counts into that key's verify-storm counter.  One source address can
    # then reach the storm rule (LICENCE_ABUSE_VFAIL_LIMIT_5MIN) even after the
    # rate limiter has locked it out.  The response stays 429 and garbage keys
    # (normalize_key returns "") are never counted here.
    if key:
        _register_verify_storm(key)
    return _rate_limited()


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


_VERIFY_ENDPOINTS = ("verify", "attest", "grant", "flags")
_VERIFY_FAIL_CODES = (
    "bad_signature",
    "bad_nonce",
    "bad_challenge",
    "counter_rollback",
    "replayed",
    "revoked",
    "not_activated",
)


def _abuse_salt() -> bytes:
    """Server secret for in-memory IP fingerprints. Never leaves the process."""
    raw = os.environ.get("LICENCE_ABUSE_SALT", "").strip()
    if raw:
        return raw.encode("utf-8")
    key = _load_signing_key()
    if key is not None:
        return _raw_public_bytes(key)
    return _FALLBACK_ABUSE_SALT


def _ip_hash(ip: str) -> str:
    return hmac.new(_abuse_salt(), ip.encode("utf-8"), hashlib.sha256).hexdigest()[:24]


def _note_ip(key: str, request: Request) -> int:
    """Record a hashed client address for one key (memory only, 10 min)."""
    ip = _client_ip(request)
    if not key or not ip:
        return 0
    fp = _ip_hash(ip)
    now = time.monotonic()
    window = 600.0
    with _IP_LOCK:
        events = [e for e in _IP_SEEN.get(key, []) if now - e[0] <= window]
        events.append((now, fp))
        _IP_SEEN[key] = events
        if len(_IP_SEEN) > 20000:
            for stale in [k for k, v in list(_IP_SEEN.items()) if not v]:
                _IP_SEEN.pop(stale, None)
        return len({f for _, f in events})


def _check_ip_abuse(conn: sqlite3.Connection, key: str, request: Request) -> None:
    distinct = _note_ip(key, request)
    if distinct >= _abuse_ip_limit():
        _record_alert(conn, key, "many_ips", f"{distinct} distinct client addresses in 10 min")


def _watch_devices_24h(licence_key: str, device_fp: str) -> int:
    """Distinct device fingerprints seen on one key in the last 24 h (memory)."""
    now = time.monotonic()
    window = 86400.0
    with _DEVICE_LOCK:
        events = [e for e in _DEVICE_WATCH_24H.get(licence_key, []) if now - e[0] <= window]
        events.append((now, device_fp))
        _DEVICE_WATCH_24H[licence_key] = events
        if len(_DEVICE_WATCH_24H) > 20000:
            for stale in [k for k, v in list(_DEVICE_WATCH_24H.items()) if not v]:
                _DEVICE_WATCH_24H.pop(stale, None)
        return len({d for _, d in events})


def _note_churn(key: str) -> int:
    """Count seat changes (new activation or release) for one key in 10 min."""
    if not key:
        return 0
    now = time.monotonic()
    window = 600.0
    with _CHURN_LOCK:
        q = _CHURN.setdefault(key, deque())
        while q and now - q[0] > window:
            q.popleft()
        q.append(now)
        if len(_CHURN) > 20000:
            for stale in [k for k, v in list(_CHURN.items()) if not v]:
                _CHURN.pop(stale, None)
        return len(q)


def _auto_revoke(conn: sqlite3.Connection, licence_key: str, reason: str) -> bool:
    """Revoke a licence for abuse with a short reason, if the kill switch allows it."""
    if not _auto_revoke_enabled():
        return False
    now = _now()
    reason = str(reason or "abuse")[:80]
    try:
        cur = conn.execute(
            "UPDATE licences SET status='revoked', revoke_reason=?, revoked_at=? "
            "WHERE licence_key=? AND status='active'",
            (reason, now, licence_key),
        )
        if cur.rowcount == 0:
            return False
        conn.execute(
            "UPDATE activations SET revoked_at=?, nonce=NULL, nonce_issued_at=NULL "
            "WHERE licence_key=? AND revoked_at IS NULL",
            (now, licence_key),
        )
        _record_alert(conn, licence_key, "auto_revoked", reason)
        try:
            _log.warning("licence.autorevoke key=%s reason=%s", mask_key(licence_key), reason)
        except Exception:  # noqa: BLE001
            pass
        try:
            import stt_relay_link
            stt_relay_link.revoke_for_licence_key(licence_key)
        except Exception:  # noqa: BLE001
            pass
        return True
    except sqlite3.Error:
        return False


def _register_verify_storm(key: str) -> None:
    """Count failed verify/attest/grant attempts; alert + auto-revoke at the limit."""
    if not key:
        return
    now = time.monotonic()
    window = 300.0
    with _VFAIL_LOCK:
        q = _VFAIL.setdefault(key, deque())
        while q and now - q[0] > window:
            q.popleft()
        q.append(now)
        count = len(q)
        if len(_VFAIL) > 20000:
            for stale in [k for k, v in list(_VFAIL.items()) if not v]:
                _VFAIL.pop(stale, None)
    if count < _abuse_vfail_limit():
        return
    try:
        conn = _connect()
        try:
            with _db_lock:
                if conn.execute("SELECT 1 FROM licences WHERE licence_key=?", (key,)).fetchone() is None:
                    return
                _record_alert(conn, key, "verify_storm", f"{count} failed attempts in 5 min")
                _auto_revoke(conn, key, "abuse:verify_storm")
                conn.commit()
        finally:
            conn.close()
    except sqlite3.Error:
        pass


def _find_activation_any(conn: sqlite3.Connection, licence_key: str, der: bytes) -> Optional[sqlite3.Row]:
    """Find a device activation row for a key, active or revoked (telemetry)."""
    rows = conn.execute(
        "SELECT * FROM activations WHERE licence_key=? ORDER BY revoked_at IS NOT NULL, seat_index", (licence_key,)
    ).fetchall()
    for row in rows:
        if hmac.compare_digest(_device_hash(row["device_salt"], der), row["device_hash"]):
            return row
    return None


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
            now = _now()
            cur = conn.execute(
                "UPDATE licences SET status='revoked', revoke_reason='admin', revoked_at=? WHERE licence_key=?",
                (now, key),
            )
            if cur.rowcount == 0:
                return False
            if revoke_activations:
                conn.execute(
                    "UPDATE activations SET revoked_at=?, nonce=NULL, nonce_issued_at=NULL "
                    "WHERE licence_key=? AND revoked_at IS NULL",
                    (now, key),
                )
            conn.commit()
            try:
                import stt_relay_link
                stt_relay_link.revoke_for_licence_key(key)
            except Exception:  # noqa: BLE001
                pass
            return True
    finally:
        conn.close()


# --------------------------------------------------------------------------- grants, attestation, telemetry


def _row_value(row: Any, name: str, default: Any = None) -> Any:
    try:
        if isinstance(row, dict):
            return row.get(name, default)
        value = row[name]
        return value if value is not None else default
    except (KeyError, IndexError, TypeError):
        return default


def _sign_prefixed(prefix: str, payload: dict) -> str:
    key = _load_signing_key()
    if key is None:
        raise RuntimeError("signing key unavailable")
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    part = _b64u(canonical)
    sig = _b64u(key.sign((prefix + "\n" + part).encode("ascii")))
    return prefix + "." + part + "." + sig


def _verify_prefixed(token: Any, prefix: str) -> tuple[Optional[dict], str]:
    if not isinstance(token, str) or len(token) > 4096 or not token.startswith(prefix + "."):
        return None, "bad_grant"
    parts = token.split(".")
    if len(parts) != 3 or parts[0] != prefix:
        return None, "bad_grant"
    try:
        payload_bytes = _b64u_dec(parts[1])
        sig = _b64u_dec(parts[2])
    except Exception:  # noqa: BLE001
        return None, "bad_grant"
    message = (prefix + "\n" + parts[1]).encode("ascii")
    checked = False
    active = _load_signing_key()
    if active is not None:
        try:
            active.public_key().verify(sig, message)
            checked = True
        except InvalidSignature:
            pass
        except Exception:  # noqa: BLE001
            pass
    if not checked:
        for old in _load_old_verify_keys():
            raw = _raw_pubkey_from_text(str(old.get("public_key") or ""))
            if raw is None:
                continue
            try:
                ed25519.Ed25519PublicKey.from_public_bytes(raw).verify(sig, message)
                checked = True
                break
            except InvalidSignature:
                continue
            except Exception:  # noqa: BLE001
                continue
    if not checked:
        return None, "bad_grant"
    try:
        payload = json.loads(payload_bytes.decode("utf-8"))
    except Exception:  # noqa: BLE001
        return None, "bad_grant"
    if not isinstance(payload, dict):
        return None, "bad_grant"
    return payload, ""


def _grant_ttl(ttl: Optional[int] = None) -> int:
    if ttl is None:
        ttl = _env_int("LICENCE_GRANT_TTL_SECONDS", GRANT_TTL_DEFAULT)
    return max(60, min(900, int(ttl)))


def _device_pub_hash(device_public_key: str) -> str:
    return hashlib.sha256(str(device_public_key).strip().encode("utf-8")).hexdigest()[:16]


def _key_ref(licence_key: str) -> str:
    return hashlib.sha256(str(licence_key).strip().upper().encode("utf-8")).hexdigest()[:16]


def issue_grant(row: Any, seat: int, device_public_key_b64: str, ttl: Optional[int] = None, now: Optional[int] = None) -> str:
    """Issue a short-lived signed Pro grant (ORP1) for one licence seat and device."""
    licence_key = str(_row_value(row, "licence_key", "") or "").strip().upper()
    licence_id = str(_row_value(row, "licence_id", "") or "")
    plan = str(_row_value(row, "plan", "pro") or "pro")
    raw_flags = _row_value(row, "flags", "[]")
    flags = _flags_of_row(raw_flags)
    iat = _now() if now is None else int(now)
    exp = iat + _grant_ttl(ttl)
    try:
        licence_exp = int(_row_value(row, "expires_at", 0) or 0)
    except (TypeError, ValueError):
        licence_exp = 0
    if licence_exp > 0:
        exp = min(exp, licence_exp)
    payload = {
        "typ": "grant",
        "v": 1,
        "lid": licence_id,
        "kref": _key_ref(licence_key),
        "plan": plan,
        "flags": flags,
        "seat": int(seat),
        "dph": _device_pub_hash(device_public_key_b64),
        "iat": iat,
        "exp": exp,
        "jti": secrets.token_urlsafe(12),
    }
    return _sign_prefixed(GRANT_TOKEN_PREFIX, payload)


def verify_grant(token: Any, now: Optional[int] = None) -> tuple[Optional[dict], str]:
    """Verify an ORP1 grant token without touching the DB.

    Returns (payload, "") or (None, code) with code "bad_grant" or
    "grant_expired".  The caller must still check the live licence row, seat
    and required flag.
    """
    payload, err = _verify_prefixed(token, GRANT_TOKEN_PREFIX)
    if payload is None:
        return None, err or "bad_grant"
    if payload.get("typ") != "grant" or payload.get("v") != 1:
        return None, "bad_grant"
    try:
        exp = int(payload.get("exp") or 0)
    except (TypeError, ValueError):
        return None, "bad_grant"
    ts = _now() if now is None else int(now)
    if exp <= ts:
        return None, "grant_expired"
    flags = payload.get("flags")
    if not isinstance(flags, list) or not str(payload.get("lid") or ""):
        return None, "bad_grant"
    return payload, ""


def _integrity_message(
    key: str,
    device_public_key: str,
    timestamp_text: str,
    nonce: str,
    opsroom_sha: str,
    native_sha: str,
    checks_ok: bool,
) -> bytes:
    return (
        INTEGRITY_PREFIX
        + key
        + "\n"
        + device_public_key
        + "\n"
        + timestamp_text
        + "\n"
        + nonce
        + "\n"
        + opsroom_sha
        + "\n"
        + native_sha
        + "\n"
        + ("1" if checks_ok else "0")
    ).encode("ascii")


def _data_message(key: str, device_public_key: str, timestamp_text: str, nonce: str, dataset: str) -> bytes:
    return (
        DATA_PREFIX + key + "\n" + device_public_key + "\n" + timestamp_text + "\n" + nonce + "\n" + dataset
    ).encode("ascii")


def integrity_max_age_seconds() -> int:
    return _env_int("LICENCE_INTEGRITY_MAX_AGE_SECONDS", INTEGRITY_MAX_AGE_DEFAULT)


def _hex64(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    text = value.strip().lower()
    return text if re.fullmatch(r"[0-9a-f]{64}", text) else ""


def integrity_allowed_builds() -> list[dict]:
    """Allowed app builds from env OPSROOM_ALLOWED_BUILDS (JSON) or pro_builds.json.

    Fails closed: a missing, unreadable or empty list returns [].
    """
    raw = os.environ.get("OPSROOM_ALLOWED_BUILDS", "").strip()
    data: Any = None
    if raw:
        try:
            data = json.loads(raw)
        except Exception:  # noqa: BLE001
            return []
    else:
        override = os.environ.get("OPSROOM_ALLOWED_BUILDS_FILE", "").strip()
        path = Path(override) if override else BUILDS_FILE
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return []
    if isinstance(data, dict):
        data = data.get("builds")
    if not isinstance(data, list):
        return []
    out: list[dict] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        entry = {
            "version": str(item.get("version") or ""),
            "opsroom_dll_sha256": _hex64(item.get("opsroom_dll_sha256")),
            "windows_dll_sha256": _hex64(item.get("windows_dll_sha256")),
            "native_core_sha256": _hex64(item.get("native_core_sha256")),
        }
        if entry["opsroom_dll_sha256"] and entry["windows_dll_sha256"] and entry["native_core_sha256"]:
            out.append(entry)
    return out


def _activation_integrity_fresh(row: Any, now: Optional[int] = None) -> bool:
    """True when the activation row has a fresh, passing integrity report."""
    if int(_row_value(row, "integrity_ok", 0) or 0) != 1:
        return False
    at = int(_row_value(row, "integrity_at", 0) or 0)
    current = _now() if now is None else int(now)
    return at > 0 and at >= current - integrity_max_age_seconds()


def _pro_data_key(grant_token: str) -> bytes:
    return hashlib.sha256(b"OPSROOM-ORP1-DATA\n" + grant_token.encode("utf-8")).digest()


def seal_pro_data(grant_token: str, dataset: str, payload: Any) -> dict:
    """Encrypt a Pro dataset with AES-256-GCM keyed from the grant token."""
    plain = json.dumps(payload, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
    nonce = os.urandom(12)
    ciphertext = AESGCM(_pro_data_key(grant_token)).encrypt(nonce, plain, dataset.encode("ascii"))
    return {
        "ok": True,
        "dataset": dataset,
        "alg": "A256GCM-ORP1",
        "nonce": _b64u(nonce),
        "ciphertext": _b64u(ciphertext),
        "fetched_at": _iso(_now()),
    }


def _pro_data_packs() -> dict:
    """Pro theme packs from pro_data/packs.json plus the public content pack view."""
    themes: list[Any] = []
    try:
        data = json.loads((PRO_DATA_DIR / "packs.json").read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("theme_packs"), list):
            for item in data["theme_packs"]:
                if isinstance(item, dict) and all(item.get(k) for k in ("id", "name", "summary", "base", "surface", "edge")):
                    themes.append(
                        {
                            "id": str(item["id"]),
                            "name": str(item["name"]),
                            "summary": str(item["summary"]),
                            "base": str(item["base"]),
                            "surface": str(item["surface"]),
                            "edge": str(item["edge"]),
                        }
                    )
    except Exception:  # noqa: BLE001
        themes = []
    content: list[Any] = []
    try:
        import app_packs as _app_packs
        content = [_app_packs._public_view(entry) for entry in _app_packs._load_manifest_raw()]
    except Exception:  # noqa: BLE001
        content = []
    return {"theme_packs": themes, "content_packs": content}


def _pro_data_sync(conn: sqlite3.Connection, licence_id: str, kinds: tuple[str, ...]) -> list[dict]:
    """Read synced records (career profiles / pilot logbook) for one licence."""
    try:
        placeholders = ",".join("?" for _ in kinds)
        rows = conn.execute(
            "SELECT kind, record_id, version, updated_at, payload_json FROM sync_records "
            f"WHERE licence_id=? AND kind IN ({placeholders}) AND deleted=0 "
            "ORDER BY updated_at DESC LIMIT 500",
            (licence_id, *kinds),
        ).fetchall()
    except sqlite3.Error:
        return []
    records: list[dict] = []
    for row in rows:
        try:
            payload = json.loads(row["payload_json"] or "null")
        except Exception:  # noqa: BLE001
            payload = None
        records.append(
            {
                "kind": row["kind"],
                "id": row["record_id"],
                "version": int(row["version"] or 0),
                "updated_at": row["updated_at"],
                "payload": payload,
            }
        )
    return records


def _pro_data_payload(conn: sqlite3.Connection, lic: sqlite3.Row, dataset: str) -> Any:
    if dataset == "packs":
        return _pro_data_packs()
    if dataset == "career_profiles":
        return {"records": _pro_data_sync(conn, str(lic["licence_id"]), ("career", "career_profile"))}
    if dataset == "logbook":
        return {"records": _pro_data_sync(conn, str(lic["licence_id"]), ("flight",))}
    return {}


def _remember_nonce(device_hash: str, nonce: str) -> bool:
    """True when the (device, nonce) pair is fresh; remembers it for 600 s."""
    mono = time.monotonic()
    replay_key = (device_hash, nonce)
    with _PROOF_LOCK:
        for old in [k for k, exp in _PROOF_SEEN.items() if exp <= mono]:
            _PROOF_SEEN.pop(old, None)
        if replay_key in _PROOF_SEEN:
            return False
        _PROOF_SEEN[replay_key] = mono + PROOF_REPLAY_SECONDS
    return True


def _grant_message(key: str, device_public_key: str, timestamp_text: str, nonce: str) -> bytes:
    return (GRANT_PREFIX + key + "\n" + device_public_key + "\n" + timestamp_text + "\n" + nonce).encode("ascii")


def _attest_message(jti: str, key: str, device_public_key: str, counter: int) -> bytes:
    return (ATTEST_PREFIX + jti + "\n" + key + "\n" + device_public_key + "\n" + str(int(counter))).encode("ascii")


def build_attest_signature(priv: Any, key: Any, device_public_key: str, jti: str, counter: int) -> str:
    """Device signature for POST /attest (used by tests and the app spec)."""
    normalized = normalize_key(key)
    message = _attest_message(jti, normalized, str(device_public_key).strip(), int(counter))
    return _b64u(priv.sign(message, ec.ECDSA(hashes.SHA256())))


def _parse_attest_counter(value: Any) -> Optional[int]:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if 0 <= value <= 2**53 else None
    return None


def telemetry_summary(licence_key: Optional[str] = None, limit: int = 100) -> list[dict]:
    """Read-only aggregate telemetry rows for the admin view (masked keys)."""
    try:
        conn = _connect()
    except sqlite3.Error:
        return []
    try:
        key = normalize_key(licence_key) if licence_key else ""
        lim = max(1, min(int(limit), 500))
        if key:
            rows = conn.execute(
                "SELECT * FROM licence_telemetry WHERE licence_key=? ORDER BY last_at DESC, kind, code, app_version LIMIT ?",
                (key, lim),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM licence_telemetry ORDER BY last_at DESC, licence_key, kind, code, app_version LIMIT ?",
                (lim,),
            ).fetchall()
        return [
            {
                "licence_key_masked": mask_key(r["licence_key"]),
                "kind": r["kind"],
                "code": r["code"],
                "app_version": r["app_version"],
                "count": int(r["count"] or 0),
                "last_at": _iso(r["last_at"]),
            }
            for r in rows
        ]
    except sqlite3.Error:
        return []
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
    auto_revoked = False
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
                if existing is None and not _activation_enabled():
                    # Sales/activation closed: no new seat or first activation.
                    # An already activated PC still refreshes its nonce below.
                    conn.rollback()
                    deny = ("activation_closed", 403)
                    nonce = ""
                else:
                    nonce = _issue_nonce()
                if deny is not None:
                    pass
                elif existing is not None:
                    conn.execute(
                        "UPDATE activations SET nonce=?, nonce_issued_at=? WHERE licence_key=? AND seat_index=?",
                        (nonce, _now(), key, existing["seat_index"]),
                    )
                    _check_ip_abuse(conn, key, request)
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
                        # Watch the raw device key fingerprint, not the salted
                        # activation hash, so one PC reactivating never counts twice.
                        device_fp = hashlib.sha256(der).hexdigest()
                        conn.execute(
                            "INSERT OR REPLACE INTO activations(licence_key, seat_index, device_salt, device_hash, device_fp, activated_at, last_check_at, nonce, nonce_issued_at, revoked_at) VALUES (?,?,?,?,?,?,?,?,?,NULL)",
                            (key, seat, salt, device_hash, device_fp, now, now, nonce, now),
                        )
                        if _watch_device(key, device_fp, int(lic["seats"])):
                            _record_alert(
                                conn, key, "many_devices",
                                "more distinct devices than seats activated in the burst window",
                            )
                        distinct_24h = _watch_devices_24h(key, device_fp)
                        if distinct_24h >= _abuse_devices_limit():
                            _record_alert(conn, key, "many_devices_24h", f"{distinct_24h} distinct devices in 24 h")
                            if _auto_revoke(conn, key, "abuse:many_devices"):
                                auto_revoked = True
                        if not auto_revoked:
                            churn = _note_churn(key)
                            if churn >= _abuse_churn_limit():
                                _record_alert(conn, key, "seat_churn", f"{churn} seat changes in 10 min")
                                if _auto_revoke(conn, key, "abuse:seat_churn"):
                                    auto_revoked = True
                        if not auto_revoked:
                            _check_ip_abuse(conn, key, request)
                        conn.commit()
                        if auto_revoked:
                            deny = ("revoked", 403)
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
    try:
        import stt_relay_link
        stt_relay_link.sync_licence(key)
    except Exception:  # noqa: BLE001
        pass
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
                            _check_ip_abuse(conn, key, request)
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
    try:
        import stt_relay_link
        stt_relay_link.sync_licence(key)
    except Exception:  # noqa: BLE001
        pass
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
                churn = _note_churn(key)
                if churn >= _abuse_churn_limit():
                    _record_alert(conn, key, "seat_churn", f"{churn} seat changes in 10 min")
                    _auto_revoke(conn, key, "abuse:seat_churn")
                _check_ip_abuse(conn, key, request)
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
        _check_ip_abuse(conn, key, request)
        conn.commit()
        view = _licence_view(lic, int(row["seat_index"]))
        view["ok"] = True
        return view
    finally:
        conn.close()


@router.post("/grant")
async def grant(request: Request):
    """Issue a short-lived signed Pro grant (ORP1) to an activated device.

    Body {key, device_public_key, timestamp, nonce, signature}.  The device
    signs "OR-Grant\\n<KEY>\\n<device_public_key>\\n<timestamp>\\n<nonce>".
    """
    https = _require_https(request)
    if https:
        return https
    body = await _json_body(request)
    if body is None:
        return await _deny(request, "", "bad_request", "grant", 400)
    key = normalize_key(body.get("key"))
    der = _device_pubkey(body.get("device_public_key"))
    limited = _limit(request, key)
    if limited:
        return limited
    if not key or der is None:
        return await _deny(request, key, "bad_request", "grant", 400)
    device_key_text = str(body.get("device_public_key") or "").strip()
    timestamp = body.get("timestamp")
    nonce = body.get("nonce")
    signature = body.get("signature")
    if isinstance(timestamp, bool) or not isinstance(timestamp, (str, int)):
        return await _deny(request, key, "bad_request", "grant", 400)
    timestamp_text = str(timestamp).strip()
    if not re.fullmatch(r"\d{1,12}", timestamp_text):
        return await _deny(request, key, "bad_request", "grant", 400)
    if not isinstance(nonce, str) or not PROOF_NONCE_RE.match(nonce):
        return await _deny(request, key, "bad_request", "grant", 400)
    if not isinstance(signature, str) or not signature:
        return await _deny(request, key, "bad_request", "grant", 400)
    if abs(_now() - int(timestamp_text)) > PROOF_SKEW_SECONDS:
        return await _deny(request, key, "stale_timestamp", "grant", 401)
    if _load_signing_key() is None:
        return _err(503, "signing_key_missing")
    deny: Optional[tuple[str, int]] = None
    out: Optional[dict] = None
    conn = _connect()
    try:
        try:
            sig_bytes = _b64u_dec(signature)
        except Exception:  # noqa: BLE001
            sig_bytes = b""
        with _db_lock:
            lic = conn.execute("SELECT * FROM licences WHERE licence_key=?", (key,)).fetchone()
            state = _licence_state_error(lic)
            if state is not None or lic is None:
                deny = ("revoked", 403)
            else:
                row = _find_activation(conn, key, der)
                if row is None:
                    deny = ("not_activated", 403)
                else:
                    flags = _flags_of_row(lic["flags"])
                    is_pro = str(lic["plan"] or "").lower() == "pro" or any(f.startswith("pro.") for f in flags)
                    if not is_pro:
                        deny = ("pro_required", 403)
                    else:
                        verified = False
                        try:
                            pub = serialization.load_der_public_key(der)
                            pub.verify(
                                sig_bytes,
                                _grant_message(key, device_key_text, timestamp_text, nonce),
                                ec.ECDSA(hashes.SHA256()),
                            )
                            verified = True
                        except InvalidSignature:
                            verified = False
                        except Exception:  # noqa: BLE001
                            verified = False
                        if not verified:
                            deny = ("bad_signature", 401)
                        elif not _remember_nonce(str(row["device_hash"]), nonce):
                            deny = ("replayed", 409)
                        elif not _activation_integrity_fresh(row):
                            # Round 0.99.0: no grant without a fresh, passing, server-checked
                            # integrity report for this activation.  A patched build cannot
                            # get the ORP1 token that the Pro data vault key is derived from.
                            conn.rollback()
                            deny = ("integrity_required", 403)
                        else:
                            seat = int(row["seat_index"])
                            token = issue_grant(lic, seat, device_key_text)
                            payload, _gerr = verify_grant(token)
                            assert payload is not None
                            _check_ip_abuse(conn, key, request)
                            conn.commit()
                            out = {
                                "ok": True,
                                "grant": token,
                                "expires_at": _iso(payload["exp"]),
                                "ttl": int(payload["exp"]) - int(payload["iat"]),
                                "plan": str(lic["plan"] or ""),
                                "flags": flags,
                                "seat": seat,
                            }
    finally:
        conn.close()
    if deny is not None:
        return await _deny(request, key, deny[0], "grant", deny[1])
    assert out is not None
    return JSONResponse(content=out, headers={"Cache-Control": "no-store"})


@router.post("/attest/challenge")
async def attest_challenge(request: Request):
    """Issue a signed one-time attestation challenge (no key existence leak)."""
    https = _require_https(request)
    if https:
        return https
    body = await _json_body(request)
    if body is None:
        return await _deny(request, "", "bad_request", "attest_challenge", 400)
    key = normalize_key(body.get("key"))
    der = _device_pubkey(body.get("device_public_key"))
    limited = _limit(request, key)
    if limited:
        return limited
    if not key or der is None:
        return await _deny(request, key, "bad_request", "attest_challenge", 400)
    if _load_signing_key() is None:
        return _err(503, "signing_key_missing")
    ttl = _env_int_range("LICENCE_ATTEST_CHALLENGE_TTL_SECONDS", ATTEST_CHALLENGE_TTL_DEFAULT, 30, 600)
    now = _now()
    exp = now + ttl
    jti = secrets.token_urlsafe(16)
    challenge = _b64u(secrets.token_bytes(32))
    kid = _signing_key_id or (_active_public_key() or {}).get("kid", "")
    server_sig = _sign_prefixed(
        CHALLENGE_TOKEN_PREFIX,
        {"typ": "challenge", "jti": jti, "challenge": challenge, "exp": exp, "kid": kid},
    )
    conn = _connect()
    try:
        with _db_lock:
            conn.execute("DELETE FROM licence_challenges WHERE created_at < ?", (now - 3600,))
            lic = conn.execute("SELECT 1 FROM licences WHERE licence_key=?", (key,)).fetchone()
            row = _find_activation(conn, key, der) if lic is not None else None
            salt = str(row["device_salt"]) if row is not None else ""
            dhash = str(row["device_hash"]) if row is not None else ""
            conn.execute(
                "INSERT INTO licence_challenges(jti, licence_key, device_salt, device_hash, challenge, expires_at, used_at, created_at) VALUES (?,?,?,?,?,?,NULL,?)",
                (jti, key, salt, dhash, challenge, exp, now),
            )
            conn.commit()
    finally:
        conn.close()
    return JSONResponse(
        content={"ok": True, "jti": jti, "challenge": challenge, "expires_at": _iso(exp), "kid": kid, "server_sig": server_sig},
        headers={"Cache-Control": "no-store"},
    )


@router.post("/attest")
async def attest(request: Request):
    """Device attestation: signed server challenge + monotonic device counter."""
    https = _require_https(request)
    if https:
        return https
    body = await _json_body(request)
    if body is None:
        return await _deny(request, "", "bad_request", "attest", 400)
    key = normalize_key(body.get("key"))
    der = _device_pubkey(body.get("device_public_key"))
    limited = _limit(request, key)
    if limited:
        return limited
    if not key or der is None:
        return await _deny(request, key, "bad_request", "attest", 400)
    device_key_text = str(body.get("device_public_key") or "").strip()
    jti = body.get("jti")
    counter = _parse_attest_counter(body.get("counter"))
    signature = body.get("signature")
    if not isinstance(jti, str) or not re.fullmatch(r"[A-Za-z0-9_-]{8,64}", jti):
        return await _deny(request, key, "bad_request", "attest", 400)
    if counter is None or not isinstance(signature, str) or not signature:
        return await _deny(request, key, "bad_request", "attest", 400)
    if _load_signing_key() is None:
        return _err(503, "signing_key_missing")
    deny: Optional[tuple[str, int]] = None
    out: Optional[dict] = None
    conn = _connect()
    try:
        try:
            sig_bytes = _b64u_dec(signature)
        except Exception:  # noqa: BLE001
            sig_bytes = b""
        with _db_lock:
            conn.execute("BEGIN IMMEDIATE")
            ch = conn.execute("SELECT * FROM licence_challenges WHERE jti=?", (jti,)).fetchone()
            now = _now()
            if ch is None or ch["used_at"] is not None or int(ch["expires_at"]) <= now:
                conn.rollback()
                deny = ("bad_challenge", 409)
            else:
                lic = conn.execute("SELECT * FROM licences WHERE licence_key=?", (key,)).fetchone()
                state = _licence_state_error(lic)
                row = _find_activation(conn, key, der) if (lic is not None and state is None) else None
                mismatch = str(ch["licence_key"]) != key
                if not mismatch and ch["device_hash"]:
                    if lic is not None:
                        for act in conn.execute(
                            "SELECT device_salt, device_hash FROM activations WHERE licence_key=?", (key,)
                        ).fetchall():
                            if hmac.compare_digest(_device_hash(act["device_salt"], der), act["device_hash"]):
                                mismatch = not hmac.compare_digest(str(act["device_hash"]), str(ch["device_hash"]))
                                break
                if mismatch:
                    conn.rollback()
                    deny = ("revoked", 403)
                elif state is not None or lic is None or row is None:
                    conn.rollback()
                    deny = ("revoked", 403)
                elif counter <= int(row["attest_counter"] or 0):
                    conn.rollback()
                    deny = ("counter_rollback", 409)
                else:
                    try:
                        pub = serialization.load_der_public_key(der)
                        pub.verify(
                            sig_bytes,
                            _attest_message(jti, key, device_key_text, counter),
                            ec.ECDSA(hashes.SHA256()),
                        )
                        verified = True
                    except (InvalidSignature, ValueError, Exception):  # noqa: BLE001
                        verified = False
                    if not verified:
                        conn.rollback()
                        deny = ("bad_signature", 401)
                    else:
                        seat = int(row["seat_index"])
                        conn.execute("UPDATE licence_challenges SET used_at=? WHERE jti=?", (now, jti))
                        conn.execute(
                            "UPDATE activations SET attest_counter=?, last_attest_at=?, last_check_at=? WHERE licence_key=? AND seat_index=?",
                            (counter, now, now, key, seat),
                        )
                        _check_ip_abuse(conn, key, request)
                        conn.commit()
                        try:
                            licence_exp = int(lic["expires_at"] or 0)
                        except (TypeError, ValueError):
                            licence_exp = 0
                        exp = now + ATTEST_RECEIPT_TTL
                        if licence_exp > 0:
                            exp = min(exp, licence_exp)
                        receipt = {
                            "typ": "attest",
                            "lid": str(lic["licence_id"]),
                            "seat": seat,
                            "dph": _device_pub_hash(device_key_text),
                            "counter": counter,
                            "iat": now,
                            "exp": exp,
                            "jti": jti,
                        }
                        out = {
                            "ok": True,
                            "counter": counter,
                            "attestation": _sign_prefixed(CHALLENGE_TOKEN_PREFIX, receipt),
                            "expires_at": _iso(exp),
                        }
    finally:
        conn.close()
    if deny is not None:
        return await _deny(request, key, deny[0], "attest", deny[1])
    assert out is not None
    return JSONResponse(content=out, headers={"Cache-Control": "no-store"})


@router.post("/telemetry")
async def telemetry(request: Request):
    """Minimal tamper / crash counters. Aggregate rows only, no personal data."""
    https = _require_https(request)
    if https:
        return https
    try:
        raw = await request.body()
    except Exception:  # noqa: BLE001
        raw = b""
    if len(raw) > TELEMETRY_MAX_BYTES:
        return await _deny(request, "", "bad_request", "telemetry", 400)
    try:
        body = json.loads(raw.decode("utf-8") or "{}")
    except Exception:  # noqa: BLE001
        body = None
    if not isinstance(body, dict):
        return await _deny(request, "", "bad_request", "telemetry", 400)
    key = normalize_key(body.get("key"))
    der = _device_pubkey(body.get("device_public_key"))
    limited = _limit(request, key)
    if limited:
        return limited
    if not key or der is None:
        return await _deny(request, key, "bad_request", "telemetry", 400)
    nonce = body.get("nonce")
    signature = body.get("signature")
    if not isinstance(nonce, str) or not PROOF_NONCE_RE.match(nonce) or not isinstance(signature, str) or not signature:
        return await _deny(request, key, "bad_request", "telemetry", 400)
    app_version = re.sub(r"[^A-Za-z0-9._-]", "", str(body.get("app_version") or ""))[:32] or "unknown"
    events = body.get("events")
    if not isinstance(events, list) or len(events) == 0:
        return await _deny(request, key, "bad_request", "telemetry", 400)
    cleaned: list[tuple[str, str]] = []
    for item in events[:TELEMETRY_MAX_EVENTS]:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("type") or "").strip().lower()
        if kind not in TELEMETRY_TYPES:
            continue
        code = str(item.get("code") or "none").strip()
        if not _TELEMETRY_CODE_RE.match(code):
            code = "none"
        cleaned.append((kind, code))
    if not cleaned:
        return await _deny(request, key, "bad_request", "telemetry", 400)
    conn = _connect()
    try:
        with _db_lock:
            lic = conn.execute("SELECT 1 FROM licences WHERE licence_key=?", (key,)).fetchone()
            row = _find_activation_any(conn, key, der) if lic is not None else None
            if lic is None or row is None:
                return await _deny(request, key, "revoked", "telemetry", 403)
            try:
                nonce_bytes = _b64u_dec(nonce)
                sig_bytes = _b64u_dec(signature)
                pub = serialization.load_der_public_key(der)
                pub.verify(sig_bytes, nonce_bytes, ec.ECDSA(hashes.SHA256()))
                verified = True
            except (InvalidSignature, ValueError, Exception):  # noqa: BLE001
                verified = False
            if not verified:
                return await _deny(request, key, "bad_signature", "telemetry", 401)
            now = _now()
            for kind, code in cleaned:
                conn.execute(
                    "INSERT INTO licence_telemetry(licence_key, kind, code, app_version, count, first_at, last_at) "
                    "VALUES (?,?,?,?,1,?,?) "
                    "ON CONFLICT(licence_key, kind, code, app_version) DO UPDATE SET "
                    "count = count + 1, last_at = excluded.last_at",
                    (key, kind, code, app_version, now, now),
                )
            if any(kind in TELEMETRY_ALERT_TYPES for kind, _code in cleaned):
                _record_alert(conn, key, "tamper", "telemetry")
            conn.commit()
            return {"ok": True, "accepted": len(cleaned)}
    finally:
        conn.close()


@router.post("/integrity")
async def integrity(request: Request):
    """Server-checked app integrity report (signed by the device key).

    Body {key, device_public_key, timestamp, nonce, signature, app_version,
    report:{opsroom_dll_sha256, windows_dll_sha256, native_core_sha256,
    tamper_ok, local_integrity_ok, native_ok}}.  The allow-list comes from
    OPSROOM_ALLOWED_BUILDS (JSON) or pro_builds.json and fails closed.
    """
    https = _require_https(request)
    if https:
        return https
    body = await _json_body(request)
    if body is None:
        return await _deny(request, "", "bad_request", "integrity", 400)
    key = normalize_key(body.get("key"))
    der = _device_pubkey(body.get("device_public_key"))
    limited = _limit(request, key)
    if limited:
        return limited
    report = body.get("report")
    if not key or der is None or not isinstance(report, dict):
        return await _deny(request, key, "bad_request", "integrity", 400)
    device_key_text = str(body.get("device_public_key") or "").strip()
    timestamp = body.get("timestamp")
    nonce = body.get("nonce")
    signature = body.get("signature")
    if isinstance(timestamp, bool) or not isinstance(timestamp, (str, int)):
        return await _deny(request, key, "bad_request", "integrity", 400)
    timestamp_text = str(timestamp).strip()
    if not re.fullmatch(r"\d{1,12}", timestamp_text):
        return await _deny(request, key, "bad_request", "integrity", 400)
    if not isinstance(nonce, str) or not PROOF_NONCE_RE.match(nonce) or not isinstance(signature, str) or not signature:
        return await _deny(request, key, "bad_request", "integrity", 400)
    if abs(_now() - int(timestamp_text)) > PROOF_SKEW_SECONDS:
        return await _deny(request, key, "stale_timestamp", "integrity", 401)
    opsroom_sha = _hex64(report.get("opsroom_dll_sha256"))
    windows_sha = _hex64(report.get("windows_dll_sha256"))
    native_sha = _hex64(report.get("native_core_sha256"))
    check_values = [report.get("tamper_ok"), report.get("local_integrity_ok"), report.get("native_ok")]
    if not opsroom_sha or not windows_sha or not native_sha or not all(isinstance(v, bool) for v in check_values):
        return await _deny(request, key, "bad_request", "integrity", 400)
    checks_ok = all(bool(v) for v in check_values)
    deny: Optional[str] = None
    out: Optional[dict] = None
    conn = _connect()
    try:
        with _db_lock:
            lic = conn.execute("SELECT * FROM licences WHERE licence_key=?", (key,)).fetchone()
            state = _licence_state_error(lic)
            if lic is None:
                deny = ("revoked", 403)
            else:
                row = _find_activation(conn, key, der)
                if row is None:
                    deny = ("revoked", 403)
                else:
                    verified = False
                    try:
                        pub = serialization.load_der_public_key(der)
                        pub.verify(
                            _b64u_dec(signature),
                            _integrity_message(key, device_key_text, timestamp_text, nonce, opsroom_sha, native_sha, checks_ok),
                            ec.ECDSA(hashes.SHA256()),
                        )
                        verified = True
                    except InvalidSignature:
                        verified = False
                    except Exception:  # noqa: BLE001
                        verified = False
                    if not verified:
                        deny = "bad_signature"
                    elif not _remember_nonce(str(row["device_hash"]), nonce):
                        deny = "replayed"
                    else:
                        build_ok = any(
                            entry["opsroom_dll_sha256"] == opsroom_sha
                            and entry["windows_dll_sha256"] == windows_sha
                            and entry["native_core_sha256"] == native_sha
                            for entry in integrity_allowed_builds()
                        )
                        now = _now()
                        seat = int(row["seat_index"])
                        ok = build_ok and checks_ok
                        conn.execute(
                            "UPDATE activations SET integrity_ok=?, integrity_at=?, integrity_build=? "
                            "WHERE licence_key=? AND seat_index=?",
                            (1 if ok else 0, now, opsroom_sha, key, seat),
                        )
                        conn.commit()
                        if ok:
                            out = {
                                "ok": True,
                                "build_ok": True,
                                "integrity_ok": True,
                                "next_after_seconds": integrity_max_age_seconds(),
                            }
                        elif not build_ok:
                            deny = "build_mismatch"
                        else:
                            deny = "integrity_failed"
    finally:
        conn.close()
    if deny is not None:
        code = deny[0] if isinstance(deny, tuple) else deny
        status = (deny[1] if isinstance(deny, tuple) else (401 if code == "bad_signature" else 409 if code == "replayed" else 403))
        return await _deny(request, key, code, "integrity", status)
    assert out is not None
    return JSONResponse(content=out, headers={"Cache-Control": "no-store"})


@router.post("/data")
async def pro_data(request: Request):
    """Sealed Pro data vault: packs, career_profiles, logbook.

    Needs X-Opsroom-Grant (valid ORP1 grant) plus a device-signed body
    {key, device_public_key, timestamp, nonce, signature, dataset} over
    "OR-Data\\n<KEY>\\n<device_public_key>\\n<timestamp>\\n<nonce>\\n<dataset>".
    Returns the dataset encrypted with AES-256-GCM; the key is derived from the
    grant token, so a client without a valid grant holds no decryption key.
    """
    https = _require_https(request)
    if https:
        return https
    body = await _json_body(request)
    if body is None:
        return await _deny(request, "", "bad_request", "data", 400)
    key = normalize_key(body.get("key"))
    der = _device_pubkey(body.get("device_public_key"))
    limited = _limit(request, key)
    if limited:
        return limited
    dataset = str(body.get("dataset") or "").strip().lower()
    required_flag = PRO_DATA_DATASETS.get(dataset)
    if not key or der is None or not required_flag:
        return await _deny(request, key, "bad_request", "data", 400)
    device_key_text = str(body.get("device_public_key") or "").strip()
    timestamp = body.get("timestamp")
    nonce = body.get("nonce")
    signature = body.get("signature")
    if isinstance(timestamp, bool) or not isinstance(timestamp, (str, int)):
        return await _deny(request, key, "bad_request", "data", 400)
    timestamp_text = str(timestamp).strip()
    if not re.fullmatch(r"\d{1,12}", timestamp_text):
        return await _deny(request, key, "bad_request", "data", 400)
    if not isinstance(nonce, str) or not PROOF_NONCE_RE.match(nonce) or not isinstance(signature, str) or not signature:
        return await _deny(request, key, "bad_request", "data", 400)
    if abs(_now() - int(timestamp_text)) > PROOF_SKEW_SECONDS:
        return await _deny(request, key, "stale_timestamp", "data", 401)
    grant_token = (request.headers.get("x-opsroom-grant") or "").strip()
    if not grant_token:
        return await _deny(request, key, "grant_required", "data", 403)
    grant_payload, grant_err = verify_grant(grant_token)
    if grant_payload is None:
        code = "grant_expired" if grant_err == "grant_expired" else "bad_grant"
        return await _deny(request, key, code, "data", 403)
    deny: Optional[tuple[str, int]] = None
    out: Optional[dict] = None
    conn = _connect()
    try:
        with _db_lock:
            lic = conn.execute("SELECT * FROM licences WHERE licence_key=?", (key,)).fetchone()
            state = _licence_state_error(lic)
            if state is not None or lic is None:
                deny = ("revoked", 403)
            else:
                row = _find_activation(conn, key, der)
                if row is None:
                    deny = ("not_activated", 403)
                else:
                    verified = False
                    try:
                        pub = serialization.load_der_public_key(der)
                        pub.verify(
                            _b64u_dec(signature),
                            _data_message(key, device_key_text, timestamp_text, nonce, dataset),
                            ec.ECDSA(hashes.SHA256()),
                        )
                        verified = True
                    except InvalidSignature:
                        verified = False
                    except Exception:  # noqa: BLE001
                        verified = False
                    if not verified:
                        deny = ("bad_signature", 401)
                    elif not _remember_nonce(str(row["device_hash"]), nonce):
                        deny = ("replayed", 409)
                    else:
                        seat = int(row["seat_index"])
                        lic_flags = set(_flags_of_row(lic["flags"]))
                        grant_flags = grant_payload.get("flags") if isinstance(grant_payload.get("flags"), list) else []
                        if (
                            grant_payload.get("lid") != lic["licence_id"]
                            or grant_payload.get("kref") != _key_ref(key)
                            or grant_payload.get("dph") != _device_pub_hash(device_key_text)
                            or int(grant_payload.get("seat") or 0) != seat
                        ):
                            deny = ("bad_grant", 403)
                        elif required_flag not in lic_flags or required_flag not in grant_flags:
                            deny = ("pro_required", 403)
                        elif not _activation_integrity_fresh(row):
                            deny = ("integrity_required", 403)
                        else:
                            out = seal_pro_data(grant_token, dataset, _pro_data_payload(conn, lic, dataset))
    finally:
        conn.close()
    if deny is not None:
        return await _deny(request, key, deny[0], "data", deny[1])
    assert out is not None
    return JSONResponse(content=out, headers={"Cache-Control": "no-store"})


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
