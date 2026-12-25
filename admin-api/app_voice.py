"""OPS ROOM cloud neural voice API (round 0.49.0).

Serves neural text-to-speech audio for two Pro features:
  * the first officer voice (flag ``pro.first_officer``)
  * cabin crew voice packs (flag ``pro.voice.cloud``)

The provider API key stays on this host (environment only).  The app sends a
short phrase and gets audio back; it never holds the key.

Auth: header ``X-Licence-Key``.  A key is accepted only while its row in the
``licences`` table is active, not expired, and its flags include
``pro.first_officer`` or ``pro.voice.cloud``.  ``/voices`` and voice synthesis
accept either flag; cabin crew pack synthesis (``pack``) needs
``pro.voice.cloud`` itself, so a ``pro.first_officer``-only licence cannot
synthesize packs.  A revoked key gets HTTP 403 and no audio.

Providers: two adapters behind one seam (``_post``), switched on by their
environment variables:
  * Azure AI Speech (first slot): ``AZURE_SPEECH_KEY`` + ``AZURE_SPEECH_REGION``
    (default ``westeurope``)
  * ElevenLabs (second slot): ``ELEVENLABS_API_KEY``
``VOICE_PROVIDER`` (``azure`` | ``elevenlabs``) picks the primary provider when
both are configured; the first configured provider is the primary.  With no
provider configured ``/voices`` answers 200 with empty lists and ``/tts``
answers 503 ``no_provider`` (the app then falls back to its local voice).

Cache: repeated phrases are synthesized once.  The cache lives in the licence
SQLite file (env LICENCE_DB_PATH), table ``voice_cache``; the text itself is
never stored there, only its SHA-256 key (sha256 of provider|voice|fmt|text),
the provider, the voice, the format, byte count, character count, the audio
BLOB, the creation time and a hit counter.  No text history is kept anywhere.

Rate limit: in-memory sliding window, 90 synthesis requests per licence per
minute (429 + Retry-After: 60).  Nothing is keyed on or logged with an IP.

Endpoints (mounted under /api/voice):
  GET  /voices   -> {ok, providers, primary, voices, packs}
  POST /tts      -> {text, voice? | pack?} -> audio/wav bytes
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import os
import sqlite3
import threading
import time
import urllib.error
import urllib.request
import wave
from collections import deque
from pathlib import Path
from typing import Any, Optional
from xml.sax.saxutils import escape as xml_escape

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

VOICE_FLAGS = ("pro.first_officer", "pro.voice.cloud")
MAX_TEXT = 600
MAX_BODY = 16 * 1024
FMT = "wav"
CACHE_DAYS = 30
PROVIDER_LABELS = {
    "azure": "Azure neural voices",
    "elevenlabs": "ElevenLabs voices",
}

AZURE_FORMAT = "riff-24khz-16bit-mono-pcm"
AZURE_USER_AGENT = "OPSROOM-Voice/1.0"
ELEVEN_MODEL = "eleven_multilingual_v2"
ELEVEN_SAMPLE_RATE = 24000

router = APIRouter(prefix="/api/voice", tags=["voice"])

_db_lock = threading.Lock()
_ready: set[str] = set()


# --------------------------------------------------------------------------- catalogue

def _v(provider: str, voice: str, name: str, accent: str, language: str, gender: str) -> dict:
    return {
        "provider": provider,
        "voice": voice,
        "name": name,
        "accent": accent,
        "language": language,
        "gender": gender,
        "label": "%s — %s (%s)" % (name, accent, gender.lower()),
    }


AZURE_VOICES = [
    _v("azure", "en-US-AvaNeural", "Ava", "American English", "en-US", "Female"),
    _v("azure", "en-US-AndrewNeural", "Andrew", "American English", "en-US", "Male"),
    _v("azure", "en-GB-SoniaNeural", "Sonia", "British English", "en-GB", "Female"),
    _v("azure", "en-GB-RyanNeural", "Ryan", "British English", "en-GB", "Male"),
    _v("azure", "en-AU-NatashaNeural", "Natasha", "Australian English", "en-AU", "Female"),
    _v("azure", "en-AU-WilliamNeural", "William", "Australian English", "en-AU", "Male"),
    _v("azure", "en-CA-ClaraNeural", "Clara", "Canadian English", "en-CA", "Female"),
    _v("azure", "en-CA-LiamNeural", "Liam", "Canadian English", "en-CA", "Male"),
    _v("azure", "en-IN-NeerjaNeural", "Neerja", "Indian English", "en-IN", "Female"),
    _v("azure", "en-IE-EmilyNeural", "Emily", "Irish English", "en-IE", "Female"),
    _v("azure", "en-NZ-MollyNeural", "Molly", "New Zealand English", "en-NZ", "Female"),
    _v("azure", "en-ZA-LeahNeural", "Leah", "South African English", "en-ZA", "Female"),
    _v("azure", "de-DE-KatjaNeural", "Katja", "German", "de-DE", "Female"),
    _v("azure", "fr-FR-DeniseNeural", "Denise", "French", "fr-FR", "Female"),
    _v("azure", "es-ES-ElviraNeural", "Elvira", "Spanish", "es-ES", "Female"),
    _v("azure", "it-IT-ElsaNeural", "Elsa", "Italian", "it-IT", "Female"),
    _v("azure", "pt-BR-FranciscaNeural", "Francisca", "Brazilian Portuguese", "pt-BR", "Female"),
    _v("azure", "nl-NL-FennaNeural", "Fenna", "Dutch", "nl-NL", "Female"),
    _v("azure", "ja-JP-NanamiNeural", "Nanami", "Japanese", "ja-JP", "Female"),
    _v("azure", "zh-CN-XiaoxiaoNeural", "Xiaoxiao", "Mandarin Chinese", "zh-CN", "Female"),
]

ELEVEN_VOICES = [
    _v("elevenlabs", "Xb7hH8MSUJpSbSDYk0k2", "Alice", "British English", "en-GB", "Female"),
    _v("elevenlabs", "9BWtsMINqrJLrRacOk9x", "Aria", "American English", "en-US", "Female"),
    _v("elevenlabs", "pqHfZKP75CvOlQylNhV4", "Bill", "American English", "en-US", "Male"),
    _v("elevenlabs", "nPczCjzI2devNBz1zQrb", "Brian", "American English", "en-US", "Male"),
    _v("elevenlabs", "N2lVS1w4EtoT3dr4eOWO", "Callum", "Transatlantic English", "en-GB", "Male"),
]

VOICES = AZURE_VOICES + ELEVEN_VOICES

# Cabin crew voice packs: one announcement line served by a different accent or
# airline style.  Each pack names its voice per provider; the pack is offered
# only while at least one of its providers is configured.
PACKS = [
    {
        "id": "skyline_uk",
        "label": "Skyline — British cabin crew",
        "accent": "British English",
        "language": "en-GB",
        "style": "Warm and formal",
        "voices": {"azure": "en-GB-SoniaNeural", "elevenlabs": "Xb7hH8MSUJpSbSDYk0k2"},
    },
    {
        "id": "skyline_us",
        "label": "Skyline — American cabin crew",
        "accent": "American English",
        "language": "en-US",
        "style": "Friendly and bright",
        "voices": {"azure": "en-US-AvaNeural", "elevenlabs": "9BWtsMINqrJLrRacOk9x"},
    },
    {
        "id": "skyline_us_m",
        "label": "Skyline — American purser",
        "accent": "American English",
        "language": "en-US",
        "style": "Calm male purser",
        "voices": {"azure": "en-US-AndrewNeural", "elevenlabs": "nPczCjzI2devNBz1zQrb"},
    },
    {
        "id": "skyline_atl",
        "label": "Skyline — Transatlantic purser",
        "accent": "Transatlantic English",
        "language": "en-GB",
        "style": "Transatlantic male",
        "voices": {"azure": "en-GB-RyanNeural", "elevenlabs": "N2lVS1w4EtoT3dr4eOWO"},
    },
]


def _voice_index() -> dict[str, dict]:
    return {"%s:%s" % (v["provider"], v["voice"]): v for v in VOICES}


def _pack_index() -> dict[str, dict]:
    return {p["id"]: p for p in PACKS}


# --------------------------------------------------------------------------- helpers

def _db_path() -> Path:
    return Path(os.environ.get("LICENCE_DB_PATH", "/opt/opsroom-licences/licences.sqlite3"))


def _now() -> int:
    return int(time.time())


def _connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=15000")
    try:
        conn.execute("PRAGMA journal_mode=WAL")
    except sqlite3.Error:
        pass
    return conn


def _ensure_db() -> Path:
    path = _db_path()
    key = str(path) + "|" + str(int(path.stat().st_mtime)) if path.exists() else str(path)
    if key in _ready:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=15)
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS voice_cache (
                cache_key  TEXT PRIMARY KEY,
                provider   TEXT NOT NULL,
                voice      TEXT NOT NULL,
                fmt        TEXT NOT NULL,
                bytes      INTEGER NOT NULL,
                chars      INTEGER NOT NULL,
                audio      BLOB NOT NULL,
                created_at INTEGER NOT NULL,
                hits       INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.commit()
    finally:
        conn.close()
    _ready.add(key)
    return path


class _Limiter:
    """In-memory sliding-window limiter (nothing is written to disk)."""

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
            if len(self._hits) > 20000:
                for old in [k for k, v in list(self._hits.items()) if not v]:
                    self._hits.pop(old, None)
            return True


_licence_limiter = _Limiter(90)   # synthesis requests per licence per minute


def _fail(status: int, detail: str, headers: Optional[dict[str, str]] = None) -> JSONResponse:
    return JSONResponse(status_code=status, content={"ok": False, "detail": detail}, headers=headers)


def _flags_of(raw: Any) -> list[str]:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:  # noqa: BLE001
            raw = [part.strip() for part in raw.split(",")]
    if not isinstance(raw, list):
        return []
    return [str(item) for item in raw]


def _licence_for(request: Request) -> tuple[Optional[sqlite3.Row], Optional[JSONResponse]]:
    """Return the licence row for X-Licence-Key, or the 403 to send back."""
    key = (request.headers.get("x-licence-key") or "").strip().upper()
    if not key:
        return None, _fail(403, "invalid_key")
    path = _ensure_db()
    conn = _connect(path)
    try:
        row = conn.execute(
            "SELECT licence_id, plan, flags, status, expires_at FROM licences WHERE UPPER(licence_key)=?",
            (key,),
        ).fetchone()
    except sqlite3.Error:
        return None, _fail(503, "unavailable")
    finally:
        conn.close()
    if row is None:
        return None, _fail(403, "invalid_key")
    if str(row["status"] or "").lower() != "active":
        return None, _fail(403, "revoked")
    if int(row["expires_at"] or 0) <= _now():
        return None, _fail(403, "expired")
    flags = _flags_of(row["flags"])
    if not any(flag in flags for flag in VOICE_FLAGS):
        return None, _fail(403, "flag_off")
    return row, None


async def _json_body(request: Request) -> Optional[dict]:
    try:
        raw = await request.body()
        if len(raw) > MAX_BODY:
            return None
        data = json.loads(raw.decode("utf-8") or "{}")
        return data if isinstance(data, dict) else None
    except Exception:  # noqa: BLE001
        return None


def _clean_text(raw: Any) -> Optional[str]:
    """1..600 characters after dropping control characters and collapsing whitespace."""
    if not isinstance(raw, str) or len(raw) > 8192:
        return None
    text = " ".join("".join(ch if (ord(ch) >= 32 and ord(ch) != 127) else " " for ch in raw).split())
    if not text or len(text) > MAX_TEXT:
        return None
    return text


# --------------------------------------------------------------------------- providers

def _configured(provider: str) -> bool:
    if provider == "azure":
        return bool((os.environ.get("AZURE_SPEECH_KEY") or "").strip())
    if provider == "elevenlabs":
        return bool((os.environ.get("ELEVENLABS_API_KEY") or "").strip())
    return False


def _providers() -> list[str]:
    """Configured provider ids, primary first (VOICE_PROVIDER picks the primary)."""
    order = ["azure", "elevenlabs"]
    pref = (os.environ.get("VOICE_PROVIDER") or "").strip().lower()
    if pref in order:
        order.remove(pref)
        order.insert(0, pref)
    return [p for p in order if _configured(p)]


def _voices_view(providers: list[str]) -> tuple[list[dict], list[dict], Optional[str]]:
    primary = providers[0] if providers else None
    voices = []
    for item in VOICES:
        if item["provider"] not in providers:
            continue
        voices.append({
            "id": "%s:%s" % (item["provider"], item["voice"]),
            "provider": item["provider"],
            "voice": item["voice"],
            "name": item["name"],
            "accent": item["accent"],
            "language": item["language"],
            "gender": item["gender"],
            "label": item["label"],
        })
    packs = []
    for pack in PACKS:
        wired = {
            provider: "%s:%s" % (provider, pack["voices"][provider])
            for provider in providers
            if provider in pack["voices"]
        }
        if not wired:
            continue
        packs.append({
            "id": pack["id"],
            "label": pack["label"],
            "accent": pack["accent"],
            "language": pack["language"],
            "style": pack["style"],
            "voice_id": wired[primary],
            "provider": primary,
            "voices": wired,
        })
    return voices, packs, primary


def _post(url: str, headers: dict[str, str], body: bytes, timeout: float = 15.0) -> tuple[int, dict, bytes]:
    """Single HTTP seam for both provider adapters (tests replace it)."""
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return int(resp.status), dict(resp.headers.items()), resp.read()
    except urllib.error.HTTPError as exc:
        try:
            payload = exc.read()
        except Exception:  # noqa: BLE001
            payload = b""
        return int(exc.code), dict(exc.headers.items()) if exc.headers else {}, payload


class ProviderError(Exception):
    """Provider call failed; the message is short and never carries the text or key."""


def _azure_synthesize(text: str, voice: str) -> bytes:
    key = (os.environ.get("AZURE_SPEECH_KEY") or "").strip()
    region = (os.environ.get("AZURE_SPEECH_REGION") or "westeurope").strip() or "westeurope"
    entry = _voice_index().get("azure:" + voice)
    if entry is None:
        raise ProviderError("unknown_voice")
    ssml = "<speak version='1.0' xml:lang='%s'><voice name='%s'>%s</voice></speak>" % (
        entry["language"], voice, xml_escape(text),
    )
    url = "https://%s.tts.speech.microsoft.com/cognitiveservices/v1" % region
    headers = {
        "Ocp-Apim-Subscription-Key": key,
        "Content-Type": "application/ssml+xml",
        "X-Microsoft-OutputFormat": AZURE_FORMAT,
        "User-Agent": AZURE_USER_AGENT,
    }
    try:
        status, _headers, data = _post(url, headers, ssml.encode("utf-8"))
    except Exception:  # noqa: BLE001
        raise ProviderError("azure_unreachable")
    if status != 200 or not data:
        raise ProviderError("azure_status_%d" % status)
    return data


def _eleven_synthesize(text: str, voice: str) -> bytes:
    key = (os.environ.get("ELEVENLABS_API_KEY") or "").strip()
    url = "https://api.elevenlabs.io/v1/text-to-speech/%s?output_format=pcm_24000" % voice
    headers = {
        "xi-api-key": key,
        "Content-Type": "application/json",
        "User-Agent": AZURE_USER_AGENT,
    }
    body = json.dumps({
        "text": text,
        "model_id": ELEVEN_MODEL,
        "voice_settings": {"stability": 0.5, "similarity_boost": 0.75, "style": 0.0, "use_speaker_boost": True},
    }).encode("utf-8")
    try:
        status, _headers, data = _post(url, headers, body)
    except Exception:  # noqa: BLE001
        raise ProviderError("elevenlabs_unreachable")
    if status != 200 or not data:
        raise ProviderError("elevenlabs_status_%d" % status)
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return data
    # pcm_24000: raw signed 16-bit little-endian mono at 24 kHz -> WAV for the app.
    if len(data) % 2:
        data = data[:-1]
    if not data:
        raise ProviderError("elevenlabs_empty_audio")
    buf = io.BytesIO()
    writer = wave.open(buf, "wb")
    try:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(ELEVEN_SAMPLE_RATE)
        writer.writeframes(data)
    finally:
        writer.close()
    return buf.getvalue()


def _synthesize(provider: str, voice: str, text: str) -> bytes:
    if provider == "azure":
        return _azure_synthesize(text, voice)
    if provider == "elevenlabs":
        return _eleven_synthesize(text, voice)
    raise ProviderError("unknown_provider")


def _is_wav(data: bytes) -> bool:
    return len(data) >= 44 and data[:4] == b"RIFF" and data[8:12] == b"WAVE"


def _cache_key(provider: str, voice: str, text: str) -> str:
    return hashlib.sha256(("%s|%s|%s|%s" % (provider, voice, FMT, text)).encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------- endpoints

@router.get("/voices")
async def voice_list(request: Request):
    lic, err = _licence_for(request)
    if err is not None:
        return err
    assert lic is not None
    providers = _providers()
    voices, packs, primary = _voices_view(providers)
    return JSONResponse(
        content={
            "ok": True,
            "providers": [{"id": p, "label": PROVIDER_LABELS[p]} for p in providers],
            "primary": primary,
            "voices": voices,
            "packs": packs,
        },
        headers={"Cache-Control": "no-store"},
    )


@router.post("/tts")
async def voice_tts(request: Request):
    lic, err = _licence_for(request)
    if err is not None:
        return err
    assert lic is not None
    if not _licence_limiter.allow("lic:" + str(lic["licence_id"])):
        return _fail(429, "rate_limited", {"Retry-After": "60"})
    body = await _json_body(request)
    if body is None:
        return _fail(400, "bad_request")
    text = _clean_text(body.get("text"))
    if text is None:
        return _fail(400, "bad_text")
    raw_voice = body.get("voice")
    raw_pack = body.get("pack")
    voice_id = raw_voice.strip() if isinstance(raw_voice, str) else ""
    pack_id = raw_pack.strip() if isinstance(raw_pack, str) else ""
    if bool(voice_id) == bool(pack_id):
        return _fail(400, "bad_request")
    if pack_id and "pro.voice.cloud" not in _flags_of(lic["flags"]):
        return _fail(403, "flag_off")

    providers = _providers()
    if pack_id:
        pack = _pack_index().get(pack_id)
        if pack is None:
            return _fail(400, "unknown_pack")
        if not providers:
            return _fail(503, "no_provider")
        provider = providers[0]
        voice = pack["voices"][provider]
    else:
        entry = _voice_index().get(voice_id)
        if entry is None:
            return _fail(400, "unknown_voice")
        provider = entry["provider"]
        voice = entry["voice"]
        if not providers or provider not in providers:
            return _fail(503, "no_provider")

    cache_key = _cache_key(provider, voice, text)
    path = _ensure_db()
    conn = _connect(path)
    try:
        row = conn.execute(
            "SELECT audio, bytes, provider, voice FROM voice_cache WHERE cache_key=?", (cache_key,)
        ).fetchone()
        if row is not None:
            conn.execute("UPDATE voice_cache SET hits=hits+1 WHERE cache_key=?", (cache_key,))
            conn.commit()
            return Response(
                content=bytes(row["audio"]),
                media_type="audio/wav",
                headers={
                    "X-Voice-Cache": "hit",
                    "X-Voice-Provider": str(row["provider"]),
                    "X-Voice-Voice": str(row["voice"]),
                    "X-Voice-Format": FMT,
                    "Cache-Control": "no-store",
                },
            )
    finally:
        conn.close()

    try:
        # Provider HTTP has a 15 s timeout; run it off the event loop so one cache miss
        # never stalls the rest of the admin API (licence check, sync, live pages).
        audio = await asyncio.to_thread(_synthesize, provider, voice, text)
    except ProviderError:
        return _fail(502, "provider_error")
    if not _is_wav(audio):
        return _fail(502, "provider_error")

    with _db_lock:
        conn = _connect(path)
        try:
            conn.execute(
                "INSERT OR REPLACE INTO voice_cache(cache_key, provider, voice, fmt, bytes, chars, audio, created_at, hits) "
                "VALUES (?,?,?,?,?,?,?,?,0)",
                (cache_key, provider, voice, FMT, len(audio), len(text), sqlite3.Binary(audio), _now()),
            )
            conn.execute("DELETE FROM voice_cache WHERE created_at < ?", (_now() - CACHE_DAYS * 86400,))
            conn.commit()
        except sqlite3.Error:
            conn.rollback()
            return _fail(503, "unavailable")
        finally:
            conn.close()

    return Response(
        content=audio,
        media_type="audio/wav",
        headers={
            "X-Voice-Cache": "miss",
            "X-Voice-Provider": provider,
            "X-Voice-Voice": voice,
            "X-Voice-Format": FMT,
            "Cache-Control": "no-store",
        },
    )
