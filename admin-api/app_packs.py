"""Round 0.58.0: content packs (announcement packs / airline backgrounds).

Packs live on the OCI host under ``PACKS_DIR`` (default
``/opt/opsroom-releases/packs``) next to a ``manifest.json`` written by
``opsroom-website/tools/pack_builder.py``.  Nginx serves that folder at
``/packs/`` for free packs.  Pro packs are never linked from the public
manifest: the app asks this module for a short-lived signed URL and nginx
serves the file through the internal ``/_packs/`` location (X-Accel-Redirect).

Manifest format (``PACKS_DIR/manifest.json``)::

    {"packs": [
      {"id": "baw-announcements", "name": "...", "summary": "...",
       "version": "1.0.0", "file": "baw-announcements-1.0.0.zip",
       "size": 12345, "sha256": "..64 hex..", "tier": "pro",
       "airline": "BAW", "kind": "announcements",
       "rights": "owned", "updated_at": "2026-12-26T20:00:00Z"}
    ]}

Optional fields (round 0.59.0): ``airline`` is a 2-4 letter/digit IATA or ICAO
airline code (stored UPPERCASE; empty = general pack, no airline match) and
``kind`` is one of ``announcements`` (default), ``background``, ``mixed`` or
``raas``. Old entries without these fields still load with ``airline: ""`` and
``kind: "announcements"``. The app uses ``airline`` to auto-download the pack
that matches the SimBrief airline.

Endpoints (router prefix ``/api/packs``):

    GET  /api/packs/manifest        public list (free packs have a URL, Pro packs do not)
    POST /api/packs/download        {id} -> free: /packs/<file>; Pro: signed URL
    GET  /api/packs/file/<token>    validate the signed URL -> X-Accel-Redirect

Pro entitlement is checked by the shared ``licence_guard`` (active licence,
Pro plan/flag, active device seat, device proof when present).  Free packs
never need a licence.  The signed URL is valid for ``PACK_URL_TTL_SECONDS``
(default 300 s).  The HMAC secret is ``PACK_URL_SECRET`` when set, else it
is derived from ``JWT_SECRET`` with a fixed label.

GDPR: nothing is stored.  The rate limiter keeps only an in-memory salted
hash of the client address and is never logged or written to disk.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

import app_licences as lic
import licence_guard

router = APIRouter(prefix="/api/packs", tags=["packs"])

DEFAULT_PACKS_DIR = "/opt/opsroom-releases/packs"
DEFAULT_TTL_SECONDS = 300
PACK_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
PACK_FILE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}\.zip$")
TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$")
AIRLINE_RE = re.compile(r"^[A-Z0-9]{2,4}$")
PACK_KINDS = ("announcements", "background", "mixed", "raas")
DEFAULT_KIND = "announcements"

_ip_limiter = lic._Limiter(int(os.environ.get("PACKS_RATE_LIMIT_PER_MIN", "60")))


# --------------------------------------------------------------------------- helpers


def _now() -> int:
    return int(time.time())


def packs_dir() -> Path:
    return Path(os.environ.get("PACKS_DIR", DEFAULT_PACKS_DIR))


def _require_https(request: Request) -> Optional[JSONResponse]:
    proto = request.headers.get("x-forwarded-proto")
    if proto and proto.lower() != "https":
        return _err(403, "https_required")
    return None


def _err(status: int, code: str, **extra: Any) -> JSONResponse:
    body: dict[str, Any] = {"ok": False, "error": code}
    body.update(extra)
    return JSONResponse(status_code=status, content=body)


def reset_for_tests() -> None:
    """Clear the in-memory rate limiter (tests only)."""
    _ip_limiter._hits.clear()


def _limit(request: Request) -> Optional[JSONResponse]:
    if not _ip_limiter.allow("ip:" + lic._client_ip(request)):
        return JSONResponse(
            status_code=429,
            content={"ok": False, "error": "rate_limited"},
            headers={"Retry-After": "60"},
        )
    return None


def _load_manifest_raw(directory: Optional[Path] = None) -> list[dict[str, Any]]:
    """Manifest entries, filtered to safe, complete records. Missing file -> []."""
    path = (directory or packs_dir()) / "manifest.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - missing or broken manifest is simply empty
        return []
    packs = data.get("packs") if isinstance(data, dict) else None
    if not isinstance(packs, list):
        return []
    entries: list[dict[str, Any]] = []
    for item in packs:
        if not isinstance(item, dict):
            continue
        pid = str(item.get("id") or "").strip()
        fname = str(item.get("file") or "").strip()
        tier = str(item.get("tier") or "").strip().lower()
        if not PACK_ID_RE.match(pid) or not PACK_FILE_RE.match(fname):
            continue
        if tier not in ("free", "pro"):
            continue
        try:
            size = int(item.get("size") or 0)
        except (TypeError, ValueError):
            size = 0
        # Round 0.59.0 optional fields: a bad airline code is treated as "no airline"
        # and an unknown kind falls back to "announcements"; the entry still loads.
        airline = str(item.get("airline") or "").strip().upper()
        if not AIRLINE_RE.match(airline):
            airline = ""
        kind = str(item.get("kind") or "").strip().lower()
        if kind not in PACK_KINDS:
            kind = DEFAULT_KIND
        entries.append(
            {
                "id": pid,
                "name": str(item.get("name") or pid),
                "summary": str(item.get("summary") or ""),
                "version": str(item.get("version") or ""),
                "file": fname,
                "size": max(0, size),
                "sha256": str(item.get("sha256") or ""),
                "tier": tier,
                "airline": airline,
                "kind": kind,
                "rights": str(item.get("rights") or ""),
                "updated_at": str(item.get("updated_at") or ""),
            }
        )
    entries.sort(key=lambda e: e["id"])
    return entries


def _find_pack(pack_id: str, directory: Optional[Path] = None) -> Optional[dict[str, Any]]:
    if not PACK_ID_RE.match(pack_id or ""):
        return None
    for entry in _load_manifest_raw(directory):
        if entry["id"] == pack_id:
            return entry
    return None


def _public_view(entry: dict[str, Any]) -> dict[str, Any]:
    free = entry["tier"] == "free"
    return {
        "id": entry["id"],
        "name": entry["name"],
        "summary": entry["summary"],
        "version": entry["version"],
        "size": entry["size"],
        "sha256": entry["sha256"],
        "tier": entry["tier"],
        "airline": entry.get("airline", ""),
        "kind": entry.get("kind", DEFAULT_KIND),
        "requires_licence": not free,
        "url": ("/packs/" + entry["file"]) if free else None,
        "updated_at": entry["updated_at"],
    }


def _ttl_seconds() -> int:
    try:
        value = int(str(os.environ.get("PACK_URL_TTL_SECONDS", "")).strip())
        return value if value > 0 else DEFAULT_TTL_SECONDS
    except (TypeError, ValueError):
        return DEFAULT_TTL_SECONDS


def _secret() -> bytes:
    direct = (os.environ.get("PACK_URL_SECRET") or "").strip()
    if direct:
        return direct.encode("utf-8")
    base = (os.environ.get("JWT_SECRET") or "opsroom-pack-url-dev").encode("utf-8")
    return hmac.new(base, b"opsroom:pack-url:v1", hashlib.sha256).digest()


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64u_dec(text: str) -> Optional[bytes]:
    if not isinstance(text, str) or not text or len(text) > 4096:
        return None
    pad = "=" * (-len(text) % 4)
    try:
        return base64.urlsafe_b64decode(text + pad)
    except Exception:  # noqa: BLE001
        return None


def make_token(pack_id: str, exp: Optional[int] = None) -> str:
    """Signed pack URL token: base64url(payload).base64url(HMAC-SHA256)."""
    payload = {
        "id": pack_id,
        "exp": int(exp if exp is not None else _now() + _ttl_seconds()),
    }
    part = _b64u(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("ascii"))
    sig = hmac.new(_secret(), part.encode("ascii"), hashlib.sha256).digest()
    return part + "." + _b64u(sig)


def read_token(token: str) -> tuple[Optional[str], Optional[str]]:
    """Return (pack_id, error) for a signed token."""
    if not isinstance(token, str) or not TOKEN_RE.match(token):
        return None, "bad_token"
    part, _, sig_text = token.partition(".")
    sig = _b64u_dec(sig_text)
    if sig is None:
        return None, "bad_token"
    expected = hmac.new(_secret(), part.encode("ascii"), hashlib.sha256).digest()
    if not hmac.compare_digest(sig, expected):
        return None, "bad_token"
    raw = _b64u_dec(part)
    if raw is None:
        return None, "bad_token"
    try:
        payload = json.loads(raw.decode("utf-8"))
    except Exception:  # noqa: BLE001
        return None, "bad_token"
    if not isinstance(payload, dict):
        return None, "bad_token"
    pid = str(payload.get("id") or "")
    if not PACK_ID_RE.match(pid):
        return None, "bad_token"
    try:
        exp = int(payload.get("exp") or 0)
    except (TypeError, ValueError):
        return None, "bad_token"
    if exp <= _now():
        return None, "expired"
    return pid, None


# --------------------------------------------------------------------------- endpoints


@router.get("/manifest")
async def packs_manifest(request: Request):
    https = _require_https(request)
    if https:
        return https
    limited = _limit(request)
    if limited:
        return limited
    packs = [_public_view(e) for e in _load_manifest_raw()]
    return JSONResponse(
        content={"ok": True, "packs": packs, "count": len(packs)},
        headers={"Cache-Control": "no-store"},
    )


@router.post("/download")
async def packs_download(request: Request):
    https = _require_https(request)
    if https:
        return https
    limited = _limit(request)
    if limited:
        return limited
    body = await lic._json_body(request)
    pack_id = ""
    if isinstance(body, dict) and isinstance(body.get("id"), str):
        pack_id = body["id"].strip()
    if not PACK_ID_RE.match(pack_id):
        return _err(400, "bad_request")
    entry = _find_pack(pack_id)
    if entry is None:
        return _err(404, "unknown_pack")
    if entry["tier"] == "free":
        return JSONResponse(
            content={
                "ok": True,
                "id": entry["id"],
                "tier": "free",
                "version": entry["version"],
                "size": entry["size"],
                "sha256": entry["sha256"],
                "url": "/packs/" + entry["file"],
            },
            headers={"Cache-Control": "no-store"},
        )
    # Pro pack: server-side entitlement (active licence, Pro flag, active seat,
    # device proof when presented).
    _licence, failure = licence_guard.verify(request, require_pro=True)
    if failure is not None:
        status, code, headers = failure
        reply_headers = {"Cache-Control": "no-store"}
        reply_headers.update(headers or {})
        return JSONResponse(status_code=status, content={"ok": False, "error": code}, headers=reply_headers)
    exp = _now() + _ttl_seconds()
    token = make_token(entry["id"], exp)
    return JSONResponse(
        content={
            "ok": True,
            "id": entry["id"],
            "tier": "pro",
            "version": entry["version"],
            "size": entry["size"],
            "sha256": entry["sha256"],
            "url": "/api/packs/file/" + token,
            "expires_at": exp,
        },
        headers={"Cache-Control": "no-store"},
    )


@router.get("/file/{token}")
async def packs_file(token: str, request: Request):
    https = _require_https(request)
    if https:
        return https
    limited = _limit(request)
    if limited:
        return limited
    pack_id, error = read_token(token)
    if error == "expired":
        return _err(403, "expired")
    if error or not pack_id:
        return _err(403, "bad_token")
    entry = _find_pack(pack_id)
    if entry is None:
        return _err(404, "unknown_pack")
    directory = packs_dir()
    file_path = directory / entry["file"]
    if not file_path.is_file():
        return _err(404, "file_missing")
    return Response(
        status_code=200,
        content=b"",
        media_type="application/zip",
        headers={
            "X-Accel-Redirect": "/_packs/" + entry["file"],
            "Content-Disposition": 'attachment; filename="%s"' % entry["file"],
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Pack-Sha256": entry["sha256"],
        },
    )


@router.get("/ping")
async def packs_ping():
    return {"ok": True, "service": "opsroom-packs", "schema": 1}
