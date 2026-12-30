"""Admin and app routes for per-licence cloud STT caps.

Admin routes (session cookie, ``auth.verify_session``):
  GET  /api/stt/admin/usage?month=YYYY-MM  per-licence used/remaining STT minutes
  POST /api/stt/admin/sync                  reconcile relay tokens with the licence DB
  POST /api/stt/admin/cap                   change one licence's monthly cap (minutes)

App route (header ``X-Licence-Key`` + device proof, ``licence_guard.verify``):
  GET  /api/licence/stt-relay               relay token, monthly cap and usage for this licence

The app uses the token with the STT relay.  When the monthly or burst cap is
reached the relay answers 429 with code ``monthly_cap_reached`` (HTTP file
route) or sends an error frame with that code and closes 4429 (WebSocket);
the app then continues with local STT.  No hard error for the user.
"""

from __future__ import annotations

import re
import time
from typing import Any, Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

import auth
import licence_guard
import stt_relay_link

router = APIRouter(prefix="/api/stt", tags=["stt"])
licence_router = APIRouter(prefix="/api/licence", tags=["licence"])

_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")

_NO_STORE = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}

_DETAILS = {
    "invalid_key": "Licence key is not valid.",
    "revoked": "Licence is not active.",
    "expired": "Licence has expired.",
    "not_activated": "Licence is not activated on this device.",
    "flag_off": "Pro is required for cloud speech.",
    "device_proof_required": "Device proof is required.",
    "bad_device_proof": "Device proof is not valid.",
    "bad_request": "Bad request.",
    "rate_limited": "Too many attempts. Try again shortly.",
    "unavailable": "Licence service is unavailable.",
}


def _err(status: int, code: str, detail: str = "", headers: Optional[dict[str, str]] = None) -> JSONResponse:
    body = {"ok": False, "code": code, "detail": detail or _DETAILS.get(code, "Request refused.")}
    return JSONResponse(content=body, status_code=status, headers={**_NO_STORE, **(headers or {})})


def _json_body(raw: bytes) -> Optional[dict[str, Any]]:
    import json

    try:
        data = json.loads((raw or b"").decode("utf-8") or "{}")
    except Exception:  # noqa: BLE001
        return None
    return data if isinstance(data, dict) else None


# --------------------------------------------------------------------------- admin


@router.get("/admin/usage")
async def stt_admin_usage(request: Request, month: Optional[str] = None,
                          _session: dict[str, Any] = Depends(auth.verify_session)):
    chosen = (month or "").strip()
    if chosen and not _MONTH_RE.match(chosen):
        return _err(400, "bad_month", "Month must be YYYY-MM.")
    report = stt_relay_link.licence_usage_report(chosen or None)
    return JSONResponse(content=report, headers=_NO_STORE)


@router.post("/admin/sync")
async def stt_admin_sync(request: Request, _session: dict[str, Any] = Depends(auth.verify_session)):
    return JSONResponse(content=stt_relay_link.reconcile(), headers=_NO_STORE)


@router.post("/admin/cap")
async def stt_admin_cap(request: Request, _session: dict[str, Any] = Depends(auth.verify_session)):
    try:
        raw = await request.body()
    except Exception:  # noqa: BLE001
        return _err(400, "bad_request", "The request body must be JSON.")
    body = _json_body(raw)
    if body is None:
        return _err(400, "bad_request", "The request body must be a JSON object.")
    licence_id = str(body.get("licence_id") or "").strip()
    if not licence_id and body.get("ref"):
        licence_id = stt_relay_link.licence_id_for_ref(body.get("ref")) or ""
    if not licence_id:
        return _err(404, "licence_not_found", "Licence not found.")
    result = stt_relay_link.set_monthly_cap(licence_id, body.get("monthly_minutes"))
    if not result.get("ok"):
        reason = str(result.get("reason") or "error")
        if reason == "bad_minutes":
            return _err(400, "bad_minutes", "monthly_minutes must be a whole number from 1 to 100000.")
        if reason == "token_not_found":
            return _err(404, "token_not_found", "This licence has no relay token yet. Sync first.")
        return _err(503, "unavailable", "The relay store is not available.")
    return JSONResponse(content={
        "ok": True,
        "licence_id": result["licence_id"],
        "monthly_minutes": result["monthly_minutes"],
    }, headers=_NO_STORE)


# --------------------------------------------------------------------------- app


@licence_router.get("/stt-relay")
async def licence_stt_relay(request: Request):
    """Relay token + monthly cloud STT allowance for the calling Pro licence."""
    row, failure = licence_guard.verify(request, require_pro=True)
    if failure is not None:
        status, code, headers = failure
        return _err(status, code, headers=headers)
    assert row is not None
    licence_key = str(row.get("licence_key") or "")
    licence_id = str(row.get("licence_id") or "")

    sync = stt_relay_link.sync_licence(licence_key)
    mapping = stt_relay_link.token_for_licence(licence_id)
    store_ok = stt_relay_link.relay_store_ok()
    configured = bool(
        store_ok and sync.get("ok") and sync.get("state") == "active"
        and mapping is not None and mapping.get("token")
    )
    now = time.time()
    month = time.strftime("%Y-%m", time.gmtime(now))
    _start, resets_at = stt_relay_link.month_bounds(now)
    used = stt_relay_link.usage_for_month(month).get(licence_id) or {}
    used_seconds = float(used.get("used_seconds") or 0.0)
    monthly_minutes = int((mapping or {}).get("monthly_minutes") or stt_relay_link.default_monthly_minutes())
    minute_seconds = stt_relay_link.burst_seconds_default()
    cap_seconds = monthly_minutes * 60
    remaining_seconds = max(0.0, cap_seconds - used_seconds)
    return JSONResponse(
        content={
            "ok": True,
            "provider": "assemblyai",
            "configured": configured,
            "relay_url": stt_relay_link.public_relay_url(),
            "token": str(mapping.get("token") or "") if configured and mapping else "",
            "licence_id": licence_id,
            "month": month,
            "monthly_minutes": monthly_minutes,
            "minute_seconds": minute_seconds,
            "used_minutes": round(used_seconds / 60.0, 2),
            "used_seconds": round(used_seconds, 2),
            "remaining_minutes": round(remaining_seconds / 60.0, 2),
            "remaining_seconds": round(remaining_seconds, 2),
            "resets_at": resets_at,
            "over_cap": remaining_seconds <= 0,
            "fallback": "local",
        },
        headers=_NO_STORE,
    )
