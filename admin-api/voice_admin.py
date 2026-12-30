"""Admin Voice tab API and the public published voice config.

Admin routes (session cookie, verify_session):
  GET  /api/admin/voice                  current published config + version history
  PUT  /api/admin/voice/publish          publish a new config (new version)
  POST /api/admin/voice/rollback         restore the previous published config
  POST /api/admin/voice/preview          render one row's voice to audio (test before publish)

App route (public, no secrets inside):
  GET  /api/voice/config?since=<version> published config with version number

Secrets: the config holds provider names, voice ids, speed, enabled flags and
STT caps only. No API keys are stored or returned here; keys stay in the relay
and admin key fields stay masked.
"""

from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response

import audit
import app_voice
from auth import verify_session

router = APIRouter(prefix="/api/admin/voice", tags=["voice-admin"])
public_router = APIRouter(prefix="/api/voice", tags=["voice"])

_lock = threading.Lock()
MAX_HISTORY = 20
PROVIDERS = ("elevenlabs", "azure", "local")
STT_PROVIDERS = ("assemblyai", "parakeet")

DEFAULT_CONFIG: dict[str, Any] = {
    "version": 0,
    "published_at": None,
    "published_by": None,
    "rows": [
        {"id": "fo_iris", "label": "Iris (first officer)", "tts_provider": "elevenlabs", "voices": {"elevenlabs": "bz9ZKXGSEr9POXBEKWV6", "azure": "es-ES-XimenaMultilingualNeural", "local": "local:phonon:Marlowe"}, "speed": 1.0, "enabled": True},
        {"id": "fo_rex", "label": "Rex (first officer)", "tts_provider": "azure", "voices": {"elevenlabs": "", "azure": "en-US-LewisMultilingualNeural", "local": "local:phonon:Preston"}, "speed": 1.0, "enabled": True},
        {"id": "fo_sana", "label": "Sana (first officer)", "tts_provider": "azure", "voices": {"elevenlabs": "", "azure": "en-IN-AnanyaNeural", "local": "local:phonon:Hadley"}, "speed": 1.2, "enabled": True},
        {"id": "fo_miles", "label": "Miles (first officer)", "tts_provider": "azure", "voices": {"elevenlabs": "", "azure": "en-GB-EthanNeural", "local": "local:zonos:Savannah"}, "speed": 1.2, "enabled": True},
        {"id": "cabin", "label": "Cabin crew", "tts_provider": "local", "voices": {"elevenlabs": "", "azure": "en-GB-SoniaNeural", "local": "zonos:Ximena"}, "speed": 1.0, "enabled": True},
        {"id": "captain", "label": "Captain", "tts_provider": "local", "voices": {"elevenlabs": "", "azure": "", "local": "phonon:Easton"}, "speed": 1.0, "enabled": True},
        {"id": "ground", "label": "Ground crew", "tts_provider": "local", "voices": {"elevenlabs": "", "azure": "en-GB-RyanNeural", "local": "zonos:Wolfgang"}, "speed": 1.0, "enabled": True},
        {"id": "raas", "label": "Runways / RAAS", "tts_provider": "azure", "voices": {"elevenlabs": "", "azure": "en-GB-RyanNeural", "local": "en-gb"}, "speed": 1.0, "enabled": True},
    ],
    "stt": {
        "provider": "assemblyai",
        "relay_url": "https://opsroom.live/api/stt-relay",
        "monthly_cap_minutes": 120,
        "per_minute_cap_seconds": 60,
    },
}


def _store_path() -> Path:
    return Path(os.environ.get("VOICE_CONFIG_PATH") or "/opt/opsroom-releases/voice-admin.json")


def _relay_defaults_path() -> Path:
    return _store_path().with_name("voice-relay-config.json")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _empty_store() -> dict[str, Any]:
    return {"config": DEFAULT_CONFIG, "history": []}


def _load() -> dict[str, Any]:
    p = _store_path()
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("config"), dict):
            data.setdefault("history", [])
            return data
    except Exception:
        pass
    return _empty_store()


def _save(store: dict[str, Any]) -> None:
    p = _store_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(store, indent=1), encoding="utf-8")
    os.replace(tmp, p)
    try:
        # Relay default caps sidecar; the relay reads this file on start or reload.
        caps = (store["config"].get("stt") or {})
        _relay_defaults_path().write_text(json.dumps({
            "version": store["config"].get("version"),
            "stt_provider": caps.get("provider"),
            "monthly_cap_minutes": caps.get("monthly_cap_minutes"),
            "per_minute_cap_seconds": caps.get("per_minute_cap_seconds"),
        }, indent=1), encoding="utf-8")
    except Exception:
        pass


def _clean_text(value: Any, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    return "".join(ch for ch in value.strip() if ch >= " " and ch != "\x7f")[:limit]


def _clean_config(body: Any) -> tuple[Optional[dict[str, Any]], str]:
    if not isinstance(body, dict):
        return None, "Body must be JSON."
    rows_in = body.get("rows")
    if not isinstance(rows_in, list) or not rows_in:
        return None, "Provide the voice rows."
    rows_out = []
    seen = set()
    for item in rows_in:
        if not isinstance(item, dict):
            return None, "Each row must be an object."
        rid = _clean_text(item.get("id"), 40)
        if not rid or rid in seen:
            return None, "Each row needs a unique id."
        seen.add(rid)
        provider = _clean_text(item.get("tts_provider"), 20).lower()
        if provider not in PROVIDERS:
            return None, "Unknown TTS provider."
        voices_in = item.get("voices") if isinstance(item.get("voices"), dict) else {}
        voices = {p: _clean_text(voices_in.get(p), 120) for p in PROVIDERS}
        try:
            speed = float(item.get("speed", 1.0))
        except Exception:
            return None, "Speed must be a number."
        if not (0.5 <= speed <= 2.0):
            return None, "%s: speed must be between 0.5 and 2.0." % (_clean_text(item.get("label"), 80) or rid)
        if rid == "fo_sana" and speed > 1.2:
            return None, "Sana (first officer): speed must not be above 1.2."
        speed = round(speed, 2)
        if not voices.get(provider):
            return None, "%s: no %s voice id for the selected provider." % (_clean_text(item.get("label"), 80) or rid, provider)
        rows_out.append({
            "id": rid,
            "label": _clean_text(item.get("label"), 80) or rid,
            "tts_provider": provider,
            "voices": voices,
            "speed": speed,
            "enabled": bool(item.get("enabled", True)),
        })
    stt_in = body.get("stt") if isinstance(body.get("stt"), dict) else {}
    provider = _clean_text(stt_in.get("provider"), 20).lower()
    if provider not in STT_PROVIDERS:
        return None, "Unknown STT provider."
    relay_url = _clean_text(stt_in.get("relay_url"), 200)
    if not (relay_url.startswith("https://") or relay_url.startswith("http://")):
        return None, "Relay URL must start with https://."
    try:
        monthly = int(stt_in.get("monthly_cap_minutes", 120))
        minute = int(stt_in.get("per_minute_cap_seconds", 60))
    except Exception:
        return None, "Caps must be whole numbers."
    if not (1 <= monthly <= 100000) or not (1 <= minute <= 3600):
        return None, "Caps are out of range."
    return {
        "rows": rows_out,
        "stt": {"provider": provider, "relay_url": relay_url, "monthly_cap_minutes": monthly, "per_minute_cap_seconds": minute},
    }, ""


def _public_view(cfg: dict[str, Any]) -> dict[str, Any]:
    return {
        "ok": True,
        "version": cfg.get("version", 0),
        "published_at": cfg.get("published_at"),
        "published_by": cfg.get("published_by"),
        "rows": cfg.get("rows", []),
        "stt": cfg.get("stt", {}),
    }


@router.get("")
async def admin_voice_get(_session: dict[str, Any] = Depends(verify_session)) -> dict[str, Any]:
    with _lock:
        store = _load()
    cfg = store["config"]
    history = [{"version": h.get("version"), "published_at": h.get("published_at"), "published_by": h.get("published_by")} for h in store.get("history", [])]
    return {"ok": True, "config": cfg, "history": history, "providers": list(PROVIDERS), "stt_providers": list(STT_PROVIDERS)}


@router.put("/publish")
async def admin_voice_publish(request: Request, session: dict[str, Any] = Depends(verify_session)) -> Any:
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"ok": False, "detail": "Body must be JSON."}, status_code=400)
    cleaned, err = _clean_config(body)
    if err:
        return JSONResponse({"ok": False, "detail": err, "error": "invalid_row"}, status_code=400)
    user = str(session.get("sub") or session.get("user") or "unknown")
    with _lock:
        store = _load()
        old = store["config"]
        new_cfg = dict(cleaned)
        new_cfg["version"] = int(old.get("version", 0)) + 1
        new_cfg["published_at"] = _now_iso()
        new_cfg["published_by"] = user
        hist = list(store.get("history", []))
        hist.insert(0, old)
        store["history"] = hist[:MAX_HISTORY]
        store["config"] = new_cfg
        _save(store)
    audit.write_audit("VOICE_CONFIG_PUBLISH", user, version=new_cfg["version"])
    return {"ok": True, "config": new_cfg}


@router.post("/rollback")
async def admin_voice_rollback(session: dict[str, Any] = Depends(verify_session)) -> Any:
    user = str(session.get("sub") or session.get("user") or "unknown")
    with _lock:
        store = _load()
        hist = list(store.get("history", []))
        if not hist:
            return JSONResponse({"ok": False, "detail": "No previous config to roll back to."}, status_code=409)
        prev = hist.pop(0)
        cur = store["config"]
        restored = dict(prev)
        restored["version"] = int(cur.get("version", 0)) + 1
        restored["published_at"] = _now_iso()
        restored["published_by"] = user
        restored["rolled_back_from"] = cur.get("version")
        store["history"] = hist
        store["config"] = restored
        _save(store)
    audit.write_audit("VOICE_CONFIG_ROLLBACK", user, version=restored["version"], restored_from=prev.get("version"))
    return {"ok": True, "config": restored}


@router.post("/preview")
async def admin_voice_preview(request: Request, session: dict[str, Any] = Depends(verify_session)) -> Any:
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"ok": False, "detail": "Body must be JSON."}, status_code=400)
    if not isinstance(body, dict):
        return JSONResponse({"ok": False, "detail": "Body must be JSON."}, status_code=400)
    provider = _clean_text(body.get("provider"), 20).lower()
    if provider not in PROVIDERS:
        return JSONResponse({"ok": False, "detail": "Unknown TTS provider."}, status_code=400)
    voice = _clean_text(body.get("voice"), 120)
    if not voice:
        return JSONResponse({"ok": False, "detail": "Set a voice id for this provider first."}, status_code=400)
    text = _clean_text(body.get("text"), 200) or "Cabin crew, doors for departure."
    try:
        speed = max(0.5, min(2.0, float(body.get("speed", 1.0))))
    except Exception:
        speed = 1.0
    rate = "%+d%%" % int(round((speed - 1.0) * 100))
    try:
        audio = app_voice._synthesize(provider, voice, text, rate=rate if provider == "azure" else None, speed="%.2f" % speed if provider == "elevenlabs" else None)
    except Exception as exc:
        audit.write_audit("VOICE_PREVIEW", str(session.get("sub") or "unknown"), provider=provider, ok=False)
        return JSONResponse({"ok": False, "detail": "Preview failed: %s" % type(exc).__name__}, status_code=502)
    audit.write_audit("VOICE_PREVIEW", str(session.get("sub") or "unknown"), provider=provider, ok=True)
    media = "audio/wav" if audio[:4] == b"RIFF" else "audio/mpeg"
    return Response(content=audio, media_type=media, headers={"Cache-Control": "no-store"})


@public_router.get("/config")
async def voice_config(since: Optional[int] = None) -> Any:
    with _lock:
        store = _load()
    cfg = store["config"]
    view = _public_view(cfg)
    if since is not None and int(since) == int(cfg.get("version", 0)):
        return JSONResponse({"ok": True, "unchanged": True, "version": cfg.get("version", 0)}, headers={"Cache-Control": "no-store"})
    return JSONResponse(view, headers={"Cache-Control": "no-store"})
