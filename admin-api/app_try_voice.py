"""Round 3: public "Try the first officer" demo voice endpoint.

``POST /api/voice/try`` speaks one short line in one of the four first officer
voices.  It is the only public voice route: no licence key, no account, no LLM.
The ElevenLabs key stays in this process (read through ``app_voice._voice_cfg``)
and never reaches the client.

Request JSON::

    {"persona": "iris" | "rex" | "sana" | "miles", "text": "..."}

Rules:
  * text is normalised with ``app_voice._normalise_text`` after control
    characters are replaced by spaces; 1..120 characters, else HTTP 400
    ``{"ok": false, "error": "bad_text", "limit": 120}``
  * unknown persona: HTTP 400 ``{"ok": false, "error": "bad_persona"}``
  * body over 4 KB: HTTP 413 ``{"ok": false, "error": "too_large"}``

Limits (all overridable from the process environment):
  * per visitor, keyed by a salted hash of the client address (never the raw
    address): 4 requests per 10 minutes and 20 requests per UTC day.  Cache
    hits count too.  Over the limit: HTTP 429 ``rate_limited``.
  * global daily cap: 4000 characters of new synthesis per UTC day
    (``TRY_VOICE_DAILY_CHARS``).  Cache hits are free.  Over the cap:
    HTTP 429 ``daily_cap``.

Every limit or provider failure carries ``"fallback": "/audio/crew/<persona>-intro.mp3"``
so the page can play a prebuilt clip.  A successful response is ``audio/wav``
(24 kHz mono 16-bit) with ``X-Voice-Cache: hit|miss``, ``X-Try-Remaining`` and
``X-Try-Daily-Chars-Remaining`` headers.

Cache: ``try_voice_cache`` in the licence SQLite file (same path as the voice
cache, ``LICENCE_DB_PATH``), keyed by ``sha256(persona | normalised_text)``,
bounded to the 500 newest entries.  The daily counter lives in
``try_voice_usage`` and is only charged when a provider call succeeds.

Nothing here logs or stores the raw client address or the request text.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

import app_voice as av
import clientip

router = APIRouter(prefix="/api/voice", tags=["voice-try"])

MAX_CHARS = 120
MAX_RAW_CHARS = 1024
MAX_BODY_BYTES = 4096
SPEED = "1.12"

# persona id -> (provider, ElevenLabs voice id)
PERSONAS: dict[str, tuple[str, str]] = {
    "iris": ("elevenlabs", "bz9ZKXGSEr9POXBEKWV6"),   # Gigi
    "rex": ("elevenlabs", "zc6OVIjixzOZm19Nn27u"),    # Frank
    "sana": ("elevenlabs", "ftDdhfYtmfGP0tFlBYA1"),   # Alisha
    "miles": ("elevenlabs", "JT6JlLsNCIFkPtexGwcM"),  # Grant
}

DAILY_CHARS_DEFAULT = 4000
VISITOR_WINDOW_MAX_DEFAULT = 4
VISITOR_WINDOW_SECONDS_DEFAULT = 600
VISITOR_DAY_MAX_DEFAULT = 20
CACHE_MAX_ENTRIES = 500
_NO_STORE = {"Cache-Control": "no-store"}

_lock = threading.Lock()
_tables_ready: set[str] = set()
_visitors: dict[str, dict[str, Any]] = {}


# --------------------------------------------------------------------------- helpers

def _env_int(name: str, default: int) -> int:
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return value if value > 0 else default


def _json(status: int, payload: dict, headers: Optional[dict[str, str]] = None) -> JSONResponse:
    merged = dict(_NO_STORE)
    if headers:
        merged.update(headers)
    return JSONResponse(status_code=status, content=payload, headers=merged)


def _fallback(persona: str) -> str:
    return "/audio/crew/%s-intro.mp3" % persona


def _reset_for_tests() -> None:
    """Test helper: clear the in-memory limiter and the table memo."""
    with _lock:
        _visitors.clear()
        _tables_ready.clear()


def _utc_day(now: Optional[float] = None) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(now if now is not None else time.time()))


def _seconds_to_utc_midnight(now: Optional[float] = None) -> int:
    stamp = now if now is not None else time.time()
    midnight = (int(stamp // 86400) + 1) * 86400
    return max(1, int(midnight - stamp))


def _cache_key(persona: str, text: str) -> str:
    return hashlib.sha256(("%s|%s" % (persona, text)).encode("utf-8")).hexdigest()


def _clean_text(raw: Any) -> Optional[str]:
    """NFC, control characters to spaces, straight quotes, collapsed spaces; 1..120 chars."""
    if not isinstance(raw, str) or len(raw) > MAX_RAW_CHARS:
        return None
    text = "".join(ch if (ord(ch) >= 32 and ord(ch) != 127) else " " for ch in raw)
    text = " ".join(av._normalise_text(text).split())
    if not text or len(text) > MAX_CHARS:
        return None
    return text


def _connect() -> sqlite3.Connection:
    path = av._db_path()
    if not path.parent.exists():
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
    return av._connect(path)


def _ensure_tables() -> None:
    path = str(av._db_path())
    with _lock:
        if path in _tables_ready:
            return
    conn = _connect()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS try_voice_cache (
                cache_key    TEXT PRIMARY KEY,
                persona      TEXT NOT NULL,
                provider     TEXT NOT NULL,
                voice        TEXT NOT NULL,
                audio        BLOB NOT NULL,
                bytes        INTEGER NOT NULL,
                chars        INTEGER NOT NULL,
                created_at   INTEGER NOT NULL,
                hits         INTEGER NOT NULL DEFAULT 0,
                last_used_at INTEGER
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS try_voice_usage (
                day        TEXT PRIMARY KEY,
                chars      INTEGER NOT NULL,
                requests   INTEGER NOT NULL,
                updated_at INTEGER NOT NULL
            )
            """
        )
        conn.commit()
    finally:
        conn.close()
    with _lock:
        _tables_ready.add(path)


def _cache_get(key: str) -> Optional[sqlite3.Row]:
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT audio, provider, voice FROM try_voice_cache WHERE cache_key=?", (key,)
        ).fetchone()
        if row is not None:
            conn.execute(
                "UPDATE try_voice_cache SET hits=hits+1, last_used_at=? WHERE cache_key=?",
                (int(time.time()), key),
            )
            conn.commit()
        return row
    finally:
        conn.close()


def _cache_put(key: str, persona: str, provider: str, voice: str, audio: bytes, chars: int) -> None:
    now = int(time.time())
    conn = _connect()
    try:
        conn.execute(
            "INSERT OR REPLACE INTO try_voice_cache"
            "(cache_key, persona, provider, voice, audio, bytes, chars, created_at, hits, last_used_at) "
            "VALUES(?,?,?,?,?,?,?,?,0,?)",
            (key, persona, provider, voice, sqlite3.Binary(audio), len(audio), chars, now, now),
        )
        total = conn.execute("SELECT COUNT(*) FROM try_voice_cache").fetchone()[0]
        extra = int(total) - CACHE_MAX_ENTRIES
        if extra > 0:
            conn.execute(
                "DELETE FROM try_voice_cache WHERE cache_key IN "
                "(SELECT cache_key FROM try_voice_cache ORDER BY created_at ASC, rowid ASC LIMIT ?)",
                (extra,),
            )
        conn.commit()
    finally:
        conn.close()


def _used_chars(day: str) -> int:
    conn = _connect()
    try:
        row = conn.execute("SELECT chars FROM try_voice_usage WHERE day=?", (day,)).fetchone()
        return int(row["chars"]) if row is not None else 0
    finally:
        conn.close()


def _add_usage(day: str, chars: int) -> None:
    conn = _connect()
    try:
        conn.execute(
            "INSERT INTO try_voice_usage(day, chars, requests, updated_at) VALUES(?,?,1,?) "
            "ON CONFLICT(day) DO UPDATE SET chars = chars + excluded.chars, "
            "requests = requests + 1, updated_at = excluded.updated_at",
            (day, int(chars), int(time.time())),
        )
        conn.commit()
    finally:
        conn.close()


def _visitor_take(visitor: str, now: float, window_max: int, window_seconds: int, day_max: int) -> tuple[bool, int, int]:
    """Record one request for this visitor hash.  Returns (allowed, retry_after, remaining)."""
    day = _utc_day(now)
    with _lock:
        rec = _visitors.get(visitor)
        if rec is None:
            rec = {"window": deque(), "day": day, "day_count": 0}
            _visitors[visitor] = rec
        if rec["day"] != day:
            rec["day"] = day
            rec["day_count"] = 0
        window: deque = rec["window"]
        cut = now - window_seconds
        while window and window[0] <= cut:
            window.popleft()
        if len(window) >= window_max:
            retry = int(window[0] + window_seconds - now) + 1
            return False, max(1, retry), 0
        if rec["day_count"] >= day_max:
            return False, _seconds_to_utc_midnight(now), 0
        window.append(now)
        rec["day_count"] += 1
        # keep the in-memory table small: drop stale visitors now and then
        if len(_visitors) > 5000:
            stale = [k for k, v in _visitors.items() if not v["window"] and v["day"] != day]
            for k in stale[:1000]:
                _visitors.pop(k, None)
        return True, 0, window_max - len(window)


# --------------------------------------------------------------------------- route

@router.post("/try")
async def try_voice(request: Request) -> Response:
    raw = await request.body()
    if len(raw) > MAX_BODY_BYTES:
        return _json(413, {"ok": False, "error": "too_large"})
    try:
        body = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return _json(400, {"ok": False, "error": "bad_request"})
    if not isinstance(body, dict):
        return _json(400, {"ok": False, "error": "bad_request"})

    persona_raw = body.get("persona")
    persona = persona_raw.strip().lower() if isinstance(persona_raw, str) else ""
    if persona not in PERSONAS:
        return _json(400, {"ok": False, "error": "bad_persona"})
    text = _clean_text(body.get("text"))
    if text is None:
        return _json(400, {"ok": False, "error": "bad_text", "limit": MAX_CHARS})

    now = time.time()
    try:
        _ensure_tables()
    except sqlite3.Error:
        return _json(503, {"ok": False, "error": "unavailable", "fallback": _fallback(persona)})

    visitor = clientip.ip_ref(clientip.client_ip(request))
    allowed, retry_after, remaining = _visitor_take(
        visitor, now,
        _env_int("TRY_VOICE_VISITOR_WINDOW_MAX", VISITOR_WINDOW_MAX_DEFAULT),
        _env_int("TRY_VOICE_VISITOR_WINDOW_SECONDS", VISITOR_WINDOW_SECONDS_DEFAULT),
        _env_int("TRY_VOICE_VISITOR_DAY_MAX", VISITOR_DAY_MAX_DEFAULT),
    )
    if not allowed:
        return _json(
            429,
            {"ok": False, "error": "rate_limited", "fallback": _fallback(persona), "retry_after": retry_after},
            {"Retry-After": str(retry_after)},
        )

    provider, voice_id = PERSONAS[persona]
    key = _cache_key(persona, text)
    day = _utc_day(now)
    cap = _env_int("TRY_VOICE_DAILY_CHARS", DAILY_CHARS_DEFAULT)
    try:
        row = _cache_get(key)
        used = _used_chars(day)
    except sqlite3.Error:
        return _json(503, {"ok": False, "error": "unavailable", "fallback": _fallback(persona)})

    if row is not None:
        audio = bytes(row["audio"])
        return Response(
            content=audio,
            media_type="audio/wav",
            headers={
                "X-Voice-Cache": "hit",
                "X-Voice-Provider": str(row["provider"]),
                "X-Voice-Voice": str(row["voice"]),
                "X-Try-Remaining": str(remaining),
                "X-Try-Daily-Chars-Remaining": str(max(0, cap - used)),
                "Cache-Control": "no-store",
            },
        )

    if used + len(text) > cap:
        retry = _seconds_to_utc_midnight(now)
        return _json(
            429,
            {"ok": False, "error": "daily_cap", "fallback": _fallback(persona), "retry_after": retry},
            {"Retry-After": str(retry)},
        )

    cfg = av._voice_cfg()
    if not (cfg.get("ELEVENLABS_API_KEY") or "").strip():
        return _json(503, {"ok": False, "error": "unavailable", "fallback": _fallback(persona)})
    model = av._eleven_models(cfg)["routine"]
    try:
        audio = av._eleven_synthesize(text, voice_id, model=model, speed=SPEED)
    except Exception:  # noqa: BLE001 - ProviderError or any transport failure
        return _json(503, {"ok": False, "error": "unavailable", "fallback": _fallback(persona)})
    if not isinstance(audio, (bytes, bytearray)) or len(audio) < 44 or bytes(audio[:4]) != b"RIFF":
        return _json(503, {"ok": False, "error": "unavailable", "fallback": _fallback(persona)})
    audio = bytes(audio)

    try:
        _cache_put(key, persona, provider, voice_id, audio, len(text))
        _add_usage(day, len(text))
    except sqlite3.Error:
        # The audio is good; a storage hiccup must not cost the visitor the clip.
        pass

    return Response(
        content=audio,
        media_type="audio/wav",
        headers={
            "X-Voice-Cache": "miss",
            "X-Voice-Provider": provider,
            "X-Voice-Voice": voice_id,
            "X-Try-Remaining": str(remaining),
            "X-Try-Daily-Chars-Remaining": str(max(0, cap - (used + len(text)))),
            "Cache-Control": "no-store",
        },
    )
