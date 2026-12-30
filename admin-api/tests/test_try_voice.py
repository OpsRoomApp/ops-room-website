"""Unit tests for the public Try the first officer endpoint (admin-api/app_try_voice.py)."""

from __future__ import annotations

import io
import os
import sqlite3
import sys
import tempfile
import unittest
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import app_try_voice as tv  # noqa: E402
import app_voice as av  # noqa: E402

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

WAV = bytes.fromhex(
    "524946462400000057415645666d7420100000000100010040e2010000800500"
    "020010006461746100000000"
)


def _wav(seconds: float = 0.08, rate: int = 24000) -> bytes:
    buf = io.BytesIO()
    writer = wave.open(buf, "wb")
    writer.setnchannels(1)
    writer.setsampwidth(2)
    writer.setframerate(rate)
    writer.writeframes(b"\x01\x00" * int(rate * seconds))
    writer.close()
    return buf.getvalue()


AUDIO = _wav()
ENV_NAMES = (
    "TRY_VOICE_DAILY_CHARS", "TRY_VOICE_VISITOR_WINDOW_MAX", "TRY_VOICE_VISITOR_WINDOW_SECONDS",
    "TRY_VOICE_VISITOR_DAY_MAX", "ELEVENLABS_API_KEY", "ELEVENLABS_MODEL_ROUTINE",
)


class TryVoiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = FastAPI()
        cls.app.include_router(tv.router)
        cls.client = TestClient(cls.app)

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="tryvoice-"))
        self.db = self.tmp / "licences.sqlite3"
        self.envfile = self.tmp / "voice.env"
        self.envfile.write_text("", encoding="utf-8")
        self._saved_env = {name: os.environ.get(name) for name in ENV_NAMES}
        for name in ENV_NAMES:
            os.environ.pop(name, None)
        os.environ["LICENCE_DB_PATH"] = str(self.db)
        os.environ["VOICE_ENV_FILE"] = str(self.envfile)
        os.environ["ELEVENLABS_API_KEY"] = "test-key-try"
        self._saved_db = os.environ.get("LICENCE_DB_PATH")
        self._saved_envfile = os.environ.get("VOICE_ENV_FILE")
        av._reset_env_cache()
        tv._reset_for_tests()
        self.calls: list[dict] = []
        self._orig_synth = av._eleven_synthesize
        self.fail = False

        def fake_synth(text, voice, model=None, speed=None):
            self.calls.append({"text": text, "voice": voice, "model": model, "speed": speed})
            if self.fail:
                raise av.ProviderError("elevenlabs_status_500")
            return AUDIO

        av._eleven_synthesize = fake_synth
        self._n = 0

    def tearDown(self):
        av._eleven_synthesize = self._orig_synth
        av._reset_env_cache()
        tv._reset_for_tests()
        for name, value in self._saved_env.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        if self._saved_db is None:
            os.environ.pop("LICENCE_DB_PATH", None)
        else:
            os.environ["LICENCE_DB_PATH"] = self._saved_db
        if self._saved_envfile is None:
            os.environ.pop("VOICE_ENV_FILE", None)
        else:
            os.environ["VOICE_ENV_FILE"] = self._saved_envfile

    def _post(self, payload, ip="198.51.100.10", **kw):
        return self.client.post("/api/voice/try", json=payload, headers={"X-Real-IP": ip}, **kw)

    def _new_ip(self):
        self._n += 1
        return "203.0.113.%d" % (self._n + 1)

    # -- validation ---------------------------------------------------------

    def test_bad_persona(self):
        r = self._post({"persona": "bob", "text": "Welcome aboard."}, ip=self._new_ip())
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json(), {"ok": False, "error": "bad_persona"})
        self.assertEqual(len(self.calls), 0)

    def test_bad_text_empty_and_control_only(self):
        for bad in ("", "   ", "\n\t\r", None, 5, ["x"]):
            r = self._post({"persona": "iris", "text": bad}, ip=self._new_ip())
            self.assertEqual(r.status_code, 400, repr(bad))
            self.assertEqual(r.json(), {"ok": False, "error": "bad_text", "limit": 120})
        self.assertEqual(len(self.calls), 0)

    def test_text_121_rejected_and_120_accepted(self):
        r = self._post({"persona": "iris", "text": "a" * 121}, ip=self._new_ip())
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["error"], "bad_text")
        r = self._post({"persona": "iris", "text": "a" * 120}, ip=self._new_ip())
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.headers["content-type"], "audio/wav")
        self.assertEqual(self.calls[-1]["text"], "a" * 120)

    def test_control_characters_collapsed_and_text_normalised(self):
        r = self._post({"persona": "rex", "text": "  Welcome\r\n\taboard,\u00a0Captain.\u2014 "}, ip=self._new_ip())
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.calls[-1]["text"], "Welcome aboard, Captain.-")
        self.assertEqual(self.calls[-1]["voice"], "zc6OVIjixzOZm19Nn27u")
        self.assertEqual(self.calls[-1]["model"], "eleven_flash_v2_5")
        self.assertEqual(self.calls[-1]["speed"], "1.12")

    def test_every_persona_uses_its_voice(self):
        want = {"iris": "bz9ZKXGSEr9POXBEKWV6", "rex": "zc6OVIjixzOZm19Nn27u",
                "sana": "ftDdhfYtmfGP0tFlBYA1", "miles": "JT6JlLsNCIFkPtexGwcM"}
        for persona, voice in want.items():
            r = self._post({"persona": persona, "text": "Line one for %s." % persona}, ip=self._new_ip())
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(r.headers["x-voice-voice"], voice)
            self.assertEqual(r.headers["x-voice-provider"], "elevenlabs")
            self.assertEqual(self.calls[-1]["voice"], voice)

    def test_oversize_body_rejected(self):
        r = self.client.post("/api/voice/try", content=b'{"persona":"iris","text":"' + b"a" * 5000 + b'"}',
                             headers={"Content-Type": "application/json", "X-Real-IP": self._new_ip()})
        self.assertEqual(r.status_code, 413)
        self.assertEqual(r.json()["error"], "too_large")

    def test_bad_json_rejected(self):
        r = self.client.post("/api/voice/try", content=b"not json",
                             headers={"Content-Type": "application/json", "X-Real-IP": self._new_ip()})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["error"], "bad_request")

    # -- cache and daily cap ------------------------------------------------

    def test_cache_hit_returns_same_bytes_and_is_free(self):
        a = self._post({"persona": "sana", "text": "Positive rate. Welcome aboard, Captain."}, ip=self._new_ip())
        self.assertEqual(a.status_code, 200, a.text)
        self.assertEqual(a.headers["x-voice-cache"], "miss")
        first_remaining = int(a.headers["x-try-daily-chars-remaining"])
        b = self._post({"persona": "sana", "text": "Positive rate.  Welcome aboard, Captain. "}, ip=self._new_ip())
        self.assertEqual(b.status_code, 200, b.text)
        self.assertEqual(b.headers["x-voice-cache"], "hit")
        self.assertEqual(a.content, b.content)
        self.assertEqual(len(self.calls), 1, "cache hit must not call the provider")
        self.assertEqual(int(b.headers["x-try-daily-chars-remaining"]), first_remaining)
        conn = sqlite3.connect(str(self.db))
        row = conn.execute("SELECT chars, requests FROM try_voice_usage").fetchone()
        conn.close()
        self.assertEqual(row, (len("Positive rate. Welcome aboard, Captain."), 1))
        # different persona, same text is a separate cache entry
        c = self._post({"persona": "iris", "text": "Positive rate. Welcome aboard, Captain."}, ip=self._new_ip())
        self.assertEqual(c.headers["x-voice-cache"], "miss")
        self.assertEqual(len(self.calls), 2)

    def test_cache_persists_across_limiter_reset(self):
        a = self._post({"persona": "miles", "text": "Positive rate. Gear up."}, ip=self._new_ip())
        self.assertEqual(a.headers["x-voice-cache"], "miss")
        tv._reset_for_tests()
        b = self._post({"persona": "miles", "text": "Positive rate. Gear up."}, ip=self._new_ip())
        self.assertEqual(b.headers["x-voice-cache"], "hit")
        self.assertEqual(len(self.calls), 1)

    def test_global_daily_cap_falls_back(self):
        os.environ["TRY_VOICE_DAILY_CHARS"] = "20"
        a = self._post({"persona": "iris", "text": "Welcome aboard."}, ip=self._new_ip())  # 15 chars
        self.assertEqual(a.status_code, 200, a.text)
        b = self._post({"persona": "iris", "text": "Welcome aboard again."}, ip=self._new_ip())  # 21 chars
        self.assertEqual(b.status_code, 429)
        body = b.json()
        self.assertEqual(body["error"], "daily_cap")
        self.assertEqual(body["fallback"], "/audio/crew/iris-intro.mp3")
        self.assertIn("retry-after", b.headers)
        self.assertEqual(len(self.calls), 1)
        # a hit on the first phrase is still served while the cap is full
        c = self._post({"persona": "iris", "text": "Welcome aboard."}, ip=self._new_ip())
        self.assertEqual(c.status_code, 200)
        self.assertEqual(c.headers["x-voice-cache"], "hit")
        self.assertEqual(c.headers["x-try-daily-chars-remaining"], "5")

    def test_provider_failure_is_503_and_not_charged(self):
        self.fail = True
        r = self._post({"persona": "miles", "text": "Gear up."}, ip=self._new_ip())
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.json(), {"ok": False, "error": "unavailable", "fallback": "/audio/crew/miles-intro.mp3"})
        conn = sqlite3.connect(str(self.db))
        rows = conn.execute("SELECT COUNT(*) FROM try_voice_usage").fetchone()[0]
        cached = conn.execute("SELECT COUNT(*) FROM try_voice_cache").fetchone()[0]
        conn.close()
        self.assertEqual(rows, 0)
        self.assertEqual(cached, 0)
        self.fail = False
        again = self._post({"persona": "miles", "text": "Gear up."}, ip=self._new_ip())
        self.assertEqual(again.status_code, 200)
        self.assertEqual(again.headers["x-voice-cache"], "miss")

    def test_missing_key_is_503(self):
        os.environ.pop("ELEVENLABS_API_KEY", None)
        av._reset_env_cache()
        r = self._post({"persona": "rex", "text": "Gear up."}, ip=self._new_ip())
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.json()["error"], "unavailable")
        self.assertEqual(len(self.calls), 0)

    # -- per-visitor limits -------------------------------------------------

    def test_visitor_window_limit_counts_hits_too(self):
        os.environ["TRY_VOICE_VISITOR_WINDOW_MAX"] = "2"
        ip = self._new_ip()
        a = self._post({"persona": "iris", "text": "Welcome aboard."}, ip=ip)
        self.assertEqual(a.status_code, 200)
        self.assertEqual(a.headers["x-try-remaining"], "1")
        b = self._post({"persona": "iris", "text": "Welcome aboard."}, ip=ip)
        self.assertEqual(b.status_code, 200)
        self.assertEqual(b.headers["x-voice-cache"], "hit")
        self.assertEqual(b.headers["x-try-remaining"], "0")
        c = self._post({"persona": "iris", "text": "Welcome aboard."}, ip=ip)
        self.assertEqual(c.status_code, 429)
        self.assertEqual(c.json()["error"], "rate_limited")
        self.assertEqual(c.json()["fallback"], "/audio/crew/iris-intro.mp3")
        self.assertGreaterEqual(c.json()["retry_after"], 1)
        self.assertIn("retry-after", c.headers)
        self.assertEqual(len(self.calls), 1)
        # another visitor is unaffected
        d = self._post({"persona": "iris", "text": "Welcome aboard."}, ip=self._new_ip())
        self.assertEqual(d.status_code, 200)

    def test_visitor_day_limit(self):
        os.environ["TRY_VOICE_VISITOR_DAY_MAX"] = "2"
        os.environ["TRY_VOICE_VISITOR_WINDOW_MAX"] = "10"
        ip = self._new_ip()
        self.assertEqual(self._post({"persona": "rex", "text": "One."}, ip=ip).status_code, 200)
        self.assertEqual(self._post({"persona": "rex", "text": "Two."}, ip=ip).status_code, 200)
        r = self._post({"persona": "rex", "text": "Three."}, ip=ip)
        self.assertEqual(r.status_code, 429)
        self.assertEqual(r.json()["error"], "rate_limited")
        self.assertGreaterEqual(r.json()["retry_after"], 1)

    def test_no_raw_ip_or_text_in_responses(self):
        secret_ip = "203.0.113.199"
        phrase = "Welcome aboard, Captain."
        for payload in ({"persona": "iris", "text": phrase}, {"persona": "iris", "text": phrase}):
            r = self._post(payload, ip=secret_ip)
            blob = r.content + repr(dict(r.headers)).encode("utf-8")
            self.assertNotIn(secret_ip.encode(), blob)
            self.assertNotIn(phrase.encode(), blob)
        os.environ["TRY_VOICE_DAILY_CHARS"] = "1"
        r = self._post({"persona": "iris", "text": "Another long line."}, ip="203.0.113.198")
        blob = r.content + repr(dict(r.headers)).encode("utf-8")
        self.assertNotIn(b"203.0.113.198", blob)
        self.assertNotIn(b"Another long line.", blob)
        self.assertIn("no-store", r.headers.get("cache-control", ""))


if __name__ == "__main__":
    unittest.main()
