"""Unit tests for the round 0.52.0 cloud voice API (admin-api/app_voice.py).

Run inside the admin-api container:  python tests/test_app_voice.py
(also works with pytest).  Temp licence SQLite + temp voice.env; provider HTTP
is replaced by the module's ``_post`` seam, so no network and no real key.
"""

from __future__ import annotations

import hashlib
import io
import logging
import os
import sqlite3
import sys
import tempfile
import time
import unittest
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
try:
    import app_voice as av  # noqa: E402
except ImportError:  # local repo copy is named app_voice_052.py
    import app_voice_052 as av  # type: ignore # noqa: E402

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
                     "VOICE_CACHE_MAX_BYTES", "VOICE_FAIR_USE_DAILY_CHARS"):
            os.environ.pop(name, None)
        os.environ["LICENCE_DB_PATH"] = str(self.db)
        os.environ["VOICE_ENV_FILE"] = str(self.envfile)
        os.environ["ADMIN_API_TOKEN"] = "admin-test-token-052"
        self._ttl = av.VOICE_ENV_TTL
        av.VOICE_ENV_TTL = 0.05
        av._reset_env_cache()
        av._ready.clear()
        av._licence_limiter._hits.clear()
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
        conn.commit()
        conn.close()
        self._n = 0

    def tearDown(self):
        av._post = self._orig_post
        av.VOICE_ENV_TTL = self._ttl
        av._reset_env_cache()
        os.environ.pop("VOICE_FAIR_USE_DAILY_CHARS", None)
        os.environ.pop("ADMIN_API_TOKEN", None)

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
        for bad in ("-21%", "+25%", "-25%", "5", "%", "fast", "-4", 5, True):
            r = self._tts(key, text="Rate check.", rate=bad)
            self.assertEqual(r.status_code, 400, "%r accepted" % (bad,))
            self.assertEqual(r.json()["detail"], "bad_rate")
        self.assertEqual(self._tts(key, text="Rate check.", rate="+20%").status_code, 200)
        self.assertEqual(self._tts(key, text="Rate check.", rate="-20%").status_code, 200)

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
        self.assertEqual(body["options"], {"rate_percent": [-20, 20], "pitch_hz": [-20, 20]})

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
        # /voices is unchanged: the 20 voices of 0.52.0, none of the voice-pass candidates
        self.assertEqual(len(ids), 20)
        self.assertIn(AZURE, ids)
        unlisted = ("azure:en-GB-ThomasNeural", "azure:en-GB-OliverNeural",
                    "azure:en-GB-OllieMultilingualNeural", "azure:en-US-AndrewMultilingualNeural",
                    "azure:en-GB-Ryan:DragonHDLatestNeural", "azure:en-GB-Ollie:DragonHDLatestNeural")
        for voice_id in unlisted:
            self.assertNotIn(voice_id, ids)
        self.assertFalse(any("DragonHD" in i for i in ids))
        self.assertTrue(all("hidden" not in v for v in body["voices"]))
        by_id = {v["id"]: v for v in body["voices"]}
        self.assertEqual(by_id[AZURE]["styles"], ["cheerful", "chat"])
        self.assertEqual(by_id["azure:en-GB-SoniaNeural"]["styles"], ["cheerful", "sad"])
        self.assertEqual(body["options"], {"rate_percent": [-20, 20], "pitch_hz": [-20, 20]})
        # every unlisted candidate is accepted by /tts when named exactly, with its own locale + voice name
        cases = (
            ("azure:en-GB-ThomasNeural", "en-GB"),
            ("azure:en-GB-OliverNeural", "en-GB"),
            ("azure:en-GB-OllieMultilingualNeural", "en-GB"),
            ("azure:en-US-AndrewMultilingualNeural", "en-US"),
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
