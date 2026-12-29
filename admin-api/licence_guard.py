"""Shared Pro endpoint entitlement guard (DRM hardening, round 0.57.0).

Every Pro endpoint (cloud voice, cloud logbook sync, live page, Pro roadmap
vote) checks the licence through this module instead of reading the licence
table on its own.  The checks, in order:

1. ``X-Licence-Key`` is a well-formed key that exists in ``licences``.
2. The licence row is ``active`` and not expired.
3. The required product flag is present (for the Pro roadmap: the licence is
   Pro, i.e. plan ``pro`` or at least one ``pro.*`` flag).  The server flags
   are the only source of truth; client flags are never trusted.
4. Device seat enforcement: the licence has at least one active activation
   row (``revoked_at IS NULL``).  A key that was never activated, or whose
   seats were all released / revoked, is refused with ``not_activated``.
5. Optional device proof (transitional, env ``LICENCE_DEVICE_PROOF``):

   Headers:
     X-Device-Public-Key   base64url SPKI DER of the P-256 device key
     X-Licence-Timestamp   unix seconds
     X-Licence-Nonce       base64url, 12..64 random bytes
     X-Licence-Signature   base64url DER ECDSA P-256 SHA-256 signature over

       "OR-Pro\\n" + UPPER(x-licence-key) + "\\n" + x-device-public-key
       + "\\n" + timestamp + "\\n" + nonce

   The signature must verify, the timestamp must be within +/-300 s, the
   nonce must not be in the in-memory replay cache (600 s TTL) and the device
   public key must match an active activation row.

   ``LICENCE_DEVICE_PROOF``:
     ``optional`` (default)  missing proof is allowed (shipped clients keep
                             working); if any proof header is present, all are
                             required and must be valid.
     ``required``            missing proof is refused (403 device_proof_required).
     ``off``                 proof headers are ignored; the seat check still runs.

6. Short-lived signed Pro grants (env ``LICENCE_GRANT_MODE``, header
   ``X-Opsroom-Grant``):

   A grant is an Ed25519-signed ``ORP1`` token issued by the licence service
   (``POST /api/licence/grant``) for one licence, one seat and one device key.
   It expires after LICENCE_GRANT_TTL_SECONDS (default 300 s, max 900 s).
   When a grant header is sent it must verify against the active or an old
   verify key, and the live checks still run: the licence row must be active
   and unexpired, the required flag must be in the server flags AND in the
   grant flags, the grant licence id, key ref (sha256 of the key, first 16
   hex) and device hash (sha256 of X-Device-Public-Key, first 16 hex) must
   match, and the grant seat must be the active activation row of that
   device.  Error codes: ``bad_grant`` (bad format, signature or binding),
   ``grant_expired`` (ttl over), ``grant_required`` (mode required, no grant
   header), ``flag_off`` (required flag not in the grant).

   ``LICENCE_GRANT_MODE``:
     ``optional`` (default)  no grant header: the legacy key + device proof
                             path above is used; a grant header, if sent,
                             must be valid.
     ``required``            no grant header is refused (403 grant_required).
     ``off``                 the grant header is ignored; legacy path only.

7. Failure rate limiting: repeated authentication failures from one hashed
   client address or one licence key are refused with 429 (Retry-After: 60).

GDPR: the guard stores nothing.  IP addresses are used only as a salted
in-memory hash for the rate limiter and are never logged or written to disk.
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
from typing import Any, Optional

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import Request

DEFAULT_DB_PATH = "/opt/opsroom-licences/licences.sqlite3"
KEY_RE = re.compile(r"^OR-(?:[0-9A-Z]{4}-){3,6}[0-9A-Z]{4}$")

PROOF_SKEW_SECONDS = 300
NONCE_TTL_SECONDS = 600
FAIL_LIMIT = int(os.environ.get("LICENCE_FAIL_LIMIT_PER_MIN", "30"))
FAIL_WINDOW_SECONDS = 60.0
_RETRY_AFTER = {"Retry-After": "60"}

PROOF_HEADERS = (
    "x-device-public-key",
    "x-licence-timestamp",
    "x-licence-nonce",
    "x-licence-signature",
)
PROOF_PREFIX = "OR-Pro\n"


# --------------------------------------------------------------------------- helpers


def _now() -> int:
    return int(time.time())


def _db_path() -> str:
    return os.environ.get("LICENCE_DB_PATH", DEFAULT_DB_PATH)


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


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64u_dec(text: Any) -> Optional[bytes]:
    if not isinstance(text, str) or not text or len(text) > 4096:
        return None
    pad = "=" * (-len(text) % 4)
    try:
        return base64.urlsafe_b64decode(text + pad)
    except Exception:  # noqa: BLE001
        return None


def _device_pubkey(text: Any) -> Optional[bytes]:
    der = _b64u_dec(text)
    if der is None or len(der) > 512:
        return None
    try:
        key = serialization.load_der_public_key(der)
        if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
            return None
        return der
    except Exception:  # noqa: BLE001
        return None


def _device_hash(salt_hex: str, der: bytes) -> str:
    return hashlib.sha256(bytes.fromhex(salt_hex) + der).hexdigest()


def _flags_of(raw: Any) -> list[str]:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:  # noqa: BLE001
            raw = [part.strip() for part in raw.split(",")]
    if not isinstance(raw, list):
        return []
    return [str(item) for item in raw]


def proof_mode() -> str:
    mode = (os.environ.get("LICENCE_DEVICE_PROOF") or "optional").strip().lower()
    return mode if mode in ("optional", "required", "off") else "optional"


def _mounted_grant_mode() -> str:
    """Read LICENCE_GRANT_MODE from the mounted env file when it is not in the
    process environment (same file FO relay reads: SERVER_ENV_FILE or
    /host-opsroom/.env).  Lets the owner switch the mode without a rebuild."""
    path = os.environ.get("SERVER_ENV_FILE") or "/host-opsroom/.env"
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                text = line.strip()
                if not text or text.startswith("#") or "=" not in text:
                    continue
                name, _, value = text.partition("=")
                if name.strip() == "LICENCE_GRANT_MODE":
                    return value.strip().strip("'").strip('"')
    except OSError:
        pass
    return ""


def grant_mode() -> str:
    mode = (os.environ.get("LICENCE_GRANT_MODE") or _mounted_grant_mode() or "optional").strip().lower()
    return mode if mode in ("optional", "required", "off") else "optional"


def _grant_key_ref(key: str) -> str:
    return hashlib.sha256(str(key).strip().upper().encode("utf-8")).hexdigest()[:16]


def _grant_device_hash(device_public_key: str) -> str:
    return hashlib.sha256(str(device_public_key).strip().encode("utf-8")).hexdigest()[:16]


def _check_grant_token(token: str) -> tuple[Optional[dict[str, Any]], str]:
    """Verify the ORP1 signature and TTL through app_licences (single source of crypto)."""
    try:
        import app_licences  # local import: avoids a circular import at module load
        verify_grant = getattr(app_licences, "verify_grant", None)
        if not callable(verify_grant):
            return None, "bad_grant"
        payload, err = verify_grant(token)
    except Exception:  # noqa: BLE001
        return None, "bad_grant"
    if not isinstance(payload, dict):
        return None, err or "bad_grant"
    return payload, ""


def verify_grant_payload(
    payload: dict[str, Any],
    *,
    licence_key: str,
    licence_id: str,
    plan: str,
    licence_flags: list[str],
    required_flags: tuple[str, ...],
    require_pro: bool,
    device_public_key: str,
    activation_row: Any,
) -> Optional[str]:
    """Check a signed grant payload against the live licence and device.

    Returns None when the grant is valid for this request, or an error code
    (``bad_grant``, ``grant_expired``, ``flag_off``).
    """
    if not isinstance(payload, dict) or payload.get("typ") != "grant" or payload.get("v") != 1:
        return "bad_grant"
    try:
        exp = int(payload.get("exp") or 0)
    except (TypeError, ValueError):
        return "bad_grant"
    if exp <= _now():
        return "grant_expired"
    if str(payload.get("lid") or "") != str(licence_id):
        return "bad_grant"
    if str(payload.get("kref") or "") != _grant_key_ref(licence_key):
        return "bad_grant"
    grant_flags = payload.get("flags")
    if not isinstance(grant_flags, list):
        return "bad_grant"
    grant_flags_text = [str(flag) for flag in grant_flags]
    if required_flags and not any(flag in grant_flags_text for flag in required_flags):
        return "flag_off"
    if require_pro:
        grant_plan = str(payload.get("plan") or "").lower()
        if grant_plan != "pro" and not any(flag.startswith("pro.") for flag in grant_flags_text):
            return "flag_off"
    if device_public_key:
        if str(payload.get("dph") or "") != _grant_device_hash(device_public_key):
            return "bad_grant"
    else:
        return "bad_grant"
    if activation_row is None:
        return "bad_grant"
    try:
        grant_seat = int(payload.get("seat") or 0)
        active_seat = int(activation_row["seat_index"])
    except (KeyError, IndexError, TypeError, ValueError):
        return "bad_grant"
    if grant_seat < 1 or grant_seat != active_seat:
        return "bad_grant"
    return None


def _client_key(request: Request) -> str:
    """Opaque in-memory limiter key: a short salted hash of the client address."""
    real = request.headers.get("x-real-ip")
    ip = (real or (request.client.host if request.client else "") or "").strip()[:64]
    if not ip:
        return ""
    return hashlib.sha256(("opsroom-guard:" + ip).encode("utf-8")).hexdigest()[:24]


# --------------------------------------------------------------------------- limiters


class _FailLimiter:
    """Sliding-window count of failed authentications. Nothing is persisted."""

    def __init__(self, limit: int = FAIL_LIMIT, window: float = FAIL_WINDOW_SECONDS) -> None:
        self.limit = limit
        self.window = window
        self._hits: dict[str, deque] = {}
        self._lock = threading.Lock()

    def _prune(self, q: deque, now: float) -> None:
        while q and now - q[0] > self.window:
            q.popleft()

    def blocked(self, key: str) -> bool:
        if not key:
            return False
        now = time.monotonic()
        with self._lock:
            q = self._hits.get(key)
            if not q:
                return False
            self._prune(q, now)
            return len(q) >= self.limit

    def record(self, key: str) -> None:
        if not key:
            return
        now = time.monotonic()
        with self._lock:
            q = self._hits.setdefault(key, deque())
            self._prune(q, now)
            q.append(now)
            if len(self._hits) > 50000:
                for old in [k for k, v in list(self._hits.items()) if not v]:
                    self._hits.pop(old, None)

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()


_fail_ip = _FailLimiter()
_fail_key = _FailLimiter()

_replay_lock = threading.Lock()
# sha256(device_hash + ":" + nonce) -> monotonic expiry
_replay: dict[str, float] = {}


def _replay_seen(device_hash: str, nonce: str) -> bool:
    key = hashlib.sha256((device_hash + ":" + nonce).encode("utf-8")).hexdigest()
    now = time.monotonic()
    with _replay_lock:
        if len(_replay) > 50000:
            for old in [k for k, exp in _replay.items() if exp <= now]:
                _replay.pop(old, None)
        exp = _replay.get(key)
        if exp is not None and exp > now:
            return True
        _replay[key] = now + NONCE_TTL_SECONDS
        return False


def reset_for_tests() -> None:
    """Clear the in-memory replay cache and failure counters (tests only)."""
    _fail_ip.clear()
    _fail_key.clear()
    with _replay_lock:
        _replay.clear()


# --------------------------------------------------------------------------- proof


def proof_message(key: str, device_public_key: str, timestamp: str, nonce: str) -> bytes:
    """The exact ASCII message a device signs for a Pro endpoint request."""
    return (PROOF_PREFIX + key + "\n" + device_public_key + "\n" + timestamp + "\n" + nonce).encode("ascii")


def build_proof_headers(
    key: str,
    private_key: Any,
    device_public_key_b64url: str,
    timestamp: Optional[int] = None,
    nonce: Optional[str] = None,
) -> dict[str, str]:
    """Create the four device proof headers (used by tests and tooling)."""
    normalized = normalize_key(key)
    ts = str(int(timestamp if timestamp is not None else _now()))
    nonce_text = nonce if nonce is not None else _b64u(secrets.token_bytes(24))
    signature = private_key.sign(proof_message(normalized, device_public_key_b64url, ts, nonce_text), ec.ECDSA(hashes.SHA256()))
    return {
        "X-Licence-Key": normalized,
        "X-Device-Public-Key": device_public_key_b64url,
        "X-Licence-Timestamp": ts,
        "X-Licence-Nonce": nonce_text,
        "X-Licence-Signature": _b64u(signature),
    }


# --------------------------------------------------------------------------- core check


def _failure(status: int, code: str, headers: Optional[dict[str, str]] = None) -> tuple[int, str, dict[str, str]]:
    return status, code, dict(headers or {})


def _fail_and_record(status: int, code: str, request: Request, key: str, headers: Optional[dict[str, str]] = None):
    ip_key = _client_key(request)
    _fail_ip.record(ip_key)
    if key:
        _fail_key.record("key:" + key)
    return _failure(status, code, headers)


def verify(
    request: Request,
    *,
    flags: tuple[str, ...] = (),
    require_pro: bool = False,
    require_device_key: bool = False,
) -> tuple[Optional[dict[str, Any]], Optional[tuple[int, str, dict[str, str]]]]:
    """Check the licence of a Pro request.

    Returns ``(licence, None)`` on success, where ``licence`` is a dict with
    ``licence_key, licence_id, plan, flags, status, expires_at``, or
    ``(None, (status, code, headers))`` on failure.  Callers build the response
    body in their own error shape.
    """
    raw_key = request.headers.get("x-licence-key") or ""
    key = normalize_key(raw_key)
    if not key:
        _fail_and_record(403, "invalid_key", request, "")
        return None, _failure(403, "invalid_key")

    ip_key = _client_key(request)
    key_bucket = "key:" + key
    if _fail_ip.blocked(ip_key) or _fail_key.blocked(key_bucket):
        return None, _failure(429, "rate_limited", _RETRY_AFTER)

    try:
        path = _db_path()
        conn = sqlite3.connect(str(path), timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=15000")
    except sqlite3.Error:
        return None, _failure(503, "unavailable")

    try:
        try:
            row = conn.execute(
                "SELECT licence_key, licence_id, plan, flags, status, expires_at FROM licences WHERE UPPER(licence_key)=?",
                (key,),
            ).fetchone()
        except sqlite3.Error:
            return None, _failure(503, "unavailable")

        if row is None:
            return None, _fail_and_record(403, "invalid_key", request, key)
        if str(row["status"] or "").lower() != "active":
            return None, _fail_and_record(403, "revoked", request, key)
        try:
            expires_at = int(row["expires_at"] or 0)
        except (TypeError, ValueError):
            expires_at = 0
        if expires_at <= _now():
            return None, _fail_and_record(403, "expired", request, key)

        licence_flags = _flags_of(row["flags"])
        if flags and not any(flag in licence_flags for flag in flags):
            return None, _fail_and_record(403, "flag_off", request, key)
        if require_pro:
            plan = str(row["plan"] or "").lower()
            is_pro = plan == "pro" or any(flag.startswith("pro.") for flag in licence_flags)
            if not is_pro:
                return None, _fail_and_record(403, "flag_off", request, key)

        # Device seat enforcement: at least one active activation row.
        try:
            activations = conn.execute(
                "SELECT seat_index, device_salt, device_hash FROM activations WHERE licence_key=? AND revoked_at IS NULL",
                (key,),
            ).fetchall()
        except sqlite3.OperationalError:
            activations = []  # activations table not created yet: no activation exists
        except sqlite3.Error:
            return None, _failure(503, "unavailable")
        if not activations:
            return None, _fail_and_record(403, "not_activated", request, key)

        # Device proof.  The X-Device-Public-Key header alone (old Pro roadmap
        # clients) only proves seat binding.  The full proof adds timestamp,
        # nonce and signature.
        headers = request.headers
        present = {name: (headers.get(name) or "").strip() for name in PROOF_HEADERS}
        mode = proof_mode()
        pk_text = present["x-device-public-key"]
        full_any = any(present[n] for n in ("x-licence-timestamp", "x-licence-nonce", "x-licence-signature"))
        full_all = all(present.values())
        matched_row = None
        device_der = None

        if mode != "off":
            if mode == "required" and not any(present.values()):
                return None, _fail_and_record(403, "device_proof_required", request, key)
            proof_requested = full_any or bool(pk_text) or mode == "required" or require_device_key
            if proof_requested:
                if not pk_text:
                    if require_device_key and not full_any:
                        return None, _fail_and_record(400, "bad_request", request, key)
                    return None, _fail_and_record(403, "bad_device_proof", request, key)
                device_der = _device_pubkey(pk_text)
                if device_der is None:
                    if require_device_key and not full_any:
                        return None, _fail_and_record(400, "bad_request", request, key)
                    return None, _fail_and_record(403, "bad_device_proof", request, key)
                matched_row = None
                for act in activations:
                    try:
                        expected = str(act["device_hash"] or "")
                        salt_hex = str(act["device_salt"] or "")
                        if expected and salt_hex and hmac.compare_digest(_device_hash(salt_hex, device_der), expected):
                            matched_row = act
                            break
                    except (ValueError, TypeError):
                        continue
                if matched_row is None:
                    return None, _fail_and_record(403, "not_activated", request, key)

                if full_any or mode == "required":
                    if not full_all:
                        return None, _fail_and_record(403, "bad_device_proof", request, key)
                    ts_text = present["x-licence-timestamp"]
                    nonce_text = present["x-licence-nonce"]
                    sig_text = present["x-licence-signature"]
                    try:
                        ts = int(ts_text)
                    except ValueError:
                        return None, _fail_and_record(403, "bad_device_proof", request, key)
                    if abs(_now() - ts) > PROOF_SKEW_SECONDS:
                        return None, _fail_and_record(401, "stale_timestamp", request, key)
                    nonce_bytes = _b64u_dec(nonce_text)
                    if nonce_bytes is None or not (12 <= len(nonce_bytes) <= 64):
                        return None, _fail_and_record(403, "bad_device_proof", request, key)
                    sig_bytes = _b64u_dec(sig_text)
                    if sig_bytes is None or len(sig_bytes) > 256:
                        return None, _fail_and_record(401, "bad_signature", request, key)
                    try:
                        public_key = serialization.load_der_public_key(device_der)
                        message = proof_message(key, pk_text, ts_text, nonce_text)
                        public_key.verify(sig_bytes, message, ec.ECDSA(hashes.SHA256()))
                    except (InvalidSignature, ValueError, Exception):  # noqa: BLE001
                        return None, _fail_and_record(401, "bad_signature", request, key)
                    if _replay_seen(str(matched_row["device_hash"]), nonce_text):
                        return None, _fail_and_record(401, "replay", request, key)

        # Short-lived signed Pro grant (ORP1).  A patched client cannot forge
        # it, and the live row, seat and flag checks below still run on every
        # request.  The legacy key + proof path stays for shipped clients in
        # optional mode; set LICENCE_GRANT_MODE=required once the app ships
        # grant support.
        gmode = grant_mode()
        grant_payload: Optional[dict[str, Any]] = None
        if gmode != "off":
            grant_token = (request.headers.get("x-opsroom-grant") or "").strip()
            if not grant_token:
                if gmode == "required":
                    return None, _fail_and_record(403, "grant_required", request, key)
            else:
                grant_payload, grant_err = _check_grant_token(grant_token)
                if grant_payload is None:
                    code = "grant_expired" if grant_err == "grant_expired" else "bad_grant"
                    return None, _fail_and_record(403, code, request, key)
                if not pk_text:
                    return None, _fail_and_record(403, "bad_grant", request, key)
                if device_der is None:
                    device_der = _device_pubkey(pk_text)
                    if device_der is None:
                        return None, _fail_and_record(403, "bad_grant", request, key)
                grant_row = matched_row
                if grant_row is None:
                    for act in activations:
                        try:
                            expected = str(act["device_hash"] or "")
                            salt_hex = str(act["device_salt"] or "")
                            if expected and salt_hex and hmac.compare_digest(_device_hash(salt_hex, device_der), expected):
                                grant_row = act
                                break
                        except (ValueError, TypeError):
                            continue
                if grant_row is None:
                    return None, _fail_and_record(403, "not_activated", request, key)
                payload_err = verify_grant_payload(
                    grant_payload,
                    licence_key=key,
                    licence_id=str(row["licence_id"]),
                    plan=str(row["plan"] or ""),
                    licence_flags=licence_flags,
                    required_flags=tuple(flags),
                    require_pro=require_pro,
                    device_public_key=pk_text,
                    activation_row=grant_row,
                )
                if payload_err:
                    return None, _fail_and_record(403, payload_err, request, key)

        licence = {
            "licence_key": str(row["licence_key"]),
            "licence_id": str(row["licence_id"]),
            "plan": str(row["plan"] or ""),
            "flags": row["flags"],
            "status": str(row["status"] or ""),
            "expires_at": expires_at,
        }
        if grant_payload is not None:
            licence["grant"] = {
                "seat": int(grant_payload.get("seat") or 0),
                "exp": int(grant_payload.get("exp") or 0),
            }
        return licence, None
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001
            pass
