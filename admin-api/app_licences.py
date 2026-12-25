"""OPS ROOM app licence service (round 0.45.0).

Licence keys (OR-XXXX-XXXX-XXXX-XXXX), two seats per key, each seat bound to one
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
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from collections import deque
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
KEY_RE = re.compile(r"^OR-[0-9A-Z]{4}-[0-9A-Z]{4}-[0-9A-Z]{4}-[0-9A-Z]{4}$")
MAX_BODY = 8192

router = APIRouter(prefix="/api/licence", tags=["licence"])

_db_lock = threading.Lock()
_signing_key: Optional[ed25519.Ed25519PrivateKey] = None
_signing_key_failed = False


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
    if re.fullmatch(r"OR[0-9A-Z]{14}", key):
        key = "OR-" + key[2:6] + "-" + key[6:10] + "-" + key[10:14] + "-" + key[14:18]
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
                seats       INTEGER NOT NULL DEFAULT 2,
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
            """
        )
        conn.execute("INSERT OR IGNORE INTO schema_meta(key, value) VALUES ('schema_version', '1')")
        conn.commit()
    finally:
        conn.close()


def _load_signing_key() -> Optional[ed25519.Ed25519PrivateKey]:
    global _signing_key, _signing_key_failed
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
        return key
    except Exception as exc:  # noqa: BLE001
        _signing_key_failed = True
        print(f"licence: signing key unavailable ({exc})", flush=True)
        return None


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

    def allow(self, key: str) -> bool:
        if not key:
            return True
        now = time.monotonic()
        with self._lock:
            q = self._hits.setdefault(key, deque())
            while q and now - q[0] > self.window:
                q.popleft()
            if len(q) >= self.limit:
                return False
            q.append(now)
            if len(self._hits) > 50000:  # bound memory
                for old in [k for k, v in list(self._hits.items()) if not v]:
                    self._hits.pop(old, None)
            return True


_ip_limiter = _Limiter(60)        # all licence endpoints, per IP, per minute
_key_limiter = _Limiter(20)       # per licence key, per minute


def _client_ip(request: Request) -> str:
    real = request.headers.get("x-real-ip")
    if real:
        return real.strip()[:64]
    return (request.client.host if request.client else "")[:64]


def _limit(request: Request, key: str = "") -> Optional[JSONResponse]:
    if not _ip_limiter.allow("ip:" + _client_ip(request)) or (key and not _key_limiter.allow("key:" + key)):
        return JSONResponse(status_code=429, content={"ok": False, "error": "rate_limited"}, headers={"Retry-After": "60"})
    return None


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
    payload = {
        "dk": _b64u(hashlib.sha256(der).digest()),
        "exp": int(lic["expires_at"]),
        "flags": json.loads(lic["flags"]),
        "iat": _now(),
        "lid": lic["licence_id"],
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
    if lic is None:
        return _err(404, "invalid_key")
    if lic["status"] != "active":
        return _err(403, "revoked")
    if int(lic["expires_at"]) <= _now():
        return _err(403, "expired")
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
        return _err(400, "bad_request")
    key = normalize_key(body.get("key"))
    der = _device_pubkey(body.get("device_public_key"))
    limited = _limit(request, key)
    if limited:
        return limited
    if not key or der is None:
        return _err(400, "bad_request")
    if _load_signing_key() is None:
        return _err(503, "signing_key_missing")
    conn = _connect()
    try:
        with _db_lock:
            lic = conn.execute("SELECT * FROM licences WHERE licence_key=?", (key,)).fetchone()
            state = _licence_state_error(lic)
            if state:
                return state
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
                    return _err(409, "seats_exhausted")
                seat = free[0]
                salt = secrets.token_hex(16)
                now = _now()
                conn.execute(
                    "INSERT OR REPLACE INTO activations(licence_key, seat_index, device_salt, device_hash, activated_at, last_check_at, nonce, nonce_issued_at, revoked_at) VALUES (?,?,?,?,?,?,?,?,NULL)",
                    (key, seat, salt, _device_hash(salt, der), now, now, nonce, now),
                )
                conn.commit()
            token = _token_for(lic, seat, der)
            return {
                "ok": True,
                "token": token,
                "licence": _licence_view(lic, seat),
                "next_nonce": nonce,
                "next_check_hours": NEXT_CHECK_HOURS,
                "grace_days": GRACE_DAYS,
            }
    finally:
        conn.close()


@router.post("/verify")
async def verify(request: Request):
    https = _require_https(request)
    if https:
        return https
    body = await _json_body(request)
    if body is None:
        return _err(400, "bad_request")
    key = normalize_key(body.get("key"))
    der = _device_pubkey(body.get("device_public_key"))
    limited = _limit(request, key)
    if limited:
        return limited
    if not key or der is None:
        return _err(400, "bad_request")
    nonce = body.get("nonce")
    signature = body.get("signature")
    if not isinstance(nonce, str) or not isinstance(signature, str):
        return _err(400, "bad_request")
    if _load_signing_key() is None:
        return _err(503, "signing_key_missing")
    conn = _connect()
    try:
        with _db_lock:
            lic = conn.execute("SELECT * FROM licences WHERE licence_key=?", (key,)).fetchone()
            state = _licence_state_error(lic)
            if state:
                return state
            row = _find_activation(conn, key, der)
            if row is None:
                return _err(404, "not_activated")
            if not row["nonce"] or not hmac.compare_digest(str(row["nonce"]), nonce):
                return _err(409, "bad_nonce")
            try:
                nonce_bytes = _b64u_dec(nonce)
                sig_bytes = _b64u_dec(signature)
                pub = serialization.load_der_public_key(der)
                pub.verify(sig_bytes, nonce_bytes, ec.ECDSA(hashes.SHA256()))
            except (InvalidSignature, ValueError, Exception):  # noqa: BLE001
                return _err(401, "bad_signature")
            new_nonce = _issue_nonce()
            now = _now()
            conn.execute(
                "UPDATE activations SET last_check_at=?, nonce=?, nonce_issued_at=? WHERE licence_key=? AND seat_index=?",
                (now, new_nonce, now, key, row["seat_index"]),
            )
            conn.commit()
            token = _token_for(lic, int(row["seat_index"]), der)
            return {
                "ok": True,
                "token": token,
                "licence": _licence_view(lic, int(row["seat_index"])),
                "next_nonce": new_nonce,
                "next_check_hours": NEXT_CHECK_HOURS,
                "grace_days": GRACE_DAYS,
            }
    finally:
        conn.close()


@router.post("/deactivate")
async def deactivate(request: Request):
    https = _require_https(request)
    if https:
        return https
    body = await _json_body(request)
    if body is None:
        return _err(400, "bad_request")
    key = normalize_key(body.get("key"))
    der = _device_pubkey(body.get("device_public_key"))
    limited = _limit(request, key)
    if limited:
        return limited
    if not key or der is None:
        return _err(400, "bad_request")
    conn = _connect()
    try:
        with _db_lock:
            lic = conn.execute("SELECT * FROM licences WHERE licence_key=?", (key,)).fetchone()
            if lic is None:
                return _err(404, "invalid_key")
            row = _find_activation(conn, key, der)
            if row is None:
                return _err(404, "not_activated")
            conn.execute("DELETE FROM activations WHERE licence_key=? AND seat_index=?", (key, row["seat_index"]))
            conn.commit()
            return {"ok": True, "released_seat": int(row["seat_index"])}
    finally:
        conn.close()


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
        return _err(400, "bad_request")
    conn = _connect()
    try:
        lic = conn.execute("SELECT * FROM licences WHERE licence_key=?", (key,)).fetchone()
        state = _licence_state_error(lic)
        if state:
            return state
        row = _find_activation(conn, key, der)
        if row is None:
            return _err(403, "not_activated")
        view = _licence_view(lic, int(row["seat_index"]))
        view["ok"] = True
        return view
    finally:
        conn.close()


@router.get("/ping")
async def ping():
    return {"ok": True, "service": "opsroom-licence", "schema": 1}


try:
    init_db()
except Exception as exc:  # noqa: BLE001
    print(f"licence: init_db failed ({exc})", flush=True)
