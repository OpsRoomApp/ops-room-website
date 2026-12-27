"""OPS ROOM Admin API -- FreeLLMAPI dashboard proxy and provider management.

Round 0.80 follow-up. All routes are behind the normal admin session
(verify_session). The FreeLLMAPI container stays on 127.0.0.1:3001 behind the
Docker network; this module is the only public path to it.

FreeLLMAPI v0.16.88 endpoints used (verified in the container):
  GET  /api/ping
  GET  /api/auth/status
  POST /api/auth/setup          {email, password, setupCode}
  POST /api/auth/login          {email, password}
  GET  /api/keys/providers
  GET  /api/keys
  POST /api/keys                {platform, key}
  PATCH /api/keys/:id           {key} or {enabled}
  PATCH /api/keys/platform/:platform  {enabled}
  GET  /api/settings/api-key    -> {apiKey}

Provider keys and passwords are never logged or returned in clear. The
unified FreeLLMAPI key is masked everywhere except one explicit, rate-limited
reveal action behind the admin login.
"""

from __future__ import annotations

import json
import logging
import os
import re
import secrets
import threading
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response

from auth import verify_session
from clientip import client_ip
import server_admin as sa

_log = logging.getLogger(__name__)

router = APIRouter(prefix="/api/server/freellmapi", tags=["freellmapi-admin"])
dashboard_router = APIRouter(tags=["freellmapi-dashboard"])

CORE_PLATFORMS: tuple[str, ...] = ("cerebras", "openrouter", "nvidia", "cloudflare")
CORE_NAMES: dict[str, str] = {
    "cerebras": "Cerebras",
    "openrouter": "OpenRouter",
    "nvidia": "NVIDIA",
    "cloudflare": "Cloudflare",
}

DEFAULT_SESSION_FILE = "/opt/opsroom-backups/freellmapi-session.json"
DEFAULT_ADMIN_EMAIL = "opsroom-admin@opsroom.live"
DEFAULT_CONTAINER = "opsroom-freellmapi"
UPSTREAM_TIMEOUT_SECONDS = 6.0
SETUP_TIMEOUT_SECONDS = 10.0
PROXY_TIMEOUT_SECONDS = 30.0
MAX_PROXY_BODY = 8 * 1024 * 1024

_rate_buckets: dict[str, list[float]] = {}
_rate_lock = threading.Lock()


class FLMError(Exception):
    def __init__(self, code: str, detail: str = "", status: int = 502) -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail
        self.status = status


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _err(status: int, code: str, detail: str = "") -> JSONResponse:
    body: dict[str, Any] = {"ok": False, "error": code}
    if detail:
        body["detail"] = detail
    return JSONResponse(status_code=status, content=body)


def _origin() -> str:
    base = sa._free_llm_base()
    if base.endswith("/v1"):
        return base[:-3]
    return base


def _session_path() -> Path:
    return Path(os.environ.get("FREELLMAPI_SESSION_FILE") or DEFAULT_SESSION_FILE)


def _admin_email() -> str:
    return (os.environ.get("FREELLMAPI_ADMIN_EMAIL") or DEFAULT_ADMIN_EMAIL).strip()


def _container_name() -> str:
    return (os.environ.get("FREELLMAPI_CONTAINER") or DEFAULT_CONTAINER).strip()


def _load_session() -> dict[str, Any]:
    try:
        path = _session_path()
        if not path.is_file():
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception as exc:
        _log.warning("freellmapi_admin: could not read session file: %s", type(exc).__name__)
        return {}


def _save_session(data: dict[str, Any]) -> None:
    path = _session_path()
    sa._ensure_private_dir(path.parent)
    sa._write_private_file(path, json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def _session_for_log() -> str:
    """Email label only; never returns a token or password."""
    return str(_load_session().get("email") or "")


# --------------------------------------------------------------------------- rate limit


def _proxy_rate_limit() -> int:
    try:
        return max(1, int(os.environ.get("FREELLMAPI_PROXY_RATE_LIMIT_PER_MIN", "600")))
    except ValueError:
        return 600


def _action_rate_limit() -> int:
    try:
        return max(1, int(os.environ.get("FREELLMAPI_ACTION_RATE_LIMIT_PER_MIN", "60")))
    except ValueError:
        return 60


def _rate_allow(key: str, limit: int) -> bool:
    now = time.time()
    cutoff = now - 60.0
    with _rate_lock:
        recent = [stamp for stamp in _rate_buckets.get(key, []) if stamp > cutoff]
        if len(recent) >= limit:
            _rate_buckets[key] = recent
            return False
        recent.append(now)
        _rate_buckets[key] = recent
    return True


def _reset_rate_limits() -> None:
    with _rate_lock:
        _rate_buckets.clear()


# --------------------------------------------------------------------------- upstream HTTP


def _upstream_json(response: httpx.Response) -> Any:
    try:
        return response.json()
    except Exception:
        return None


def _upstream_error(response: httpx.Response, fallback: str) -> str:
    data = _upstream_json(response)
    if isinstance(data, dict):
        error = data.get("error")
        if isinstance(error, dict):
            message = error.get("message")
            if isinstance(message, str) and message.strip():
                return message.strip()[:240]
        if isinstance(error, str) and error.strip():
            return error.strip()[:240]
        if isinstance(data.get("detail"), str) and data["detail"].strip():
            return data["detail"].strip()[:240]
    return fallback


async def _raw_request(
    method: str,
    path: str,
    *,
    json_body: Any = None,
    content: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = UPSTREAM_TIMEOUT_SECONDS,
    token: str | None = None,
) -> httpx.Response:
    request_headers = {"Accept": "application/json"}
    if headers:
        request_headers.update(headers)
    if token:
        request_headers["Authorization"] = f"Bearer {token}"
    url = _origin() + path
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
        return await client.request(method, url, json=json_body, content=content, headers=request_headers)


def _upstream_exception(exc: Exception) -> FLMError:
    if isinstance(exc, httpx.TimeoutException):
        return FLMError("free_llm_timeout", "FreeLLMAPI did not answer in time.", 504)
    return FLMError("free_llm_unreachable", "FreeLLMAPI is not reachable right now.", 502)


async def _auth_status() -> dict[str, Any]:
    session = _load_session()
    token = session.get("token") if isinstance(session.get("token"), str) else None
    try:
        response = await _raw_request("GET", "/api/auth/status", timeout=3.0, token=token)
    except Exception as exc:
        raise _upstream_exception(exc)
    data = _upstream_json(response)
    if response.status_code != 200 or not isinstance(data, dict):
        raise FLMError("free_llm_bad_response", f"FreeLLMAPI status answered HTTP {response.status_code}.", 502)
    return data


async def _login(session: dict[str, Any] | None = None) -> str:
    session = session if session is not None else _load_session()
    email = str(session.get("email") or _admin_email())
    password = str(session.get("password") or "")
    if not password:
        raise FLMError("free_llm_setup_required", "FreeLLMAPI setup is not complete yet.", 409)
    try:
        response = await _raw_request(
            "POST", "/api/auth/login", json_body={"email": email, "password": password}, timeout=5.0
        )
    except Exception as exc:
        raise _upstream_exception(exc)
    data = _upstream_json(response)
    if response.status_code != 200 or not isinstance(data, dict) or not data.get("token"):
        raise FLMError("free_llm_auth_failed", "FreeLLMAPI rejected the admin API's saved dashboard sign-in.", 502)
    token = str(data["token"])
    session = dict(session)
    session.update({"email": str(data.get("email") or email), "password": password, "token": token})
    _save_session(session)
    return token


async def _get_token() -> str:
    session = _load_session()
    token = session.get("token")
    if isinstance(token, str) and token:
        return token
    if session.get("password"):
        return await _login(session)
    raise FLMError("free_llm_setup_required", "FreeLLMAPI setup is not complete yet.", 409)


async def _api_call(method: str, path: str, json_body: Any = None, timeout: float = UPSTREAM_TIMEOUT_SECONDS) -> httpx.Response:
    token = await _get_token()
    try:
        response = await _raw_request(method, path, json_body=json_body, timeout=timeout, token=token)
    except Exception as exc:
        raise _upstream_exception(exc)
    if response.status_code in (401, 403):
        session = _load_session()
        if session.get("password"):
            try:
                token = await _login(session)
                response = await _raw_request(method, path, json_body=json_body, timeout=timeout, token=token)
            except FLMError:
                raise
            except Exception as exc:
                raise _upstream_exception(exc)
        else:
            raise FLMError("free_llm_auth_failed", "FreeLLMAPI rejected the admin API's dashboard request.", 502)
    if response.status_code in (401, 403):
        raise FLMError("free_llm_auth_failed", "FreeLLMAPI rejected the admin API's dashboard request.", 502)
    return response


# --------------------------------------------------------------------------- setup code


def _read_setup_code_from_logs() -> str:
    """Read the one-time first-run code from the FreeLLMAPI container logs.

    Docker may mux stdout/stderr with 8-byte frames; decoding as text and
    matching the documented log line works for both muxed and TTY output.
    The code is never logged or returned to the browser.
    """
    container = _container_name()
    quoted = urllib.parse.quote(container, safe="")
    url = f"http://docker/containers/{quoted}/logs"
    try:
        transport = httpx.HTTPTransport(uds=sa._docker_socket())
        with httpx.Client(transport=transport, timeout=4.0) as client:
            response = client.get(url, params={"stdout": "1", "stderr": "1", "tail": "800"})
        if response.status_code != 200:
            return ""
        text = response.content.decode("utf-8", errors="ignore")
        matches = re.findall(r"First-run setup code:\s*([A-Za-z0-9_-]+)", text)
        return matches[-1] if matches else ""
    except Exception as exc:
        _log.warning("freellmapi_admin: could not read setup code from logs: %s", type(exc).__name__)
        return ""


async def _read_json_body(request: Request, max_bytes: int = 8192) -> tuple[dict[str, Any] | None, JSONResponse | None]:
    try:
        raw = await request.body()
    except Exception:
        return None, _err(400, "invalid_body", "The request body must be JSON.")
    if len(raw) > max_bytes:
        return None, _err(413, "request_too_large", "The request body is too large.")
    if not raw:
        return {}, None
    try:
        payload = json.loads(raw.decode("utf-8"))
    except Exception:
        return None, _err(400, "invalid_json", "The request body must be valid JSON.")
    if not isinstance(payload, dict):
        return None, _err(400, "invalid_json", "The request body must be a JSON object.")
    return payload, None


# --------------------------------------------------------------------------- status / providers


def _safe_key_row(row: dict[str, Any]) -> dict[str, Any]:
    masked = str(row.get("maskedKey") or row.get("masked_key") or "••••••••")[:64]
    last4 = masked[-4:] if len(masked) >= 4 and all(ch.isalnum() for ch in masked[-4:]) else ""
    return {
        "id": int(row.get("id") or 0),
        "platform": str(row.get("platform") or ""),
        "label": str(row.get("label") or "")[:80],
        "masked_key": masked,
        "last4": last4,
        "status": str(row.get("status") or "unknown")[:32],
        "enabled": bool(row.get("enabled")),
        "keyless": bool(row.get("keyless")),
    }


async def _keys_payload() -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    """Return (keys, provider meta, unified key payload).

    All values here stay server-side except the safe masked rows / masked
    unified key payload returned by the status route.
    """
    meta_response = await _api_call("GET", "/api/keys/providers")
    meta_data = _upstream_json(meta_response)
    if meta_response.status_code != 200 or not isinstance(meta_data, dict):
        raise FLMError("free_llm_bad_response", f"FreeLLMAPI providers answered HTTP {meta_response.status_code}.", 502)

    keys_response = await _api_call("GET", "/api/keys")
    keys_data = _upstream_json(keys_response)
    if keys_response.status_code != 200 or not isinstance(keys_data, list):
        raise FLMError("free_llm_bad_response", f"FreeLLMAPI keys answered HTTP {keys_response.status_code}.", 502)
    keys = [_safe_key_row(row) for row in keys_data if isinstance(row, dict)]

    unified_response = await _api_call("GET", "/api/settings/api-key")
    unified_data = _upstream_json(unified_response)
    if unified_response.status_code != 200 or not isinstance(unified_data, dict):
        raise FLMError("free_llm_bad_response", f"FreeLLMAPI unified key answered HTTP {unified_response.status_code}.", 502)
    unified_key = unified_data.get("apiKey")
    unified_key = unified_key.strip() if isinstance(unified_key, str) else ""
    file_values = sa._file_values()
    env_value = sa._effective_value("FO_LLM_API_KEY", file_values)
    masked, last4 = sa._mask(unified_key)
    unified_payload = {
        "present": bool(unified_key),
        "masked": masked,
        "last4": last4,
        "in_env": bool(unified_key and env_value == unified_key),
        "env_present": bool(env_value),
    }
    return keys, meta_data, unified_payload


def _provider_payload(meta: dict[str, Any], keys: list[dict[str, Any]]) -> list[dict[str, Any]]:
    providers_meta = meta.get("providers") if isinstance(meta.get("providers"), list) else []
    by_platform: dict[str, dict[str, Any]] = {}
    for item in providers_meta:
        if isinstance(item, dict) and item.get("platform"):
            by_platform[str(item["platform"])] = item

    keys_by_platform: dict[str, list[dict[str, Any]]] = {}
    for row in keys:
        keys_by_platform.setdefault(row["platform"], []).append(row)

    wanted = list(CORE_PLATFORMS)
    for platform, item in by_platform.items():
        if item.get("keyless") is True and platform not in wanted:
            wanted.append(platform)
    for platform in keys_by_platform:
        if platform not in wanted and platform in by_platform and platform != "custom":
            wanted.append(platform)

    out: list[dict[str, Any]] = []
    for platform in wanted:
        item = by_platform.get(platform) or {}
        rows = keys_by_platform.get(platform, [])
        keyless = bool(item.get("keyless"))
        if platform in CORE_NAMES:
            name = CORE_NAMES[platform]
        else:
            name = str(item.get("name") or platform)
        enabled_rows = [row for row in rows if row["enabled"]]
        out.append({
            "platform": platform,
            "name": name,
            "keyless": keyless,
            "core": platform in CORE_PLATFORMS,
            "configured": bool(rows),
            "key_count": len(rows),
            "enabled_key_count": len(enabled_rows),
            "enabled": bool(enabled_rows),
            "keys": rows,
        })
    return out


async def _provider_status() -> dict[str, Any]:
    try:
        auth = await _auth_status()
    except FLMError as exc:
        return {"ok": False, "available": False, "error": exc.code, "detail": exc.detail}
    if auth.get("needsSetup"):
        return {
            "ok": True,
            "available": True,
            "setup_needed": True,
            "authenticated": False,
            "unified_key": {"present": False, "masked": "", "last4": "", "in_env": False, "env_present": bool(sa._effective_value("FO_LLM_API_KEY", sa._file_values()))},
            "providers": [],
            "fetched_at": _now_iso(),
        }
    try:
        keys, meta, unified = await _keys_payload()
    except FLMError as exc:
        return {"ok": False, "available": False, "error": exc.code, "detail": exc.detail}
    return {
        "ok": True,
        "available": True,
        "setup_needed": False,
        "authenticated": True,
        "unified_key": unified,
        "providers": _provider_payload(meta, keys),
        "fetched_at": _now_iso(),
    }


async def _allowed_platform(platform: str) -> dict[str, Any]:
    response = await _api_call("GET", "/api/keys/providers")
    data = _upstream_json(response)
    if response.status_code != 200 or not isinstance(data, dict):
        raise FLMError("free_llm_bad_response", f"FreeLLMAPI providers answered HTTP {response.status_code}.", 502)
    meta_rows = data.get("providers") if isinstance(data.get("providers"), list) else []
    for item in meta_rows:
        if isinstance(item, dict) and str(item.get("platform") or "") == platform:
            if platform in CORE_PLATFORMS or item.get("keyless") is True:
                return item
            raise FLMError("provider_not_allowed", "Only the core and keyless FreeLLMAPI providers can be managed here.", 400)
    if platform in CORE_PLATFORMS:
        return {"platform": platform, "name": CORE_NAMES[platform], "keyless": False}
    raise FLMError("provider_not_allowed", "Only the core and keyless FreeLLMAPI providers can be managed here.", 400)


async def _platform_keys(platform: str) -> list[dict[str, Any]]:
    response = await _api_call("GET", "/api/keys")
    data = _upstream_json(response)
    if response.status_code != 200 or not isinstance(data, list):
        raise FLMError("free_llm_bad_response", f"FreeLLMAPI keys answered HTTP {response.status_code}.", 502)
    out: list[dict[str, Any]] = []
    for row in data:
        if isinstance(row, dict) and str(row.get("platform") or "") == platform:
            out.append({
                "id": int(row.get("id") or 0),
                "masked_key": str(row.get("maskedKey") or "••••••••")[:64],
                "enabled": bool(row.get("enabled")),
                "keyless": bool(row.get("keyless")),
            })
    return out


# --------------------------------------------------------------------------- API routes


@router.get("/status")
async def freellmapi_status(_session: dict[str, Any] = Depends(verify_session)) -> dict[str, Any]:
    return await _provider_status()


@router.post("/setup")
async def freellmapi_setup(request: Request, session: dict[str, Any] = Depends(verify_session)) -> Any:
    user = str(session.get("sub") or "unknown")
    if not _rate_allow(f"flm_setup:{user}", _action_rate_limit()):
        return _err(429, "rate_limited", "Too many setup attempts. Wait a minute and try again.")
    payload, bad = await _read_json_body(request)
    if bad is not None:
        return bad
    provided_code = str((payload or {}).get("setup_code") or (payload or {}).get("setupCode") or "").strip()
    if len(provided_code) > 128 or any(ord(ch) < 32 or ord(ch) == 127 for ch in provided_code):
        return _err(400, "invalid_setup_code", "The setup code is not valid.")

    try:
        auth = await _auth_status()
    except FLMError as exc:
        return _err(exc.status, exc.code, exc.detail)
    if not auth.get("needsSetup"):
        # Already claimed. If our saved session works, report success.
        try:
            await _keys_payload()
        except FLMError as exc:
            return _err(exc.status, exc.code, exc.detail)
        return {"ok": True, "setup_completed": True, "already_setup": True, "email": _session_for_log() or None}

    code = provided_code
    auto_code = False
    if not code:
        code = _read_setup_code_from_logs()
        auto_code = bool(code)
    if not code:
        return _err(400, "setup_code_required", "Enter the one-time setup code from the FreeLLMAPI first-run logs.")

    email = _admin_email()
    password = secrets.token_urlsafe(32)
    try:
        response = await _raw_request(
            "POST",
            "/api/auth/setup",
            json_body={"email": email, "password": password, "setupCode": code},
            timeout=SETUP_TIMEOUT_SECONDS,
        )
    except Exception as exc:
        mapped = _upstream_exception(exc)
        return _err(mapped.status, mapped.code, mapped.detail)
    data = _upstream_json(response)
    if response.status_code == 403:
        err_type = ""
        if isinstance(data, dict) and isinstance(data.get("error"), dict):
            err_type = str(data["error"].get("type") or "")
        if err_type == "setup_code_required":
            return _err(400, "setup_code_required", "Enter the one-time setup code from the FreeLLMAPI first-run logs.")
        return _err(502, "setup_failed", "FreeLLMAPI refused the setup request.")
    if response.status_code == 409:
        return _err(409, "setup_already_complete", "FreeLLMAPI setup is already complete. Refresh the page.")
    if response.status_code not in (200, 201) or not isinstance(data, dict) or not data.get("token"):
        return _err(502, "setup_failed", "FreeLLMAPI setup failed.")

    saved_email = str(data.get("email") or email)
    _save_session({
        "email": saved_email,
        "password": password,
        "token": str(data["token"]),
        "created_at": _now_iso(),
    })
    sa._audit({
        "action": "FREELLMAPI_SETUP",
        "user": user,
        "email": saved_email,
        "auto_setup_code": auto_code,
    })
    _log.info("freellmapi_admin: %s completed FreeLLMAPI setup (auto_code=%s)", user, auto_code)
    try:
        keys, meta, unified = await _keys_payload()
        status_body = {
            "ok": True,
            "setup_completed": True,
            "email": saved_email,
            "unified_key": unified,
            "providers": _provider_payload(meta, keys),
        }
    except FLMError:
        status_body = {"ok": True, "setup_completed": True, "email": saved_email}
    return status_body


@router.post("/providers/{platform}/key")
async def set_provider_key(platform: str, request: Request, session: dict[str, Any] = Depends(verify_session)) -> Any:
    user = str(session.get("sub") or "unknown")
    platform = platform.strip().lower()
    if not _rate_allow(f"flm_key:{user}", _action_rate_limit()):
        return _err(429, "rate_limited", "Too many provider key changes. Wait a minute and try again.")
    payload, bad = await _read_json_body(request)
    if bad is not None:
        return bad
    key = str((payload or {}).get("key") or "").strip()
    if not key:
        return _err(400, "key_required", "Enter a provider key.")
    if len(key) > 4096 or any(ord(ch) < 32 or ord(ch) == 127 for ch in key):
        return _err(400, "invalid_key", "The key contains characters that are not allowed.")
    try:
        meta = await _allowed_platform(platform)
        rows = await _platform_keys(platform)
    except FLMError as exc:
        return _err(exc.status, exc.code, exc.detail)

    key_id = 0
    mode = "add"
    try:
        if rows:
            mode = "replace"
            key_id = int(rows[0]["id"])
            response = await _api_call("PATCH", f"/api/keys/{key_id}", json_body={"key": key})
        else:
            response = await _api_call("POST", "/api/keys", json_body={"platform": platform, "key": key})
    except FLMError as exc:
        return _err(exc.status, exc.code, exc.detail)
    data = _upstream_json(response)
    if response.status_code not in (200, 201) or not isinstance(data, dict):
        detail = _upstream_error(response, f"FreeLLMAPI answered HTTP {response.status_code}.")
        detail = detail.replace(key, "[redacted]")
        return _err(400 if response.status_code < 500 else 502, "provider_key_failed", detail)
    if not key_id and data.get("id"):
        try:
            key_id = int(data["id"])
        except (TypeError, ValueError):
            key_id = 0
    masked_src = data.get("maskedKey") if isinstance(data.get("maskedKey"), str) else ""
    if masked_src:
        masked = masked_src[:64]
        last4 = masked[-4:] if len(masked) >= 4 and all(ch.isalnum() for ch in masked[-4:]) else ""
    else:
        masked, last4 = sa._mask(key)
    sa._audit({
        "action": "FREELLMAPI_PROVIDER_KEY",
        "user": user,
        "platform": platform,
        "provider": str(meta.get("name") or platform),
        "key_id": key_id,
        "mode": mode,
        "last4": last4,
    })
    _log.info("freellmapi_admin: %s %s provider key for %s (id=%s)", user, mode, platform, key_id or "?")
    return {
        "ok": True,
        "platform": platform,
        "mode": mode,
        "key": {"id": key_id, "masked": masked, "last4": last4, "status": "unknown", "enabled": True},
    }


@router.post("/providers/{platform}/toggle")
async def toggle_provider(platform: str, request: Request, session: dict[str, Any] = Depends(verify_session)) -> Any:
    user = str(session.get("sub") or "unknown")
    platform = platform.strip().lower()
    if not _rate_allow(f"flm_toggle:{user}", _action_rate_limit()):
        return _err(429, "rate_limited", "Too many provider changes. Wait a minute and try again.")
    payload, bad = await _read_json_body(request)
    if bad is not None:
        return bad
    enabled = (payload or {}).get("enabled")
    if not isinstance(enabled, bool):
        return _err(400, "enabled_required", "Provide enabled: true or false.")
    try:
        meta = await _allowed_platform(platform)
        rows = await _platform_keys(platform)
    except FLMError as exc:
        return _err(exc.status, exc.code, exc.detail)

    keyless = bool(meta.get("keyless"))
    updated_keys = 0
    if enabled and not rows:
        if not keyless:
            return _err(400, "key_required", "Add a provider key first, then enable it.")
        try:
            response = await _api_call("POST", "/api/keys", json_body={"platform": platform})
        except FLMError as exc:
            return _err(exc.status, exc.code, exc.detail)
        if response.status_code not in (200, 201):
            return _err(502, "provider_toggle_failed", "FreeLLMAPI could not enable that keyless provider.")
        updated_keys = 1
    else:
        try:
            response = await _api_call("PATCH", f"/api/keys/platform/{platform}", json_body={"enabled": enabled})
        except FLMError as exc:
            return _err(exc.status, exc.code, exc.detail)
        data = _upstream_json(response)
        if response.status_code != 200 or not isinstance(data, dict):
            return _err(502, "provider_toggle_failed", "FreeLLMAPI could not change that provider.")
        updated_keys = int(data.get("updatedKeys") or 0)

    sa._audit({
        "action": "FREELLMAPI_PROVIDER_TOGGLE",
        "user": user,
        "platform": platform,
        "provider": str(meta.get("name") or platform),
        "enabled": enabled,
        "updated_keys": updated_keys,
    })
    _log.info("freellmapi_admin: %s set %s enabled=%s", user, platform, enabled)
    return {"ok": True, "platform": platform, "enabled": enabled, "updated_keys": updated_keys}


@router.post("/unified-key/reveal")
async def reveal_unified_key(request: Request, session: dict[str, Any] = Depends(verify_session)) -> Any:
    user = str(session.get("sub") or "unknown")
    if not _rate_allow(f"flm_reveal:{user}", 10):
        return _err(429, "rate_limited", "Too many reveal requests. Wait a minute and try again.")
    try:
        unified, _meta, _keys = await _fetch_unified_key()
    except FLMError as exc:
        return _err(exc.status, exc.code, exc.detail)
    masked, last4 = sa._mask(unified)
    sa._audit({"action": "FREELLMAPI_UNIFIED_KEY_REVEAL", "user": user, "last4": last4})
    _log.info("freellmapi_admin: %s revealed unified key (last4=%s)", user, last4)
    return JSONResponse(
        content={"ok": True, "api_key": unified, "masked": masked, "last4": last4, "shown_once": True},
        headers={"Cache-Control": "no-store", "Pragma": "no-cache", "Expires": "0"},
    )


async def _fetch_unified_key() -> tuple[str, dict[str, Any], list[dict[str, Any]]]:
    keys, meta, unified_payload = await _keys_payload()
    # _keys_payload never exposes the clear key; fetch it once here server-side.
    response = await _api_call("GET", "/api/settings/api-key")
    data = _upstream_json(response)
    key = data.get("apiKey") if isinstance(data, dict) else None
    if not isinstance(key, str) or not key.strip():
        raise FLMError("free_llm_unified_key_missing", "FreeLLMAPI has no unified key yet.", 404)
    return key.strip(), meta, keys


@router.post("/use-unified-key")
async def use_unified_key(session: dict[str, Any] = Depends(verify_session)) -> Any:
    user = str(session.get("sub") or "unknown")
    if not _rate_allow(f"flm_use:{user}", 10):
        return _err(429, "rate_limited", "Too many requests. Wait a minute and try again.")
    try:
        unified, _meta, _keys = await _fetch_unified_key()
    except FLMError as exc:
        return _err(exc.status, exc.code, exc.detail)

    name = "FO_LLM_API_KEY"
    item = sa._MANAGED_BY_NAME.get(name)
    if item is None:
        return _err(500, "key_not_managed", "FO_LLM_API_KEY is not managed by the server page.")
    backup_name = ""
    with sa._lock:
        old_text = sa._read_env_text()
        try:
            if old_text is not None:
                backup_name = sa._make_backup(old_text)
            new_text = sa._replace_env_line(old_text or "", name, unified)
            env_path = sa._env_path()
            env_path.parent.mkdir(parents=True, exist_ok=True)
            # Write in place: the file may be a single-file bind mount.
            with open(env_path, "w", encoding="utf-8", newline="") as handle:
                handle.write(new_text)
                handle.flush()
                try:
                    os.fsync(handle.fileno())
                except OSError:
                    pass
            os.chmod(env_path, 0o600)
        except Exception as exc:
            _log.warning("freellmapi_admin: env write failed for FO_LLM_API_KEY: %s", type(exc).__name__)
            return _err(503, "env_write_failed", "The server .env file could not be written.")
        file_values = sa._parse_env_text(new_text)
        key_payload = sa._key_payload(item, file_values)
        record = {
            "container": "opsroom-admin-api",
            "ok": True,
            "status": "pending",
            "message": "Restart requested",
            "time": sa._now_iso(),
        }
        sa._write_last_restart(record)
        sa._audit({
            "action": "SERVER_ENV_EDIT",
            "user": user,
            "key": name,
            "backup": backup_name,
            "restart_needed": True,
            "source": "freellmapi_unified_key",
            "restart_requested": True,
        })
        _log.info("freellmapi_admin: %s wrote unified key to %s (backup=%s) and requested admin-api restart", user, name, backup_name or "none")
    sa._schedule_self_restart(record)
    return {
        "ok": True,
        "wrote": True,
        "key": key_payload,
        "backup": backup_name,
        "accepted": True,
        "container": "opsroom-admin-api",
        "status": "pending",
        "message": "Restart requested",
        "time": record["time"],
        "restart_requested": True,
    }


# --------------------------------------------------------------------------- dashboard proxy


def _prefix_path(path: str) -> str:
    if not path.startswith("/"):
        return path
    if path == "/":
        return "/freellmapi/"
    if path == "/freellmapi" or path.startswith("/freellmapi/"):
        return path
    return "/freellmapi" + path


def _rewrite_location(value: str, origin: str) -> str:
    if not value:
        return value
    if value.startswith("/"):
        return _prefix_path(value)
    if value.startswith(origin):
        rest = value[len(origin):]
        return "/freellmapi" + (rest if rest.startswith("/") else "/" + rest)
    return value


def _rewrite_set_cookie(value: str) -> str:
    value = re.sub(r"(?i);\s*Domain=[^;]*", "", value)
    value = re.sub(r"(?i)(;\s*Path=)(/[^;]*)", lambda m: m.group(1) + _prefix_path(m.group(2)), value)
    return value


def _rewrite_body(data: bytes) -> bytes:
    # FreeLLMAPI's dashboard is built for the origin root. Serve it under
    # /freellmapi/ by prefixing its absolute root URLs on text responses.
    for old, new in (
        (b"/assets/", b"/freellmapi/assets/"),
        (b"/api/", b"/freellmapi/api/"),
        (b"/v1/", b"/freellmapi/v1/"),
        (b"/favicon.svg", b"/freellmapi/favicon.svg"),
        (b"/icons.svg", b"/freellmapi/icons.svg"),
        (b"/wrapped-sample.", b"/freellmapi/wrapped-sample."),
        # The dashboard hardcodes the router basename "/" and builds lazy chunk
        # paths as "/" + "assets/...". Prefix both for the /freellmapi/ mount.
        (b"basename:`/`", b"basename:`/freellmapi`"),
        (b"return`/`+e}", b"return`/freellmapi/`+e}"),
        (b"window.location.origin}/v1", b"window.location.origin}/freellmapi/v1"),
    ):
        data = data.replace(old, new)
    return data


def _should_rewrite(content_type: str, path: str) -> bool:
    ct = content_type.lower()
    if "text/html" in ct or "text/css" in ct or "javascript" in ct or "ecmascript" in ct:
        return True
    lower = path.lower()
    return lower.endswith((".html", ".js", ".css", ".svg"))


def _dashboard_auth(request: Request, path: str) -> tuple[dict[str, Any] | None, Response | None]:
    try:
        return verify_session(request), None
    except HTTPException as exc:
        accept = request.headers.get("accept", "")
        is_nav = request.method in ("GET", "HEAD") and "text/html" in accept and not path.startswith("api/")
        if is_nav:
            return None, RedirectResponse("/login", status_code=302)
        return None, JSONResponse(
            status_code=exc.status_code if exc.status_code in (401, 403) else 401,
            content={"ok": False, "error": "not_authenticated", "detail": str(exc.detail or "Not authenticated")},
            headers={"Cache-Control": "no-store"},
        )


@dashboard_router.get("/freellmapi")
async def freellmapi_dashboard_noslash(request: Request) -> Response:
    session, failure = _dashboard_auth(request, "")
    if failure is not None:
        return failure
    return RedirectResponse("/freellmapi/", status_code=307)


@dashboard_router.api_route(
    "/freellmapi/",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"],
)
async def freellmapi_dashboard_root(request: Request) -> Response:
    return await _dashboard_proxy("", request)


@dashboard_router.api_route(
    "/freellmapi/{path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"],
)
async def freellmapi_dashboard_proxy(path: str, request: Request) -> Response:
    return await _dashboard_proxy(path, request)


async def _dashboard_proxy(path: str, request: Request) -> Response:
    session, failure = _dashboard_auth(request, path)
    if failure is not None:
        return failure
    assert session is not None
    user = str(session.get("sub") or "unknown")
    ip = client_ip(request)
    if not _rate_allow(f"flm_proxy:{user}:{ip}", _proxy_rate_limit()):
        return JSONResponse(
            status_code=429,
            content={"ok": False, "error": "rate_limited", "detail": "Too many FreeLLMAPI dashboard requests. Wait a minute."},
            headers={"Retry-After": "60", "Cache-Control": "no-store"},
        )

    accept = request.headers.get("accept", "")
    is_nav = request.method in ("GET", "HEAD") and "text/html" in accept and not path.startswith("api/")
    try:
        token = await _get_token()
    except FLMError as exc:
        if is_nav and exc.code in ("free_llm_setup_required", "free_llm_auth_failed"):
            return RedirectResponse("/server", status_code=302)
        return JSONResponse(
            status_code=exc.status,
            content={"ok": False, "error": exc.code, "detail": exc.detail},
            headers={"Cache-Control": "no-store"},
        )

    body = b""
    if request.method not in ("GET", "HEAD"):
        try:
            body = await request.body()
        except Exception:
            return _err(400, "invalid_body", "The request body could not be read.")
        if len(body) > MAX_PROXY_BODY:
            return _err(413, "request_too_large", "The request body is too large.")

    upstream_path = "/" + path if path else "/"
    query = request.url.query
    target = upstream_path + (("?" + query) if query else "")

    forward_headers: dict[str, str] = {
        "Accept": accept or "*/*",
        "Accept-Encoding": "identity",
        "Authorization": f"Bearer {token}",
    }
    content_type = request.headers.get("content-type")
    if content_type:
        forward_headers["Content-Type"] = content_type
    for name in ("accept-language", "if-none-match", "if-modified-since"):
        value = request.headers.get(name)
        if value:
            forward_headers[name] = value

    async def send() -> httpx.Response:
        async with httpx.AsyncClient(timeout=PROXY_TIMEOUT_SECONDS, follow_redirects=False) as client:
            return await client.request(
                request.method,
                _origin() + target,
                content=body if request.method not in ("GET", "HEAD") else None,
                headers=forward_headers,
            )

    try:
        upstream = await send()
        # If the saved dashboard session expired, re-login once and retry the
        # API request without exposing a login form to the owner.
        if upstream.status_code in (401, 403) and path.startswith("api/") and not path.startswith("api/auth/") and _load_session().get("password"):
            try:
                token = await _login(_load_session())
                forward_headers["Authorization"] = f"Bearer {token}"
                upstream = await send()
            except FLMError:
                pass
    except Exception as exc:
        mapped = _upstream_exception(exc)
        return JSONResponse(
            status_code=mapped.status,
            content={"ok": False, "error": mapped.code, "detail": mapped.detail},
            headers={"Cache-Control": "no-store"},
        )

    content_type_out = upstream.headers.get("content-type", "")
    data = upstream.content
    if request.method != "HEAD" and _should_rewrite(content_type_out, upstream_path):
        data = _rewrite_body(data)

    out_headers: dict[str, str] = {}
    skip = {
        "content-encoding", "content-length", "transfer-encoding", "connection", "keep-alive",
        "proxy-authenticate", "proxy-authorization", "te", "trailers", "upgrade",
        "content-security-policy", "content-security-policy-report-only", "set-cookie", "location",
        "cache-control", "pragma", "expires", "x-frame-options", "referrer-policy", "x-content-type-options",
    }
    for name, value in upstream.headers.items():
        if name.lower() in skip:
            continue
        out_headers[name] = value
    out_headers["Cache-Control"] = "no-store"
    out_headers["Pragma"] = "no-cache"
    out_headers["Expires"] = "0"
    out_headers["X-Content-Type-Options"] = "nosniff"
    out_headers["Referrer-Policy"] = "no-referrer"

    location = upstream.headers.get("location")
    if location:
        out_headers["location"] = _rewrite_location(location, _origin())
    response = Response(content=b"" if request.method == "HEAD" else data, status_code=upstream.status_code, headers=out_headers)
    for cookie in upstream.headers.get_list("set-cookie"):
        response.headers.append("set-cookie", _rewrite_set_cookie(cookie))
    return response
