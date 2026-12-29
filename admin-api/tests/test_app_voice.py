"""Unit tests for the cloud voice API (admin-api/app_voice.py): 0.52.0 base,
0.55.0 voice options and addendum 3 (large cache + admin prewarm path).

Run inside the admin-api container:  python tests/test_app_voice.py
(also works with pytest).  Temp licence SQLite + temp voice.env; provider HTTP
is replaced by the module's ``_post`` seam, so no network and no real key.
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import sqlite3
import sys
import tempfile
import time
import unittest
import wave
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
try:
    import app_voice as av  # noqa: E402
except ImportError:  # local repo copy is named app_voice_052.py
    import app_voice_052 as av  # type: ignore # noqa: E402

import licence_guard  # noqa: E402
import usage_meter as um  # noqa: E402

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

AZURE = "azure:en-GB-RyanNeural"
TEXT = "Line up runway two seven left. Wind zero nine zero at five."


def _wav(seconds: float = 0.08, rate: int = 24000) -> bytes:
    buf = io.BytesIO()
    writer = wave.open(buf, "wb")
    writer.setnchannels(1)
    writer.setsampwidth(2)
    writer.setframerate(rate)
    writer.writeframes(b"\x01\x00" * int(rate * seconds))
    writer.close()
    return buf.getvalue()


WAV = _wav()


class VoiceApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = FastAPI()
        cls.app.include_router(av.router)
        cls.client = TestClient(cls.app)

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="voice052-"))
        self.db = self.tmp / "licences.sqlite3"
        self.envfile = self.tmp / "voice.env"
        self.envfile.write_text("", encoding="utf-8")
        for name in ("AZURE_SPEECH_KEY", "AZURE_SPEECH_REGION", "ELEVENLABS_API_KEY",
                     "VOICE_PROVIDER", "AZURE_SPEECH_ENDPOINT", "VOICE_CACHE_MAX_ENTRIES",
                     "VOICE_CACHE_MAX_BYTES", "VOICE_FAIR_USE_DAILY_CHARS", "VOICE_PREWARM_MIN_INTERVAL_MS",
                     "VOICE_PREWARM_RETRIES", "VOICE_PREWARM_RETRY_BASE_MS",
                     "AZURE_SPEECH_KEY_STUDENT", "AZURE_SPEECH_REGION_STUDENT",
                     "AZURE_SPEECH_ENDPOINT_STUDENT", "AZURE_STUDENT_MONTHLY_CHARS"):
            os.environ.pop(name, None)
        os.environ["LICENCE_DB_PATH"] = str(self.db)
        os.environ["VOICE_ENV_FILE"] = str(self.envfile)
        os.environ["ADMIN_API_TOKEN"] = "admin-test-token-052"
        self._saved_usage_db = os.environ.get("BILLING_USAGE_DB")
        os.environ["BILLING_USAGE_DB"] = str(self.tmp / "billing-usage.sqlite3")
        um.reset_for_tests()
        self._ttl = av.VOICE_ENV_TTL
        av.VOICE_ENV_TTL = 0.05
        av._reset_env_cache()
        with av._azure_key_pending_lock:
            av._azure_key_pending.clear()
            av._azure_key_pending_events = 0
        av._ready.clear()
        av._licence_limiter._hits.clear()
        licence_guard.reset_for_tests()
        av._reset_prewarm_gate()
        self.calls: list[dict] = []
        self._orig_post = av._post
        self._orig_max_text = av.MAX_TEXT

        def fake_post(url, headers, body, timeout=15.0):
            self.calls.append({"url": url, "headers": dict(headers), "body": body})
            return 200, {}, WAV

        av._post = fake_post
        av._ensure_db()
        conn = sqlite3.connect(str(self.db))
        conn.execute(
            "CREATE TABLE IF NOT EXISTS licences (licence_key TEXT PRIMARY KEY, licence_id TEXT NOT NULL UNIQUE, "
            "plan TEXT NOT NULL DEFAULT 'pro', flags TEXT NOT NULL DEFAULT '[]', seats INTEGER NOT NULL DEFAULT 2, "
            "status TEXT NOT NULL DEFAULT 'active', created_at INTEGER NOT NULL, expires_at INTEGER NOT NULL, note TEXT)"
        )
        # Round 0.57.0: the licence guard requires at least one active device seat.
        conn.execute(
            "CREATE TABLE IF NOT EXISTS activations (licence_key TEXT NOT NULL, seat_index INTEGER NOT NULL, "
            "device_salt TEXT NOT NULL, device_hash TEXT NOT NULL, activated_at INTEGER NOT NULL, "
            "last_check_at INTEGER, nonce TEXT, nonce_issued_at INTEGER, revoked_at INTEGER, "
            "PRIMARY KEY (licence_key, seat_index))"
        )
        conn.commit()
        conn.close()
        self._n = 0

    def tearDown(self):
        av._post = self._orig_post
        av.VOICE_ENV_TTL = self._ttl
        av._reset_env_cache()
        with av._azure_key_pending_lock:
            av._azure_key_pending.clear()
            av._azure_key_pending_events = 0
        av._reset_prewarm_gate()
        if self._saved_usage_db is None:
            os.environ.pop("BILLING_USAGE_DB", None)
        else:
            os.environ["BILLING_USAGE_DB"] = self._saved_usage_db
        um.reset_for_tests()
        for name in ("VOICE_FAIR_USE_DAILY_CHARS", "ADMIN_API_TOKEN", "VOICE_CACHE_MAX_ENTRIES",
                     "VOICE_CACHE_MAX_BYTES", "VOICE_PREWARM_MIN_INTERVAL_MS", "VOICE_PREWARM_RETRIES",
                     "VOICE_PREWARM_RETRY_BASE_MS",
                     "AZURE_SPEECH_KEY_STUDENT", "AZURE_SPEECH_REGION_STUDENT",
                     "AZURE_SPEECH_ENDPOINT_STUDENT", "AZURE_STUDENT_MONTHLY_CHARS"):
            os.environ.pop(name, None)

    # -- helpers ---------------------------------------------------------------

    def _licence(self, flags=("pro.first_officer", "pro.voice.cloud"), status="active", expires_in=86400) -> str:
        import json as _json
        self._n += 1
        key = "OR-T%03d-0000-0000-%04d" % (self._n, self._n)
        now = int(time.time())
        conn = sqlite3.connect(str(self.db))
        conn.execute(
            "INSERT INTO licences(licence_key, licence_id, plan, flags, seats, status, created_at, expires_at) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (key, "lic_%s" % key.lower().replace("-", "_"), "pro", _json.dumps(list(flags)), 2, status, now, now + expires_in),
        )
        salt = "00" * 16
        conn.execute(
            "INSERT OR REPLACE INTO activations(licence_key, seat_index, device_salt, device_hash, activated_at, "
            "last_check_at, nonce, nonce_issued_at, revoked_at) VALUES (?,?,?,?,?,?,?,?,NULL)",
            (key, 1, salt, hashlib.sha256(bytes.fromhex(salt)).hexdigest(), now, now, None, None),
        )
        conn.commit()
        conn.close()
        return key

    def _env(self, **values):
        self.envfile.write_text("".join("%s=%s\n" % (k, v) for k, v in values.items()), encoding="utf-8")
        av._reset_env_cache()

    def _tts(self, key, text=TEXT, voice=AZURE, **extra):
        payload = {"text": text, "voice": voice}
        payload.update(extra)
        return self.client.post("/api/voice/tts", headers={"X-Licence-Key": key}, json=payload)

    def _stats(self, token="admin-test-token-052"):
        headers = {"X-Admin-Token": token} if token is not None else {}
        return self.client.get("/api/voice/stats", headers=headers)

    def _voices(self, key):
        return self.client.get("/api/voice/voices", headers={"X-Licence-Key": key})

    def _prewarm(self, text, voice=AZURE, token="admin-test-token-052", **extra):
        headers = {"X-Admin-Token": token} if token is not None else {}
        payload = {"text": text}
        if voice is not None:
            payload["voice"] = voice
        payload.update(extra)
        return self.client.post("/api/voice/prewarm", headers=headers, json=payload)

    def _prewarm_row(self, text, voice="en-GB-RyanNeural", style=None, rate=None, pitch=None):
        key = av._cache_key("azure", voice, text, style, rate, pitch)
        conn = sqlite3.connect(str(self.db))
        try:
            return conn.execute(
                "SELECT pinned, hits, chars, bytes, style, rate, pitch FROM voice_cache WHERE cache_key=?", (key,)
            ).fetchone()
        finally:
            conn.close()

    def _provider_ids(self, key):
        return [p["id"] for p in self._voices(key).json()["providers"]]

    # -- tests -----------------------------------------------------------------

    def test_provider_order_azure_first_then_eleven(self):
        key = self._licence()
        self._env(AZURE_SPEECH_KEY="test-key-azure", AZURE_SPEECH_REGION="westeurope")
        self.assertEqual(self._provider_ids(key), ["azure"])
        self._env(AZURE_SPEECH_KEY="test-key-azure", ELEVENLABS_API_KEY="test-key-eleven")
        body = self._voices(key).json()
        self.assertEqual([p["id"] for p in body["providers"]], ["azure", "elevenlabs"])
        self.assertEqual(body["primary"], "azure")
        self.assertEqual(body["profile"], {"style": "neutral", "rate": "-4%", "pitch": "+0Hz"})
        self._env(AZURE_SPEECH_KEY="test-key-azure", ELEVENLABS_API_KEY="test-key-eleven", VOICE_PROVIDER="elevenlabs")
        self.assertEqual(self._voices(key).json()["primary"], "elevenlabs")
        # elevenlabs voice works when azure is off
        self._env(ELEVENLABS_API_KEY="test-key-eleven")
        self.assertEqual(self._voices(key).json()["primary"], "elevenlabs")
        r = self._tts(key, voice="elevenlabs:Xb7hH8MSUJpSbSDYk0k2")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.headers["x-voice-provider"], "elevenlabs")

    def test_no_key_answers_503_and_empty_provider_list(self):
        key = self._licence()
        body = self._voices(key).json()
        self.assertEqual(self._provider_ids(key), [])
        self.assertEqual(body["voices"], [])
        r = self._tts(key)
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.json()["detail"], "no_provider")
        self.assertEqual(self.calls, [])

    def test_hot_key_file_switches_within_ttl(self):
        key = self._licence()
        self.assertEqual(self._provider_ids(key), [])
        started = time.monotonic()
        self.envfile.write_text("#AZURE_SPEECH_KEY=\nAZURE_SPEECH_REGION=westeurope\n", encoding="utf-8")
        self.envfile.write_text("AZURE_SPEECH_KEY=test-key-azure\nAZURE_SPEECH_REGION=westeurope\n", encoding="utf-8")
        # without a reset, the TTL (0.05 s here, 20 s in production) expires and the file is re-read
        deadline = started + 2.0
        providers = []
        while time.monotonic() < deadline:
            providers = self._provider_ids(key)
            if providers:
                break
            time.sleep(0.01)
        elapsed_on = time.monotonic() - started
        self.assertEqual(providers, ["azure"])
        self.assertLessEqual(elapsed_on, 2.0)
        # remove the key -> provider goes away without restart
        self.envfile.write_text("#AZURE_SPEECH_KEY=\nAZURE_SPEECH_REGION=westeurope\n", encoding="utf-8")
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            providers = self._provider_ids(key)
            if not providers:
                break
            time.sleep(0.01)
        self.assertEqual(providers, [])
        self.assertEqual(self._tts(key).status_code, 503)

    def test_default_region_is_westeurope(self):
        key = self._licence()
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        r = self._tts(key)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.calls[-1]["url"], "https://westeurope.tts.speech.microsoft.com/cognitiveservices/v1")
        self.assertEqual(self.calls[-1]["headers"]["Ocp-Apim-Subscription-Key"], "test-key-azure")
        self._env(AZURE_SPEECH_KEY="test-key-azure", AZURE_SPEECH_REGION="uksouth")
        self._tts(key, text="A different phrase.")
        self.assertTrue(self.calls[-1]["url"].startswith("https://uksouth.tts.speech.microsoft.com/"))

    def test_ssml_has_only_sentence_pauses_and_small_rate_tune(self):
        key = self._licence()
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        r = self._tts(key, text="Altimeter one zero one three. Minimums four hundred feet & one mile. Any questions?")
        self.assertEqual(r.status_code, 200, r.text)
        ssml = self.calls[-1]["body"].decode("utf-8")
        self.assertIn("<break time=\"250ms\"/>", ssml)
        self.assertEqual(ssml.count("<break"), 2)
        self.assertIn("<prosody rate='-4%'>", ssml)
        self.assertIn("&amp;", ssml)
        for banned in ("express-as", "mstts", "styledegree", "emotion", "style=", "pitch", "rate='+", "rate='-9", "prosody rate='0"):
            self.assertNotIn(banned, ssml.lower())
        self.assertIn("xml:lang='en-GB'", ssml)
        self.assertIn("name='en-GB-RyanNeural'", ssml)

    def test_elevenlabs_request_stays_neutral(self):
        key = self._licence()
        self._env(ELEVENLABS_API_KEY="test-key-eleven")
        r = self._tts(key, voice="elevenlabs:Xb7hH8MSUJpSbSDYk0k2", text="  “Ready” — line up.  ")
        self.assertEqual(r.status_code, 200, r.text)
        import json as _json
        body = _json.loads(self.calls[-1]["body"].decode("utf-8"))
        self.assertEqual(body["text"], '"Ready" - line up.')
        self.assertEqual(body["voice_settings"]["style"], 0.0)
        self.assertNotIn("express-as", body["text"])

    def test_cache_key_includes_provider_voice_style_rate_pitch_and_normalised_text(self):
        base = av._cache_key("azure", "en-GB-RyanNeural", "Hello  world.")
        self.assertEqual(base, av._cache_key("azure", "en-GB-RyanNeural", "  Hello   world. "))
        self.assertEqual(base, av._cache_key("azure", "en-GB-RyanNeural", "Hello world."))
        self.assertEqual(base, av._cache_key("azure", "en-GB-RyanNeural", "Hello\u00a0world."))
        self.assertNotEqual(base, av._cache_key("azure", "en-GB-RyanNeural", "Hello, world."))
        self.assertNotEqual(base, av._cache_key("azure", "en-GB-SoniaNeural", "Hello world."))
        self.assertNotEqual(base, av._cache_key("elevenlabs", "en-GB-RyanNeural", "Hello world."))
        self.assertNotEqual(base, av._cache_key("azure", "en-GB-RyanNeural", "Hello world!"))
        material = "azure|en-GB-RyanNeural|neutral|-4%|+0Hz|wav|Hello world."
        self.assertEqual(base, hashlib.sha256(material.encode("utf-8")).hexdigest())
        old_style, old_rate, old_pitch = av.PROFILE_STYLE, av.PROFILE_RATE, av.PROFILE_PITCH
        try:
            av.PROFILE_STYLE = "cheerful"
            self.assertNotEqual(base, av._cache_key("azure", "en-GB-RyanNeural", "Hello world."))
            av.PROFILE_STYLE = old_style
            av.PROFILE_RATE = "-8%"
            self.assertNotEqual(base, av._cache_key("azure", "en-GB-RyanNeural", "Hello world."))
            av.PROFILE_RATE = old_rate
            av.PROFILE_PITCH = "+2Hz"
            self.assertNotEqual(base, av._cache_key("azure", "en-GB-RyanNeural", "Hello world."))
        finally:
            av.PROFILE_STYLE, av.PROFILE_RATE, av.PROFILE_PITCH = old_style, old_rate, old_pitch
        # Unicode punctuation normalisation
        self.assertEqual(
            av._cache_key("azure", "en-GB-RyanNeural", "It\u2019s \u201cfine\u201d \u2014 ok\u2026"),
            av._cache_key("azure", "en-GB-RyanNeural", "It's \"fine\" - ok..."),
        )

    def test_cache_miss_then_hit_shared_across_licences(self):
        key_a = self._licence()
        key_b = self._licence()
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        r1 = self._tts(key_a)
        self.assertEqual(r1.status_code, 200, r1.text)
        self.assertEqual(r1.headers["x-voice-cache"], "miss")
        self.assertEqual(len(self.calls), 1)
        self.assertGreaterEqual(float(r1.headers["x-voice-latency-ms"]), 0.0)
        # same phrase, other licence, extra whitespace: real cache hit, provider not called again
        r2 = self._tts(key_b, text="  " + TEXT.replace(". ", ".   ") + "  ")
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.headers["x-voice-cache"], "hit")
        self.assertEqual(r1.content, r2.content)
        self.assertEqual(len(self.calls), 1)
        self.assertIn("x-voice-cache-age", r2.headers)
        st = self._stats().json()
        self.assertEqual(st["counts"]["tts_requests"], 2)
        self.assertEqual(st["counts"]["tts_hits"], 1)
        self.assertEqual(st["counts"]["tts_misses"], 1)
        self.assertEqual(st["counts"]["synth_ok"], 1)
        self.assertEqual(st["cache"]["entries"], 1)
        self.assertGreater(st["latency_ms"]["miss_last"], 0.0)
        self.assertGreater(st["latency_ms"]["hit_last"], 0.0)
        # a second licence sees the same phrase as a hit too; remaining budget for key_b unchanged by the hit
        r3 = self._tts(key_b)
        self.assertEqual(r3.headers["x-voice-cache"], "hit")
        self.assertEqual(self._stats().json()["counts"]["tts_hits"], 2)
        self.assertEqual(len(self.calls), 1)

    def test_lru_eviction_by_entries(self):
        os.environ["VOICE_CACHE_MAX_ENTRIES"] = "2"
        key = self._licence()
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        for i in range(3):
            r = self._tts(key, text="Phrase number %d for the cache." % i)
            self.assertEqual(r.status_code, 200, r.text)
            time.sleep(0.02)
        self.assertEqual(len(self.calls), 3)
        conn = sqlite3.connect(str(self.db))
        keys = [row[0] for row in conn.execute("SELECT cache_key FROM voice_cache ORDER BY last_used_at ASC")]
        conn.close()
        k0 = av._cache_key("azure", "en-GB-RyanNeural", "Phrase number 0 for the cache.")
        k1 = av._cache_key("azure", "en-GB-RyanNeural", "Phrase number 1 for the cache.")
        k2 = av._cache_key("azure", "en-GB-RyanNeural", "Phrase number 2 for the cache.")
        self.assertEqual(len(keys), 2)
        self.assertNotIn(k0, keys)
        self.assertEqual(keys, [k1, k2])
        self.assertEqual(self._stats().json()["counts"]["cache_evictions"], 1)
        # touch k1 (hit) -> k2 becomes least recently used; adding a 4th phrase evicts k2, keeps k1
        self.assertEqual(self._tts(key, text="Phrase number 1 for the cache.").headers["x-voice-cache"], "hit")
        time.sleep(0.02)
        self.assertEqual(self._tts(key, text="Phrase number 3 for the cache.").status_code, 200)
        self.assertEqual(self._tts(key, text="Phrase number 1 for the cache.").headers["x-voice-cache"], "hit")
        # phrase 2 is not cached any more (it was evicted by phrase 3), so a request is a miss and
        # evicts phrase 3 (least recently used); phrase 1 is still a hit.
        self.assertEqual(self._tts(key, text="Phrase number 2 for the cache.").headers["x-voice-cache"], "miss")
        self.assertEqual(self._tts(key, text="Phrase number 1 for the cache.").headers["x-voice-cache"], "hit")
        self.assertEqual(self._tts(key, text="Phrase number 3 for the cache.").headers["x-voice-cache"], "miss")

    def test_lru_eviction_by_bytes(self):
        os.environ["VOICE_CACHE_MAX_BYTES"] = str(len(WAV) * 2 + 10)
        key = self._licence()
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        for i in range(3):
            self.assertEqual(self._tts(key, text="Bytes phrase %d." % i).status_code, 200)
            time.sleep(0.02)
        conn = sqlite3.connect(str(self.db))
        n, total = conn.execute("SELECT COUNT(*), COALESCE(SUM(size_bytes),0) FROM voice_cache").fetchone()
        conn.close()
        self.assertEqual(n, 2)
        self.assertLessEqual(total, len(WAV) * 2 + 10)
        self.assertEqual(self._stats().json()["counts"]["cache_evictions"], 1)

    def test_cache_survives_restart(self):
        key = self._licence()
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        self.assertEqual(self._tts(key).headers["x-voice-cache"], "miss")
        self.assertEqual(len(self.calls), 1)
        # simulate a process restart: drop every in-memory handle and rebuild the app client
        av._ready.clear()
        av._reset_env_cache()
        av._licence_limiter._hits.clear()
        client2 = TestClient(self.app)
        r = client2.post("/api/voice/tts", headers={"X-Licence-Key": key}, json={"text": TEXT, "voice": AZURE})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["x-voice-cache"], "hit")
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(av._parse_env_file(self.envfile)["AZURE_SPEECH_KEY"], "test-key-azure")

    def test_revoked_expired_flag_off_and_bad_key_get_no_audio(self):
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        revoked = self._licence(status="revoked")
        expired = self._licence(expires_in=-10)
        wrong = self._licence(flags=("pro.career",))
        fo_only = self._licence(flags=("pro.first_officer",))
        active = self._licence()
        self.assertEqual(self._tts(revoked).status_code, 403)
        self.assertEqual(self._tts(revoked).json()["detail"], "revoked")
        self.assertEqual(self._tts(expired).json()["detail"], "expired")
        self.assertEqual(self._tts(wrong).json()["detail"], "flag_off")
        self.assertEqual(self._tts("OR-NOPE-0000-0000-0000").status_code, 403)
        self.assertEqual(self.client.post("/api/voice/tts", json={"text": TEXT, "voice": AZURE}).status_code, 403)
        self.assertEqual(self._voices(revoked).status_code, 403)
        # cabin pack needs pro.voice.cloud itself
        r = self._tts(fo_only, pack="skyline_uk", voice="")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["detail"], "flag_off")
        self.assertEqual(self.calls, [])
        self.assertEqual(self._tts(active).status_code, 200)
        self.assertEqual(self._tts(active, pack="skyline_uk", voice="").status_code, 200)
        self.assertEqual(len(self.calls), 2)
        # pack uses the primary provider voice
        self.assertEqual(self._stats().json()["counts"]["synth_ok"], 2)

    def test_unknown_voice_pack_and_bad_text(self):
        key = self._licence()
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        r = self._tts(key, voice="azure:DoesNotExistNeural")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["detail"], "unknown_voice")
        r = self._tts(key, pack="nope", voice="")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["detail"], "unknown_pack")
        self.assertEqual(self._tts(key, text="   ").json()["detail"], "bad_text")
        self.assertEqual(self.client.post("/api/voice/tts", headers={"X-Licence-Key": key}, json={"text": TEXT}).status_code, 400)

    def test_rate_limit_90_per_minute(self):
        key = self._licence()
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        self.assertEqual(self._tts(key).status_code, 200)  # one synthesis; the rest are free cache hits
        for i in range(89):
            r = self._tts(key)
            self.assertEqual(r.status_code, 200, "request %d failed" % (i + 2))
        r = self._tts(key)
        self.assertEqual(r.status_code, 429)
        self.assertEqual(r.json()["detail"], "rate_limited")
        self.assertEqual(r.headers.get("retry-after"), "60")

    def test_fair_use_cap_per_licence_and_hits_stay_free(self):
        os.environ["VOICE_FAIR_USE_DAILY_CHARS"] = "50"
        key = self._licence()
        other = self._licence()
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        first = "First phrase is here."
        second = "Second phrase is here."
        r1 = self._tts(key, text=first)
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.headers["x-voice-fair-use-remaining"], str(50 - len(first)))
        r2 = self._tts(key, text=second)
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.headers["x-voice-fair-use-remaining"], str(50 - len(first) - len(second)))
        r3 = self._tts(key, text="Third phrase goes over the cap.")  # 30 chars -> over
        self.assertEqual(r3.status_code, 429)
        self.assertEqual(r3.json()["detail"], "fair_use_cap")
        self.assertGreater(int(r3.headers["retry-after"]), 0)
        self.assertEqual(len(self.calls), 2)
        # cache hits stay free, even at the cap
        r4 = self._tts(key, text=first)
        self.assertEqual(r4.status_code, 200)
        self.assertEqual(r4.headers["x-voice-cache"], "hit")
        self.assertEqual(r4.headers["x-voice-fair-use-remaining"], str(50 - len(first) - len(second)))
        # another licence has its own budget
        self.assertEqual(self._tts(other, text="Third phrase goes over the cap.").status_code, 200)
        st = self._stats().json()
        self.assertEqual(st["counts"]["fair_use_rejected"], 1)
        self.assertEqual(st["counts"]["synth_ok"], 3)
        self.assertEqual(st["counts"]["tts_hits"], 1)

    def test_provider_failure_is_502_and_does_not_charge_fair_use(self):
        key = self._licence()
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        av._post = lambda url, headers, body, timeout=15.0: (500, {}, b"")
        r = self._tts(key)
        self.assertEqual(r.status_code, 502)
        self.assertEqual(r.json()["detail"], "provider_error")
        st = self._stats().json()
        self.assertEqual(st["counts"]["synth_fail"], 1)
        self.assertEqual(st["counts"]["synth_ok"], 0)
        conn = sqlite3.connect(str(self.db))
        used = conn.execute("SELECT COALESCE(SUM(chars),0) FROM voice_usage").fetchone()[0]
        conn.close()
        self.assertEqual(used, 0)
        self.assertEqual(self._stats().json()["counts"]["tts_misses"], 1)

    def test_stats_endpoint_auth(self):
        key = self._licence()
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        self.assertEqual(self._stats().status_code, 200)
        self.assertIn(self._stats(token="wrong").status_code, (401, 403))
        self.assertIn(self._stats(token=None).status_code, (401, 403))
        os.environ.pop("ADMIN_API_TOKEN", None)
        self.assertEqual(self._stats().status_code, 404)
        os.environ["ADMIN_API_TOKEN"] = "admin-test-token-052"
        body = self._stats(token="admin-test-token-052").json()
        self.assertEqual(body["counts"]["tts_requests"], 0)

    def test_key_never_leaks_into_responses_stats_or_logs(self):
        secret = "azure-secret-key-do-not-leak-052"
        key = self._licence()
        self._env(AZURE_SPEECH_KEY=secret, ELEVENLABS_API_KEY="eleven-secret-052")
        records = []

        class Capture(logging.Handler):
            def emit(self, record):
                records.append(self.format(record))

        handler = Capture()
        root = logging.getLogger()
        root.addHandler(handler)
        old_level = root.level
        root.setLevel(logging.DEBUG)
        try:
            views = self._voices(key)
            miss = self._tts(key)
            hit = self._tts(key)
            stats = self._stats()
            bad = self._tts(key, voice="azure:Nope")
            self.assertEqual(self._tts(self._licence(status="revoked")).status_code, 403)
        finally:
            root.removeHandler(handler)
            root.setLevel(old_level)
        blobs = [views.text, str(views.headers), miss.content[:64].hex(), str(miss.headers), hit.text,
                 stats.text, bad.text]
        for blob in blobs:
            self.assertNotIn(secret, blob)
            self.assertNotIn("eleven-secret-052", blob)
        joined = "\n".join(records)
        self.assertNotIn(secret, joined)
        self.assertNotIn("eleven-secret-052", joined)
        # the provider received the key in its header, as the only place it belongs
        self.assertEqual(self.calls[0]["headers"]["Ocp-Apim-Subscription-Key"], secret)

    def test_oversized_text_rejected(self):
        key = self._licence()
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        r = self._tts(key, text="A" * (av.MAX_TEXT + 1))
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["detail"], "bad_text")
        self.assertEqual(self.calls, [])
        self.assertEqual(self._tts(key, text="A" * av.MAX_TEXT).status_code, 200)

    # -- round 0.55.0: optional Azure style/rate/pitch, new voices, hidden HD ----

    def test_rate_option_changes_ssml_cache_and_headers(self):
        key = self._licence()
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        base = self._tts(key)
        self.assertEqual(base.status_code, 200, base.text)
        self.assertEqual(base.headers["x-voice-rate"], "-4%")
        self.assertEqual(base.headers["x-voice-style"], "neutral")
        self.assertEqual(base.headers["x-voice-pitch"], "+0Hz")
        self.assertIn("<prosody rate='-4%'>", self.calls[-1]["body"].decode("utf-8"))
        # explicit -4% resolves to the default profile: same SSML and a cache hit
        same = self._tts(key, rate="-4%")
        self.assertEqual(same.status_code, 200, same.text)
        self.assertEqual(same.headers["x-voice-cache"], "hit")
        self.assertEqual(len(self.calls), 1)
        # 0% is a new synthesis and a new SSML with no pitch attribute
        zero = self._tts(key, rate="0%")
        self.assertEqual(zero.status_code, 200, zero.text)
        self.assertEqual(zero.headers["x-voice-cache"], "miss")
        self.assertEqual(zero.headers["x-voice-rate"], "0%")
        ssml = self.calls[-1]["body"].decode("utf-8")
        self.assertIn("<prosody rate='0%'>", ssml)
        self.assertNotIn("pitch", ssml.lower())
        # signed zero and spacing normalise to 0%
        self.assertEqual(self._tts(key, rate=" +0% ").headers["x-voice-rate"], "0%")
        self.assertEqual(len(self.calls), 2)
        # positive rate keeps its sign in the SSML
        plus = self._tts(key, rate="+5%")
        self.assertEqual(plus.status_code, 200, plus.text)
        self.assertIn("<prosody rate='+5%'>", self.calls[-1]["body"].decode("utf-8"))
        # the cached row carries the resolved profile
        conn = sqlite3.connect(str(self.db))
        row = conn.execute(
            "SELECT style, rate, pitch FROM voice_cache WHERE cache_key=?",
            (av._cache_key("azure", "en-GB-RyanNeural", av._normalise_text(TEXT), None, "0%"),),
        ).fetchone()
        conn.close()
        self.assertEqual(row, ("neutral", "0%", "+0Hz"))
        for bad in ("-21%", "+101%", "-25%", "5", "%", "fast", "-4", 5, True):
            r = self._tts(key, text="Rate check.", rate=bad)
            self.assertEqual(r.status_code, 400, "%r accepted" % (bad,))
            self.assertEqual(r.json()["detail"], "bad_rate")
        self.assertEqual(self._tts(key, text="Rate check.", rate="+20%").status_code, 200)
        self.assertEqual(self._tts(key, text="Rate check.", rate="-20%").status_code, 200)
        # round 3: the Azure rate ceiling rose to +100% so Azure voices can match the ElevenLabs pace
        high = self._tts(key, text="Rate check.", rate="+35%")
        self.assertEqual(high.status_code, 200, high.text)
        self.assertIn("<prosody rate='+35%'>", self.calls[-1]["body"].decode("utf-8"))
        self.assertEqual(self._tts(key, text="Rate check.", rate="+40%").status_code, 200)
        top = self._tts(key, text="Rate check.", rate="+100%")
        self.assertEqual(top.status_code, 200, top.text)
        self.assertIn("<prosody rate='+100%'>", self.calls[-1]["body"].decode("utf-8"))

    def test_first_officer_nationality_voices_listed_and_accepted(self):
        key = self._licence()
        self._env(AZURE_SPEECH_KEY="test-key-azure", ELEVENLABS_API_KEY="test-key-eleven")
        body = self._voices(key).json()
        ids = [v["id"] for v in body["voices"]]
        # the four new ElevenLabs first officer voices are listed for the picker
        for voice_id in ("elevenlabs:bz9ZKXGSEr9POXBEKWV6", "elevenlabs:zc6OVIjixzOZm19Nn27u",
                         "elevenlabs:JT6JlLsNCIFkPtexGwcM"):
            self.assertIn(voice_id, ids)
        # round 3: Shivani and Neerja are gone from the catalogue; Alisha and Ananya are hidden alternatives
        for voice_id in ("elevenlabs:j82rLDtCRC2ARXPn5CQB", "azure:en-IN-NeerjaIndicNeural", "azure:en-IN-NeerjaNeural"):
            self.assertNotIn(voice_id, ids)
            gone = self._tts(key, text="Removed voice.", voice=voice_id)
            self.assertEqual(gone.status_code, 400, voice_id)
            self.assertEqual(gone.json()["detail"], "unknown_voice")
        self.assertNotIn("elevenlabs:ftDdhfYtmfGP0tFlBYA1", ids)
        self.assertNotIn("azure:en-IN-AnanyaNeural", ids)
        # the four new Azure accents stay hidden from /voices but /tts accepts them exactly
        cases = (
            ("azure:es-ES-XimenaMultilingualNeural", "es-ES", "XimenaMultilingualNeural"),
            ("azure:en-US-LewisMultilingualNeural", "en-US", "LewisMultilingualNeural"),
            ("azure:en-IN-AnanyaNeural", "en-IN", "AnanyaNeural"),
            ("azure:en-GB-EthanNeural", "en-GB", "EthanNeural"),
        )
        for voice_id, lang, name in cases:
            self.assertNotIn(voice_id, ids)
            r = self._tts(key, text="Nationality check.", voice=voice_id)
            self.assertEqual(r.status_code, 200, "%s: %s" % (voice_id, r.text))
            self.assertEqual(r.headers["x-voice-voice"], voice_id.split(":", 1)[1])
            ssml = self.calls[-1]["body"].decode("utf-8")
            self.assertIn("xml:lang='%s'" % lang, ssml)
            self.assertIn("name='%s'" % voice_id.split(":", 1)[1], ssml)

    def test_role_voices_listed_and_language_ssml(self):
        key = self._licence()
        self._env(AZURE_SPEECH_KEY="test-key-azure", ELEVENLABS_API_KEY="test-key-eleven")
        body = self._voices(key).json()
        ids = [v["id"] for v in body["voices"]]
        # the two new role ElevenLabs voices are listed for the picker
        self.assertIn("elevenlabs:rIJLAEbZtTuf9dMdQv5G", ids)
        self.assertIn("elevenlabs:tMIUJmi6IZdUQ0uSyjWu", ids)
        # Conrad is hidden from /voices but accepted by /tts; each role voice gets its own SSML language
        self.assertNotIn("azure:de-DE-ConradNeural", ids)
        cases = (
            ("azure:de-DE-ConradNeural", "de-DE"),
            ("azure:es-ES-ElviraNeural", "es-ES"),
            ("azure:en-GB-RyanNeural", "en-GB"),
        )
        for voice_id, lang in cases:
            r = self._tts(key, text="Rollenprobe.", voice=voice_id)
            self.assertEqual(r.status_code, 200, "%s: %s" % (voice_id, r.text))
            ssml = self.calls[-1]["body"].decode("utf-8")
            self.assertIn("xml:lang='%s'" % lang, ssml)
            self.assertIn("name='%s'" % voice_id.split(":", 1)[1], ssml)
        r = self._tts(key, text="Rollenprobe.", voice="elevenlabs:rIJLAEbZtTuf9dMdQv5G", speed=1.12)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.headers["x-voice-speed"], "1.12")

    def test_elevenlabs_speed_option_body_cache_and_errors(self):
        key = self._licence()
        self._env(ELEVENLABS_API_KEY="test-key-eleven")
        voice = "elevenlabs:bz9ZKXGSEr9POXBEKWV6"
        base = self._tts(key, text="Speed check.", voice=voice)
        self.assertEqual(base.status_code, 200, base.text)
        self.assertEqual(base.headers["x-voice-speed"], "")
        self.assertNotIn("speed", json.loads(self.calls[-1]["body"])["voice_settings"])
        fast = self._tts(key, text="Speed check.", voice=voice, speed=1.12)
        self.assertEqual(fast.status_code, 200, fast.text)
        self.assertEqual(fast.headers["x-voice-cache"], "miss")
        self.assertEqual(fast.headers["x-voice-speed"], "1.12")
        self.assertEqual(json.loads(self.calls[-1]["body"])["voice_settings"]["speed"], 1.12)
        self.assertNotEqual(av._cache_key("elevenlabs", "bz9ZKXGSEr9POXBEKWV6", "Speed check.", model="eleven_flash_v2_5"),
                            av._cache_key("elevenlabs", "bz9ZKXGSEr9POXBEKWV6", "Speed check.", model="eleven_flash_v2_5", speed="1.12"))
        # the same speed in string form is a cache hit (no second provider call)
        calls_before = len(self.calls)
        again = self._tts(key, text="Speed check.", voice=voice, speed="1.12")
        self.assertEqual(again.headers["x-voice-cache"], "hit")
        self.assertEqual(len(self.calls), calls_before)
        # 1.0 is the provider default and reuses the plain cache key
        default = self._tts(key, text="Speed check.", voice=voice, speed=1.0)
        self.assertEqual(default.headers["x-voice-cache"], "hit")
        self.assertEqual(len(self.calls), calls_before)
        for bad in (0.69, 1.21, "fast", True, 0, 2):
            r = self._tts(key, text="Speed check.", voice=voice, speed=bad)
            self.assertEqual(r.status_code, 400, "%r accepted" % (bad,))
            self.assertEqual(r.json()["detail"], "bad_speed")
        # speed is an ElevenLabs field only
        self._env(AZURE_SPEECH_KEY="test-key-azure", ELEVENLABS_API_KEY="test-key-eleven")
        r = self._tts(key, text="Speed check.", voice=AZURE, speed=1.1)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["detail"], "bad_speed")
        self.assertEqual(self._tts(key, text="Speed check.", voice=voice, speed=0.70).status_code, 200)
        self.assertEqual(self._tts(key, text="Speed check.", voice=voice, speed=1.20).status_code, 200)

    def test_prewarm_accepts_elevenlabs_speed_and_shares_the_cache_key(self):
        key = self._licence()
        self._env(AZURE_SPEECH_KEY="test-key-azure", ELEVENLABS_API_KEY="test-key-eleven")
        voice = "elevenlabs:zc6OVIjixzOZm19Nn27u"
        pre = self._prewarm("Prewarm speed check.", voice=voice, model="routine", speed=1.12)
        self.assertEqual(pre.status_code, 200, pre.text)
        self.assertEqual(pre.headers["x-voice-speed"], "1.12")
        self.assertEqual(json.loads(self.calls[-1]["body"])["voice_settings"]["speed"], 1.12)
        calls_before = len(self.calls)
        tts = self._tts(key, text="Prewarm speed check.", voice=voice, model="routine", speed=1.12)
        self.assertEqual(tts.status_code, 200, tts.text)
        self.assertEqual(tts.headers["x-voice-cache"], "hit")
        self.assertEqual(len(self.calls), calls_before)
        bad = self._prewarm("Prewarm speed check.", voice=voice, speed=1.5)
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(bad.json()["detail"], "bad_speed")

    def test_pitch_option_changes_ssml_and_cache(self):
        key = self._licence()
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        base = self._tts(key, text="Pitch check.")
        self.assertEqual(base.status_code, 200, base.text)
        self.assertNotIn("pitch='", self.calls[-1]["body"].decode("utf-8").lower())
        up = self._tts(key, text="Pitch check.", pitch="+2Hz")
        self.assertEqual(up.status_code, 200, up.text)
        self.assertEqual(up.headers["x-voice-cache"], "miss")
        self.assertEqual(up.headers["x-voice-pitch"], "+2Hz")
        ssml = self.calls[-1]["body"].decode("utf-8")
        self.assertIn("<prosody rate='-4%' pitch='+2Hz'>", ssml)
        self.assertNotIn("express-as", ssml.lower())
        down = self._tts(key, text="Pitch check.", pitch="-2Hz")
        self.assertEqual(down.status_code, 200, down.text)
        self.assertIn("<prosody rate='-4%' pitch='-2Hz'>", self.calls[-1]["body"].decode("utf-8"))
        # +0Hz is the default: same cache key as the plain request
        same = self._tts(key, text="Pitch check.", pitch="+0Hz")
        self.assertEqual(same.headers["x-voice-cache"], "hit")
        self.assertEqual(same.headers["x-voice-pitch"], "+0Hz")
        self.assertEqual(len(self.calls), 3)
        for bad in ("+21Hz", "-25Hz", "2", "+2%", "2st", "high", 2):
            r = self._tts(key, text="Pitch check.", pitch=bad)
            self.assertEqual(r.status_code, 400, "%r accepted" % (bad,))
            self.assertEqual(r.json()["detail"], "bad_pitch")

    def test_style_option_only_for_supported_azure_voices(self):
        key = self._licence()
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        base = self._tts(key, text="Style check.")
        self.assertEqual(base.status_code, 200, base.text)
        self.assertNotIn("mstts", self.calls[-1]["body"].decode("utf-8").lower())
        chat = self._tts(key, text="Style check.", style="chat")
        self.assertEqual(chat.status_code, 200, chat.text)
        self.assertEqual(chat.headers["x-voice-cache"], "miss")
        self.assertEqual(chat.headers["x-voice-style"], "chat")
        ssml = self.calls[-1]["body"].decode("utf-8")
        self.assertIn("xmlns:mstts='http://www.w3.org/2001/mstts'", ssml)
        self.assertIn("<mstts:express-as style='chat'><prosody rate='-4%'>", ssml)
        self.assertIn("name='en-GB-RyanNeural'", ssml)
        self.assertIn("xml:lang='en-GB'", ssml)
        self.assertTrue(ssml.startswith("<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis'"))
        self.assertLess(ssml.index("express-as"), ssml.index("<prosody"))
        # style + rate + pitch together, and a hit returns the same headers
        combo = self._tts(key, text="Style check.", style="Chat", rate="0%", pitch="+2Hz")
        self.assertEqual(combo.status_code, 200, combo.text)
        self.assertEqual(combo.headers["x-voice-style"], "chat")
        self.assertEqual(combo.headers["x-voice-rate"], "0%")
        self.assertEqual(combo.headers["x-voice-pitch"], "+2Hz")
        ssml = self.calls[-1]["body"].decode("utf-8")
        self.assertIn("<mstts:express-as style='chat'><prosody rate='0%' pitch='+2Hz'>", ssml)
        again = self._tts(key, text="Style check.", style="chat", rate="0%", pitch="+2Hz")
        self.assertEqual(again.headers["x-voice-cache"], "hit")
        self.assertEqual(again.headers["x-voice-style"], "chat")
        self.assertEqual(again.headers["x-voice-rate"], "0%")
        self.assertEqual(again.headers["x-voice-pitch"], "+2Hz")
        # neutral is the default: same SSML and cache key as the plain request
        neutral = self._tts(key, text="Style check.", style="neutral")
        self.assertEqual(neutral.status_code, 200, neutral.text)
        self.assertEqual(neutral.headers["x-voice-cache"], "hit")
        self.assertEqual(len(self.calls), 3)
        # a voice without that style, an unknown style and a non-string are rejected
        for voice, style in (("azure:en-GB-ThomasNeural", "chat"), (AZURE, "newscast"), (AZURE, "bogus")):
            r = self._tts(key, text="Style check.", voice=voice, style=style)
            self.assertEqual(r.status_code, 400, "%s %s" % (voice, style))
            self.assertEqual(r.json()["detail"], "unsupported_style")
        self.assertEqual(self._tts(key, text="Style check.", style=5).status_code, 400)
        self.assertEqual(len(self.calls), 3)
        # styles reported on /voices come from the same map
        body = self._voices(key).json()
        by_id = {v["id"]: v for v in body["voices"]}
        self.assertEqual(by_id[AZURE]["styles"], ["cheerful", "chat"])
        self.assertEqual(by_id["azure:en-US-AndrewNeural"]["styles"], [])
        self.assertEqual(body["options"], {"rate_percent": [-20, 100], "pitch_hz": [-20, 20]})

    def test_options_rejected_for_elevenlabs_and_packs(self):
        key = self._licence()
        self._env(AZURE_SPEECH_KEY="test-key-azure", ELEVENLABS_API_KEY="test-key-eleven")
        eleven = "elevenlabs:Xb7hH8MSUJpSbSDYk0k2"
        for extra in ({"style": "chat"}, {"rate": "0%"}, {"pitch": "+2Hz"}):
            r = self._tts(key, voice=eleven, **extra)
            self.assertEqual(r.status_code, 400, extra)
            self.assertEqual(r.json()["detail"], "bad_request")
            r = self._tts(key, pack="skyline_uk", voice="", **extra)
            self.assertEqual(r.status_code, 400, extra)
            self.assertEqual(r.json()["detail"], "bad_request")
        self.assertEqual(self.calls, [])
        # the same ElevenLabs voice still works without options
        r = self._tts(key, voice=eleven)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.headers["x-voice-style"], "neutral")
        self.assertEqual(r.headers["x-voice-rate"], "-4%")
        self.assertEqual(r.headers["x-voice-pitch"], "+0Hz")

    def test_unlisted_candidate_and_hd_voices(self):
        key = self._licence()
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        body = self._voices(key).json()
        ids = [v["id"] for v in body["voices"]]
        # /voices lists the 19 remaining voices of 0.52.0 (Neerja dropped in round 3) plus the 3 promoted backups
        self.assertEqual(len(ids), 22)
        self.assertIn(AZURE, ids)
        for promoted in ("azure:en-GB-OllieMultilingualNeural", "azure:en-US-AndrewMultilingualNeural",
                         "azure:en-US-BrianMultilingualNeural"):
            self.assertIn(promoted, ids)
        unlisted = ("azure:en-GB-ThomasNeural", "azure:en-GB-OliverNeural",
                    "azure:en-GB-Ryan:DragonHDLatestNeural", "azure:en-GB-Ollie:DragonHDLatestNeural")
        for voice_id in unlisted:
            self.assertNotIn(voice_id, ids)
        self.assertFalse(any("DragonHD" in i for i in ids))
        self.assertTrue(all("hidden" not in v for v in body["voices"]))
        by_id = {v["id"]: v for v in body["voices"]}
        self.assertEqual(by_id[AZURE]["styles"], ["cheerful", "chat"])
        self.assertEqual(by_id["azure:en-GB-SoniaNeural"]["styles"], ["cheerful", "sad"])
        self.assertEqual(body["options"], {"rate_percent": [-20, 100], "pitch_hz": [-20, 20]})
        # every unlisted candidate is accepted by /tts when named exactly, with its own locale + voice name
        cases = (
            ("azure:en-GB-ThomasNeural", "en-GB"),
            ("azure:en-GB-OliverNeural", "en-GB"),
            ("azure:en-GB-Ryan:DragonHDLatestNeural", "en-GB"),
            ("azure:en-GB-Ollie:DragonHDLatestNeural", "en-GB"),
        )
        for voice_id, lang in cases:
            r = self._tts(key, text="Candidate check.", voice=voice_id)
            self.assertEqual(r.status_code, 200, "%s: %s" % (voice_id, r.text))
            self.assertEqual(r.headers["x-voice-cache"], "miss")
            name = voice_id.split(":", 1)[1]
            self.assertEqual(r.headers["x-voice-voice"], name)
            ssml = self.calls[-1]["body"].decode("utf-8")
            self.assertIn("name='%s'" % name, ssml)
            self.assertIn("xml:lang='%s'" % lang, ssml)
            self.assertIn("<prosody rate='-4%'>", ssml)
        # voices with no live styles reject chat; the multilingual voice accepts its own style
        for voice_id in ("azure:en-GB-ThomasNeural", "azure:en-GB-Ollie:DragonHDLatestNeural"):
            r = self._tts(key, text="Candidate check.", voice=voice_id, style="chat")
            self.assertEqual(r.status_code, 400, voice_id)
            self.assertEqual(r.json()["detail"], "unsupported_style")
        r = self._tts(key, text="Multi check.", voice="azure:en-US-AndrewMultilingualNeural", style="empathetic", rate="0%")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("<mstts:express-as style='empathetic'><prosody rate='0%'>", self.calls[-1]["body"].decode("utf-8"))
        self.assertIn("xml:lang='en-US'", self.calls[-1]["body"].decode("utf-8"))
        # a rate override works on an HD voice
        r = self._tts(key, text="HD check.", voice="azure:en-GB-Ollie:DragonHDLatestNeural", rate="0%")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("<prosody rate='0%'>", self.calls[-1]["body"].decode("utf-8"))

    # -- round 0.56.0: role voice map voices stay hidden and are served by /tts ----

    def test_round_056_map_voices_are_hidden_and_accepted(self):
        key = self._licence()
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        ids = [v["id"] for v in self._voices(key).json()["voices"]]
        # /voices lists the 19 remaining voices of 0.52.0 (Neerja dropped in round 3) plus the 3 promoted backups
        self.assertEqual(len(ids), 22)
        for promoted in ("azure:en-GB-OllieMultilingualNeural", "azure:en-US-AndrewMultilingualNeural",
                         "azure:en-US-BrianMultilingualNeural"):
            self.assertIn(promoted, ids)
        new_voices = (
            ("azure:en-AU-WilliamMultilingualNeural", "en-AU"),
            ("azure:en-IE-ConnorNeural", "en-IE"),
            ("azure:en-NZ-MitchellNeural", "en-NZ"),
            ("azure:en-SG-WayneNeural", "en-SG"),
            ("azure:de-DE-FlorianMultilingualNeural", "de-DE"),
            ("azure:fr-FR-VivienneMultilingualNeural", "fr-FR"),
            ("azure:es-ES-TristanMultilingualNeural", "es-ES"),
            ("azure:it-IT-GiuseppeMultilingualNeural", "it-IT"),
        )
        for voice_id, lang in new_voices:
            self.assertNotIn(voice_id, ids)
            r = self._tts(key, text="Role voice check.", voice=voice_id)
            self.assertEqual(r.status_code, 200, "%s: %s" % (voice_id, r.text))
            name = voice_id.split(":", 1)[1]
            self.assertEqual(r.headers["x-voice-voice"], name)
            ssml = self.calls[-1]["body"].decode("utf-8")
            self.assertIn("name='%s'" % name, ssml)
            self.assertIn("xml:lang='%s'" % lang, ssml)
            # default profile, so the cache key is the unchanged 0.52.0 default key
            self.assertIn("<prosody rate='-4%'>", ssml)
            self.assertNotIn("express-as", ssml)
        self.assertFalse(any("DragonHD" in i for i in ids))

    def test_round_056_app_voice_map_is_served_by_the_catalogue(self):
        # Local repo runs only (the relay container has no app data folder): every voice
        # in data/voice_map.json must exist in the relay catalogue and be standard/multilingual.
        root = Path(__file__).resolve().parents[2] / "src" / "OpsRoom" / "data" / "voice_map.json"
        if not root.exists():
            self.skipTest("app voice_map.json not present in this checkout")
        import json as _json
        data = _json.loads(root.read_text(encoding="utf-8"))
        voices = list(data["first_officer"]) + list(data["cabin_crew"]) + list(data["ground"].values())
        self.assertGreaterEqual(len(voices), 8)
        self.assertLessEqual(len(set(voices)), 20)
        by_id = {"%s:%s" % (v["provider"], v["voice"]): v for v in av.VOICES}
        for voice_id in voices:
            self.assertTrue(voice_id.startswith("azure:"), voice_id)
            self.assertNotIn("DragonHD", voice_id)
            self.assertIn(voice_id, by_id, voice_id)
        # role sets are disjoint
        fo, cabin, ground = set(data["first_officer"]), set(data["cabin_crew"]), set(data["ground"].values())
        self.assertFalse(fo & cabin)
        self.assertFalse(fo & ground)
        self.assertFalse(cabin & ground)
        for locale in data["ground"]:
            self.assertIn(locale, set(data["airport_locale"].values()) | set(data["airline_locale"].values()) | {data["default_locale"]})


    # -- round 0.55.0 addendum 3: large persistent cache + admin prewarm ----------

    def test_cache_defaults_hold_the_whole_bank(self):
        self._licence()
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        st = self._stats().json()
        self.assertEqual(st["cache"]["max_entries"], 50000)
        self.assertEqual(st["cache"]["max_bytes"], 4 * 1024 * 1024 * 1024)
        self.assertEqual(st["cache"]["prune_days"], 30)
        self.assertEqual(st["cache"]["pinned_entries"], 0)
        self.assertEqual(st["prewarm"]["min_interval_ms"], 3200)
        self.assertEqual(st["prewarm"]["retries"], 2)
        self.assertEqual(st["prewarm"]["retry_base_ms"], 10000)
        self.assertEqual(st["prewarm"]["counts"], {
            "prewarm_requests": 0, "prewarm_hits": 0, "prewarm_misses": 0, "prewarm_synth_ok": 0,
            "prewarm_synth_fail": 0, "prewarm_retries": 0,
        })
        # both limits are env overridable
        os.environ["VOICE_CACHE_MAX_ENTRIES"] = "1234"
        os.environ["VOICE_CACHE_MAX_BYTES"] = str(512 * 1024 * 1024)
        st = self._stats().json()
        self.assertEqual(st["cache"]["max_entries"], 1234)
        self.assertEqual(st["cache"]["max_bytes"], 512 * 1024 * 1024)

    def test_prewarm_requires_admin_token(self):
        self._env(AZURE_SPEECH_KEY="test-key-azure", VOICE_PREWARM_MIN_INTERVAL_MS="0")
        no_token = self.client.post("/api/voice/prewarm", json={"text": TEXT, "voice": AZURE})
        self.assertEqual(no_token.status_code, 401)
        wrong = self._prewarm(TEXT, token="wrong-token")
        self.assertEqual(wrong.status_code, 401)
        # a licence key alone is not accepted on the prewarm path
        key = self._licence()
        r = self.client.post("/api/voice/prewarm", headers={"X-Licence-Key": key}, json={"text": TEXT, "voice": AZURE})
        self.assertEqual(r.status_code, 401)
        self.assertEqual(self.calls, [])
        self.assertIsNone(self._prewarm_row(TEXT))
        os.environ.pop("ADMIN_API_TOKEN", None)
        self.assertEqual(self._prewarm(TEXT).status_code, 404)

    def test_prewarm_stores_phrase_and_normal_tts_is_a_free_hit(self):
        # fair-use cap far below the phrase length and no licence row at all: prewarm must not care
        os.environ["VOICE_FAIR_USE_DAILY_CHARS"] = "50"
        os.environ["VOICE_PREWARM_MIN_INTERVAL_MS"] = "0"
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        r = self._prewarm(TEXT)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.headers["x-voice-cache"], "miss")
        self.assertEqual(r.headers["x-voice-prewarm"], "synth")
        self.assertEqual(r.headers["x-voice-pinned"], "1")
        self.assertEqual(r.headers["x-voice-provider"], "azure")
        self.assertEqual(r.headers["x-voice-voice"], "en-GB-RyanNeural")
        self.assertEqual(r.headers["x-voice-style"], "neutral")
        self.assertEqual(r.headers["x-voice-rate"], "-4%")
        self.assertEqual(r.headers["x-voice-pitch"], "+0Hz")
        self.assertEqual(r.headers["x-voice-format"], "wav")
        self.assertEqual(r.content, WAV)
        self.assertEqual(len(self.calls), 1)
        self.assertGreater(len(TEXT), 50)
        row = self._prewarm_row(TEXT)
        self.assertEqual(row, (1, 0, len(TEXT), len(WAV), "neutral", "-4%", "+0Hz"))
        st = self._stats().json()
        self.assertEqual(st["prewarm"]["counts"]["prewarm_requests"], 1)
        self.assertEqual(st["prewarm"]["counts"]["prewarm_misses"], 1)
        self.assertEqual(st["prewarm"]["counts"]["prewarm_synth_ok"], 1)
        self.assertEqual(st["prewarm"]["counts"]["prewarm_hits"], 0)
        self.assertEqual(st["counts"]["tts_requests"], 0)
        self.assertEqual(st["counts"]["synth_ok"], 0)
        self.assertEqual(st["cache"]["entries"], 1)
        self.assertEqual(st["cache"]["pinned_entries"], 1)
        conn = sqlite3.connect(str(self.db))
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM voice_usage").fetchone()[0], 0)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM licences").fetchone()[0], 0)
        conn.close()
        # a normal /tts lookup (with a real licence) is a cache hit: zero Azure call, zero fair-use charge
        key = self._licence()
        hit = self._tts(key)
        self.assertEqual(hit.status_code, 200, hit.text)
        self.assertEqual(hit.headers["x-voice-cache"], "hit")
        self.assertEqual(hit.content, WAV)
        self.assertEqual(hit.headers["x-voice-fair-use-remaining"], "50")
        self.assertGreaterEqual(float(hit.headers["x-voice-latency-ms"]), 0.0)
        self.assertEqual(len(self.calls), 1)
        st2 = self._stats().json()
        self.assertEqual(st2["counts"]["tts_hits"], 1)
        self.assertEqual(st2["counts"]["tts_misses"], 0)
        self.assertEqual(st2["counts"]["synth_ok"], 0)
        self.assertEqual(st2["prewarm"]["counts"], st["prewarm"]["counts"])
        conn = sqlite3.connect(str(self.db))
        used = conn.execute("SELECT COALESCE(SUM(chars),0) FROM voice_usage").fetchone()[0]
        conn.close()
        self.assertEqual(used, 0)
        self.assertEqual(self._prewarm_row(TEXT)[:2], (1, 1))
        # repeating the prewarm is a hit (no provider call, no tts_* counters)
        again = self._prewarm("  " + TEXT.replace(". ", ".   ") + "  ")
        self.assertEqual(again.status_code, 200)
        self.assertEqual(again.headers["x-voice-cache"], "hit")
        self.assertEqual(again.headers["x-voice-prewarm"], "hit")
        self.assertEqual(again.headers["x-voice-pinned"], "1")
        self.assertEqual(again.content, WAV)
        self.assertEqual(len(self.calls), 1)
        st3 = self._stats().json()
        self.assertEqual(st3["prewarm"]["counts"]["prewarm_hits"], 1)
        self.assertEqual(st3["counts"]["tts_hits"], 1)

    def test_prewarm_uses_cache_profile_keys_and_packs(self):
        os.environ["VOICE_PREWARM_MIN_INTERVAL_MS"] = "0"
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        key = self._licence()
        # prewarm with rate 0% is stored under that profile, not the default key
        r = self._prewarm("Profile phrase.", rate="0%")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.headers["x-voice-rate"], "0%")
        self.assertEqual(self._prewarm_row("Profile phrase.", rate="0%")[:3], (1, 0, 15))
        self.assertIsNone(self._prewarm_row("Profile phrase."))
        plain = self._tts(key, text="Profile phrase.")
        self.assertEqual(plain.headers["x-voice-cache"], "miss")  # default profile: own key, own synthesis
        same = self._tts(key, text="Profile phrase.", rate="0%")
        self.assertEqual(same.headers["x-voice-cache"], "hit")
        self.assertEqual(same.headers["x-voice-rate"], "0%")
        self.assertEqual(len(self.calls), 2)
        # style + rate + pitch all stay in the key
        styled = self._prewarm("Styled phrase.", style="chat", rate="0%", pitch="+2Hz")
        self.assertEqual(styled.status_code, 200, styled.text)
        self.assertEqual(styled.headers["x-voice-style"], "chat")
        self.assertEqual(styled.headers["x-voice-rate"], "0%")
        self.assertEqual(styled.headers["x-voice-pitch"], "+2Hz")
        self.assertEqual(self._prewarm_row("Styled phrase.", style="chat", rate="0%", pitch="+2Hz")[:2], (1, 0))
        self.assertIn("<mstts:express-as style='chat'><prosody rate='0%' pitch='+2Hz'>",
                      self.calls[-1]["body"].decode("utf-8"))
        self.assertEqual(self._tts(key, text="Styled phrase.", style="chat", rate="0%", pitch="+2Hz")
                         .headers["x-voice-cache"], "hit")
        # another voice is a different key
        self.assertIsNone(self._prewarm_row("Profile phrase.", voice="en-GB-SoniaNeural"))
        # cabin pack prewarm
        pack = self._prewarm("Cabin pack phrase.", voice=None, pack="skyline_uk")
        self.assertEqual(pack.status_code, 200, pack.text)
        self.assertEqual(pack.headers["x-voice-voice"], "en-GB-SoniaNeural")
        self.assertEqual(self._prewarm_row("Cabin pack phrase.", voice="en-GB-SoniaNeural")[:2], (1, 0))
        self.assertEqual(self._tts(key, pack="skyline_uk", voice="", text="Cabin pack phrase.")
                         .headers["x-voice-cache"], "hit")
        # validation mirrors /tts
        self.assertEqual(self._prewarm("Bad.", voice=AZURE, pack="skyline_uk").status_code, 400)
        self.assertEqual(self._prewarm("Bad.", voice=None).json()["detail"], "bad_request")
        self.assertEqual(self._prewarm("Bad.", voice="azure:NopeNeural").json()["detail"], "unknown_voice")
        self.assertEqual(self._prewarm("Bad.", voice=None, pack="nope").json()["detail"], "unknown_pack")
        self.assertEqual(self._prewarm("   ").json()["detail"], "bad_text")
        self.assertEqual(self._prewarm("A" * (av.MAX_TEXT + 1)).json()["detail"], "bad_text")
        self.assertEqual(self._prewarm("Bad.", style="newscast").json()["detail"], "unsupported_style")
        self.assertEqual(self._prewarm("Bad.", style="chat", rate="+2Hz").json()["detail"], "bad_rate")
        self.assertEqual(self._prewarm("Bad.", voice="azure:en-GB-ThomasNeural", style="chat").status_code, 400)
        self.assertEqual(self._prewarm("Bad.", voice=None, pack="skyline_uk", rate="0%").status_code, 400)
        self.assertEqual(self._prewarm("Bad.", pin="yes").status_code, 400)
        self.assertEqual(len(self.calls), 4)

    def test_prewarm_pin_false_is_pruned_when_old_and_pinned_rows_go_last(self):
        os.environ["VOICE_PREWARM_MIN_INTERVAL_MS"] = "0"
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        a, b, c, e, f = ("Pinned phrase alpha.", "Unpinned phrase bravo.", "Pinned phrase charlie.",
                         "Unpinned phrase echo.", "Pinned phrase foxtrot.")
        self.assertEqual(self._prewarm(a).status_code, 200)
        rb = self._prewarm(b, pin=False)
        self.assertEqual(rb.status_code, 200, rb.text)
        self.assertEqual(rb.headers["x-voice-pinned"], "0")
        self.assertEqual(self._prewarm_row(a)[0], 1)
        self.assertEqual(self._prewarm_row(b)[0], 0)
        # age both rows past the 30-day prune window; a new prewarm deletes only the unpinned old row
        conn = sqlite3.connect(str(self.db))
        conn.execute("UPDATE voice_cache SET created_at = created_at - 40 * 86400")
        conn.commit()
        conn.close()
        self.assertEqual(self._prewarm(c).status_code, 200)
        self.assertIsNotNone(self._prewarm_row(a))
        self.assertIsNone(self._prewarm_row(b))
        self.assertIsNotNone(self._prewarm_row(c))
        st = self._stats().json()
        self.assertEqual(st["cache"]["entries"], 2)
        self.assertEqual(st["cache"]["pinned_entries"], 2)
        self.assertEqual(st["counts"]["cache_evictions"], 0)
        self.assertEqual(st["counts"]["cache_pruned"], 1)
        # over the entry limit: unpinned rows are evicted before any pinned row
        os.environ["VOICE_CACHE_MAX_ENTRIES"] = "3"
        re_ = self._prewarm(e, pin=False)
        self.assertEqual(re_.status_code, 200, re_.text)
        self.assertEqual(self._stats().json()["cache"]["entries"], 3)
        self.assertEqual(self._prewarm(f).status_code, 200)
        self.assertIsNotNone(self._prewarm_row(a))
        self.assertIsNotNone(self._prewarm_row(c))
        self.assertIsNotNone(self._prewarm_row(f))
        self.assertIsNone(self._prewarm_row(e))
        st = self._stats().json()
        self.assertEqual(st["cache"]["entries"], 3)
        self.assertEqual(st["cache"]["pinned_entries"], 3)
        self.assertEqual(st["counts"]["cache_evictions"], 1)
        self.assertEqual(st["counts"]["cache_pruned"], 1)
        # a normal /tts hit touches the pinned row and keeps the pin
        key = self._licence()
        hit = self._tts(key, text=a)
        self.assertEqual(hit.headers["x-voice-cache"], "hit")
        self.assertEqual(self._prewarm_row(a)[:2], (1, 1))
        self.assertEqual(self._stats().json()["cache"]["pinned_entries"], 3)

    def test_prewarm_paces_provider_calls_and_hits_do_not_wait(self):
        os.environ["VOICE_PREWARM_MIN_INTERVAL_MS"] = "150"
        os.environ["VOICE_PREWARM_RETRIES"] = "0"
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        started = time.monotonic()
        self.assertEqual(self._prewarm("Pacing phrase one.").status_code, 200)
        self.assertEqual(self._prewarm("Pacing phrase two.").status_code, 200)
        elapsed = time.monotonic() - started
        self.assertGreaterEqual(elapsed, 0.12)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self._stats().json()["prewarm"]["counts"]["prewarm_synth_ok"], 2)
        hit_started = time.monotonic()
        hit = self._prewarm("Pacing phrase two.")
        self.assertEqual(hit.headers["x-voice-prewarm"], "hit")
        self.assertLess(time.monotonic() - hit_started, 0.1)
        self.assertEqual(len(self.calls), 2)
        self.assertGreaterEqual(self._stats().json()["prewarm"]["wait_ms_total"], 100)

    def test_prewarm_retries_429_and_captures_failure_without_key(self):
        secret = "azure-secret-key-do-not-leak-prewarm"
        os.environ["VOICE_PREWARM_MIN_INTERVAL_MS"] = "0"
        os.environ["VOICE_PREWARM_RETRY_BASE_MS"] = "5"
        os.environ["VOICE_PREWARM_RETRIES"] = "2"
        self._env(AZURE_SPEECH_KEY=secret)
        script = [(429, {}, b""), (200, {}, WAV)]

        def fake(url, headers, body, timeout=15.0):
            self.calls.append({"url": url, "headers": dict(headers), "body": body})
            return script.pop(0) if script else (429, {}, b"")

        av._post = fake
        r = self._prewarm("Retry phrase.")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.headers["x-voice-prewarm"], "synth")
        self.assertEqual(r.headers["x-voice-prewarm-attempts"], "2")
        self.assertEqual(r.content, WAV)
        self.assertEqual(len(self.calls), 2)
        st = self._stats().json()
        self.assertEqual(st["prewarm"]["counts"]["prewarm_synth_ok"], 1)
        self.assertEqual(st["prewarm"]["counts"]["prewarm_retries"], 1)
        self.assertEqual(st["prewarm"]["counts"]["prewarm_synth_fail"], 0)
        # always 429: 1 + 2 retries, 502 provider_error with short codes, nothing cached, nothing charged
        r = self._prewarm("Failing phrase.")
        self.assertEqual(r.status_code, 502)
        body = r.json()
        self.assertEqual(body["detail"], "provider_error")
        self.assertEqual(body["error"], "azure_status_429")
        self.assertEqual(body["attempts"], 3)
        self.assertEqual(body["retries"], 2)
        self.assertEqual(r.headers["x-voice-prewarm"], "fail")
        self.assertEqual(len(self.calls), 5)
        self.assertIsNone(self._prewarm_row("Failing phrase."))
        st = self._stats().json()
        self.assertEqual(st["prewarm"]["counts"]["prewarm_synth_fail"], 1)
        self.assertEqual(st["prewarm"]["counts"]["prewarm_retries"], 3)
        self.assertEqual(st["prewarm"]["counts"]["prewarm_misses"], 2)
        self.assertEqual(st["counts"]["tts_misses"], 0)
        self.assertEqual(st["counts"]["synth_fail"], 0)
        conn = sqlite3.connect(str(self.db))
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM voice_usage").fetchone()[0], 0)
        conn.close()
        # a non-retryable provider error stops after one attempt
        os.environ["VOICE_PREWARM_RETRY_BASE_MS"] = "0"

        def forbidden(url, headers, body, timeout=15.0):
            self.calls.append({"url": url, "headers": dict(headers), "body": body})
            return 400, {}, b""

        av._post = forbidden
        calls_before = len(self.calls)
        r = self._prewarm("Rejected phrase.")
        self.assertEqual(r.status_code, 502)
        self.assertEqual(r.json()["attempts"], 1)
        self.assertEqual(len(self.calls) - calls_before, 1)
        # the Azure key never appears in prewarm responses, headers or stats
        for blob in (r.text, str(r.headers), self._stats().text):
            self.assertNotIn(secret, blob)

    def test_prewarm_hit_pins_existing_unpinned_row_and_tts_insert_keeps_pin(self):
        os.environ["VOICE_PREWARM_MIN_INTERVAL_MS"] = "0"
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        key = self._licence()
        first = self._tts(key, text="On demand phrase.")
        self.assertEqual(first.headers["x-voice-cache"], "miss")
        self.assertEqual(self._prewarm_row("On demand phrase.")[:2], (0, 0))
        hit = self._prewarm("On demand phrase.")
        self.assertEqual(hit.status_code, 200, hit.text)
        self.assertEqual(hit.headers["x-voice-cache"], "hit")
        self.assertEqual(hit.headers["x-voice-prewarm"], "hit")
        self.assertEqual(hit.headers["x-voice-pinned"], "1")
        self.assertEqual(self._prewarm_row("On demand phrase.")[:2], (1, 1))
        self.assertEqual(len(self.calls), 1)
        # a later /tts hit and a /prewarm with pin false keep the pin
        self.assertEqual(self._tts(key, text="On demand phrase.").headers["x-voice-cache"], "hit")
        unpin = self._prewarm("On demand phrase.", pin=False)
        self.assertEqual(unpin.headers["x-voice-pinned"], "1")
        self.assertEqual(self._prewarm_row("On demand phrase.")[:2], (1, 3))
        # a /tts insert racing a pinned row never clears the pin (preserve_pin=True)
        self.assertEqual(self._prewarm("Race phrase.").headers["x-voice-pinned"], "1")
        conn = sqlite3.connect(str(self.db))
        conn.row_factory = sqlite3.Row
        race_key = av._cache_key("azure", "en-GB-RyanNeural", "Race phrase.")
        av._store_cache_row(conn, race_key, "azure", "en-GB-RyanNeural", WAV, 11, "neutral", "-4%", "+0Hz", 0,
                            av._voice_cfg(), preserve_pin=True)
        conn.commit()
        conn.close()
        self.assertEqual(self._prewarm_row("Race phrase.")[:2], (1, 0))

    def test_tts_miss_books_pacer_slot_for_prewarm(self):
        os.environ["VOICE_PREWARM_MIN_INTERVAL_MS"] = "250"
        os.environ["VOICE_PREWARM_RETRIES"] = "0"
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        key = self._licence()
        started = time.monotonic()
        miss = self._tts(key, text="Uncached tts phrase.")
        tts_elapsed = time.monotonic() - started
        self.assertEqual(miss.headers["x-voice-cache"], "miss")
        self.assertLess(tts_elapsed, 0.2)  # /tts is never delayed by the gate
        started = time.monotonic()
        r = self._prewarm("Prewarm after tts phrase.")
        elapsed = time.monotonic() - started
        self.assertEqual(r.status_code, 200, r.text)
        self.assertGreaterEqual(elapsed, 0.20)
        self.assertGreaterEqual(float(r.headers["x-voice-prewarm-wait-ms"]), 180.0)
        self.assertEqual(len(self.calls), 2)

    def test_prewarm_retries_any_5xx(self):
        os.environ["VOICE_PREWARM_MIN_INTERVAL_MS"] = "0"
        os.environ["VOICE_PREWARM_RETRY_BASE_MS"] = "0"
        os.environ["VOICE_PREWARM_RETRIES"] = "2"
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        script = [(501, {}, b""), (503, {}, b""), (200, {}, WAV)]

        def fake(url, headers, body, timeout=15.0):
            self.calls.append({"url": url})
            return script.pop(0) if script else (500, {}, b"")

        av._post = fake
        r = self._prewarm("Five hundred retry phrase.")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.headers["x-voice-prewarm-attempts"], "3")
        self.assertEqual(len(self.calls), 3)
        st = self._stats().json()
        self.assertEqual(st["prewarm"]["counts"]["prewarm_retries"], 2)
        self.assertEqual(st["prewarm"]["counts"]["prewarm_synth_ok"], 1)
        self.assertEqual(st["prewarm"]["counts"]["prewarm_synth_fail"], 0)

    def test_prewarm_is_not_bound_by_licence_rate_limit(self):
        os.environ["VOICE_PREWARM_MIN_INTERVAL_MS"] = "0"
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        self.assertEqual(self._prewarm("Rate limit phrase.").status_code, 200)
        for _ in range(95):
            r = self._prewarm("Rate limit phrase.")
            self.assertEqual(r.status_code, 200, r.text)
        st = self._stats().json()
        self.assertEqual(st["prewarm"]["counts"]["prewarm_requests"], 96)
        self.assertEqual(st["prewarm"]["counts"]["prewarm_hits"], 95)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(av._licence_limiter._hits, {})

    # -- Billing usage meter (round 6 follow-up) ---------------------------------

    def test_azure_tts_miss_meters_characters_seconds_and_call(self):
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        key = self._licence()
        r = self._tts(key)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.headers["x-voice-cache"], "miss")
        usage = um.get_month()["azure_speech"]
        self.assertEqual(float(len(TEXT)), usage["characters"])
        self.assertEqual(1.0, usage["calls"])
        # WAV fixture is 0.08 s at 24 kHz 16-bit mono.
        self.assertAlmostEqual(0.08, usage["seconds"], places=3)

    def test_azure_cache_hit_meters_nothing(self):
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        key = self._licence()
        self.assertEqual(self._tts(key).status_code, 200)
        before = um.get_month()["azure_speech"]
        hit = self._tts(key)
        self.assertEqual(hit.status_code, 200, hit.text)
        self.assertEqual(hit.headers["x-voice-cache"], "hit")
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(before, um.get_month()["azure_speech"])

    def test_azure_provider_error_meters_nothing(self):
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        key = self._licence()
        av._post = lambda url, headers, body, timeout=15.0: (500, {}, b"")
        r = self._tts(key)
        self.assertEqual(r.status_code, 502)
        self.assertNotIn("azure_speech", um.get_month())

    def test_azure_prewarm_miss_meters_but_prewarm_hit_does_not(self):
        os.environ["VOICE_PREWARM_MIN_INTERVAL_MS"] = "0"
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        first = self._prewarm(TEXT)
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.headers["x-voice-prewarm"], "synth")
        usage = um.get_month()["azure_speech"]
        self.assertEqual(float(len(TEXT)), usage["characters"])
        self.assertEqual(1.0, usage["calls"])
        again = self._prewarm(TEXT)
        self.assertEqual(again.headers["x-voice-prewarm"], "hit")
        self.assertEqual(usage, um.get_month()["azure_speech"])
        self.assertEqual(len(self.calls), 1)

    def test_elevenlabs_miss_is_not_metered_as_azure(self):
        self._env(ELEVENLABS_API_KEY="test-key-eleven")
        key = self._licence()
        r = self._tts(key, voice="elevenlabs:Xb7hH8MSUJpSbSDYk0k2")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertNotIn("azure_speech", um.get_month())

    # -- provider switch, ElevenLabs models, local provider, cache, admin view and test endpoint

    def _test_post(self, payload=None, token="admin-test-token-052"):
        headers = {"X-Admin-Token": token} if token is not None else {}
        return self.client.post("/api/voice/test", headers=headers, json=payload if payload is not None else {})

    def _mock_local(self):
        local_calls = []

        def fake_local(text, voice):
            local_calls.append((text, voice))
            return WAV

        old_avail = av._local_available
        old_synth = av._local_synthesize
        av._local_available = lambda cfg=None: True
        av._local_synthesize = fake_local
        return local_calls, old_avail, old_synth

    def test_provider_switch_per_request_and_bare_voice_ids(self):
        key = self._licence()
        self._env(AZURE_SPEECH_KEY="test-key-azure", ELEVENLABS_API_KEY="test-key-eleven")
        # explicit provider + bare voice id resolves that provider's voice
        az = self._tts(key, provider="azure", voice="en-GB-RyanNeural", text="Explicit azure.")
        self.assertEqual(az.status_code, 200, az.text)
        self.assertEqual(az.headers["x-voice-provider"], "azure")
        self.assertEqual(az.headers["x-voice-voice"], "en-GB-RyanNeural")
        self.assertEqual(az.headers["x-voice-model"], "azure-neural")
        eleven = self._tts(key, provider="elevenlabs", voice="Xb7hH8MSUJpSbSDYk0k2", text="Explicit eleven.")
        self.assertEqual(eleven.status_code, 200, eleven.text)
        self.assertEqual(eleven.headers["x-voice-provider"], "elevenlabs")
        self.assertEqual(eleven.headers["x-voice-voice"], "Xb7hH8MSUJpSbSDYk0k2")
        self.assertEqual(eleven.headers["x-voice-model"], av.ELEVEN_MODEL_ROUTINE)
        # auto and the old prefixed form still work
        auto = self._tts(key, provider="auto", voice="azure:en-GB-RyanNeural", text="Auto form.")
        self.assertEqual(auto.status_code, 200, auto.text)
        self.assertEqual(auto.headers["x-voice-provider"], "azure")
        # invalid provider, mismatched prefix and unconfigured provider
        bad = self._tts(key, provider="bogus", voice="azure:en-GB-RyanNeural", text="Bad provider.")
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(bad.json()["detail"], "bad_provider")
        mismatch = self._tts(key, provider="azure", voice="elevenlabs:Xb7hH8MSUJpSbSDYk0k2", text="Mismatch.")
        self.assertEqual(mismatch.status_code, 400)
        self.assertEqual(mismatch.json()["detail"], "unknown_voice")
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        absent = self._tts(key, provider="elevenlabs", voice="Xb7hH8MSUJpSbSDYk0k2", text="No eleven key.")
        self.assertEqual(absent.status_code, 503)
        self.assertEqual(absent.json()["detail"], "no_provider")
        calls_before = len(self.calls)
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        self.assertEqual(self._tts(key, provider="azure", voice="en-GB-RyanNeural", text="Explicit azure.").headers["x-voice-cache"], "hit")
        self.assertEqual(len(self.calls), calls_before)

    def test_elevenlabs_models_flash_routine_premium_hero_cache_key_and_restart(self):
        secret = "eleven-secret-model-test-052"
        os.environ["VOICE_FAIR_USE_DAILY_CHARS"] = "500"
        self._env(ELEVENLABS_API_KEY=secret)
        key = self._licence()
        voice = "elevenlabs:Xb7hH8MSUJpSbSDYk0k2"
        text = "Routine line from the flight deck."
        routine = self._tts(key, voice=voice, text=text)
        self.assertEqual(routine.status_code, 200, routine.text)
        self.assertEqual(routine.headers["x-voice-cache"], "miss")
        self.assertEqual(routine.headers["x-voice-model"], "eleven_flash_v2_5")
        body = json.loads(self.calls[-1]["body"].decode("utf-8"))
        self.assertEqual(body["model_id"], "eleven_flash_v2_5")
        # the key is only in the xi-api-key header, never in the URL or response
        self.assertEqual(self.calls[-1]["headers"]["xi-api-key"], secret)
        self.assertNotIn(secret, self.calls[-1]["url"])
        self.assertNotIn(secret, str(self.calls[-1]["headers"].get("Authorization", "")))
        # hero line -> premium model, new cache key, provider called again
        hero = self._tts(key, voice=voice, text=text, model="hero")
        self.assertEqual(hero.status_code, 200, hero.text)
        self.assertEqual(hero.headers["x-voice-cache"], "miss")
        self.assertEqual(hero.headers["x-voice-model"], "eleven_multilingual_v2")
        body = json.loads(self.calls[-1]["body"].decode("utf-8"))
        self.assertEqual(body["model_id"], "eleven_multilingual_v2")
        self.assertEqual(len(self.calls), 2)
        # aliases resolve to the same tiers and are free cache hits
        self.assertEqual(self._tts(key, voice=voice, text=text, model="flash").headers["x-voice-cache"], "hit")
        premium = self._tts(key, voice=voice, text=text, model="premium")
        self.assertEqual(premium.headers["x-voice-cache"], "hit")
        self.assertEqual(premium.headers["x-voice-model"], "eleven_multilingual_v2")
        self.assertEqual(len(self.calls), 2)
        # cache key includes model: same voice/text, different model -> different key
        k_routine = av._cache_key("elevenlabs", "Xb7hH8MSUJpSbSDYk0k2", text, model="eleven_flash_v2_5")
        k_hero = av._cache_key("elevenlabs", "Xb7hH8MSUJpSbSDYk0k2", text, model="eleven_multilingual_v2")
        self.assertNotEqual(k_routine, k_hero)
        material_hero = "elevenlabs|Xb7hH8MSUJpSbSDYk0k2|eleven_multilingual_v2|neutral|-4%|+0Hz|wav|" + av._normalise_text(text)
        self.assertEqual(k_hero, hashlib.sha256(material_hero.encode("utf-8")).hexdigest())
        # persistent cache survives a process restart (same SQLite file, new in-memory state)
        av._ready.clear()
        av._reset_env_cache()
        av._licence_limiter._hits.clear()
        client2 = TestClient(self.app)
        again = client2.post("/api/voice/tts", headers={"X-Licence-Key": key},
                             json={"text": text, "voice": voice, "model": "hero"})
        self.assertEqual(again.status_code, 200)
        self.assertEqual(again.headers["x-voice-cache"], "hit")
        self.assertEqual(len(self.calls), 2)
        # two cloud misses charged twice, aliases and restart hits are free
        rem = int(again.headers["x-voice-fair-use-remaining"])
        self.assertEqual(rem, 500 - 2 * len(text))
        # bad model and model on Azure are refused before any provider call
        self._env(ELEVENLABS_API_KEY=secret, AZURE_SPEECH_KEY="test-key-azure")
        for payload, detail in (({"model": "ultra"}, "bad_model"), ({"provider": "azure", "voice": "en-GB-RyanNeural", "model": "routine"}, "bad_request")):
            body_payload = {"text": "Model check.", "voice": voice}
            body_payload.update(payload)
            r = self.client.post("/api/voice/tts", headers={"X-Licence-Key": key}, json=body_payload)
            self.assertEqual(r.status_code, 400)
            self.assertEqual(r.json()["detail"], detail)
        self.assertEqual(len(self.calls), 2)
        # env can override both models
        self._env(ELEVENLABS_API_KEY=secret, ELEVENLABS_MODEL_ROUTINE="flash_override", ELEVENLABS_MODEL_HERO="hero_override")
        r = self._tts(key, voice=voice, text="Override routine.")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(json.loads(self.calls[-1]["body"].decode("utf-8"))["model_id"], "flash_override")
        r = self._tts(key, voice=voice, text="Override hero.", model="hero")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(json.loads(self.calls[-1]["body"].decode("utf-8"))["model_id"], "hero_override")

    def test_local_provider_is_free_cached_and_needs_no_cloud_key(self):
        local_calls, old_avail, old_synth = self._mock_local()
        try:
            key = self._licence()
            # no cloud keys at all: local still works and there is no cloud provider call
            r = self.client.post("/api/voice/tts", headers={"X-Licence-Key": key},
                                 json={"text": "Local voice line.", "provider": "local"})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(r.headers["x-voice-provider"], "local")
            self.assertEqual(r.headers["x-voice-voice"], "en-gb")
            self.assertEqual(r.headers["x-voice-model"], "espeak-ng")
            self.assertEqual(r.headers["x-voice-cache"], "miss")
            self.assertEqual(r.content, WAV)
            self.assertEqual(len(local_calls), 1)
            # same phrase + local:auto is a free cache hit
            hit = self._tts(key, text="Local voice line.", voice="local:auto", provider="local")
            self.assertEqual(hit.status_code, 200, hit.text)
            self.assertEqual(hit.headers["x-voice-cache"], "hit")
            self.assertEqual(len(local_calls), 1)
            # local prefix without explicit provider also switches to local
            pref = self._tts(key, text="Local prefixed line.", voice="local:en-us")
            self.assertEqual(pref.status_code, 200, pref.text)
            self.assertEqual(pref.headers["x-voice-provider"], "local")
            self.assertEqual(pref.headers["x-voice-voice"], "en-us")
            # local is not charged against the cloud fair-use counter
            conn = sqlite3.connect(str(self.db))
            used = conn.execute("SELECT COALESCE(SUM(chars),0) FROM voice_usage").fetchone()[0]
            conn.close()
            self.assertEqual(used, 0)
            self.assertEqual(int(pref.headers["x-voice-fair-use-remaining"]), 20000)
            # local is always available, even with cloud keys configured; still no cloud call
            self._env(AZURE_SPEECH_KEY="test-key-azure")
            self.assertEqual(self.client.post("/api/voice/tts", headers={"X-Licence-Key": key},
                                              json={"text": "Local with cloud on.", "provider": "local", "voice": "en-gb"}).status_code, 200)
            self.assertEqual(self.calls, [])
            # validation: unknown local voice, options and model
            bad = self.client.post("/api/voice/tts", headers={"X-Licence-Key": key},
                                   json={"text": "Bad local.", "provider": "local", "voice": "local:fr-fr"})
            self.assertEqual(bad.status_code, 400)
            self.assertEqual(bad.json()["detail"], "unknown_voice")
            style = self.client.post("/api/voice/tts", headers={"X-Licence-Key": key},
                                     json={"text": "Bad local.", "provider": "local", "style": "chat"})
            self.assertEqual(style.status_code, 400)
            self.assertEqual(style.json()["detail"], "bad_request")
            model = self.client.post("/api/voice/tts", headers={"X-Licence-Key": key},
                                     json={"text": "Bad local.", "provider": "local", "model": "hero"})
            self.assertEqual(model.status_code, 400)
            self.assertEqual(model.json()["detail"], "bad_request")
            # when the binary is missing, local answers 503 no_provider like a missing cloud key
            av._local_available = lambda cfg=None: False
            gone = self.client.post("/api/voice/tts", headers={"X-Licence-Key": key},
                                    json={"text": "No local engine.", "provider": "local"})
            self.assertEqual(gone.status_code, 503)
            self.assertEqual(gone.json()["detail"], "no_provider")
        finally:
            av._local_available = old_avail
            av._local_synthesize = old_synth

    def test_fair_use_cap_counts_elevenlabs_cloud_not_local(self):
        local_calls, old_avail, old_synth = self._mock_local()
        try:
            os.environ["VOICE_FAIR_USE_DAILY_CHARS"] = "30"
            self._env(ELEVENLABS_API_KEY="test-key-eleven")
            key = self._licence()
            eleven_voice = "elevenlabs:Xb7hH8MSUJpSbSDYk0k2"
            # local line longer than the cap is still free
            local = self._tts(key, provider="local", voice="", text="A local line that is longer than the cloud cap.")
            self.assertEqual(local.status_code, 200, local.text)
            self.assertEqual(local.headers["x-voice-fair-use-remaining"], "30")
            # cloud ElevenLabs line consumes the per-licence counter
            first = self._tts(key, provider="elevenlabs", voice=eleven_voice, text="First cloud line.")
            self.assertEqual(first.status_code, 200, first.text)
            self.assertEqual(first.headers["x-voice-fair-use-remaining"], str(30 - len("First cloud line.")))
            # new hero model line over the cap is rejected before the provider call
            calls_before = len(self.calls)
            over = self._tts(key, provider="elevenlabs", voice=eleven_voice, text="Second cloud line is over.", model="hero")
            self.assertEqual(over.status_code, 429)
            self.assertEqual(over.json()["detail"], "fair_use_cap")
            self.assertEqual(len(self.calls), calls_before)
            # cached line is still free, local still free
            self.assertEqual(self._tts(key, provider="elevenlabs", voice=eleven_voice, text="First cloud line.").headers["x-voice-cache"], "hit")
            self.assertEqual(self._tts(key, provider="local", voice="", text="Another local line.").status_code, 200)
            self.assertEqual(len(self.calls), calls_before)
        finally:
            av._local_available = old_avail
            av._local_synthesize = old_synth

    def test_listening_test_endpoint_gate_models_zip_and_spend_logging(self):
        azure_secret = "azure-secret-test-endpoint-052"
        eleven_secret = "eleven-secret-test-endpoint-052"
        admin_token = "admin-test-token-052"
        self._env(AZURE_SPEECH_KEY=azure_secret, ELEVENLABS_API_KEY=eleven_secret)
        local_calls, old_avail, old_synth = self._mock_local()
        records = []

        class Capture(logging.Handler):
            def emit(self, record):
                records.append(self.format(record))

        handler = Capture()
        log = av._log
        log.addHandler(handler)
        old_level = log.level
        log.setLevel(logging.DEBUG)
        try:
            # gate: admin token or admin session only; licence key is not enough
            self.assertEqual(self._test_post(token=None).status_code, 401)
            key = self._licence()
            licensed = self.client.post("/api/voice/test", headers={"X-Licence-Key": key}, json={})
            self.assertEqual(licensed.status_code, 401)
            self.assertEqual(self.calls, [])
            # default: all configured cloud providers + local, 4 sample lines (3 routine + 1 hero)
            r = self._test_post()
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(r.headers["content-type"], "application/zip")
            self.assertEqual(r.headers["x-voice-test-lines"], "12")
            self.assertEqual(r.headers["x-voice-test-cache-hits"], "0")
            billed = int(r.headers["x-voice-test-chars"])
            zf = zipfile.ZipFile(io.BytesIO(r.content))
            names = zf.namelist()
            manifest = json.loads(zf.read("manifest.json"))
            self.assertIn("wav/", names[0])
            self.assertEqual(len([n for n in names if n.endswith(".wav")]), 12)
            self.assertEqual(manifest["providers"], ["azure", "elevenlabs", "local"])
            self.assertEqual(len(manifest["lines"]), 12)
            self.assertEqual(manifest["spend"]["cloud_chars_billed"], billed)
            self.assertGreater(manifest["spend"]["azure_chars"], 0)
            self.assertGreater(manifest["spend"]["elevenlabs_chars"], 0)
            self.assertEqual(manifest["spend"]["local_lines"], 4)
            self.assertEqual(manifest["spend"]["synth_ok"], 12)
            self.assertEqual(manifest["spend"]["synth_fail"], 0)
            # ElevenLabs: routine lines use Flash, the hero line uses the premium model
            eleven_lines = [item for item in manifest["lines"] if item["provider"] == "elevenlabs"]
            self.assertEqual([item["kind"] for item in eleven_lines], ["routine", "routine", "routine", "hero"])
            self.assertEqual([item["model"] for item in eleven_lines], ["eleven_flash_v2_5"] * 3 + ["eleven_multilingual_v2"])
            azure_lines = [item for item in manifest["lines"] if item["provider"] == "azure"]
            self.assertEqual([item["model"] for item in azure_lines], ["azure-neural"] * 4)
            local_lines = [item for item in manifest["lines"] if item["provider"] == "local"]
            self.assertEqual([item["model"] for item in local_lines], ["espeak-ng"] * 4)
            self.assertEqual(len(local_calls), 4)
            # 4 Azure + 4 ElevenLabs provider calls; keys only in their provider headers, never in URLs
            self.assertEqual(len(self.calls), 8)
            for call in self.calls:
                self.assertNotIn(azure_secret, call["url"])
                self.assertNotIn(eleven_secret, call["url"])
                self.assertNotIn(azure_secret, call["body"].decode("utf-8", "ignore"))
                self.assertNotIn(eleven_secret, call["body"].decode("utf-8", "ignore"))
            azure_calls = [c for c in self.calls if "speech.microsoft.com" in c["url"]]
            eleven_calls = [c for c in self.calls if "api.elevenlabs.io" in c["url"]]
            self.assertEqual(len(azure_calls), 4)
            self.assertEqual(len(eleven_calls), 4)
            self.assertTrue(all(c["headers"]["Ocp-Apim-Subscription-Key"] == azure_secret for c in azure_calls))
            self.assertTrue(all(c["headers"]["xi-api-key"] == eleven_secret for c in eleven_calls))
            # spend is logged in metrics and voice_test_runs, not in any licence fair-use row
            st = self._stats().json()
            self.assertEqual(st["test"]["runs"], 1)
            self.assertEqual(st["test"]["lines"], 12)
            self.assertEqual(st["test"]["cloud_chars"], billed)
            self.assertEqual(st["test"]["local_lines"], 4)
            self.assertEqual(st["test"]["synth_ok"], 12)
            self.assertEqual(st["test"]["runs"], 1)
            conn = sqlite3.connect(str(self.db))
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM voice_usage").fetchone()[0], 0)
            run = conn.execute("SELECT providers, lines, cloud_chars, azure_chars, eleven_chars, local_lines FROM voice_test_runs").fetchall()
            conn.close()
            self.assertEqual(len(run), 1)
            self.assertEqual(run[0][:3], ("azure,elevenlabs,local", 12, billed))
            # log contains the spend summary, but never keys, the admin token or sample text
            joined = "\n".join(records)
            self.assertIn("voice listening test", joined)
            self.assertIn("cloud_chars=%d" % billed, joined)
            for secret in (azure_secret, eleven_secret, admin_token, "Good evening, this is your first officer"):
                self.assertNotIn(secret, joined)
            # response headers and zip bytes carry no key or token
            blob = r.content.decode("latin-1", "ignore") + str(r.headers)
            for secret in (azure_secret, eleven_secret, admin_token):
                self.assertNotIn(secret, blob)
            # second run: every line is a cache hit, no provider calls and zero cloud spend
            r2 = self._test_post()
            self.assertEqual(r2.status_code, 200, r2.text)
            self.assertEqual(len(self.calls), 8)
            self.assertEqual(r2.headers["x-voice-test-cache-hits"], "12")
            self.assertEqual(r2.headers["x-voice-test-chars"], "0")
            self.assertEqual(len(local_calls), 4)
            st2 = self._stats().json()
            self.assertEqual(st2["test"]["runs"], 2)
            self.assertEqual(st2["test"]["cloud_chars"], billed)
            self.assertEqual(st2["test"]["cache_hits"], 12)
            # explicit provider/model/voice/lines override
            r3 = self._test_post({"provider": "elevenlabs", "model": "premium", "voice": "Xb7hH8MSUJpSbSDYk0k2", "lines": ["One listener line."]})
            self.assertEqual(r3.status_code, 200, r3.text)
            m3 = json.loads(zipfile.ZipFile(io.BytesIO(r3.content)).read("manifest.json"))
            self.assertEqual(len(m3["lines"]), 1)
            self.assertEqual(m3["lines"][0]["model"], "eleven_multilingual_v2")
            self.assertEqual(m3["lines"][0]["kind"], "hero")
            # validation and missing provider key
            for payload, detail in (({"model": "ultra"}, "bad_model"), ({"provider": "bogus"}, "bad_provider"),
                                    ({"lines": []}, "bad_lines"), ({"provider": "all", "voice": "azure:en-GB-RyanNeural"}, "bad_request")):
                bad = self._test_post(payload)
                self.assertEqual(bad.status_code, 400, payload)
                self.assertEqual(bad.json()["detail"], detail)
            self._env(AZURE_SPEECH_KEY=azure_secret)
            no_eleven = self._test_post({"provider": "elevenlabs"})
            self.assertEqual(no_eleven.status_code, 503)
            self.assertEqual(no_eleven.json()["detail"], "no_provider")
        finally:
            log.removeHandler(handler)
            log.setLevel(old_level)
            av._local_available = old_avail
            av._local_synthesize = old_synth

    def test_admin_usage_endpoint_shows_per_licence_counter_and_cap(self):
        os.environ["VOICE_FAIR_USE_DAILY_CHARS"] = "100"
        self._env(AZURE_SPEECH_KEY="test-key-azure")
        key = self._licence()
        conn = sqlite3.connect(str(self.db))
        conn.execute("UPDATE licences SET note='Test pilot licence' WHERE licence_key=?", (key,))
        conn.commit()
        conn.close()
        miss = self._tts(key)
        self.assertEqual(miss.status_code, 200, miss.text)
        auth = {"X-Admin-Token": "admin-test-token-052"}
        r = self.client.get("/api/voice/admin/usage", headers=auth)
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["fair_use_daily_chars"], 100)
        self.assertEqual(body["providers_configured"], ["azure"])
        self.assertEqual(body["elevenlabs_models"], {"routine": "eleven_flash_v2_5", "hero": "eleven_multilingual_v2"})
        self.assertEqual(body["totals"]["chars"], len(TEXT))
        self.assertEqual(body["totals"]["requests"], 1)
        self.assertEqual(len(body["licences"]), 1)
        row = body["licences"][0]
        self.assertEqual(row["label"], "Test pilot licence")
        self.assertEqual(row["chars"], len(TEXT))
        self.assertEqual(row["requests"], 1)
        self.assertEqual(row["cap"], 100)
        self.assertEqual(row["remaining"], 100 - len(TEXT))
        self.assertEqual(row["percent"], round(100.0 * len(TEXT) / 100, 1))
        self.assertEqual(body["cache"]["entries"], 1)
        self.assertEqual(body["test"]["runs"], 0)
        self.assertNotIn("test-key-azure", r.text)
        # day filter validation and auth
        self.assertEqual(self.client.get("/api/voice/admin/usage?day=2026/01/01", headers=auth).status_code, 400)
        self.assertEqual(self.client.get("/api/voice/admin/usage", headers=auth).json()["day"], time.strftime("%Y-%m-%d", time.gmtime()))
        self.assertEqual(self.client.get("/api/voice/admin/usage").status_code, 401)
        self.assertEqual(self.client.get("/api/voice/admin/usage", headers={"X-Admin-Token": "wrong"}).status_code, 401)
        # admin panel session cookie path also works without the token header
        old_session = av._session_valid
        saved_token = os.environ.pop("ADMIN_API_TOKEN", None)
        try:
            av._session_valid = lambda request: True
            ok = self.client.get("/api/voice/admin/usage")
            self.assertEqual(ok.status_code, 200)
            av._session_valid = lambda request: False
            self.assertEqual(self.client.get("/api/voice/admin/usage").status_code, 404)
        finally:
            av._session_valid = old_session
            if saved_token is not None:
                os.environ["ADMIN_API_TOKEN"] = saved_token

    # -- round 4: second Azure Speech key slot (student F0, paid fallback) -----

    def _capture_voice_logs(self):
        records: list[str] = []

        class Capture(logging.Handler):
            def emit(self, record):
                records.append(self.format(record))

        handler = Capture()
        av._log.addHandler(handler)
        return records, handler

    def test_round4_student_key_first_and_paid_not_called(self):
        key = self._licence()
        self._env(AZURE_SPEECH_KEY="paid-key-secret-1", AZURE_SPEECH_KEY_STUDENT="student-key-secret-1",
                  AZURE_SPEECH_REGION="westeurope")
        records, handler = self._capture_voice_logs()
        try:
            r = self._tts(key)
        finally:
            av._log.removeHandler(handler)
        self.assertEqual(200, r.status_code, r.text)
        self.assertEqual(r.content, WAV)
        self.assertEqual(1, len(self.calls))
        self.assertEqual(self.calls[0]["headers"]["Ocp-Apim-Subscription-Key"], "student-key-secret-1")
        self.assertEqual(self.calls[0]["url"],
                         "https://germanywestcentral.tts.speech.microsoft.com/cognitiveservices/v1")
        synth_lines = [x for x in records if "azure synth key=" in x]
        self.assertEqual(1, len(synth_lines))
        self.assertIn("key=student", synth_lines[0])
        joined = "\n".join(records) + r.text + self._stats().text
        self.assertNotIn("student-key-secret-1", joined)
        self.assertNotIn("paid-key-secret-1", joined)
        # free tier characters are not recorded as billable Azure usage
        usage = um.get_month()
        self.assertEqual(0.0, usage.get("azure_speech", {}).get("characters", 0.0))
        # per-key stats: student chars this month, paid untouched
        ak = self._stats().json()["azure_keys"]
        self.assertEqual(ak["month"], time.strftime("%Y-%m", time.gmtime()))
        self.assertTrue(ak["student"]["configured"])
        self.assertTrue(ak["paid"]["configured"])
        self.assertEqual(ak["student"]["chars_month"], len(TEXT))
        self.assertEqual(ak["student"]["calls_month"], 1)
        self.assertEqual(ak["student"]["failures_month"], 0)
        self.assertEqual(ak["student"]["monthly_chars_cap"], 500000)
        self.assertEqual(ak["student"]["chars_remaining"], 500000 - len(TEXT))
        self.assertEqual(ak["student"]["region"], "germanywestcentral")
        self.assertEqual(ak["paid"]["chars_month"], 0)
        self.assertEqual(ak["paid"]["failures_month"], 0)

    def test_round4_student_failure_falls_back_to_paid_in_same_request(self):
        key = self._licence()
        self._env(AZURE_SPEECH_KEY="paid-key-secret-2", AZURE_SPEECH_KEY_STUDENT="student-key-secret-2",
                  AZURE_SPEECH_REGION="germanywestcentral")
        expected = {"429": "quota_429", "401": "auth_401", "403": "auth_403",
                    "timeout": "timeout", "conn": "unreachable"}

        def make_fake(mode):
            def fake(url, headers, body, timeout=15.0):
                self.calls.append({"url": url, "headers": dict(headers), "body": body})
                if headers["Ocp-Apim-Subscription-Key"] == "student-key-secret-2":
                    if mode in ("429", "401", "403"):
                        return int(mode), {}, b""
                    if mode == "timeout":
                        raise TimeoutError("timed out")
                    raise OSError("network down")
                return 200, {}, WAV
            return fake

        texts = {}
        for mode in expected:
            self.calls.clear()
            av._post = make_fake(mode)
            text = "Fallback phrase for mode %s." % mode
            texts[mode] = text
            records, handler = self._capture_voice_logs()
            try:
                r = self._tts(key, text=text)
            finally:
                av._log.removeHandler(handler)
            self.assertEqual(200, r.status_code, mode)
            self.assertEqual(r.content, WAV)
            self.assertEqual(2, len(self.calls), mode)
            self.assertEqual(self.calls[0]["headers"]["Ocp-Apim-Subscription-Key"], "student-key-secret-2")
            self.assertEqual(self.calls[0]["url"],
                             "https://germanywestcentral.tts.speech.microsoft.com/cognitiveservices/v1")
            self.assertEqual(self.calls[1]["headers"]["Ocp-Apim-Subscription-Key"], "paid-key-secret-2")
            synth_lines = [x for x in records if "azure synth key=" in x]
            self.assertEqual(1, len(synth_lines), mode)
            self.assertIn("key=paid", synth_lines[0])
            self.assertIn("fallback=student:" + expected[mode], synth_lines[0])
            joined = "\n".join(records) + r.text
            self.assertNotIn("student-key-secret-2", joined)
            self.assertNotIn("paid-key-secret-2", joined)
        ak = self._stats().json()["azure_keys"]
        self.assertEqual(ak["student"]["chars_month"], 0)
        self.assertEqual(ak["student"]["failures_month"], len(expected))
        self.assertEqual(ak["paid"]["chars_month"], sum(len(t) for t in texts.values()))
        self.assertEqual(ak["paid"]["calls_month"], len(expected))
        self.assertEqual(ak["paid"]["failures_month"], 0)

    def test_round4_student_and_paid_failure_logs_none_and_counts_both(self):
        key = self._licence()
        self._env(AZURE_SPEECH_KEY="paid-key-secret-3", AZURE_SPEECH_KEY_STUDENT="student-key-secret-3")

        def fake(url, headers, body, timeout=15.0):
            self.calls.append({"url": url, "headers": dict(headers), "body": body})
            return 429, {}, b""

        av._post = fake
        records, handler = self._capture_voice_logs()
        try:
            r = self._tts(key)
        finally:
            av._log.removeHandler(handler)
        self.assertEqual(502, r.status_code)
        self.assertEqual(r.json()["detail"], "provider_error")
        self.assertEqual(2, len(self.calls))
        synth_lines = [x for x in records if "azure synth key=" in x]
        self.assertEqual(1, len(synth_lines))
        self.assertIn("key=none", synth_lines[0])
        self.assertIn("student:quota_429", synth_lines[0])
        self.assertIn("paid:quota_429", synth_lines[0])
        self.assertNotIn("student-key-secret-3", "\n".join(records))
        self.assertNotIn("paid-key-secret-3", "\n".join(records))
        ak = self._stats().json()["azure_keys"]
        self.assertEqual(ak["student"]["failures_month"], 1)
        self.assertEqual(ak["paid"]["failures_month"], 1)
        self.assertEqual(ak["student"]["chars_month"], 0)
        self.assertEqual(ak["paid"]["chars_month"], 0)

    def test_round4_student_key_keeps_cache_and_works_alone(self):
        key = self._licence()
        self._env(AZURE_SPEECH_KEY_STUDENT="student-key-secret-4")
        self.assertEqual(["azure"], self._provider_ids(key))
        r1 = self._tts(key)
        r2 = self._tts(key)
        self.assertEqual(200, r1.status_code, r1.text)
        self.assertEqual(200, r2.status_code, r2.text)
        self.assertEqual(r1.content, WAV)
        self.assertEqual(r2.content, WAV)
        # the second request is served from the cache: the phrase is generated once
        self.assertEqual(1, len(self.calls))
        self.assertEqual(self.calls[0]["headers"]["Ocp-Apim-Subscription-Key"], "student-key-secret-4")
        ak = self._stats().json()["azure_keys"]
        self.assertEqual(ak["student"]["chars_month"], len(TEXT))
        self.assertEqual(ak["student"]["calls_month"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
