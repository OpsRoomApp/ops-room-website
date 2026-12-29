"""OPS ROOM Admin API -- Server page backend (round 0.80).

Admin-only server operations for the OPS ROOM stack on OCI:
  * masked view / edit of the managed OPS ROOM env keys in the host .env;
  * timestamped backups (mode 600) before every edit, restart-needed state;
  * whitelisted Docker restarts of OPS ROOM containers only;
  * read-only FreeLLMAPI usage/provider status (unified key stays server-side).

Every route requires the normal admin session (Depends(verify_session)). Secrets
are never returned in API responses or written to logs; logs contain only the
key name, admin user, UTC time and backup filename.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, Request
from fastapi.responses import JSONResponse

from auth import verify_session

_log = logging.getLogger(__name__)
_log.setLevel(logging.INFO)
if not _log.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(levelname)s:     %(message)s"))
    _log.addHandler(_handler)
# Server admin audit lines (masked key names only) must reach the container log.
_log.propagate = False
router = APIRouter(prefix="/api/server", tags=["server"])

# Managed keys shown on the Server page. Only these names may be edited.
MANAGED_KEYS: tuple[dict[str, Any], ...] = (
    {"name": "STRIPE_SECRET_KEY", "label": "Stripe secret key", "secret": True},
    {"name": "STRIPE_TEST_SECRET_KEY", "label": "Stripe test secret key", "secret": True},
    {"name": "STRIPE_WEBHOOK_SECRET", "label": "Stripe webhook secret", "secret": True},
    {"name": "AZURE_SPEECH_KEY", "label": "Azure Speech key", "secret": True},
    {"name": "AZURE_SPEECH_REGION", "label": "Azure Speech region", "secret": False},
    {"name": "ASSEMBLYAI_API_KEY", "label": "AssemblyAI API key", "secret": True},
    {"name": "RESEND_API_KEY", "label": "Resend API key", "secret": True},
    {"name": "FO_LLM_API_KEY", "label": "FO LLM API key (FreeLLMAPI unified key)", "secret": True},
    {"name": "FO_LLM_BASE_URL", "label": "FreeLLMAPI URL", "secret": False},
    # Optional Azure Cost Management feed for the Billing page (service principal).
    {"name": "AZURE_TENANT_ID", "label": "Azure Cost Management tenant ID", "secret": False},
    {"name": "AZURE_CLIENT_ID", "label": "Azure Cost Management client ID", "secret": False},
    {"name": "AZURE_CLIENT_SECRET", "label": "Azure Cost Management client secret", "secret": True},
    {"name": "AZURE_SUBSCRIPTION_ID", "label": "Azure Cost Management subscription ID", "secret": False},
)
_MANAGED_BY_NAME = {item["name"]: item for item in MANAGED_KEYS}

# Exact container names the panel may restart. Anything else is refused before
# any Docker call. "opsroom-admin-api" restarts itself last in restart-all.
ALLOWED_CONTAINERS: tuple[str, ...] = (
    "opsroom-website",
    "opsroom-freellmapi",
    "opsroom-umami",
    "opsroom-umami-db",
    "opsroom-stt-relay",
    "ops-control-bot",
    "opsroom-admin-api",
)

DEFAULT_ENV_FILE = "/host-opsroom/.env"
DEFAULT_VOICE_ENV_FILE = "/opt/opsroom-releases/voice.env"
VOICE_KEY_NAME = "ELEVENLABS_API_KEY"
# Round 4: second Azure Speech key slot (owner's free tier F0 key). The paid
# key (AZURE_SPEECH_KEY) stays untouched in the server env as the fallback.
VOICE_STUDENT_KEY_NAME = "AZURE_SPEECH_KEY_STUDENT"
VOICE_KEY_SLOTS: dict[str, dict[str, str]] = {
    "elevenlabs": {"env": VOICE_KEY_NAME, "label": "ElevenLabs API key", "log": "elevenlabs key updated"},
    "azure_student": {"env": VOICE_STUDENT_KEY_NAME, "label": "Azure Speech student key",
                      "log": "azure speech student key updated"},
}
DEFAULT_VOICE_KEY_SLOT = "elevenlabs"
# Hot key file re-read interval in app_voice.py; the save also resets its cache.
VOICE_HOT_RELOAD_SECONDS = 20
DEFAULT_BACKUP_DIR = "/opt/opsroom-backups"
DEFAULT_AUDIT_LOG = "/opt/opsroom-backups/server-audit.jsonl"
DEFAULT_STATUS_FILE = "/opt/opsroom-backups/server-restart.json"
DEFAULT_DOCKER_SOCKET = "/var/run/docker.sock"
DEFAULT_FREE_LLM_BASE_URL = "http://127.0.0.1:3001/v1"
USAGE_TIMEOUT_SECONDS = 2.5

_lock = threading.Lock()


# --------------------------------------------------------------------------- paths / env


def _env_path() -> Path:
    return Path(os.environ.get("SERVER_ENV_FILE") or DEFAULT_ENV_FILE)


def _voice_env_path() -> Path:
    return Path(os.environ.get("VOICE_ENV_FILE") or DEFAULT_VOICE_ENV_FILE)


def _backup_dir() -> Path:
    return Path(os.environ.get("SERVER_BACKUP_DIR") or DEFAULT_BACKUP_DIR)


def _audit_path() -> Path:
    return Path(os.environ.get("SERVER_AUDIT_LOG") or DEFAULT_AUDIT_LOG)


def _status_path() -> Path:
    return Path(os.environ.get("SERVER_STATUS_FILE") or DEFAULT_STATUS_FILE)


def _docker_socket() -> str:
    return os.environ.get("SERVER_DOCKER_SOCKET") or DEFAULT_DOCKER_SOCKET


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _err(status: int, code: str, detail: str = "") -> JSONResponse:
    body: dict[str, Any] = {"ok": False, "error": code}
    if detail:
        body["detail"] = detail
    return JSONResponse(status_code=status, content=body)


# --------------------------------------------------------------------------- env file helpers


def _parse_env_text(text: str) -> dict[str, str]:
    """Parse KEY=VALUE lines the way compose .env does (comments/blank ignored)."""
    values: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not key:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            quote = value[0]
            value = value[1:-1]
            if quote == '"':
                value = value.replace('\\"', '"').replace("\\\\", "\\")
        values[key] = value
    return values


def _read_env_text() -> str | None:
    try:
        path = _env_path()
        if not path.is_file():
            return None
        return path.read_text(encoding="utf-8")
    except Exception as exc:
        _log.warning("server_admin: could not read env file: %s", exc)
        return None


def _file_values() -> dict[str, str]:
    text = _read_env_text()
    if text is None:
        return {}
    return _parse_env_text(text)


def _effective_value(name: str, file_values: dict[str, str]) -> str:
    if name in file_values:
        return file_values[name]
    # Keys not written in .env can still have an effective container value from
    # docker-compose defaults (for example FO_LLM_BASE_URL). Show that value
    # masked instead of claiming the key is unset.
    return os.environ.get(name, "")


def _mask(value: str) -> tuple[str, str]:
    """Return (masked, last4). Never reveal a full short value."""
    if not value:
        return "", ""
    if len(value) >= 8:
        last4 = value[-4:]
        return ("•" * 8) + last4, last4
    # A value of 4 or fewer characters must not be shown as "last 4", because
    # that would be the whole secret.
    return "•" * 8, ""


def _key_restart_needed(name: str, file_values: dict[str, str]) -> bool:
    # A key that is absent from .env has not been changed by the admin page;
    # the container may still get a compose default, which needs no restart.
    if name not in file_values:
        return False
    # The FO relay reads its key and base URL from the mounted .env on each
    # request, so edits apply without recreating the container.
    if name in (
        "FO_LLM_API_KEY", "FO_LLM_BASE_URL",
        "AZURE_TENANT_ID", "AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET", "AZURE_SUBSCRIPTION_ID",
    ):
        return False
    return file_values[name] != os.environ.get(name, "")


def _restart_needed(file_values: dict[str, str]) -> bool:
    return any(_key_restart_needed(item["name"], file_values) for item in MANAGED_KEYS)


def _key_payload(item: dict[str, Any], file_values: dict[str, str]) -> dict[str, Any]:
    name = item["name"]
    value = _effective_value(name, file_values)
    masked, last4 = _mask(value)
    return {
        "name": name,
        "label": item["label"],
        "secret": bool(item["secret"]),
        "present": bool(value),
        "masked": masked,
        "last4": last4,
        "restart_needed": _key_restart_needed(name, file_values),
    }


def _format_env_value(value: str) -> str:
    if value == "":
        return ""
    if any(ch.isspace() for ch in value) or any(ch in value for ch in '#"\'\\'):
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return value


def _replace_env_line(text: str, name: str, value: str) -> str:
    """Replace the first KEY= line in place, preserving comments/order.

    Duplicate lines for the same key are removed (the first one stays at its
    original position).
    """
    formatted = f"{name}={_format_env_value(value)}"
    lines = text.splitlines(keepends=True)
    found = False
    out: list[str] = []
    for line in lines:
        bare = line.rstrip("\r\n")
        ending = line[len(bare):] or "\n"
        stripped = bare.strip()
        check = stripped[7:].strip() if stripped.startswith("export ") else stripped
        key = check.split("=", 1)[0].strip() if "=" in check else ""
        if key == name and not stripped.startswith("#"):
            if found:
                continue
            out.append(formatted + ending)
            found = True
        else:
            out.append(line)
    if not found:
        if out and not out[-1].endswith(("\n", "\r")):
            out[-1] += "\n"
        out.append(formatted + "\n")
    return "".join(out)


def _ensure_private_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass


def _write_private_file(path: Path, data: bytes) -> None:
    path.write_bytes(data)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _make_backup(old_text: str) -> str:
    """Write a timestamped copy of the old .env in the backup dir; return filename."""
    backup_dir = _backup_dir()
    _ensure_private_dir(backup_dir)
    base = ".env.bak." + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    candidate = backup_dir / base
    counter = 1
    while candidate.exists():
        candidate = backup_dir / f"{base}-{counter}"
        counter += 1
    _write_private_file(candidate, old_text.encode("utf-8"))
    return candidate.name


# --------------------------------------------------------------------------- voice env key


def _read_voice_env_text() -> str | None:
    try:
        path = _voice_env_path()
        if not path.is_file():
            return None
        return path.read_text(encoding="utf-8")
    except Exception as exc:
        _log.warning("server_admin: could not read voice env file: %s", type(exc).__name__)
        return None


def _voice_file_values() -> dict[str, str]:
    text = _read_voice_env_text()
    if text is None:
        return {}
    return _parse_env_text(text)


def _masked_key_payload(env_name: str, label: str, value: str) -> dict[str, Any]:
    masked, last4 = _mask(value)
    return {
        "name": env_name,
        "label": label,
        "present": bool(value),
        "masked": masked,
        "last4": last4,
        "restart_needed": False,
    }


def _voice_key_status(file_values: dict[str, str] | None = None, env_name: str = VOICE_KEY_NAME,
                      label: str = "ElevenLabs API key") -> dict[str, Any]:
    """Masked key status only; the full key never leaves the server."""
    values = file_values if file_values is not None else _voice_file_values()
    env_value = (os.environ.get(env_name) or "").strip()
    value = env_value or (values.get(env_name) or "").strip()
    return _masked_key_payload(env_name, label, value)


def _voice_keys_status(file_values: dict[str, str] | None = None) -> dict[str, Any]:
    """Masked status for every Voice relay key slot (the paid Azure key is read-only)."""
    values = file_values if file_values is not None else _voice_file_values()
    keys = {
        "elevenlabs": _voice_key_status(values, VOICE_KEY_NAME, "ElevenLabs API key"),
        "azure_student": _voice_key_status(values, VOICE_STUDENT_KEY_NAME, "Azure Speech student key"),
    }
    paid_value = ((os.environ.get("AZURE_SPEECH_KEY") or "").strip()
                  or (values.get("AZURE_SPEECH_KEY") or "").strip())
    paid = _masked_key_payload("AZURE_SPEECH_KEY", "Azure Speech paid key (fallback)", paid_value)
    paid["read_only"] = True
    keys["azure_paid"] = paid
    return keys


def _make_voice_backup(old_text: str) -> str:
    """Timestamped mode-600 copy of the old voice.env in the private backup dir."""
    backup_dir = _backup_dir()
    _ensure_private_dir(backup_dir)
    base = "voice.env.bak." + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    candidate = backup_dir / base
    counter = 1
    while candidate.exists():
        candidate = backup_dir / f"{base}-{counter}"
        counter += 1
    _write_private_file(candidate, old_text.encode("utf-8"))
    return candidate.name


def _audit(entry: dict[str, Any]) -> None:
    """Append a structured audit line. Never pass secret values here."""
    entry = dict(entry)
    entry.setdefault("time", _now_iso())
    entry.setdefault("action", "SERVER_ENV_EDIT")
    try:
        path = _audit_path()
        _ensure_private_dir(path.parent)
        line = json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n"
        with path.open("a", encoding="utf-8") as handle:
            handle.write(line)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    except Exception as exc:
        _log.warning("server_admin: audit log write failed: %s", exc)


# --------------------------------------------------------------------------- restart helpers


def _read_last_restart() -> dict[str, Any]:
    default: dict[str, Any] = {
        "container": "",
        "ok": None,
        "status": "none",
        "message": "No restart requested yet.",
        "time": "",
    }
    try:
        path = _status_path()
        if not path.is_file():
            return default
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return default
        return {
            "container": str(data.get("container") or ""),
            "ok": data.get("ok"),
            "status": str(data.get("status") or ""),
            "message": str(data.get("message") or ""),
            "time": str(data.get("time") or ""),
            "results": data.get("results") if isinstance(data.get("results"), list) else None,
        }
    except Exception as exc:
        _log.warning("server_admin: could not read restart status: %s", exc)
        return default


def _write_last_restart(record: dict[str, Any]) -> None:
    try:
        path = _status_path()
        _ensure_private_dir(path.parent)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(record, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        os.replace(tmp, path)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    except Exception as exc:
        _log.warning("server_admin: could not persist restart status: %s", exc)


def _reconcile_pending() -> dict[str, Any]:
    """A pending self-restart record is proof the API came back up."""
    record = _read_last_restart()
    if record.get("status") != "pending":
        return record
    container = record.get("container") or ""
    if container not in ("opsroom-admin-api", "all"):
        return record
    now = _now_iso()
    if container == "opsroom-admin-api":
        record.update({"ok": True, "status": "ok", "message": "Restart completed", "time": now})
    else:
        results = record.get("results") if isinstance(record.get("results"), list) else []
        for item in results:
            if isinstance(item, dict) and item.get("container") == "opsroom-admin-api" and item.get("status") == "pending":
                item.update({"ok": True, "status": "ok", "message": "Restart completed"})
        record["results"] = results
        record["ok"] = all(bool(item.get("ok")) for item in results if isinstance(item, dict))
        record.update({"status": "ok", "message": "Restart all completed", "time": now})
    _write_last_restart(record)
    return record


def _docker_restart_container(name: str, timeout: int = 10) -> tuple[bool, str]:
    """Restart one whitelisted container through the Docker Engine unix socket."""
    if name not in ALLOWED_CONTAINERS:
        return False, "container_not_allowed"
    quoted = urllib.parse.quote(name, safe="")
    url = f"http://docker/containers/{quoted}/restart"
    try:
        transport = httpx.HTTPTransport(uds=_docker_socket())
        with httpx.Client(transport=transport, timeout=max(5.0, float(timeout) + 5.0)) as client:
            response = client.post(url, params={"t": int(timeout)})
        if response.status_code in (200, 204, 304):
            return True, "Restarted"
        return False, f"Docker answered HTTP {response.status_code}"
    except Exception as exc:
        msg = str(exc).replace("\n", " ").strip()[:160]
        return False, f"Docker socket error: {msg or type(exc).__name__}"


def _schedule_self_restart(record: dict[str, Any]) -> None:
    """Restart admin-api after the HTTP response has been sent."""
    def worker() -> None:
        time.sleep(0.6)
        ok, message = _docker_restart_container("opsroom-admin-api")
        # If we are still alive after the Docker call (e.g. Docker failed to
        # restart us), record the real result. On success the process dies and
        # the next status call reconciles the pending record.
        latest = _read_last_restart()
        if latest.get("container") == record.get("container") and latest.get("status") == "pending":
            if record.get("container") == "all":
                results = latest.get("results") if isinstance(latest.get("results"), list) else []
                for item in results:
                    if isinstance(item, dict) and item.get("container") == "opsroom-admin-api":
                        item.update({"ok": ok, "status": "ok" if ok else "error", "message": message})
                latest["results"] = results
                latest["ok"] = all(bool(item.get("ok")) for item in results if isinstance(item, dict))
                latest["status"] = "ok" if latest["ok"] else "error"
                latest["message"] = "Restart all completed" if latest["ok"] else "Restart all failed for opsroom-admin-api"
            else:
                latest.update({"ok": ok, "status": "ok" if ok else "error", "message": message})
            latest["time"] = _now_iso()
            _write_last_restart(latest)

    thread = threading.Thread(target=worker, name="opsroom-self-restart", daemon=True)
    thread.start()


def _restart_one(name: str) -> tuple[dict[str, Any], bool]:
    ok, message = _docker_restart_container(name)
    record = {
        "container": name,
        "ok": ok,
        "status": "ok" if ok else "error",
        "message": message,
        "time": _now_iso(),
    }
    _write_last_restart(record)
    return record, ok


# --------------------------------------------------------------------------- FreeLLMAPI usage


def _free_llm_base() -> str:
    # File value wins: the Server page edits the mounted host .env, and Docker
    # restart does not refresh container env. Fall back to process env.
    raw = (_effective_value("FO_LLM_BASE_URL", _file_values()) or DEFAULT_FREE_LLM_BASE_URL).strip()
    raw = raw.rstrip("/")
    if raw.endswith("/chat/completions"):
        raw = raw[: -len("/chat/completions")]
    if not raw.endswith("/v1"):
        raw += "/v1"
    return raw


async def _http_get_json(url: str, key: str, timeout: float = USAGE_TIMEOUT_SECONDS) -> tuple[int, Any, str]:
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(url, headers={"Authorization": f"Bearer {key}"})
        try:
            data = response.json()
        except Exception:
            data = None
        return response.status_code, data, ""
    except httpx.TimeoutException:
        return 0, None, "timeout"
    except Exception as exc:
        return 0, None, type(exc).__name__


async def _usage_payload() -> dict[str, Any]:
    key = (_effective_value("FO_LLM_API_KEY", _file_values()) or "").strip()
    base = _free_llm_base()
    if not key:
        return {
            "ok": False,
            "available": False,
            "error": "free_llm_not_configured",
            "detail": "FO_LLM_API_KEY is not set. FreeLLMAPI usage is not available.",
        }
    status, usage, failure = await _http_get_json(base + "/usage", key)
    if failure or status == 0:
        return {
            "ok": False,
            "available": False,
            "error": "free_llm_unreachable",
            "detail": "FreeLLMAPI is not reachable right now.",
        }
    if status in (401, 403):
        return {
            "ok": False,
            "available": False,
            "error": "free_llm_auth_failed",
            "detail": "FreeLLMAPI rejected FO_LLM_API_KEY.",
        }
    if status >= 400 or not isinstance(usage, dict):
        return {
            "ok": False,
            "available": False,
            "error": "free_llm_bad_response",
            "detail": f"FreeLLMAPI usage answered HTTP {status}.",
        }

    by_platform: list[dict[str, Any]] = []
    raw_platforms = usage.get("byPlatform")
    if isinstance(raw_platforms, list):
        for row in raw_platforms[:80]:
            if not isinstance(row, dict):
                continue
            by_platform.append({
                "platform": str(row.get("platform") or ""),
                "requests": int(row.get("requests") or 0),
                "tokens": int(row.get("tokens") or 0),
            })

    providers: list[dict[str, Any]] = []
    counts: dict[str, Any] = {}
    providers_error = ""
    p_status, p_data, p_failure = await _http_get_json(base + "/providers", key)
    if p_failure or p_status == 0:
        providers_error = "free_llm_unreachable"
    elif p_status in (401, 403):
        providers_error = "free_llm_auth_failed"
    elif p_status >= 400 or not isinstance(p_data, dict):
        providers_error = f"free_llm_http_{p_status}"
    else:
        raw_counts = p_data.get("counts")
        if isinstance(raw_counts, dict):
            counts = {
                str(k): int(v) for k, v in raw_counts.items()
                if isinstance(v, (int, float)) and k in ("healthy", "rate_limited", "invalid", "unknown")
            }
        raw_providers = p_data.get("providers")
        if isinstance(raw_providers, list):
            for row in raw_providers[:120]:
                if not isinstance(row, dict):
                    continue
                entry: dict[str, Any] = {
                    "platform": str(row.get("platform") or ""),
                    "name": str(row.get("name") or row.get("platform") or ""),
                    "status": str(row.get("status") or "unknown"),
                    "keys": int(row.get("keys") or 0),
                }
                if row.get("resume_at"):
                    entry["resume_at"] = str(row.get("resume_at"))[:64]
                if row.get("last_error"):
                    entry["last_error"] = str(row.get("last_error"))[:200]
                if isinstance(row.get("requests_remaining_pct"), (int, float)):
                    entry["requests_remaining_pct"] = int(row.get("requests_remaining_pct"))
                providers.append(entry)

    payload: dict[str, Any] = {
        "ok": True,
        "available": True,
        "requests": int(usage.get("requests") or 0),
        "tokens": int(usage.get("tokens") or 0),
        "month": str(usage.get("month") or ""),
        "resetsAt": str(usage.get("resetsAt") or ""),
        "by_platform": by_platform,
        "providers": providers,
        "counts": counts,
    }
    if providers_error:
        payload["providers_error"] = providers_error
    return payload


# --------------------------------------------------------------------------- API routes


@router.get("/status")
async def server_status(_session: dict[str, Any] = Depends(verify_session)) -> dict[str, Any]:
    file_values = _file_values()
    keys = [_key_payload(item, file_values) for item in MANAGED_KEYS]
    return {
        "ok": True,
        "env_file": str(_env_path()),
        "env_file_present": _env_path().is_file(),
        "keys": keys,
        "restart_needed": _restart_needed(file_values),
        "containers": [{"name": name, "whitelisted": True} for name in ALLOWED_CONTAINERS],
        "last_restart": _reconcile_pending(),
    }


@router.put("/keys/{name}")
async def update_server_key(
    name: str,
    request: Request,
    _session: dict[str, Any] = Depends(verify_session),
) -> Any:
    item = _MANAGED_BY_NAME.get(name)
    if item is None:
        return _err(400, "unknown_key", "That env key is not managed from the server page.")
    try:
        raw = await request.body()
    except Exception:
        return _err(400, "invalid_body", "The request body must be JSON.")
    if len(raw) > 8192:
        return _err(413, "request_too_large", "The request body is too large.")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except Exception:
        return _err(400, "invalid_json", "The request body must be valid JSON.")
    if not isinstance(payload, dict) or not isinstance(payload.get("value"), str):
        return _err(400, "value_required", "Provide a string value.")
    value = payload["value"].strip()
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        return _err(400, "invalid_value", "Newlines and control characters are not allowed in env values.")
    if len(value) > 4096:
        return _err(400, "value_too_long", "The value is too long.")

    user = str(_session.get("sub") or "unknown")
    with _lock:
        old_text = _read_env_text()
        backup_name = ""
        try:
            if old_text is not None:
                backup_name = _make_backup(old_text)
            new_text = _replace_env_line(old_text or "", name, value)
            env_path = _env_path()
            env_path.parent.mkdir(parents=True, exist_ok=True)
            # Write in place: the file may be a single-file bind mount, where
            # rename-over would fail with EBUSY.
            with open(env_path, "w", encoding="utf-8", newline="") as handle:
                handle.write(new_text)
                handle.flush()
                try:
                    os.fsync(handle.fileno())
                except OSError:
                    pass
            os.chmod(env_path, 0o600)
        except Exception as exc:
            _log.warning("server_admin: env edit failed for %s: %s", name, type(exc).__name__)
            return _err(503, "env_write_failed", "The server .env file could not be written.")
        file_values = _parse_env_text(new_text)
        key_payload = _key_payload(item, file_values)
        _audit({
            "action": "SERVER_ENV_EDIT",
            "user": user,
            "key": name,
            "backup": backup_name,
            "restart_needed": _restart_needed(file_values),
        })
        _log.info("server_admin: %s edited %s (backup=%s)", user, name, backup_name or "none")
    return {
        "ok": True,
        "key": key_payload,
        "backup": backup_name,
        "restart_needed": _restart_needed(file_values),
        "updated_at": _now_iso(),
    }


@router.get("/voice-key")
async def get_voice_key(_session: dict[str, Any] = Depends(verify_session)) -> dict[str, Any]:
    """Key presence and masked last 4 only for every Voice relay slot. Never returns a full key."""
    keys = _voice_keys_status()
    return {
        "ok": True,
        "key": keys["elevenlabs"],
        "keys": keys,
        "hot_reload_seconds": VOICE_HOT_RELOAD_SECONDS,
    }


@router.put("/voice-key")
async def update_voice_key(
    request: Request,
    _session: dict[str, Any] = Depends(verify_session),
) -> Any:
    """Save one Voice relay key from the JSON body into the host voice.env file.

    The body is {"value": "..."} (ElevenLabs slot, default) or
    {"slot": "azure_student", "value": "..."}. The key is accepted in the JSON
    body only (HTTPS), never in a URL or query. It is written to
    /opt/opsroom-releases/voice.env (mode 600) and is never returned, logged or
    audited. The relay cache is reset so the new key applies at once; otherwise
    the file is hot-reloaded within 20 s.
    """
    try:
        raw = await request.body()
    except Exception:
        return _err(400, "invalid_body", "The request body must be JSON.")
    if len(raw) > 8192:
        return _err(413, "request_too_large", "The request body is too large.")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except Exception:
        return _err(400, "invalid_json", "The request body must be valid JSON.")
    if not isinstance(payload, dict):
        return _err(400, "value_required", "Provide a key value.")
    slot = payload.get("slot", DEFAULT_VOICE_KEY_SLOT)
    if not isinstance(slot, str) or slot not in VOICE_KEY_SLOTS:
        return _err(400, "unknown_slot", "That voice key slot is not supported.")
    slot_info = VOICE_KEY_SLOTS[slot]
    env_name = slot_info["env"]
    label = slot_info["label"]
    if not isinstance(payload.get("value"), str):
        return _err(400, "value_required", "Provide the %s." % label)
    value = payload["value"].strip()
    if not value:
        return _err(400, "value_required", "Provide the %s." % label)
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        return _err(400, "invalid_value", "Newlines and control characters are not allowed in the key.")
    if len(value) > 4096:
        return _err(400, "value_too_long", "The key is too long.")

    user = str(_session.get("sub") or "unknown")
    with _lock:
        old_text = _read_voice_env_text()
        backup_name = ""
        try:
            if old_text:
                backup_name = _make_voice_backup(old_text)
            new_text = _replace_env_line(old_text or "", env_name, value)
            voice_path = _voice_env_path()
            voice_path.parent.mkdir(parents=True, exist_ok=True)
            # Write in place: the file may be a bind mount, where rename-over would fail.
            with open(voice_path, "w", encoding="utf-8", newline="") as handle:
                handle.write(new_text)
                handle.flush()
                try:
                    os.fsync(handle.fileno())
                except OSError:
                    pass
            os.chmod(voice_path, 0o600)
        except Exception as exc:
            _log.warning("server_admin: voice env write failed: %s", type(exc).__name__)
            return _err(503, "env_write_failed", "The voice env file could not be written.")
        file_values = _parse_env_text(new_text)
        keys = _voice_keys_status(file_values)
        key_payload = keys[slot]
        # Let the relay see the new key now; the file is still hot-reloaded every 20 s.
        try:
            import app_voice
            app_voice._reset_env_cache()
        except Exception:
            pass
        _audit({
            "action": "VOICE_ENV_EDIT",
            "user": user,
            "key": env_name,
            "backup": backup_name,
            "restart_needed": False,
        })
        _log.info(slot_info["log"])
    return {
        "ok": True,
        "slot": slot,
        "key": key_payload,
        "keys": keys,
        "backup": backup_name,
        "restart_needed": False,
        "hot_reload_seconds": VOICE_HOT_RELOAD_SECONDS,
        "updated_at": _now_iso(),
    }


@router.post("/restart/{container}")
async def restart_container(
    container: str,
    background: BackgroundTasks,
    _session: dict[str, Any] = Depends(verify_session),
) -> Any:
    if container not in ALLOWED_CONTAINERS:
        return _err(400, "container_not_allowed", "Only OPS ROOM containers can be restarted from this page.")
    if container == "opsroom-admin-api":
        record = {
            "container": container,
            "ok": True,
            "status": "pending",
            "message": "Restart requested",
            "time": _now_iso(),
        }
        _write_last_restart(record)
        _schedule_self_restart(record)
        return {"ok": True, "accepted": True, "container": container, "status": "pending",
                "message": "Restart requested", "time": record["time"]}
    record, ok = _restart_one(container)
    return JSONResponse(status_code=200 if ok else 502, content={"ok": ok, **record})


@router.post("/restart-all")
async def restart_all(background: BackgroundTasks, _session: dict[str, Any] = Depends(verify_session)) -> Any:
    results: list[dict[str, Any]] = []
    all_ok = True
    for name in ALLOWED_CONTAINERS:
        if name == "opsroom-admin-api":
            continue
        ok, message = _docker_restart_container(name)
        results.append({
            "container": name,
            "ok": ok,
            "status": "ok" if ok else "error",
            "message": message,
        })
        all_ok = all_ok and ok
    now = _now_iso()
    results.append({
        "container": "opsroom-admin-api",
        "ok": True,
        "status": "pending",
        "message": "Restart requested",
    })
    record = {
        "container": "all",
        "ok": all_ok,
        "status": "pending",
        "message": "Restart all requested" if all_ok else "Restart all requested with errors",
        "time": now,
        "results": results,
    }
    _write_last_restart(record)
    _schedule_self_restart(record)
    return JSONResponse(
        status_code=200 if all_ok else 502,
        content={"ok": all_ok, "accepted": True, "container": "all", "status": "pending",
                 "message": record["message"], "time": now, "results": results},
    )


@router.get("/usage")
async def server_usage(_session: dict[str, Any] = Depends(verify_session)) -> dict[str, Any]:
    return await _usage_payload()
