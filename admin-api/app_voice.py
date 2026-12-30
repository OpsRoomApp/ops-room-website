"""OPS ROOM cloud neural voice API (round 0.52.0).

Serves neural text-to-speech audio for two Pro features:
  * the first officer voice (flag ``pro.first_officer``)
  * cabin crew voice packs (flag ``pro.voice.cloud``)

The provider API key stays on this host and never reaches the client, the app
logs or the evidence files.  Keys are read from the process environment,
falling back to the hot key file ``/opt/opsroom-releases/voice.env`` (path
overridable with ``VOICE_ENV_FILE``).  The key file is re-read at most every
20 seconds, so adding or removing ``AZURE_SPEECH_KEY`` (line 1) switches Azure
on or off within 60 s with no rebuild and no restart.  File format: one
``KEY=VALUE`` per line, ``#`` starts a comment.  Keys: ``AZURE_SPEECH_KEY``,
``AZURE_SPEECH_REGION`` (default ``westeurope``), ``ELEVENLABS_API_KEY``,
``VOICE_PROVIDER`` (``azure`` | ``elevenlabs``), optional test hooks
``AZURE_SPEECH_ENDPOINT``, ``VOICE_CACHE_MAX_ENTRIES``, ``VOICE_CACHE_MAX_BYTES``
and ``VOICE_FAIR_USE_DAILY_CHARS``.  A process environment value that is set
wins over the key file.

Auth: header ``X-Licence-Key``.  A key is accepted only while its row in the
``licences`` table is active, not expired, and its flags include
``pro.first_officer`` or ``pro.voice.cloud``.  ``/voices`` and voice synthesis
accept either flag; cabin crew pack synthesis (``pack``) needs
``pro.voice.cloud`` itself, so a ``pro.first_officer``-only licence cannot
synthesize packs.  A revoked key gets HTTP 403 and no audio.

Providers: three adapters behind one seam (``_post`` for cloud):
  * Azure AI Speech (first slot): ``AZURE_SPEECH_KEY`` + ``AZURE_SPEECH_REGION``
    (default ``westeurope``)
  * ElevenLabs (second slot): ``ELEVENLABS_API_KEY`` (header ``xi-api-key`` only)
  * local (third slot): server-side espeak-ng, no key and no cloud call
``VOICE_PROVIDER`` (``azure`` | ``elevenlabs``) picks the primary provider when
both are configured; the first configured provider is the primary.  With no
cloud provider configured ``/voices`` answers 200 with empty cloud lists and
``/tts`` for a cloud voice answers 503 ``no_provider``.  Per-request provider
switch on /tts and /prewarm: optional ``provider`` field ``elevenlabs`` |
``azure`` | ``local`` (or ``auto``); for cloud providers ``voice`` may be a bare
voice id or the old ``<provider>:<voice>`` form.  ``provider=local`` (or a
``local:...`` voice) uses espeak-ng on the server, is free and is never charged
to the per-licence cloud fair-use counter.  ElevenLabs model tiers: ``model``
field ``routine``/``flash`` (default, ``eleven_flash_v2_5``) for routine lines
and ``hero``/``premium`` (``eleven_multilingual_v2``) for hero lines; both can
be overridden with ``ELEVENLABS_MODEL_ROUTINE`` / ``ELEVENLABS_MODEL_HERO`` in
the env or hot key file.  Azure and old clients need no ``model`` field and
keep the exact previous SSML and cache key.

Naturalness, not theatre: plain neural voices by default.  The default Azure
SSML is unchanged from round 0.52.0: sentence pauses (``<break time="250ms"/>``
between sentences) and the small rate tune (``<prosody rate="-4%">``); no
``mstts:express-as`` and no pitch change.  Round 0.55.0 voice pass adds three
optional Azure-only request fields on ``/tts``, all off by default:

  * ``rate``: "-20%" .. "+100%" (whole percent), e.g. "-4%", "0%", "+5%"; round 3
    raised the top from +20% to +100%. Azure SSML rate scales weakly, so matching the
    ElevenLabs pace needs +35% on some voices and up to +100% on others
  * ``pitch``: "-20Hz" .. "+20Hz" (whole Hz), e.g. "-2Hz", "+2Hz"
  * ``style``: "neutral" (default) or one of the voice's styles in
    ``AZURE_STYLES`` (from the Azure voices list), e.g. "chat" on
    ``en-GB-RyanNeural``; rendered as ``<mstts:express-as style='...'>``

A request that sends style/rate/pitch with a pack or an ElevenLabs voice gets
400 bad_request; an unsupported style gets 400 unsupported_style; a malformed
or out-of-range rate/pitch gets 400 bad_rate / bad_pitch.  The ElevenLabs
request keeps ``style`` at 0.0.

``/voices`` stays at the 20 voices of 0.52.0.  The additional voices are in
``AZURE_UNLISTED_VOICES``: ``/tts`` accepts them when named exactly, but
``/voices`` does not list them until the owner promotes one.  Round 0.55.0 added
the four standard voice-pass candidates (Thomas, Oliver, Ollie multilingual,
Andrew multilingual) and the two HD ones (DragonHDLatestNeural), which answered
200 on Free F0 but HD is billed higher than standard neural.  Round 0.56.0 adds
the nine standard/multilingual role voice map voices (Brian multilingual,
William multilingual, Connor, Mitchell, Wayne, Florian multilingual, Vivienne
multilingual, Tristan multilingual, Giuseppe multilingual): all tested on Free
F0 on 2026-12-26 and read English cleanly.  The catalogue and style data were
checked against the live voices/list of the germanywestcentral region (Free F0)
on 2026-12-26.

Cache: repeated phrases are synthesized once for all users.  The cache lives
in the licence SQLite file (env LICENCE_DB_PATH, persistent volume on OCI),
table ``voice_cache`` and survives restarts and deploys.  Azure keeps the
round 0.52.0 key ``sha256(provider|voice|style|rate|pitch|fmt|normalised_text)``
so the existing Azure cache stays usable.  ElevenLabs and local use
``sha256(provider|voice|model|style|rate|pitch|fmt|normalised_text)`` so Flash
and premium audio for the same phrase never collide.  Style ``neutral``, rate
``-4%``, pitch ``+0Hz`` are the defaults; text is normalised (NFC, straight
quotes and dashes, collapsed whitespace) and never stored there.  Rows carry
``created_at``, ``last_used_at``, ``size_bytes``, ``hits`` and ``pinned``.
Round 0.55.0 addendum 3 raised the limits so the whole sound bank fits:
VOICE_CACHE_MAX_ENTRIES default 50000 and VOICE_CACHE_MAX_BYTES default 4 GiB
(env or hot key file override).  Each insert prunes unpinned rows older than
30 days and then evicts the least recently used rows (unpinned first) until
the cache is within both limits.  The cache survives restarts.

Prewarm: POST /prewarm (header X-Admin-Token = ADMIN_API_TOKEN, same gate as
/stats) is the internal prewarm path.  It needs no licence, is not counted
against any per-licence rate limit or fair-use cap, and stores the phrase in
the same cache with the same key as /tts, so a later /tts lookup is a cache
hit.  Real provider calls are paced by VOICE_PREWARM_MIN_INTERVAL_MS (default
3200 ms, about 18.75 requests per minute, below the Free F0 limit of 20
transactions per 60 s) and retried with backoff on 429/5xx
(VOICE_PREWARM_RETRIES default 2, VOICE_PREWARM_RETRY_BASE_MS default 10000).
Rows are pinned by default (``pin`` false opts out) so the 30-day prune and
LRU eviction keep the prewarmed bank; pinned rows are evicted only after all
unpinned rows.  ``/stats`` reports pinned entries and prewarm counters.
The gate is shared with /tts: a /tts cache miss is never delayed, but it books
the next gate slot so a concurrent prewarm waits after it.

Gates: per-licence rate limit (in-memory sliding window, 90 requests per
minute, 429 + Retry-After: 60) and per-licence cloud fair-use cap (synthesized
Azure + ElevenLabs characters per UTC day, VOICE_FAIR_USE_DAILY_CHARS, default
20000; cache hits and local lines are free; over the cap answers 429
``fair_use_cap``).  Per-licence usage, cap and remaining counts are shown in
the admin Server page via GET /admin/usage (admin session or X-Admin-Token).
/prewarm bypasses both by design (admin token only).  HTTPS only: the API is
bound to loopback behind the TLS reverse proxy and no route bypasses it.
Nothing is keyed on or logged with an IP.  No key or token is ever put in a
URL or a log line: provider keys travel in headers only (``xi-api-key``,
``Ocp-Apim-Subscription-Key``) and admin/test auth is header or session cookie
only.  POST /test generates a listening-test ZIP (default: Azure, ElevenLabs
Flash/Premium and local sample lines), stores misses in the cache and logs
only the character spend summary (no text, key or token).

Endpoints (mounted under /api/voice):
  GET  /voices      -> {ok, providers, primary, voices, packs, profile, options, local, elevenlabs_models}
  POST /tts         -> {text, provider?, voice? | pack?, model?, style?, rate?, pitch?} -> audio/wav bytes
  POST /prewarm     -> {text, provider?, voice? | pack?, model?, style?, rate?, pitch?, pin?} -> audio/wav bytes
                       (header X-Admin-Token = ADMIN_API_TOKEN; no licence)
  GET  /stats       -> counters and latency (header X-Admin-Token = ADMIN_API_TOKEN)
  GET  /admin/usage -> per-licence cloud character counter/cap, cache and test spend
                       (admin session cookie or X-Admin-Token)
  POST /test        -> listening-test ZIP of sample lines + character spend logging
                       (admin session cookie or X-Admin-Token; no licence)
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import io
import json
import logging
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import tempfile
import threading
import time
import unicodedata
import urllib.error
import urllib.request
import wave
import zipfile
from collections import deque
from pathlib import Path
from typing import Any, Optional
from xml.sax.saxutils import escape as xml_escape

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

import licence_guard
import usage_meter

VOICE_FLAGS = ("pro.first_officer", "pro.voice.cloud")
MAX_TEXT = 600
MAX_BODY = 16 * 1024
FMT = "wav"
CACHE_DAYS = 30
PROVIDER_LABELS = {
    "azure": "Azure neural voices",
    "elevenlabs": "ElevenLabs voices",
    "local": "Local voice",
}

# Per-request provider switch values (besides unset = old auto behaviour).
REQUEST_PROVIDERS = ("azure", "elevenlabs", "local")
# Model tiers for ElevenLabs: Flash for routine lines, multilingual v2 for hero lines.
MODEL_ALIASES = {
    "routine": "routine", "flash": "routine",
    "hero": "hero", "premium": "hero",
}
LOCAL_VOICES = {
    "en-gb": {"id": "local:en-gb", "voice": "en-gb", "name": "Local English (UK)", "language": "en-GB"},
    "en-us": {"id": "local:en-us", "voice": "en-us", "name": "Local English (US)", "language": "en-US"},
}
# Default listening-test set: routine lines go to ElevenLabs Flash, the hero line to the premium model.
TEST_SAMPLE_LINES = (
    ("routine", "Good evening, this is your first officer speaking."),
    ("routine", "Cabin crew, prepare for landing."),
    ("routine", "Line up runway two seven left, wind zero nine zero at five."),
    ("hero", "Ladies and gentlemen, we have begun our descent. Please return to your seats and fasten your seat belts."),
)

AZURE_FORMAT = "riff-24khz-16bit-mono-pcm"
AZURE_USER_AGENT = "OPSROOM-Voice/1.0"
ELEVEN_MODEL_ROUTINE = "eleven_flash_v2_5"
ELEVEN_MODEL_HERO = "eleven_multilingual_v2"
ELEVEN_SAMPLE_RATE = 24000
LOCAL_MODEL = "espeak-ng"
LOCAL_TTS_BIN_DEFAULT = "espeak-ng"
LOCAL_DEFAULT_VOICE = "en-gb"
LOCAL_SAMPLE_WPM = 158  # espeak-ng default 165 wpm with the -4% profile

# Voice profile shared by both providers.  Kept in the cache key so a future
# change to the tune can never serve stale audio.
PROFILE_STYLE = "neutral"
PROFILE_RATE = "-4%"
PROFILE_PITCH = "+0Hz"
SENTENCE_BREAK_MS = 250
VOICE_ENV_DEFAULT = "/opt/opsroom-releases/voice.env"
VOICE_ENV_TTL = 20.0
CACHE_MAX_ENTRIES_DEFAULT = 50000
CACHE_MAX_BYTES_DEFAULT = 4 * 1024 * 1024 * 1024
FAIR_USE_DAILY_DEFAULT = 20000
PREWARM_MIN_INTERVAL_MS_DEFAULT = 3200
PREWARM_RETRIES_DEFAULT = 2
PREWARM_RETRY_BASE_MS_DEFAULT = 10000
RATE_PERCENT_MIN = -20
RATE_PERCENT_MAX = 100
# Round 4: second Azure Speech key slot (owner's Azure for Students free tier F0).
# The paid production key (AZURE_SPEECH_KEY) stays the fallback in the same request.
AZURE_STUDENT_KEY_ENV = "AZURE_SPEECH_KEY_STUDENT"
AZURE_STUDENT_REGION_ENV = "AZURE_SPEECH_REGION_STUDENT"
AZURE_STUDENT_ENDPOINT_ENV = "AZURE_SPEECH_ENDPOINT_STUDENT"
AZURE_STUDENT_REGION_DEFAULT = "germanywestcentral"
AZURE_STUDENT_MONTHLY_CHARS_DEFAULT = 500000
# ElevenLabs voice_settings.speed range (1.0 is the provider default).
SPEED_MIN = 0.70
SPEED_MAX = 1.20
PITCH_HZ_MIN = -20
PITCH_HZ_MAX = 20
_RATE_RE = re.compile(r"^([+-]?)([0-9]{1,3})%$")  # round 3: three digits so +100% is accepted
_PITCH_RE = re.compile(r"^([+-]?)([0-9]{1,2})Hz$")
_ENV_KEYS = (
    "AZURE_SPEECH_KEY", "AZURE_SPEECH_REGION", "ELEVENLABS_API_KEY", "VOICE_PROVIDER",
    "AZURE_SPEECH_ENDPOINT", "VOICE_CACHE_MAX_ENTRIES", "VOICE_CACHE_MAX_BYTES",
    "VOICE_FAIR_USE_DAILY_CHARS", "VOICE_PREWARM_MIN_INTERVAL_MS", "VOICE_PREWARM_RETRIES",
    "VOICE_PREWARM_RETRY_BASE_MS", "ELEVENLABS_MODEL_ROUTINE", "ELEVENLABS_MODEL_HERO",
    "LOCAL_TTS_BIN", AZURE_STUDENT_KEY_ENV, AZURE_STUDENT_REGION_ENV, AZURE_STUDENT_ENDPOINT_ENV,
    "AZURE_STUDENT_MONTHLY_CHARS",
)

router = APIRouter(prefix="/api/voice", tags=["voice"])
_log = logging.getLogger(__name__)
_log.setLevel(logging.INFO)
if not _log.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(levelname)s:     %(message)s"))
    _log.addHandler(_handler)
# Keep the once-per-test spend line on the admin-api container log (no keys or text).
_log.propagate = False

_db_lock = threading.Lock()
_ready: set[str] = set()


# --------------------------------------------------------------------------- catalogue

def _v(provider: str, voice: str, name: str, accent: str, language: str, gender: str, hidden: bool = False) -> dict:
    return {
        "provider": provider,
        "voice": voice,
        "name": name,
        "accent": accent,
        "language": language,
        "gender": gender,
        "label": "%s — %s (%s)" % (name, accent, gender.lower()),
        "hidden": hidden,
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
    # First officer voice backups (2026-12-29): promoted from the hidden candidate list so
    # /voices lists them and the relay serves them as the chosen Azure backups.
    _v("azure", "en-GB-OllieMultilingualNeural", "Ollie (multilingual)", "British English", "en-GB", "Male"),
    _v("azure", "en-US-AndrewMultilingualNeural", "Andrew (multilingual)", "American English", "en-US", "Male"),
    _v("azure", "en-US-BrianMultilingualNeural", "Brian (multilingual)", "American English", "en-US", "Male"),
]

# Round 0.55.0 voice pass: candidate voices that /tts accepts when named
# exactly (e.g. "azure:en-GB-ThomasNeural", "azure:en-GB-Ollie:DragonHDLatestNeural")
# but /voices does not list.  The standard candidates are the alternatives of the
# owner's listening set; the two HD voices (DragonHDLatestNeural) answered 200 on
# Free F0 in the probes, but HD is billed higher than standard neural.  Promote an
# entry into AZURE_VOICES once the owner chooses a voice.
AZURE_UNLISTED_VOICES = [
    _v("azure", "en-GB-ThomasNeural", "Thomas", "British English", "en-GB", "Male", hidden=True),
    _v("azure", "en-GB-OliverNeural", "Oliver", "British English", "en-GB", "Male", hidden=True),
    _v("azure", "en-GB-Ryan:DragonHDLatestNeural", "Ryan HD", "British English", "en-GB", "Male", hidden=True),
    _v("azure", "en-GB-Ollie:DragonHDLatestNeural", "Ollie HD", "British English", "en-GB", "Male", hidden=True),
    # Round 0.56.0 role voice map voices (data/voice_map.json): all standard/multilingual,
    # all answered 200 on Free F0 and read English cleanly in the 2026-12-26 live test.
    _v("azure", "en-AU-WilliamMultilingualNeural", "William (multilingual)", "Australian English", "en-AU", "Male", hidden=True),
    _v("azure", "en-IE-ConnorNeural", "Connor", "Irish English", "en-IE", "Male", hidden=True),
    _v("azure", "en-NZ-MitchellNeural", "Mitchell", "New Zealand English", "en-NZ", "Male", hidden=True),
    _v("azure", "en-SG-WayneNeural", "Wayne", "Singapore English", "en-SG", "Male", hidden=True),
    _v("azure", "de-DE-FlorianMultilingualNeural", "Florian (multilingual)", "German", "de-DE", "Male", hidden=True),
    _v("azure", "fr-FR-VivienneMultilingualNeural", "Vivienne (multilingual)", "French", "fr-FR", "Female", hidden=True),
    _v("azure", "es-ES-TristanMultilingualNeural", "Tristan (multilingual)", "Spanish", "es-ES", "Male", hidden=True),
    _v("azure", "it-IT-GiuseppeMultilingualNeural", "Giuseppe (multilingual)", "Italian", "it-IT", "Male", hidden=True),
    # Round 0.98.0 first officer nationality voices: accepted by /tts when named exactly.
    _v("azure", "es-ES-XimenaMultilingualNeural", "Ximena (multilingual)", "Spanish English (Spain)", "es-ES", "Female", hidden=True),
    _v("azure", "en-US-LewisMultilingualNeural", "Lewis (multilingual)", "American English", "en-US", "Male", hidden=True),
    # Round 3: Sana alternatives. Neerja and Neerja Indic were dropped by the owner.
    _v("azure", "en-IN-AnanyaNeural", "Ananya", "Indian English (light)", "en-IN", "Female", hidden=True),
    _v("azure", "en-GB-EthanNeural", "Ethan", "British English", "en-GB", "Male", hidden=True),
    # Round 0.98.0 role voice: Frankfurt ground crew (native German male).
    _v("azure", "de-DE-ConradNeural", "Conrad", "German", "de-DE", "Male", hidden=True),
]

# Styles each Azure voice supports, copied from the live voices/list (StyleList)
# for germanywestcentral on 2026-12-26.  Voices not in this map (the HD voices
# and the other unlisted voices, which list no styles) accept only "neutral".
AZURE_STYLES = {
    "en-US-AvaNeural": ("angry", "fearful", "sad"),
    "en-US-AndrewMultilingualNeural": ("empathetic", "relieved"),
    "en-GB-SoniaNeural": ("cheerful", "sad"),
    "en-GB-RyanNeural": ("cheerful", "chat"),
    "fr-FR-DeniseNeural": ("cheerful", "sad"),
    "pt-BR-FranciscaNeural": ("calm",),
    "ja-JP-NanamiNeural": ("chat", "customerservice", "cheerful"),
    "zh-CN-XiaoxiaoNeural": (
        "assistant", "chat", "customerservice", "newscast", "affectionate", "angry", "calm", "cheerful",
        "disgruntled", "fearful", "gentle", "lyrical", "sad", "serious", "poetry-reading", "friendly",
        "chat-casual", "whispering", "sorry", "excited",
    ),
}

ELEVEN_VOICES = [
    _v("elevenlabs", "Xb7hH8MSUJpSbSDYk0k2", "Alice", "British English", "en-GB", "Female"),
    _v("elevenlabs", "9BWtsMINqrJLrRacOk9x", "Aria", "American English", "en-US", "Female"),
    _v("elevenlabs", "pqHfZKP75CvOlQylNhV4", "Bill", "American English", "en-US", "Male"),
    _v("elevenlabs", "nPczCjzI2devNBz1zQrb", "Brian", "American English", "en-US", "Male"),
    _v("elevenlabs", "N2lVS1w4EtoT3dr4eOWO", "Callum", "Transatlantic English", "en-GB", "Male"),
    # Round 0.98.0 first officer voices from the shared library, picked by nationality.
    _v("elevenlabs", "bz9ZKXGSEr9POXBEKWV6", "Gigi", "Castilian Spanish English", "en-ES", "Female"),
    _v("elevenlabs", "zc6OVIjixzOZm19Nn27u", "Frank", "American English", "en-US", "Male"),
    _v("elevenlabs", "JT6JlLsNCIFkPtexGwcM", "Grant", "British English", "en-GB", "Male"),
    # Round 3: Sana light-accent alternative from the shared library (Shivani dropped by the owner).
    _v("elevenlabs", "ftDdhfYtmfGP0tFlBYA1", "Alisha", "Indian English (light)", "en-IN", "Female", hidden=True),
    # Round 0.98.0 role voices: Frankfurt ground crew (German male) and Madrid cabin crew (Spanish female).
    _v("elevenlabs", "rIJLAEbZtTuf9dMdQv5G", "Yannick", "German", "de-DE", "Male"),
    _v("elevenlabs", "tMIUJmi6IZdUQ0uSyjWu", "Monica", "Spanish (Spain)", "es-ES", "Female"),
]

VOICES = AZURE_VOICES + AZURE_UNLISTED_VOICES + ELEVEN_VOICES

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
                hits       INTEGER NOT NULL DEFAULT 0,
                pinned     INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        columns = {row[1] for row in conn.execute("PRAGMA table_info(voice_cache)")}
        for name, ddl in (
            ("style", "TEXT NOT NULL DEFAULT 'neutral'"),
            ("rate", "TEXT NOT NULL DEFAULT '-4%'"),
            ("pitch", "TEXT NOT NULL DEFAULT '+0Hz'"),
            ("last_used_at", "REAL"),
            ("size_bytes", "INTEGER"),
            ("pinned", "INTEGER NOT NULL DEFAULT 0"),
        ):
            if name not in columns:
                conn.execute("ALTER TABLE voice_cache ADD COLUMN %s %s" % (name, ddl))
        conn.execute("CREATE INDEX IF NOT EXISTS voice_cache_created ON voice_cache(created_at)")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS voice_usage (
                licence_id TEXT NOT NULL,
                day        TEXT NOT NULL,
                chars      INTEGER NOT NULL DEFAULT 0,
                requests   INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (licence_id, day)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS voice_metrics (
                name  TEXT PRIMARY KEY,
                value REAL NOT NULL DEFAULT 0
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS voice_test_runs (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                at             INTEGER NOT NULL,
                providers      TEXT NOT NULL DEFAULT '',
                lines          INTEGER NOT NULL DEFAULT 0,
                cloud_chars    INTEGER NOT NULL DEFAULT 0,
                azure_chars    INTEGER NOT NULL DEFAULT 0,
                eleven_chars   INTEGER NOT NULL DEFAULT 0,
                local_lines    INTEGER NOT NULL DEFAULT 0,
                cache_hits     INTEGER NOT NULL DEFAULT 0,
                synth_ok       INTEGER NOT NULL DEFAULT 0,
                synth_fail     INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.commit()
    finally:
        conn.close()
    _ready.add(key)
    return path


# --------------------------------------------------------------------------- hot key file

_env_lock = threading.Lock()
_env_cache: dict[str, Any] = {"at": -1e9, "values": {}}


def _parse_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return values
    for line in raw.splitlines():
        text = line.strip()
        if not text or text.startswith("#") or "=" not in text:
            continue
        name, _, value = text.partition("=")
        name = name.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if name in _ENV_KEYS:
            values[name] = value
    return values


def _reset_env_cache() -> None:
    """Test helper: force the next call to re-read the key file."""
    with _env_lock:
        _env_cache["at"] = -1e9
        _env_cache["values"] = {}


def _voice_cfg() -> dict[str, str]:
    """Provider config: hot key file (re-read at most every 20 s); process env wins when set."""
    now = time.monotonic()
    with _env_lock:
        if now - float(_env_cache["at"]) >= VOICE_ENV_TTL:
            path = Path(os.environ.get("VOICE_ENV_FILE") or VOICE_ENV_DEFAULT)
            _env_cache["values"] = _parse_env_file(path)
            _env_cache["at"] = now
        values = dict(_env_cache["values"])
    for name in _ENV_KEYS:
        env = (os.environ.get(name) or "").strip()
        if env:
            values[name] = env
    return {k: str(v).strip() for k, v in values.items() if str(v).strip()}


def _cfg_int(cfg: dict[str, str], name: str, default: int) -> int:
    try:
        value = int(str(cfg.get(name, "")).strip())
        return value if value > 0 else default
    except (TypeError, ValueError):
        return default


def _cfg_nonneg(cfg: dict[str, str], name: str, default: int) -> int:
    """Non-negative integer setting (0 is valid, e.g. no pacing in tests)."""
    raw = str(cfg.get(name, "")).strip()
    if not raw:
        return default
    try:
        value = int(raw)
        return value if value >= 0 else default
    except ValueError:
        return default


_PUNCT_MAP = str.maketrans({
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"',
    "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-", "\u2212": "-",
    "\u2026": "...", "\u00a0": " ",
})


def _normalise_text(text: str) -> str:
    """Cache and synthesis normalisation: NFC, straight quotes and dashes, single spaces."""
    value = unicodedata.normalize("NFC", text).translate(_PUNCT_MAP)
    return " ".join(value.split())


def _ssml_sentences(text: str) -> list[str]:
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text) if p.strip()]
    return parts or [text]


def _build_ssml(language: str, voice: str, text: str, style: Optional[str] = None, rate: Optional[str] = None,
                pitch: Optional[str] = None) -> str:
    """Plain neural SSML: sentence pauses and a small rate tune; optional style/pitch/rate.

    With no style/rate/pitch (the defaults) the output is byte for byte the round
    0.52.0 string: only sentence breaks and the -4% rate tune, no mstts, no pitch.
    """
    joiner = '<break time="%dms"/>' % SENTENCE_BREAK_MS
    inner = joiner.join(xml_escape(sentence) for sentence in _ssml_sentences(text))
    rate_value = rate or PROFILE_RATE
    pitch_value = pitch or PROFILE_PITCH
    attrs = "rate='%s'" % rate_value
    if pitch_value != PROFILE_PITCH:
        attrs += " pitch='%s'" % pitch_value
    prosody = "<prosody %s>%s</prosody>" % (attrs, inner)
    if style and style != PROFILE_STYLE:
        body = "<mstts:express-as style='%s'>%s</mstts:express-as>" % (style, prosody)
        return (
            "<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis' "
            "xmlns:mstts='http://www.w3.org/2001/mstts' xml:lang='%s'><voice name='%s'>%s</voice></speak>"
            % (language, voice, body)
        )
    return (
        "<speak version='1.0' xml:lang='%s'><voice name='%s'>%s</voice></speak>"
        % (language, voice, prosody)
    )


def _utc_day() -> str:
    return time.strftime("%Y-%m-%d", time.gmtime())


def _seconds_to_utc_midnight() -> int:
    now = time.time()
    midnight = (int(now // 86400) + 1) * 86400
    return max(1, int(midnight - now))


def _metric_add(conn: sqlite3.Connection, name: str, delta: float) -> None:
    conn.execute(
        "INSERT INTO voice_metrics(name, value) VALUES(?, ?) "
        "ON CONFLICT(name) DO UPDATE SET value = value + excluded.value",
        (name, float(delta)),
    )


def _metric_max(conn: sqlite3.Connection, name: str, value: float) -> None:
    conn.execute(
        "INSERT INTO voice_metrics(name, value) VALUES(?, ?) "
        "ON CONFLICT(name) DO UPDATE SET value = MAX(value, excluded.value)",
        (name, float(value)),
    )


def _record_latency(conn: sqlite3.Connection, kind: str, ms: float) -> None:
    _metric_add(conn, kind + "_latency_ms_sum", ms)
    conn.execute(
        "INSERT INTO voice_metrics(name, value) VALUES(?, ?) "
        "ON CONFLICT(name) DO UPDATE SET value = excluded.value",
        (kind + "_latency_ms_last", float(ms)),
    )
    _metric_max(conn, kind + "_latency_ms_max", ms)


def _usage_for(conn: sqlite3.Connection, licence_id: str, day: str) -> tuple[int, int]:
    row = conn.execute(
        "SELECT chars, requests FROM voice_usage WHERE licence_id=? AND day=?", (licence_id, day)
    ).fetchone()
    return (int(row["chars"] or 0), int(row["requests"] or 0)) if row is not None else (0, 0)


def _enforce_cache_bounds(conn: sqlite3.Connection, cfg: dict[str, str]) -> int:
    """LRU eviction: drop least recently used rows until within entry and byte limits."""
    max_entries = _cfg_int(cfg, "VOICE_CACHE_MAX_ENTRIES", CACHE_MAX_ENTRIES_DEFAULT)
    max_bytes = _cfg_int(cfg, "VOICE_CACHE_MAX_BYTES", CACHE_MAX_BYTES_DEFAULT)
    row = conn.execute(
        "SELECT COUNT(*) AS n, COALESCE(SUM(COALESCE(size_bytes, bytes)), 0) AS b FROM voice_cache"
    ).fetchone()
    count, total = int(row["n"] or 0), int(row["b"] or 0)
    if count <= max_entries and total <= max_bytes:
        return 0
    rows = conn.execute(
        "SELECT cache_key, COALESCE(size_bytes, bytes) AS size FROM voice_cache "
        "ORDER BY pinned ASC, COALESCE(last_used_at, created_at) ASC, created_at ASC, cache_key ASC"
    ).fetchall()
    keys: list[str] = []
    for item in rows:
        if count <= max_entries and total <= max_bytes:
            break
        keys.append(str(item["cache_key"]))
        count -= 1
        total -= int(item["size"] or 0)
    for cache_key in keys:
        conn.execute("DELETE FROM voice_cache WHERE cache_key=?", (cache_key,))
    return len(keys)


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


# --------------------------------------------------------------------------- provider call gate

_provider_gate_lock = threading.Lock()
_provider_gate = {"next_call": 0.0}


def _reset_prewarm_gate() -> None:
    """Test helper: forget the next allowed provider call slot."""
    with _provider_gate_lock:
        _provider_gate["next_call"] = 0.0


def _note_provider_call(cfg: dict[str, str]) -> None:
    """/tts synthesis is never delayed, but it books the next gate slot.

    A prewarm call then waits at least the interval after any /tts synth, so the
    two paths together stay near the prewarm pace instead of adding up.
    """
    interval = _cfg_nonneg(cfg, "VOICE_PREWARM_MIN_INTERVAL_MS", PREWARM_MIN_INTERVAL_MS_DEFAULT) / 1000.0
    now = time.monotonic()
    with _provider_gate_lock:
        _provider_gate["next_call"] = max(_provider_gate["next_call"], now + interval)


def _prewarm_pace(cfg: dict[str, str]) -> float:
    """Reserve the next provider call slot, spaced by VOICE_PREWARM_MIN_INTERVAL_MS.

    The slot is reserved under the lock and slept outside it, so concurrent
    prewarm workers queue up in time instead of calling the provider together.
    /tts misses book a slot through _note_provider_call, so prewarm yields to
    them.  Returns the seconds slept.  Default 3200 ms keeps Azure Free F0
    below its 20 requests / 60 s cap.
    """
    interval = _cfg_nonneg(cfg, "VOICE_PREWARM_MIN_INTERVAL_MS", PREWARM_MIN_INTERVAL_MS_DEFAULT) / 1000.0
    now = time.monotonic()
    with _provider_gate_lock:
        slot = max(now, _provider_gate["next_call"])
        _provider_gate["next_call"] = slot + interval
    wait = slot - now
    if wait > 0:
        time.sleep(wait)
    return max(0.0, wait)


class _PrewarmFailure(Exception):
    """Prewarm synthesis failed after pacing/retries; carries only short error codes."""

    def __init__(self, error: str, attempts: int, retries: int, waited_ms: float) -> None:
        super().__init__(error)
        self.error = error
        self.attempts = attempts
        self.retries = retries
        self.waited_ms = waited_ms


_STATUS_ERR_RE = re.compile(r"_status_(\d{3})$")


def _retryable(detail: str) -> bool:
    """429, any 5xx and unreachable provider errors are worth another attempt."""
    if detail.endswith("_unreachable"):
        return True
    match = _STATUS_ERR_RE.search(detail)
    return match is not None and (int(match.group(1)) == 429 or 500 <= int(match.group(1)) <= 599)


def _prewarm_synthesize(provider: str, voice: str, text: str, style: Optional[str], rate: Optional[str],
                        pitch: Optional[str], cfg: dict[str, str], model: Optional[str] = None,
                        speed: Optional[str] = None) -> tuple[bytes, int, int, float]:
    """Synthesize one phrase for the prewarm path with pacing and retries on 429/5xx.

    Every real provider request, including a retry, passes the pacing gate, so
    the F0 transactions-per-minute limit is not tripped.  Returns
    (audio, attempts, retries, waited_ms); raises _PrewarmFailure with the last
    short error code (never the text or the key).
    """
    max_retries = _cfg_nonneg(cfg, "VOICE_PREWARM_RETRIES", PREWARM_RETRIES_DEFAULT)
    base = _cfg_nonneg(cfg, "VOICE_PREWARM_RETRY_BASE_MS", PREWARM_RETRY_BASE_MS_DEFAULT) / 1000.0
    waited = 0.0
    attempts = 0
    last_error = "provider_error"
    for attempt in range(max_retries + 1):
        waited += _prewarm_pace(cfg)
        attempts += 1
        try:
            audio = _synthesize(provider, voice, text, style, rate, pitch, model=model, speed=speed)
            if not audio or not _is_wav(audio):
                raise ProviderError("bad_audio")
            return audio, attempts, attempts - 1, waited * 1000.0
        except ProviderError as exc:
            last_error = str(exc) or "provider_error"
            if attempt >= max_retries or not _retryable(last_error):
                break
            backoff = base * (attempt + 1)
            if backoff > 0:
                time.sleep(backoff)
                waited += backoff
    raise _PrewarmFailure(last_error, attempts, max(0, attempts - 1), waited * 1000.0)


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


def _require_https(request: Request) -> Optional[JSONResponse]:
    """Reject a plain-HTTP request when nginx forwards the client scheme."""
    proto = request.headers.get("x-forwarded-proto")
    if proto and proto.lower() != "https":
        return _fail(403, "https_required")
    return None


def _licence_for(request: Request):
    """Check X-Licence-Key through the shared guard, or return the 403/401/429 to send back."""
    row, failure = licence_guard.verify(request, flags=VOICE_FLAGS)
    if failure is not None:
        status, code, headers = failure
        return None, _fail(status, code, headers)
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

def _configured(provider: str, cfg: Optional[dict[str, str]] = None) -> bool:
    cfg = cfg if cfg is not None else _voice_cfg()
    if provider == "azure":
        return bool((cfg.get("AZURE_SPEECH_KEY") or "").strip()
                    or (cfg.get(AZURE_STUDENT_KEY_ENV) or "").strip())
    if provider == "elevenlabs":
        return bool((cfg.get("ELEVENLABS_API_KEY") or "").strip())
    return False


def _local_available(cfg: Optional[dict[str, str]] = None) -> bool:
    """True when the server-side local TTS binary (espeak-ng) is installed."""
    cfg = cfg if cfg is not None else _voice_cfg()
    binary = (cfg.get("LOCAL_TTS_BIN") or LOCAL_TTS_BIN_DEFAULT).strip() or LOCAL_TTS_BIN_DEFAULT
    return bool(shutil.which(binary))


def _local_voice_name(voice_id: Any) -> Optional[str]:
    """Resolve a local voice id ("", "local:auto", "local:en-gb", "en-gb") to espeak-ng name."""
    if not isinstance(voice_id, str):
        return None
    value = voice_id.strip().lower()
    if value in ("", "auto", "local:auto"):
        return LOCAL_DEFAULT_VOICE
    if value.startswith("local:"):
        value = value[6:]
    return value if value in LOCAL_VOICES else None


def _eleven_models(cfg: Optional[dict[str, str]] = None) -> dict[str, str]:
    cfg = cfg if cfg is not None else _voice_cfg()
    routine = (cfg.get("ELEVENLABS_MODEL_ROUTINE") or "").strip() or ELEVEN_MODEL_ROUTINE
    hero = (cfg.get("ELEVENLABS_MODEL_HERO") or "").strip() or ELEVEN_MODEL_HERO
    return {"routine": routine, "hero": hero}


def _model_tier(raw: Any) -> Optional[str]:
    """Map a request model value (routine|flash|hero|premium) to a tier, else None."""
    if not isinstance(raw, str):
        return None
    return MODEL_ALIASES.get(raw.strip().lower())


def _resolve_model(provider: str, body: dict, cfg: dict[str, str]) -> tuple[Optional[str], Optional[str]]:
    """Resolve the provider model: ElevenLabs tier (routine Flash default, hero premium), local fixed, Azure fixed.

    Azure keeps the legacy cache key and SSML; a model field on Azure or local is refused.
    Returns (model, error_detail).
    """
    raw = body.get("model")
    if provider == "elevenlabs":
        if raw is None:
            return _eleven_models(cfg)["routine"], None
        tier = _model_tier(raw)
        if tier is None:
            return None, "bad_model"
        return _eleven_models(cfg)[tier], None
    if provider == "local":
        if raw is None:
            return LOCAL_MODEL, None
        if _model_tier(raw) is None:
            return None, "bad_model"
        return None, "bad_request"
    if raw is not None:
        return None, "bad_request"
    return "azure-neural", None


def _providers(cfg: Optional[dict[str, str]] = None) -> list[str]:
    """Configured provider ids, primary first (VOICE_PROVIDER picks the primary)."""
    cfg = cfg if cfg is not None else _voice_cfg()
    order = ["azure", "elevenlabs"]
    pref = (cfg.get("VOICE_PROVIDER") or "").strip().lower()
    if pref in order:
        order.remove(pref)
        order.insert(0, pref)
    return [p for p in order if _configured(p, cfg)]


def _voices_view(providers: list[str]) -> tuple[list[dict], list[dict], Optional[str]]:
    primary = providers[0] if providers else None
    voices = []
    for item in VOICES:
        if item["provider"] not in providers:
            continue
        if item.get("hidden"):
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
            "styles": list(AZURE_STYLES.get(item["voice"], ())) if item["provider"] == "azure" else [],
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


def _utc_month() -> str:
    return time.strftime("%Y-%m", time.gmtime())


# Per-key Azure counters are buffered in memory and flushed in one commit every
# 25 events and on every /stats read, so speech latency does not pay for a DB write.
_azure_key_pending: dict[str, float] = {}
_azure_key_pending_events = 0
_azure_key_pending_lock = threading.Lock()
_AZURE_KEY_FLUSH_EVERY = 25


def _azure_key_flush() -> None:
    """Write buffered per-key Azure counters to voice_metrics in one commit. Never raises."""
    global _azure_key_pending_events
    with _azure_key_pending_lock:
        items = list(_azure_key_pending.items())
        _azure_key_pending.clear()
        _azure_key_pending_events = 0
    if not items:
        return
    try:
        path = _ensure_db()
        conn = _connect(path)
        try:
            with _db_lock:
                for name, delta in items:
                    _metric_add(conn, name, delta)
                conn.commit()
        finally:
            conn.close()
    except Exception:  # noqa: BLE001
        # Keep the counts for the next flush rather than losing them.
        with _azure_key_pending_lock:
            for name, delta in items:
                _azure_key_pending[name] = _azure_key_pending.get(name, 0.0) + delta


def _azure_key_bump(items: list[tuple[str, float]]) -> None:
    """Buffer per-key Azure counters; flush when the batch is full. Never raises."""
    global _azure_key_pending_events
    do_flush = False
    with _azure_key_pending_lock:
        for name, delta in items:
            _azure_key_pending[name] = _azure_key_pending.get(name, 0.0) + float(delta)
        _azure_key_pending_events += 1
        do_flush = _azure_key_pending_events >= _AZURE_KEY_FLUSH_EVERY
    if do_flush:
        _azure_key_flush()


def _record_azure_key_success(slot: str, chars: int) -> None:
    base = "azure_key_%s_" % slot
    month = _utc_month().replace("-", "")
    _azure_key_bump([
        (base + "chars_total", chars),
        (base + "chars_" + month, chars),
        (base + "calls_total", 1),
        (base + "calls_" + month, 1),
    ])


def _record_azure_key_failure(slot: str, kind: str) -> None:
    base = "azure_key_%s_" % slot
    month = _utc_month().replace("-", "")
    _azure_key_bump([
        (base + "failures_total", 1),
        (base + "failures_" + month, 1),
    ])


def _azure_keys_payload(cfg: dict[str, str], metrics: dict[str, float]) -> dict[str, Any]:
    """Per-key Azure Speech usage for the admin panel: chars/failures this month and in total."""
    month = _utc_month()
    suffix = month.replace("-", "")
    cap = _cfg_int(cfg, "AZURE_STUDENT_MONTHLY_CHARS", AZURE_STUDENT_MONTHLY_CHARS_DEFAULT)
    student_chars = int(round(metrics.get("azure_key_student_chars_" + suffix, 0.0)))
    student_region = ((cfg.get(AZURE_STUDENT_REGION_ENV) or "").strip()
                      or AZURE_STUDENT_REGION_DEFAULT)
    paid_region = ((cfg.get("AZURE_SPEECH_REGION") or "").strip() or "westeurope")
    student = {
        "configured": bool((cfg.get(AZURE_STUDENT_KEY_ENV) or "").strip()),
        "role": "primary",
        "region": student_region,
        "chars_month": student_chars,
        "calls_month": int(round(metrics.get("azure_key_student_calls_" + suffix, 0.0))),
        "failures_month": int(round(metrics.get("azure_key_student_failures_" + suffix, 0.0))),
        "chars_total": int(round(metrics.get("azure_key_student_chars_total", 0.0))),
        "calls_total": int(round(metrics.get("azure_key_student_calls_total", 0.0))),
        "failures_total": int(round(metrics.get("azure_key_student_failures_total", 0.0))),
        "monthly_chars_cap": cap,
        "chars_remaining": max(0, cap - student_chars),
    }
    paid = {
        "configured": bool((cfg.get("AZURE_SPEECH_KEY") or "").strip()),
        "role": "fallback",
        "region": paid_region,
        "chars_month": int(round(metrics.get("azure_key_paid_chars_" + suffix, 0.0))),
        "calls_month": int(round(metrics.get("azure_key_paid_calls_" + suffix, 0.0))),
        "failures_month": int(round(metrics.get("azure_key_paid_failures_" + suffix, 0.0))),
        "chars_total": int(round(metrics.get("azure_key_paid_chars_total", 0.0))),
        "calls_total": int(round(metrics.get("azure_key_paid_calls_total", 0.0))),
        "failures_total": int(round(metrics.get("azure_key_paid_failures_total", 0.0))),
    }
    return {"month": month, "student": student, "paid": paid}


def _azure_synthesize(text: str, voice: str, style: Optional[str] = None, rate: Optional[str] = None,
                      pitch: Optional[str] = None) -> bytes:
    """Azure Speech with the student F0 key first and the paid key as fallback.

    The student key is tried first. Any failure of that attempt (429 quota, 401/403
    auth, timeout or other transport/HTTP error) falls back to the paid key in the
    same request. One log line per synthesis names the key that answered; the key
    value is never logged. Per-key chars/failures are counted in voice_metrics.
    """
    cfg = _voice_cfg()
    entry = _voice_index().get("azure:" + voice)
    if entry is None:
        raise ProviderError("unknown_voice")
    ssml = _build_ssml(entry["language"], voice, text, style=style, rate=rate, pitch=pitch)
    body = ssml.encode("utf-8")

    paid_key = (cfg.get("AZURE_SPEECH_KEY") or "").strip()
    paid_region = (cfg.get("AZURE_SPEECH_REGION") or "westeurope").strip() or "westeurope"
    paid_endpoint = (cfg.get("AZURE_SPEECH_ENDPOINT") or "").strip()
    paid_url = paid_endpoint or ("https://%s.tts.speech.microsoft.com/cognitiveservices/v1" % paid_region)

    student_key = (cfg.get(AZURE_STUDENT_KEY_ENV) or "").strip()
    student_region = ((cfg.get(AZURE_STUDENT_REGION_ENV) or "").strip()
                      or AZURE_STUDENT_REGION_DEFAULT)
    student_endpoint = (cfg.get(AZURE_STUDENT_ENDPOINT_ENV) or "").strip()
    student_url = student_endpoint or (
        "https://%s.tts.speech.microsoft.com/cognitiveservices/v1" % student_region)

    attempts: list[tuple[str, str, str]] = []
    if student_key:
        attempts.append(("student", student_key, student_url))
    if paid_key:
        attempts.append(("paid", paid_key, paid_url))
    if not attempts:
        raise ProviderError("azure_no_key")

    failures: list[str] = []
    for slot, key, url in attempts:
        headers = {
            "Ocp-Apim-Subscription-Key": key,
            "Content-Type": "application/ssml+xml",
            "X-Microsoft-OutputFormat": AZURE_FORMAT,
            "User-Agent": AZURE_USER_AGENT,
        }
        try:
            status, _headers, data = _post(url, headers, body)
        except Exception as exc:  # noqa: BLE001
            kind = "timeout" if (isinstance(exc, (TimeoutError, socket.timeout))
                                 or "timed out" in str(exc).lower()) else "unreachable"
            _record_azure_key_failure(slot, kind)
            failures.append("%s:%s" % (slot, kind))
            if slot == "student" and paid_key:
                continue  # paid key answers in the same request
            _log.info("voice: azure synth key=none failure=%s voice=%s chars=%d",
                      ",".join(failures), voice, len(text))
            raise ProviderError("azure_unreachable")
        if status != 200 or not data:
            if status == 429:
                kind = "quota_429"
            elif status in (401, 403):
                kind = "auth_%d" % status
            else:
                kind = "status_%d" % status
            _record_azure_key_failure(slot, kind)
            failures.append("%s:%s" % (slot, kind))
            if slot == "student" and paid_key:
                continue  # quota/auth/HTTP failure: paid key answers in the same request
            _log.info("voice: azure synth key=none failure=%s voice=%s chars=%d",
                      ",".join(failures), voice, len(text))
            raise ProviderError("azure_status_%d" % status)
        _record_azure_key_success(slot, len(text))
        if slot == "student":
            # Free tier F0: counted per key in voice_metrics, never billed as paid usage.
            _log.info("voice: azure synth key=student fallback=none voice=%s chars=%d", voice, len(text))
        else:
            _log.info("voice: azure synth key=paid fallback=%s voice=%s chars=%d",
                      ",".join(failures) if failures else "none", voice, len(text))
            # Only paid-key successes are billed; metered here so a student-key or a
            # cached phrase never adds Azure Speech usage to the Billing page.
            try:
                usage_meter.record_many("azure_speech", {
                    "characters": len(text),
                    "seconds": round(_wav_seconds(data), 3),
                    "calls": 1,
                })
            except Exception:  # noqa: BLE001
                pass
        return data
    raise ProviderError("azure_unreachable")


def _meter_elevenlabs(text: str, model_id: str) -> None:
    """Record ElevenLabs characters for the Billing page (never raises).

    One record per successful provider call: total characters, calls and characters per model id
    (metric ``model:<model_id>``), so billing.py can apply the per-model credit rate
    (Flash and Turbo 0.5 credit per character; v3, v4 and Multilingual 1.0; configurable).
    Cache hits and failed calls never reach this function, so they are not metered.
    """
    try:
        usage_meter.record_many("elevenlabs", {
            "characters": len(text),
            "calls": 1,
            "model:" + str(model_id or "unknown"): len(text),
        })
    except Exception:  # noqa: BLE001
        pass


def _eleven_synthesize(text: str, voice: str, model: Optional[str] = None, speed: Optional[str] = None) -> bytes:
    cfg = _voice_cfg()
    key = (cfg.get("ELEVENLABS_API_KEY") or "").strip()
    model_id = (model or "").strip() or _eleven_models(cfg)["routine"]
    # The key goes in the xi-api-key header only; the URL carries just the voice id and format.
    url = "https://api.elevenlabs.io/v1/text-to-speech/%s?output_format=pcm_24000" % voice
    headers = {
        "xi-api-key": key,
        "Content-Type": "application/json",
        "User-Agent": AZURE_USER_AGENT,
    }
    voice_settings = {"stability": 0.5, "similarity_boost": 0.75, "style": 0.0, "use_speaker_boost": True}
    if speed:
        voice_settings["speed"] = float(speed)
    body = json.dumps({
        "text": text,
        "model_id": model_id,
        "voice_settings": voice_settings,
    }).encode("utf-8")
    try:
        status, _headers, data = _post(url, headers, body)
    except Exception:  # noqa: BLE001
        raise ProviderError("elevenlabs_unreachable")
    if status != 200 or not data:
        raise ProviderError("elevenlabs_status_%d" % status)
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        _meter_elevenlabs(text, model_id)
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
    _meter_elevenlabs(text, model_id)
    return buf.getvalue()


def _local_synthesize(text: str, voice: str) -> bytes:
    """Server-side local voice (espeak-ng): no cloud call, no key, no fair-use charge."""
    cfg = _voice_cfg()
    binary = (cfg.get("LOCAL_TTS_BIN") or LOCAL_TTS_BIN_DEFAULT).strip() or LOCAL_TTS_BIN_DEFAULT
    path_bin = shutil.which(binary)
    if not path_bin:
        raise ProviderError("local_unavailable")
    if voice not in LOCAL_VOICES:
        raise ProviderError("unknown_voice")
    tmpdir = tempfile.mkdtemp(prefix="opsroom-voice-")
    try:
        text_path = os.path.join(tmpdir, "text.txt")
        wav_path = os.path.join(tmpdir, "out.wav")
        with open(text_path, "w", encoding="utf-8") as fh:
            fh.write(text)
        proc = subprocess.run(
            [path_bin, "-v", voice, "-s", str(LOCAL_SAMPLE_WPM), "-w", wav_path, "-f", text_path],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15, check=False,
        )
        if proc.returncode != 0 or not os.path.exists(wav_path):
            raise ProviderError("local_failed")
        data = Path(wav_path).read_bytes()
        if not _is_wav(data):
            raise ProviderError("local_bad_audio")
        return data
    except ProviderError:
        raise
    except Exception:  # noqa: BLE001
        raise ProviderError("local_failed")
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def _synthesize(provider: str, voice: str, text: str, style: Optional[str] = None, rate: Optional[str] = None,
                pitch: Optional[str] = None, model: Optional[str] = None, speed: Optional[str] = None) -> bytes:
    if provider == "azure":
        return _azure_synthesize(text, voice, style=style, rate=rate, pitch=pitch)
    if provider == "elevenlabs":
        return _eleven_synthesize(text, voice, model=model, speed=speed)
    if provider == "local":
        return _local_synthesize(text, voice)
    raise ProviderError("unknown_provider")


def _is_wav(data: bytes) -> bool:
    return len(data) >= 44 and data[:4] == b"RIFF" and data[8:12] == b"WAVE"


def _wav_seconds(data: bytes) -> float:
    """Duration of WAV audio in seconds; falls back to 24 kHz 16-bit mono frame math."""
    try:
        with wave.open(io.BytesIO(data), "rb") as reader:
            rate = reader.getframerate()
            frames = reader.getnframes()
            if rate > 0 and frames > 0:
                return frames / float(rate)
    except Exception:  # noqa: BLE001
        pass
    return max(0.0, (len(data) - 44) / 48000.0)


def _meter_provider(provider: str, text: str, audio: bytes) -> None:
    """Kept for existing call sites; Azure billing now happens per key inside _azure_synthesize.

    Only paid-key Azure successes reach usage_meter (student F0 phrases are free
    tier), so cache hits, failures, student-key calls and other providers never
    add billable Azure Speech usage. ElevenLabs characters are recorded inside
    _eleven_synthesize, and local voices are never metered. Never raises.
    """
    return


def _norm_offset(raw: Any, pattern: re.Pattern[str], unit: str, low: int, high: int, zero: str) -> Optional[str]:
    """Normalise a signed whole-number offset ("-4%", "+5%", "+2Hz") to Azure form; None if invalid."""
    if not isinstance(raw, str):
        return None
    match = pattern.match(raw.strip())
    if match is None:
        return None
    sign, digits = match.groups()
    value = int(digits) * (-1 if sign == "-" else 1)
    if value < low or value > high:
        return None
    if value == 0:
        return zero
    return ("+" if value > 0 else "-") + str(abs(value)) + unit


def _norm_rate(raw: Any) -> Optional[str]:
    return _norm_offset(raw, _RATE_RE, "%", RATE_PERCENT_MIN, RATE_PERCENT_MAX, "0%")


def _norm_pitch(raw: Any) -> Optional[str]:
    return _norm_offset(raw, _PITCH_RE, "Hz", PITCH_HZ_MIN, PITCH_HZ_MAX, "+0Hz")


def _resolve_voice_options(provider: str, voice: str, pack_id: str, body: dict) -> tuple[str, str, str, Optional[str]]:
    """Resolve the optional Azure-only style/rate/pitch fields; returns (style, rate, pitch, error_detail).

    Left out (the common plain request), the round 0.52.0 profile applies, so the
    SSML and the cache key are unchanged.  Options on a pack or an ElevenLabs
    voice are refused before any fair-use charge or provider call.
    """
    style, rate, pitch = PROFILE_STYLE, PROFILE_RATE, PROFILE_PITCH
    raw_style = body.get("style")
    raw_rate = body.get("rate")
    raw_pitch = body.get("pitch")
    if raw_style is None and raw_rate is None and raw_pitch is None:
        return style, rate, pitch, None
    if pack_id or provider != "azure":
        return style, rate, pitch, "bad_request"
    if raw_style is not None:
        if not isinstance(raw_style, str):
            return style, rate, pitch, "unsupported_style"
        wanted = raw_style.strip().lower()
        if wanted and wanted != PROFILE_STYLE:
            if wanted not in AZURE_STYLES.get(voice, ()):
                return style, rate, pitch, "unsupported_style"
            style = wanted
    if raw_rate is not None:
        norm_rate = _norm_rate(raw_rate)
        if norm_rate is None:
            return style, rate, pitch, "bad_rate"
        rate = norm_rate
    if raw_pitch is not None:
        norm_pitch = _norm_pitch(raw_pitch)
        if norm_pitch is None:
            return style, rate, pitch, "bad_pitch"
        pitch = norm_pitch
    return style, rate, pitch, None


class _RequestError(Exception):
    """Request validation failure: carries the HTTP status and short error detail."""

    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


def _voice_pack_fields(body: dict) -> tuple[str, str, bool]:
    """Return (voice_id, pack_id, fields_ok) from a /tts or /prewarm request body."""
    raw_voice = body.get("voice")
    raw_pack = body.get("pack")
    voice_id = raw_voice.strip() if isinstance(raw_voice, str) else ""
    pack_id = raw_pack.strip() if isinstance(raw_pack, str) else ""
    return voice_id, pack_id, bool(voice_id) != bool(pack_id)


def _resolve_request(body: dict, cfg: dict[str, str]) -> tuple[str, str, str, str, str, str, str, str]:
    """Validate text, provider, voice|pack, options, model and speed for /tts and /prewarm.

    ``provider`` (optional) is ``elevenlabs``, ``azure``, ``local`` or ``auto``.
    With no ``provider`` the old voice-prefix/pack behaviour is unchanged, so
    existing Azure clients keep working as before.  Returns
    (text, provider, voice, style, rate, pitch, model, speed) or raises _RequestError.
    """
    text = _clean_text(body.get("text"))
    if text is None:
        raise _RequestError(400, "bad_text")
    text = _normalise_text(text)
    if not text or len(text) > MAX_TEXT:
        raise _RequestError(400, "bad_text")
    raw_provider = body.get("provider")
    req_provider: Optional[str] = None
    if raw_provider is not None:
        if not isinstance(raw_provider, str):
            raise _RequestError(400, "bad_provider")
        wanted = raw_provider.strip().lower()
        if wanted in ("", "auto"):
            req_provider = None
        elif wanted in REQUEST_PROVIDERS:
            req_provider = wanted
        else:
            raise _RequestError(400, "bad_provider")
    voice_id, pack_id, fields_ok = _voice_pack_fields(body)
    if not fields_ok and not (req_provider == "local" and not voice_id and not pack_id):
        raise _RequestError(400, "bad_request")
    providers = _providers(cfg)
    if pack_id:
        if req_provider == "local":
            raise _RequestError(400, "bad_request")
        pack = _pack_index().get(pack_id)
        if pack is None:
            raise _RequestError(400, "unknown_pack")
        if req_provider is not None:
            provider = req_provider
            if provider not in providers:
                raise _RequestError(503, "no_provider")
        else:
            if not providers:
                raise _RequestError(503, "no_provider")
            provider = providers[0]
        voice = pack["voices"][provider]
    elif req_provider == "local" or (req_provider is None and voice_id.lower().startswith("local:")):
        local_voice = _local_voice_name(voice_id)
        if local_voice is None:
            raise _RequestError(400, "unknown_voice")
        if not _local_available(cfg):
            raise _RequestError(503, "no_provider")
        provider, voice = "local", local_voice
    else:
        entry = None
        if req_provider in ("azure", "elevenlabs"):
            prefix, sep, _rest = voice_id.partition(":")
            if sep and prefix in ("azure", "elevenlabs", "local"):
                if prefix == req_provider:
                    entry = _voice_index().get(voice_id)
            else:
                # bare voice id with an explicit provider, e.g. {provider:"azure", voice:"en-GB-RyanNeural"}
                entry = _voice_index().get(req_provider + ":" + voice_id)
        else:
            entry = _voice_index().get(voice_id)
        if entry is None:
            raise _RequestError(400, "unknown_voice")
        provider = entry["provider"]
        voice = entry["voice"]
        if provider not in providers:
            raise _RequestError(503, "no_provider")
    # Round 0.55.0: optional Azure-only voice options; left out, the round 0.52.0
    # profile (neutral, -4%, +0Hz) applies, so the SSML and the cache key of a
    # plain {text, voice} request are unchanged.
    style, rate, pitch, option_error = _resolve_voice_options(provider, voice, pack_id, body)
    if option_error is not None:
        raise _RequestError(400, option_error)
    model, model_error = _resolve_model(provider, body, cfg)
    if model_error is not None:
        raise _RequestError(400, model_error)
    assert model is not None
    speed, speed_error = _resolve_speed(provider, pack_id, body)
    if speed_error is not None:
        raise _RequestError(400, speed_error)
    return text, provider, voice, style, rate, pitch, model, speed


def _store_cache_row(conn: sqlite3.Connection, cache_key: str, provider: str, voice: str, audio: bytes,
                     chars: int, style: str, rate: str, pitch: str, pinned: int, cfg: dict[str, str],
                     preserve_pin: bool) -> tuple[int, int]:
    """Upsert one cache row, prune old unpinned rows and enforce the cache bounds.

    /tts passes pinned=0, preserve_pin=True so a later insert never clears a pin
    an earlier prewarm set (hits stay as they are).  /prewarm passes
    preserve_pin=False so its pin flag and an existing pin combine with MAX.
    Returns (pruned, evicted) row counts.
    """
    pin_clause = ("pinned=voice_cache.pinned" if preserve_pin
                  else "pinned=MAX(voice_cache.pinned, excluded.pinned)")
    conn.execute(
        "INSERT INTO voice_cache(cache_key, provider, voice, fmt, bytes, chars, audio, created_at, hits, "
        "style, rate, pitch, last_used_at, size_bytes, pinned) VALUES (?,?,?,?,?,?,?,?,0,?,?,?,?,?,?) "
        "ON CONFLICT(cache_key) DO UPDATE SET provider=excluded.provider, voice=excluded.voice, "
        "fmt=excluded.fmt, bytes=excluded.bytes, chars=excluded.chars, audio=excluded.audio, "
        "created_at=excluded.created_at, style=excluded.style, rate=excluded.rate, pitch=excluded.pitch, "
        "last_used_at=excluded.last_used_at, size_bytes=excluded.size_bytes, " + pin_clause,
        (cache_key, provider, voice, FMT, len(audio), chars, sqlite3.Binary(audio), _now(),
         style, rate, pitch, time.time(), len(audio), pinned),
    )
    pruned = conn.execute(
        "DELETE FROM voice_cache WHERE created_at < ? AND pinned = 0", (_now() - CACHE_DAYS * 86400,)
    ).rowcount or 0
    evicted = _enforce_cache_bounds(conn, cfg)
    return pruned, evicted


def _norm_speed(raw: Any) -> Optional[str]:
    """Normalise an ElevenLabs voice_settings.speed value to two decimals, or None when invalid."""
    if isinstance(raw, bool) or not isinstance(raw, (int, float, str)):
        return None
    try:
        value = float(raw.strip()) if isinstance(raw, str) else float(raw)
    except (TypeError, ValueError):
        return None
    if value != value or value < SPEED_MIN or value > SPEED_MAX:
        return None
    return "%.2f" % value


def _resolve_speed(provider: str, pack_id: str, body: dict) -> tuple[str, Optional[str]]:
    """Optional ElevenLabs speed (0.70..1.20); left out, no speed is sent and the body is unchanged."""
    raw = body.get("speed")
    if raw is None:
        return "", None
    if provider != "elevenlabs":
        return "", "bad_speed"
    speed = _norm_speed(raw)
    if speed is None:
        return "", "bad_speed"
    if pack_id:
        return "", "bad_request"
    # An explicit 1.0 is the provider default: treat it as "no speed" so the plain cache key is reused.
    if speed == "1.00":
        return "", None
    return speed, None


def _cache_key(provider: str, voice: str, text: str, style: Optional[str] = None, rate: Optional[str] = None,
               pitch: Optional[str] = None, model: Optional[str] = None, speed: Optional[str] = None) -> str:
    """sha256 cache key; the text is never stored.

    Azure keeps the legacy 0.52.0 key sha256(provider|voice|style|rate|pitch|fmt|text) so
    the existing Azure cache stays usable.  ElevenLabs and local include the resolved model:
    sha256(provider|voice|model|style|rate|pitch|fmt|normalised_text).  A non-default
    ElevenLabs speed is appended so lines at different speeds never collide.
    """
    profile = (style or PROFILE_STYLE, rate or PROFILE_RATE, pitch or PROFILE_PITCH, FMT, _normalise_text(text))
    if provider == "azure":
        material = "|".join((provider, voice) + profile)
    else:
        model_value = (model or "").strip() or (ELEVEN_MODEL_ROUTINE if provider == "elevenlabs" else LOCAL_MODEL)
        material = "|".join((provider, voice, model_value) + profile)
        speed_value = (speed or "").strip()
        if provider == "elevenlabs" and speed_value:
            material += "|speed=" + speed_value
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------- endpoints

@router.get("/voices")
async def voice_list(request: Request):
    https = _require_https(request)
    if https is not None:
        return https
    lic, err = _licence_for(request)
    if err is not None:
        return err
    assert lic is not None
    cfg = _voice_cfg()
    providers = _providers(cfg)
    voices, packs, primary = _voices_view(providers)
    return JSONResponse(
        content={
            "ok": True,
            "providers": [{"id": p, "label": PROVIDER_LABELS[p]} for p in providers],
            "primary": primary,
            "voices": voices,
            "packs": packs,
            "profile": {"style": PROFILE_STYLE, "rate": PROFILE_RATE, "pitch": PROFILE_PITCH},
            "options": {
                "rate_percent": [RATE_PERCENT_MIN, RATE_PERCENT_MAX],
                "pitch_hz": [PITCH_HZ_MIN, PITCH_HZ_MAX],
            },
            "request_providers": list(REQUEST_PROVIDERS),
            "local": {
                "available": _local_available(cfg),
                "model": LOCAL_MODEL,
                "voices": list(LOCAL_VOICES.values()),
            },
            "elevenlabs_models": _eleven_models(cfg),
        },
        headers={"Cache-Control": "no-store"},
    )


@router.post("/tts")
async def voice_tts(request: Request):
    https = _require_https(request)
    if https is not None:
        return https
    lic, err = _licence_for(request)
    if err is not None:
        return err
    assert lic is not None
    licence_id = str(lic["licence_id"])
    if not _licence_limiter.allow("lic:" + licence_id):
        return _fail(429, "rate_limited", {"Retry-After": "60"})
    body = await _json_body(request)
    if body is None:
        return _fail(400, "bad_request")
    _voice_id, pack_id, _fields_ok = _voice_pack_fields(body)
    if pack_id and "pro.voice.cloud" not in _flags_of(lic["flags"]):
        return _fail(403, "flag_off")
    cfg = _voice_cfg()
    try:
        text, provider, voice, style, rate, pitch, model, speed = _resolve_request(body, cfg)
    except _RequestError as exc:
        return _fail(exc.status, exc.detail)

    started = time.perf_counter()
    cache_key = _cache_key(provider, voice, text, style, rate, pitch, model=model, speed=speed)
    path = _ensure_db()
    cap = _cfg_int(cfg, "VOICE_FAIR_USE_DAILY_CHARS", FAIR_USE_DAILY_DEFAULT)
    day = _utc_day()
    # Fair-use characters count cloud TTS only (Azure and ElevenLabs); local is free.
    cloud = provider in ("azure", "elevenlabs")

    # -- cache lookup (hits are free: no fair-use charge, no provider call) ------
    conn = _connect(path)
    try:
        row = conn.execute(
            "SELECT audio, bytes, provider, voice, created_at FROM voice_cache WHERE cache_key=?", (cache_key,)
        ).fetchone()
        # style/rate/pitch are bound to the cache key, so the resolved values below are the row's values.
        used, _requests = _usage_for(conn, licence_id, day)
    finally:
        conn.close()

    if row is not None:
        latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
        age = max(0, _now() - int(row["created_at"] or 0))
        try:
            with _db_lock:
                wconn = _connect(path)
                try:
                    wconn.execute(
                        "UPDATE voice_cache SET hits=hits+1, last_used_at=? WHERE cache_key=?",
                        (time.time(), cache_key),
                    )
                    _metric_add(wconn, "tts_requests", 1)
                    _metric_add(wconn, "tts_hits", 1)
                    _record_latency(wconn, "hit", latency_ms)
                    wconn.commit()
                except sqlite3.Error:
                    wconn.rollback()
                finally:
                    wconn.close()
        except sqlite3.Error:
            pass
        return Response(
            content=bytes(row["audio"]),
            media_type="audio/wav",
            headers={
                "X-Voice-Cache": "hit",
                "X-Voice-Cache-Age": str(age),
                "X-Voice-Latency-Ms": "%.3f" % latency_ms,
                "X-Voice-Provider": str(row["provider"]),
                "X-Voice-Voice": str(row["voice"]),
                "X-Voice-Model": model,
                "X-Voice-Style": style,
                "X-Voice-Rate": rate,
                "X-Voice-Pitch": pitch,
                "X-Voice-Speed": speed,
                "X-Voice-Format": FMT,
                "X-Voice-Fair-Use-Limit": str(cap),
                "X-Voice-Fair-Use-Remaining": str(max(0, cap - used)),
                "Cache-Control": "no-store",
            },
        )

    # -- fair-use check and reservation for the characters about to be synthesized
    # (cloud TTS only; local voice lines are free and never touch voice_usage).
    charged = len(text) if cloud else 0
    over_cap = False
    with _db_lock:
        wconn = _connect(path)
        try:
            used, _requests = _usage_for(wconn, licence_id, day)
            if cloud and used + charged > cap:
                _metric_add(wconn, "fair_use_rejected", 1)
                wconn.commit()
                over_cap = True
            elif cloud:
                wconn.execute(
                    "INSERT INTO voice_usage(licence_id, day, chars, requests) VALUES(?,?,?,0) "
                    "ON CONFLICT(licence_id, day) DO UPDATE SET chars = chars + excluded.chars",
                    (licence_id, day, charged),
                )
                wconn.commit()
        except sqlite3.Error:
            wconn.rollback()
            return _fail(503, "unavailable")
        finally:
            wconn.close()
    if over_cap:
        return _fail(429, "fair_use_cap", {
            "Retry-After": str(_seconds_to_utc_midnight()),
            "X-Voice-Fair-Use-Limit": str(cap),
            "X-Voice-Fair-Use-Remaining": str(max(0, cap - used)),
        })

    # -- synthesis (off the event loop) -----------------------------------------
    try:
        # Provider HTTP has a 15 s timeout; run it off the event loop so one cache miss
        # never stalls the rest of the admin API (licence check, sync, live pages).
        # The call books a slot in the shared gate; prewarm waits after it.
        _note_provider_call(cfg)
        audio = await asyncio.to_thread(_synthesize, provider, voice, text, style, rate, pitch, model, speed)
    except ProviderError:
        audio = b""
    ok = bool(audio) and _is_wav(audio)
    latency_ms = round((time.perf_counter() - started) * 1000.0, 3)

    if not ok:
        with _db_lock:
            wconn = _connect(path)
            try:
                if cloud:
                    wconn.execute(
                        "UPDATE voice_usage SET chars = MAX(0, chars - ?) WHERE licence_id=? AND day=?",
                        (charged, licence_id, day),
                    )
                _metric_add(wconn, "tts_requests", 1)
                _metric_add(wconn, "tts_misses", 1)
                _metric_add(wconn, "synth_fail", 1)
                _record_latency(wconn, "miss", latency_ms)
                wconn.commit()
            except sqlite3.Error:
                wconn.rollback()
            finally:
                wconn.close()
        return _fail(502, "provider_error")

    with _db_lock:
        conn = _connect(path)
        try:
            pruned, evicted = _store_cache_row(
                conn, cache_key, provider, voice, audio, len(text), style, rate, pitch, 0, cfg, preserve_pin=True
            )
            if cloud:
                conn.execute(
                    "UPDATE voice_usage SET requests = requests + 1 WHERE licence_id=? AND day=?",
                    (licence_id, day),
                )
            _metric_add(conn, "tts_requests", 1)
            _metric_add(conn, "tts_misses", 1)
            _metric_add(conn, "synth_ok", 1)
            if pruned:
                _metric_add(conn, "cache_pruned", pruned)
            if evicted:
                _metric_add(conn, "cache_evictions", evicted)
            _record_latency(conn, "miss", latency_ms)
            used_after, _requests = _usage_for(conn, licence_id, day)
            conn.commit()
        except sqlite3.Error:
            conn.rollback()
            return _fail(503, "unavailable")
        finally:
            conn.close()

    _meter_provider(provider, text, audio)
    return Response(
        content=audio,
        media_type="audio/wav",
        headers={
            "X-Voice-Cache": "miss",
            "X-Voice-Latency-Ms": "%.3f" % latency_ms,
            "X-Voice-Provider": provider,
            "X-Voice-Voice": voice,
            "X-Voice-Model": model,
            "X-Voice-Style": style,
            "X-Voice-Rate": rate,
            "X-Voice-Pitch": pitch,
            "X-Voice-Speed": speed,
            "X-Voice-Format": FMT,
            "X-Voice-Fair-Use-Limit": str(cap),
            "X-Voice-Fair-Use-Remaining": str(max(0, cap - used_after)),
            "Cache-Control": "no-store",
        },
    )


@router.post("/prewarm")
async def voice_prewarm(request: Request):
    """Internal prewarm path (X-Admin-Token = ADMIN_API_TOKEN), no licence needed.

    Synthesizes one phrase into the shared cache with the same key /tts uses.
    Not bound by the per-licence rate limit or fair-use cap.  Provider calls
    are paced and retried; rows are pinned by default (``pin`` false opts out).
    """
    token = (os.environ.get("ADMIN_API_TOKEN") or "").strip()
    if not token:
        return _fail(404, "not_found")
    given = (request.headers.get("x-admin-token") or "").strip()
    if not given or not hmac.compare_digest(given, token):
        return _fail(401, "unauthorized")
    body = await _json_body(request)
    if body is None:
        return _fail(400, "bad_request")
    pin = body.get("pin", True)
    if not isinstance(pin, bool):
        return _fail(400, "bad_request")
    cfg = _voice_cfg()
    try:
        text, provider, voice, style, rate, pitch, model, speed = _resolve_request(body, cfg)
    except _RequestError as exc:
        return _fail(exc.status, exc.detail)

    started = time.perf_counter()
    cache_key = _cache_key(provider, voice, text, style, rate, pitch, model=model, speed=speed)
    path = _ensure_db()
    conn = _connect(path)
    try:
        row = conn.execute(
            "SELECT audio, bytes, provider, voice, created_at, pinned FROM voice_cache WHERE cache_key=?", (cache_key,)
        ).fetchone()
    finally:
        conn.close()

    base_headers = {
        "X-Voice-Provider": provider,
        "X-Voice-Voice": voice,
        "X-Voice-Model": model,
        "X-Voice-Style": style,
        "X-Voice-Rate": rate,
        "X-Voice-Pitch": pitch,
        "X-Voice-Speed": speed,
        "X-Voice-Format": FMT,
        "Cache-Control": "no-store",
    }

    # -- already cached: no provider call, just touch (and pin when asked) ------------
    if row is not None:
        latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
        age = max(0, _now() - int(row["created_at"] or 0))
        pinned = 1 if (int(row["pinned"] or 0) or pin) else 0
        try:
            with _db_lock:
                wconn = _connect(path)
                try:
                    wconn.execute(
                        "UPDATE voice_cache SET hits=hits+1, last_used_at=?, pinned=MAX(pinned, ?) WHERE cache_key=?",
                        (time.time(), 1 if pin else 0, cache_key),
                    )
                    _metric_add(wconn, "prewarm_requests", 1)
                    _metric_add(wconn, "prewarm_hits", 1)
                    _record_latency(wconn, "prewarm_hit", latency_ms)
                    wconn.commit()
                except sqlite3.Error:
                    wconn.rollback()
                finally:
                    wconn.close()
        except sqlite3.Error:
            pass
        headers = dict(base_headers)
        headers.update({
            "X-Voice-Cache": "hit",
            "X-Voice-Prewarm": "hit",
            "X-Voice-Pinned": str(pinned),
            "X-Voice-Cache-Age": str(age),
            "X-Voice-Latency-Ms": "%.3f" % latency_ms,
        })
        return Response(content=bytes(row["audio"]), media_type="audio/wav", headers=headers)

    # -- cache miss: paced synthesis with retries (no licence, no fair-use charge) ----
    synth_started = time.perf_counter()
    try:
        audio, attempts, retries, waited_ms = await asyncio.to_thread(
            _prewarm_synthesize, provider, voice, text, style, rate, pitch, cfg, model, speed
        )
    except _PrewarmFailure as exc:
        latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
        with _db_lock:
            wconn = _connect(path)
            try:
                _metric_add(wconn, "prewarm_requests", 1)
                _metric_add(wconn, "prewarm_misses", 1)
                _metric_add(wconn, "prewarm_synth_fail", 1)
                _metric_add(wconn, "prewarm_retries", exc.retries)
                _metric_add(wconn, "prewarm_wait_ms_sum", exc.waited_ms)
                _record_latency(wconn, "prewarm_miss", latency_ms)
                wconn.commit()
            except sqlite3.Error:
                wconn.rollback()
            finally:
                wconn.close()
        return JSONResponse(
            status_code=502,
            content={"ok": False, "detail": "provider_error", "error": exc.error,
                     "attempts": exc.attempts, "retries": exc.retries},
            headers={"X-Voice-Prewarm": "fail", "Cache-Control": "no-store"},
        )
    synth_ms = round((time.perf_counter() - synth_started) * 1000.0, 3)
    latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
    pinned = 1 if pin else 0
    with _db_lock:
        conn = _connect(path)
        try:
            pruned, evicted = _store_cache_row(
                conn, cache_key, provider, voice, audio, len(text), style, rate, pitch, pinned, cfg, preserve_pin=False
            )
            _metric_add(conn, "prewarm_requests", 1)
            _metric_add(conn, "prewarm_misses", 1)
            _metric_add(conn, "prewarm_synth_ok", 1)
            _metric_add(conn, "prewarm_retries", retries)
            _metric_add(conn, "prewarm_wait_ms_sum", waited_ms)
            if pruned:
                _metric_add(conn, "cache_pruned", pruned)
            if evicted:
                _metric_add(conn, "cache_evictions", evicted)
            _record_latency(conn, "prewarm_miss", latency_ms)
            conn.commit()
        except sqlite3.Error:
            conn.rollback()
            return _fail(503, "unavailable")
        finally:
            conn.close()
    _meter_provider(provider, text, audio)
    headers = dict(base_headers)
    headers.update({
        "X-Voice-Cache": "miss",
        "X-Voice-Prewarm": "synth",
        "X-Voice-Pinned": str(pinned),
        "X-Voice-Latency-Ms": "%.3f" % latency_ms,
        "X-Voice-Synth-Ms": "%.3f" % synth_ms,
        "X-Voice-Prewarm-Wait-Ms": "%.0f" % waited_ms,
        "X-Voice-Prewarm-Attempts": str(attempts),
    })
    return Response(content=audio, media_type="audio/wav", headers=headers)


DEFAULT_TEST_VOICES = {
    "azure": "en-GB-RyanNeural",
    "elevenlabs": "Xb7hH8MSUJpSbSDYk0k2",
    "local": LOCAL_DEFAULT_VOICE,
}


def _session_valid(request: Request) -> bool:
    """True when the admin panel session cookie is valid (no token needed for admin UI calls)."""
    try:
        from auth import verify_session
        verify_session(request)
        return True
    except Exception:  # noqa: BLE001
        return False


def _admin_or_session(request: Request) -> tuple[bool, Optional[JSONResponse]]:
    """Admin token header (scripts/prewarm) or a valid admin panel session (UI); never a query token."""
    token = (os.environ.get("ADMIN_API_TOKEN") or "").strip()
    given = (request.headers.get("x-admin-token") or "").strip()
    if token and given and hmac.compare_digest(given, token):
        return True, None
    if _session_valid(request):
        return True, None
    if not token:
        return False, _fail(404, "not_found")
    return False, _fail(401, "unauthorized")


def _masked_licence(note: Any, licence_key: Any) -> str:
    text = str(note or "").strip()
    if text:
        return text[:80]
    key = str(licence_key or "").strip()
    return ("..." + key[-4:]) if key else "unknown"


def _voice_usage_payload(day: Optional[str]) -> tuple[int, dict]:
    """Per-licence cloud TTS character counter and fair-use cap for the admin panel."""
    cfg = _voice_cfg()
    chosen = (day or "").strip() or _utc_day()
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", chosen):
        return 400, {"ok": False, "detail": "bad_day"}
    cap = _cfg_int(cfg, "VOICE_FAIR_USE_DAILY_CHARS", FAIR_USE_DAILY_DEFAULT)
    path = _ensure_db()
    conn = _connect(path)
    try:
        rows = conn.execute(
            "SELECT u.licence_id, u.chars, u.requests, l.licence_key, l.note, l.plan, l.status "
            "FROM voice_usage u LEFT JOIN licences l ON l.licence_id = u.licence_id "
            "WHERE u.day=? ORDER BY u.chars DESC, u.requests DESC LIMIT 200",
            (chosen,),
        ).fetchall()
        cache_row = conn.execute(
            "SELECT COUNT(*) AS n, COALESCE(SUM(COALESCE(size_bytes, bytes)), 0) AS b, "
            "COALESCE(SUM(CASE WHEN pinned = 1 THEN 1 ELSE 0 END), 0) AS p FROM voice_cache"
        ).fetchone()
        metrics = {str(r["name"]): float(r["value"]) for r in conn.execute("SELECT name, value FROM voice_metrics")}
    finally:
        conn.close()
    licences = []
    total_chars = 0
    total_requests = 0
    for row in rows:
        chars = int(row["chars"] or 0)
        requests = int(row["requests"] or 0)
        total_chars += chars
        total_requests += requests
        licences.append({
            "licence_id": str(row["licence_id"]),
            "label": _masked_licence(row["note"], row["licence_key"]),
            "plan": str(row["plan"] or "") if row["plan"] is not None else "",
            "status": str(row["status"] or "") if row["status"] is not None else "",
            "chars": chars,
            "requests": requests,
            "cap": cap,
            "remaining": max(0, cap - chars),
            "percent": round(100.0 * chars / cap, 1) if cap > 0 else 0.0,
        })
    providers = _providers(cfg)
    return 200, {
        "ok": True,
        "day": chosen,
        "fair_use_daily_chars": cap,
        "providers_configured": providers,
        "primary": providers[0] if providers else None,
        "local": {"available": _local_available(cfg), "model": LOCAL_MODEL},
        "elevenlabs_models": _eleven_models(cfg),
        "totals": {"chars": total_chars, "requests": total_requests, "licences": len(licences)},
        "licences": licences,
        "cache": {
            "entries": int(cache_row["n"] or 0),
            "bytes": int(cache_row["b"] or 0),
            "pinned_entries": int(cache_row["p"] or 0),
            "max_entries": _cfg_int(cfg, "VOICE_CACHE_MAX_ENTRIES", CACHE_MAX_ENTRIES_DEFAULT),
            "max_bytes": _cfg_int(cfg, "VOICE_CACHE_MAX_BYTES", CACHE_MAX_BYTES_DEFAULT),
        },
        "test": {
            "runs": int(round(metrics.get("test_requests", 0.0))),
            "lines": int(round(metrics.get("test_lines", 0.0))),
            "cloud_chars": int(round(metrics.get("test_cloud_chars", 0.0))),
            "azure_chars": int(round(metrics.get("test_azure_chars", 0.0))),
            "elevenlabs_chars": int(round(metrics.get("test_elevenlabs_chars", 0.0))),
            "local_lines": int(round(metrics.get("test_local_lines", 0.0))),
            "cache_hits": int(round(metrics.get("test_cache_hits", 0.0))),
            "synth_ok": int(round(metrics.get("test_synth_ok", 0.0))),
            "synth_fail": int(round(metrics.get("test_synth_fail", 0.0))),
            "last_at": int(round(metrics.get("test_last_at", 0.0))) or None,
        },
    }


def monthly_licence_tts(month: str) -> list[dict]:
    """Per-licence cloud TTS characters for one UTC month ("YYYY-MM") from voice_usage.

    Used by the Billing page monthly summary per licence. Counts cloud characters already
    charged to the licence's fair-use counter (Azure and ElevenLabs together; local lines are
    free and never stored). Returns [] when the store or table is not available; never raises.
    """
    try:
        chosen = str(month or "").strip()[:7]
        if not re.match(r"^\d{4}-\d{2}$", chosen):
            return []
        path = _db_path()
        if not path.is_file():
            return []
        conn = _connect(path)
        try:
            rows = conn.execute(
                "SELECT u.licence_id AS licence_id, SUM(u.chars) AS chars, SUM(u.requests) AS requests, "
                "l.licence_key AS licence_key, l.note AS note, l.plan AS plan, l.status AS status "
                "FROM voice_usage u LEFT JOIN licences l ON l.licence_id = u.licence_id "
                "WHERE substr(u.day, 1, 7) = ? GROUP BY u.licence_id ORDER BY SUM(u.chars) DESC",
                (chosen,),
            ).fetchall()
        finally:
            conn.close()
        out: list[dict] = []
        for row in rows:
            out.append({
                "licence_id": str(row["licence_id"]),
                "label": _masked_licence(row["note"], row["licence_key"]),
                "plan": str(row["plan"] or "") if row["plan"] is not None else "",
                "status": str(row["status"] or "") if row["status"] is not None else "",
                "characters": int(row["chars"] or 0),
                "requests": int(row["requests"] or 0),
            })
        return out
    except Exception:  # noqa: BLE001
        return []


@router.get("/admin/usage")
async def voice_admin_usage(request: Request, day: Optional[str] = None):
    """Voice relay admin view: per-licence cloud character counter/cap, cache and test spend."""
    ok, fail = _admin_or_session(request)
    if not ok:
        return fail
    status, payload = _voice_usage_payload(day)
    return JSONResponse(status_code=status, content=payload, headers={"Cache-Control": "no-store"})


@router.post("/test")
async def voice_test(request: Request):
    """Generate a small listening-test ZIP of sample lines and log the character spend.

    Auth: X-Admin-Token = ADMIN_API_TOKEN or an admin panel session cookie.  No licence
    is charged; generated lines that miss the cache are stored in the persistent cache and
    the cloud characters billed are logged in voice_metrics/voice_test_runs (never the
    sample text, key or token).
    """
    ok, fail = _admin_or_session(request)
    if not ok:
        return fail
    raw_body = await request.body()
    if len(raw_body) > MAX_BODY:
        return _fail(400, "bad_request")
    try:
        body = json.loads(raw_body.decode("utf-8") or "{}")
    except Exception:  # noqa: BLE001
        return _fail(400, "bad_request")
    if not isinstance(body, dict):
        return _fail(400, "bad_request")
    cfg = _voice_cfg()
    configured = _providers(cfg)
    raw_provider = body.get("provider")
    if raw_provider is None:
        wanted = "all"
    elif isinstance(raw_provider, str):
        wanted = raw_provider.strip().lower() or "all"
    else:
        return _fail(400, "bad_provider")
    if wanted == "all":
        provider_list = list(configured)
        if _local_available(cfg):
            provider_list.append("local")
        if not provider_list:
            return _fail(503, "no_provider")
    elif wanted in REQUEST_PROVIDERS:
        if wanted == "local":
            if not _local_available(cfg):
                return _fail(503, "no_provider")
        elif wanted not in configured:
            return _fail(503, "no_provider")
        provider_list = [wanted]
    else:
        return _fail(400, "bad_provider")
    model_override: Optional[str] = None
    if body.get("model") is not None:
        model_override = _model_tier(body.get("model"))
        if model_override is None:
            return _fail(400, "bad_model")
    raw_voice = body.get("voice")
    if raw_voice is not None and not isinstance(raw_voice, str):
        return _fail(400, "bad_request")
    voice_override = (raw_voice or "").strip()
    if voice_override and len(provider_list) != 1:
        return _fail(400, "bad_request")
    # Optional speed profile for the listening test: Azure SSML rate, ElevenLabs voice speed.
    test_rate = ""
    if body.get("rate") is not None:
        raw_test_rate = body.get("rate")
        if not isinstance(raw_test_rate, str) or _norm_rate(raw_test_rate) is None or provider_list != ["azure"]:
            return _fail(400, "bad_rate")
        test_rate = raw_test_rate.strip()
    test_speed = ""
    if body.get("speed") is not None:
        norm_speed = _norm_speed(body.get("speed"))
        if norm_speed is None or provider_list != ["elevenlabs"]:
            return _fail(400, "bad_speed")
        test_speed = norm_speed
    raw_lines = body.get("lines")
    if raw_lines is None:
        lines = list(TEST_SAMPLE_LINES)
    else:
        if not isinstance(raw_lines, list) or not raw_lines or len(raw_lines) > 8:
            return _fail(400, "bad_lines")
        lines = []
        for item in raw_lines:
            cleaned = _clean_text(item)
            if cleaned is None:
                return _fail(400, "bad_text")
            lines.append(("routine", _normalise_text(cleaned)))
    jobs = []
    for provider in provider_list:
        for line_index, (line_tier, line_text) in enumerate(lines):
            req_body = {
                "text": line_text,
                "provider": provider,
                "voice": voice_override or DEFAULT_TEST_VOICES[provider],
            }
            if provider == "elevenlabs":
                req_body["model"] = model_override or line_tier
                if test_speed:
                    req_body["speed"] = test_speed
            if provider == "azure" and test_rate:
                req_body["rate"] = test_rate
            try:
                text, prov, voice, style, rate, pitch, model, speed = _resolve_request(req_body, cfg)
            except _RequestError as exc:
                return _fail(exc.status, exc.detail)
            tier_label = (model_override or line_tier) if prov == "elevenlabs" else ("local" if prov == "local" else "standard")
            jobs.append((line_index + 1, tier_label, text, prov, voice, style, rate, pitch, model, speed))
    path = _ensure_db()
    counts = {"cache_hits": 0, "synth_ok": 0, "synth_fail": 0}
    provider_chars = {"azure": 0, "elevenlabs": 0}
    local_lines = 0
    manifest_lines = []
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for index, (line_no, tier_label, text, prov, voice, style, rate, pitch, model, speed) in enumerate(jobs, 1):
            cloud = prov in ("azure", "elevenlabs")
            cache_key = _cache_key(prov, voice, text, style, rate, pitch, model=model, speed=speed)
            conn = _connect(path)
            try:
                row = conn.execute("SELECT audio, bytes, created_at FROM voice_cache WHERE cache_key=?", (cache_key,)).fetchone()
            finally:
                conn.close()
            audio = b""
            cache_status = "miss"
            chars_billed = 0
            error_code = ""
            age = 0
            if row is not None:
                audio = bytes(row["audio"])
                cache_status = "hit"
                counts["cache_hits"] += 1
                age = max(0, _now() - int(row["created_at"] or 0))
                with _db_lock:
                    wconn = _connect(path)
                    try:
                        wconn.execute("UPDATE voice_cache SET hits=hits+1, last_used_at=? WHERE cache_key=?", (time.time(), cache_key))
                        wconn.commit()
                    except sqlite3.Error:
                        wconn.rollback()
                    finally:
                        wconn.close()
            else:
                try:
                    audio = await asyncio.to_thread(_synthesize, prov, voice, text, style, rate, pitch, model, speed)
                except ProviderError:
                    audio = b""
                if not audio or not _is_wav(audio):
                    audio = b""
                    error_code = "provider_error"
                    counts["synth_fail"] += 1
                else:
                    counts["synth_ok"] += 1
                    if cloud:
                        chars_billed = len(text)
                        provider_chars[prov] = provider_chars.get(prov, 0) + chars_billed
                        _meter_provider(prov, text, audio)
                    with _db_lock:
                        wconn = _connect(path)
                        try:
                            _store_cache_row(
                                wconn, cache_key, prov, voice, audio, len(text), style, rate, pitch, 0, cfg, preserve_pin=True
                            )
                            wconn.commit()
                        except sqlite3.Error:
                            wconn.rollback()
                        finally:
                            wconn.close()
            if prov == "local":
                local_lines += 1
            wav_name = "%02d_%s_%s_%s.wav" % (
                index, prov, tier_label, re.sub(r"[^A-Za-z0-9_.-]", "_", voice),
            )
            if audio:
                zf.writestr("wav/" + wav_name, audio)
            manifest_lines.append({
                "index": index,
                "line": line_no,
                "kind": tier_label,
                "provider": prov,
                "voice": voice,
                "model": model,
                "rate": rate,
                "speed": speed,
                "cache": cache_status,
                "cache_age_s": age,
                "chars_requested": len(text),
                "chars_billed": chars_billed,
                "seconds": round(_wav_seconds(audio), 3) if audio else 0.0,
                "bytes": len(audio),
                "wav": ("wav/" + wav_name) if audio else "",
                "error": error_code,
            })
        cloud_chars = provider_chars.get("azure", 0) + provider_chars.get("elevenlabs", 0)
        manifest = {
            "ok": counts["synth_fail"] == 0,
            "providers": provider_list,
            "lines": manifest_lines,
            "spend": {
                "cloud_chars_billed": cloud_chars,
                "azure_chars": provider_chars.get("azure", 0),
                "elevenlabs_chars": provider_chars.get("elevenlabs", 0),
                "local_lines": local_lines,
                "chars_requested": sum(item["chars_requested"] for item in manifest_lines),
                "cache_hits": counts["cache_hits"],
                "synth_ok": counts["synth_ok"],
                "synth_fail": counts["synth_fail"],
            },
        }
        zf.writestr("manifest.json", json.dumps(manifest, indent=2))
    now = _now()
    with _db_lock:
        conn = _connect(path)
        try:
            _metric_add(conn, "test_requests", 1)
            _metric_add(conn, "test_lines", len(jobs))
            _metric_add(conn, "test_cloud_chars", cloud_chars)
            _metric_add(conn, "test_azure_chars", provider_chars.get("azure", 0))
            _metric_add(conn, "test_elevenlabs_chars", provider_chars.get("elevenlabs", 0))
            _metric_add(conn, "test_local_lines", local_lines)
            _metric_add(conn, "test_cache_hits", counts["cache_hits"])
            _metric_add(conn, "test_synth_ok", counts["synth_ok"])
            _metric_add(conn, "test_synth_fail", counts["synth_fail"])
            conn.execute(
                "INSERT INTO voice_metrics(name, value) VALUES('test_last_at', ?) "
                "ON CONFLICT(name) DO UPDATE SET value = excluded.value", (float(now),),
            )
            conn.execute(
                "INSERT INTO voice_test_runs(at, providers, lines, cloud_chars, azure_chars, eleven_chars, "
                "local_lines, cache_hits, synth_ok, synth_fail) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (now, ",".join(provider_list), len(jobs), cloud_chars, provider_chars.get("azure", 0),
                 provider_chars.get("elevenlabs", 0), local_lines, counts["cache_hits"], counts["synth_ok"],
                 counts["synth_fail"]),
            )
            conn.commit()
        except sqlite3.Error:
            conn.rollback()
        finally:
            conn.close()
    _log.info(
        "voice listening test: providers=%s lines=%d cloud_chars=%d azure_chars=%d elevenlabs_chars=%d "
        "local_lines=%d cache_hits=%d synth_ok=%d synth_fail=%d",
        ",".join(provider_list), len(jobs), cloud_chars, provider_chars.get("azure", 0),
        provider_chars.get("elevenlabs", 0), local_lines, counts["cache_hits"], counts["synth_ok"],
        counts["synth_fail"],
    )
    if counts["synth_ok"] == 0 and counts["synth_fail"] > 0:
        return _fail(502, "provider_error")
    return Response(
        content=zip_buf.getvalue(),
        media_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="opsroom-voice-test.zip"',
            "X-Voice-Test-Lines": str(len(jobs)),
            "X-Voice-Test-Chars": str(cloud_chars),
            "X-Voice-Test-Cache-Hits": str(counts["cache_hits"]),
            "Cache-Control": "no-store",
        },
    )


@router.get("/stats")
async def voice_stats(request: Request):
    token = (os.environ.get("ADMIN_API_TOKEN") or "").strip()
    if not token:
        return _fail(404, "not_found")
    given = (request.headers.get("x-admin-token") or "").strip()
    if not given or not hmac.compare_digest(given, token):
        return _fail(401, "unauthorized")
    cfg = _voice_cfg()
    providers = _providers(cfg)
    # Flush buffered per-key Azure counters so the stats below are current.
    _azure_key_flush()
    path = _ensure_db()
    conn = _connect(path)
    try:
        metrics = {str(r["name"]): float(r["value"]) for r in conn.execute("SELECT name, value FROM voice_metrics")}
        row = conn.execute(
            "SELECT COUNT(*) AS n, COALESCE(SUM(COALESCE(size_bytes, bytes)), 0) AS b, "
            "COALESCE(SUM(CASE WHEN pinned = 1 THEN 1 ELSE 0 END), 0) AS p FROM voice_cache"
        ).fetchone()
        entries, total_bytes, pinned_entries = int(row["n"] or 0), int(row["b"] or 0), int(row["p"] or 0)
    finally:
        conn.close()

    hits = metrics.get("tts_hits", 0.0)
    misses = metrics.get("tts_misses", 0.0)
    latency = {
        "hit_avg": round(metrics.get("hit_latency_ms_sum", 0.0) / hits, 3) if hits > 0 else 0.0,
        "miss_avg": round(metrics.get("miss_latency_ms_sum", 0.0) / misses, 3) if misses > 0 else 0.0,
        "hit_last": round(metrics.get("hit_latency_ms_last", 0.0), 3),
        "miss_last": round(metrics.get("miss_latency_ms_last", 0.0), 3),
        "hit_max": round(metrics.get("hit_latency_ms_max", 0.0), 3),
        "miss_max": round(metrics.get("miss_latency_ms_max", 0.0), 3),
    }
    counts = {
        name: int(round(metrics.get(name, 0.0)))
        for name in ("tts_requests", "tts_hits", "tts_misses", "synth_ok", "synth_fail", "cache_evictions",
                     "cache_pruned", "fair_use_rejected")
    }
    prewarm_counts = {
        name: int(round(metrics.get(name, 0.0)))
        for name in ("prewarm_requests", "prewarm_hits", "prewarm_misses", "prewarm_synth_ok", "prewarm_synth_fail",
                     "prewarm_retries")
    }
    prewarm_latency = {
        "hit_avg": round(metrics.get("prewarm_hit_latency_ms_sum", 0.0) / prewarm_counts["prewarm_hits"], 3)
        if prewarm_counts["prewarm_hits"] > 0 else 0.0,
        "synth_avg": round(metrics.get("prewarm_miss_latency_ms_sum", 0.0) / prewarm_counts["prewarm_misses"], 3)
        if prewarm_counts["prewarm_misses"] > 0 else 0.0,
        "synth_max": round(metrics.get("prewarm_miss_latency_ms_max", 0.0), 3),
    }
    test_counts = {
        "runs": int(round(metrics.get("test_requests", 0.0))),
        "lines": int(round(metrics.get("test_lines", 0.0))),
        "cloud_chars": int(round(metrics.get("test_cloud_chars", 0.0))),
        "azure_chars": int(round(metrics.get("test_azure_chars", 0.0))),
        "elevenlabs_chars": int(round(metrics.get("test_elevenlabs_chars", 0.0))),
        "local_lines": int(round(metrics.get("test_local_lines", 0.0))),
        "cache_hits": int(round(metrics.get("test_cache_hits", 0.0))),
        "synth_ok": int(round(metrics.get("test_synth_ok", 0.0))),
        "synth_fail": int(round(metrics.get("test_synth_fail", 0.0))),
        "last_at": int(round(metrics.get("test_last_at", 0.0))) or None,
    }
    return JSONResponse(
        content={
            "ok": True,
            "providers_configured": providers,
            "primary": providers[0] if providers else None,
            "profile": {"style": PROFILE_STYLE, "rate": PROFILE_RATE, "pitch": PROFILE_PITCH},
            "request_providers": list(REQUEST_PROVIDERS),
            "local": {"available": _local_available(cfg), "model": LOCAL_MODEL},
            "elevenlabs_models": _eleven_models(cfg),
            "test": test_counts,
            "cache": {
                "entries": entries,
                "bytes": total_bytes,
                "pinned_entries": pinned_entries,
                "max_entries": _cfg_int(cfg, "VOICE_CACHE_MAX_ENTRIES", CACHE_MAX_ENTRIES_DEFAULT),
                "max_bytes": _cfg_int(cfg, "VOICE_CACHE_MAX_BYTES", CACHE_MAX_BYTES_DEFAULT),
                "prune_days": CACHE_DAYS,
            },
            "counts": counts,
            "latency_ms": latency,
            "prewarm": {
                "counts": prewarm_counts,
                "latency_ms": prewarm_latency,
                "wait_ms_total": int(round(metrics.get("prewarm_wait_ms_sum", 0.0))),
                "min_interval_ms": _cfg_nonneg(cfg, "VOICE_PREWARM_MIN_INTERVAL_MS", PREWARM_MIN_INTERVAL_MS_DEFAULT),
                "retries": _cfg_nonneg(cfg, "VOICE_PREWARM_RETRIES", PREWARM_RETRIES_DEFAULT),
                "retry_base_ms": _cfg_nonneg(cfg, "VOICE_PREWARM_RETRY_BASE_MS", PREWARM_RETRY_BASE_MS_DEFAULT),
                "pinned_default": True,
            },
            "azure_keys": _azure_keys_payload(cfg, metrics),
            "fair_use_daily_chars": _cfg_int(cfg, "VOICE_FAIR_USE_DAILY_CHARS", FAIR_USE_DAILY_DEFAULT),
        },
        headers={"Cache-Control": "no-store"},
    )
