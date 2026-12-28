"""Tests for the server-side usage meter (Billing page cost projection).

Run from opsroom-website/admin-api:
    python -m unittest tests.test_usage_meter

Covers:
  * monthly accumulation per provider/metric, month rollover, get_month shape
  * non-finite / negative / bool amounts are ignored
  * unwritable database falls back to memory and never raises
  * FO relay: mock mode meters nothing; a real stream meters one Cerebras call
    with estimated tokens; a reported usage chunk is used when present; an
    upstream timeout still meters the call; an unreachable provider is not metered
"""

from __future__ import annotations

import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import fo_relay as fr  # noqa: E402
import usage_meter as um  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

FO_ENV = (
    "FO_LLM_API_KEY", "FO_LLM_BASE_URL", "FO_LLM_MODEL", "FO_LLM_MOCK",
    "FO_LLM_MAX_TOKENS", "FO_LLM_TIMEOUT_SECONDS", "FO_LLM_RATE_LIMIT_PER_MIN",
    "FO_LLM_DAILY_CAP_PER_LICENCE", "FO_LLM_USAGE_DB",
    "FO_RELAY_PUBLIC_KEYS", "FO_RELAY_PUBLIC_KEY", "FO_RELAY_REQUIRE_AUTH",
    "FO_RELAY_TRUST_PROXY", "BILLING_USAGE_DB",
)


class UsageMeterStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self._saved = os.environ.get("BILLING_USAGE_DB")
        self._tmp = tempfile.TemporaryDirectory(prefix="usage-meter-")
        os.environ["BILLING_USAGE_DB"] = os.path.join(self._tmp.name, "sub", "billing-usage.sqlite3")
        um.reset_for_tests()

    def tearDown(self) -> None:
        if self._saved is None:
            os.environ.pop("BILLING_USAGE_DB", None)
        else:
            os.environ["BILLING_USAGE_DB"] = self._saved
        um.reset_for_tests()
        self._tmp.cleanup()

    def test_accumulates_per_provider_and_metric(self):
        um.record("cerebras", "calls", 1)
        um.record_many("cerebras", {"calls": 2, "prompt_tokens": 100.0, "completion_tokens": 25.0})
        um.record_many("azure_speech", {"characters": 450, "seconds": 12.5, "calls": 1})
        month = um.get_month()
        self.assertEqual(month["cerebras"]["calls"], 3.0)
        self.assertEqual(month["cerebras"]["prompt_tokens"], 100.0)
        self.assertEqual(month["cerebras"]["completion_tokens"], 25.0)
        self.assertEqual(month["azure_speech"]["characters"], 450.0)
        self.assertEqual(month["azure_speech"]["seconds"], 12.5)
        self.assertEqual(month["azure_speech"]["calls"], 1.0)
        # Writing a second time on the same month adds up in the DB too.
        um.record("cerebras", "calls", 4)
        self.assertEqual(um.get_month()["cerebras"]["calls"], 7.0)

    def test_month_rollover_keeps_months_separate(self):
        um.record("cerebras", "calls", 5, month="2026-11")
        um.record("cerebras", "calls", 2, month="2026-12")
        self.assertEqual(um.get_month("2026-11")["cerebras"]["calls"], 5.0)
        self.assertEqual(um.get_month("2026-12")["cerebras"]["calls"], 2.0)
        self.assertEqual(um.get_month("2026-10"), {})

    def test_get_month_shape_and_rounding(self):
        um.record_many("assemblyai", {"minutes": 1.23456789})
        month = um.get_month("2030-01")  # empty month is an empty dict
        self.assertEqual(month, {})
        data = um.get_month()
        self.assertIsInstance(data, dict)
        self.assertIsInstance(data["assemblyai"], dict)
        self.assertAlmostEqual(data["assemblyai"]["minutes"], 1.234568, places=6)

    def test_invalid_amounts_are_ignored(self):
        um.record_many("cerebras", {
            "calls": -1,
            "prompt_tokens": float("nan"),
            "completion_tokens": float("inf"),
            "total_tokens": True,
            "": 5,
            "ok": "12",
        })
        um.record("", "calls", 1)
        um.record_many("cerebras", "not-a-dict")  # type: ignore[arg-type]
        self.assertEqual(um.get_month(), {})
        um.record("cerebras", "calls", 0)
        self.assertEqual(um.get_month()["cerebras"]["calls"], 0.0)

    def test_unwritable_database_falls_back_to_memory_without_raising(self):
        blocker = Path(self._tmp.name) / "blocker"
        blocker.write_text("not a directory", encoding="utf-8")
        # A file used as a parent directory cannot be created or opened on any OS.
        os.environ["BILLING_USAGE_DB"] = str(blocker / "billing-usage.sqlite3")
        um.reset_for_tests()
        um.record_many("cerebras", {"calls": 3, "prompt_tokens": 60})
        data = um.get_month()
        self.assertEqual(data["cerebras"]["calls"], 3.0)
        self.assertEqual(data["cerebras"]["prompt_tokens"], 60.0)
        # A second write still accumulates in memory.
        um.record("cerebras", "calls", 1)
        self.assertEqual(um.get_month()["cerebras"]["calls"], 4.0)

    def test_database_file_is_private(self):
        um.record("cerebras", "calls", 1)
        path = Path(os.environ["BILLING_USAGE_DB"])
        self.assertTrue(path.is_file())
        if os.name == "posix":
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)


def _free_port() -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


class _FakeProvider:
    """Small OpenAI-compatible SSE stand-in: reports usage, times out, or fails."""

    PIECES = ("Copy that. ", "We are level at three five thousand. ")

    def __init__(self, mode: str = "ok"):
        self.mode = mode
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                return

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                if length:
                    self.rfile.read(length)
                if outer.mode == "slow":
                    time.sleep(1.3)
                if outer.mode == "error":
                    self.send_response(500)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                try:
                    for piece in outer.PIECES:
                        obj = {"choices": [{"delta": {"content": piece}}]}
                        self.wfile.write(("data: " + json.dumps(obj) + "\n\n").encode("utf-8"))
                        self.wfile.flush()
                    if outer.mode == "usage":
                        usage = {"choices": [], "usage": {"prompt_tokens": 111, "completion_tokens": 22,
                                                          "total_tokens": 133}}
                        self.wfile.write(("data: " + json.dumps(usage) + "\n\n").encode("utf-8"))
                    self.wfile.write(b"data: [DONE]\n\n")
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/v1"

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_exc):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=2)


class FoRelayMeteringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = FastAPI()
        cls.app.include_router(fr.router)
        cls.client = TestClient(cls.app)

    def setUp(self) -> None:
        self._saved = {name: os.environ.get(name) for name in FO_ENV}
        for name in FO_ENV:
            os.environ.pop(name, None)
        self._tmp = tempfile.TemporaryDirectory(prefix="fo-meter-")
        os.environ["BILLING_USAGE_DB"] = os.path.join(self._tmp.name, "billing-usage.sqlite3")
        os.environ["FO_LLM_USAGE_DB"] = os.path.join(self._tmp.name, "fo_daily.sqlite3")
        os.environ["FO_RELAY_REQUIRE_AUTH"] = "0"
        fr.reset_for_tests()
        um.reset_for_tests()

    def tearDown(self) -> None:
        for name, value in self._saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        fr.reset_for_tests()
        um.reset_for_tests()
        self._tmp.cleanup()

    def _chat(self, payload: dict):
        return self.client.post("/api/fo/chat", json=payload)

    def test_mock_mode_meters_nothing(self):
        os.environ["FO_LLM_MOCK"] = "1"
        r = self._chat({"text": "How is the ride?", "stream": False})
        self.assertEqual(200, r.status_code)
        self.assertTrue(r.json()["mock"])
        self.assertEqual({}, um.get_month())

    def test_real_stream_meters_one_call_with_estimated_tokens(self):
        with _FakeProvider("ok") as srv:
            os.environ["FO_LLM_API_KEY"] = "test-key"
            os.environ["FO_LLM_BASE_URL"] = srv.base_url
            r = self._chat({"text": "How is the ride?", "flight": {"callsign": "OPS1"}, "stream": True})
            self.assertEqual(200, r.status_code)
            self.assertIn("Copy that.", r.text)
        month = um.get_month()
        self.assertEqual(1.0, month["cerebras"]["calls"])
        reply_chars = sum(len(p) for p in _FakeProvider.PIECES)
        self.assertEqual((reply_chars + 3) // 4, month["cerebras"]["completion_tokens"])
        self.assertGreaterEqual(month["cerebras"]["prompt_tokens"], 1.0)
        self.assertEqual(
            month["cerebras"]["prompt_tokens"] + month["cerebras"]["completion_tokens"],
            month["cerebras"]["total_tokens"],
        )

    def test_non_stream_also_meters(self):
        with _FakeProvider("ok") as srv:
            os.environ["FO_LLM_API_KEY"] = "test-key"
            os.environ["FO_LLM_BASE_URL"] = srv.base_url
            r = self._chat({"text": "Say hi", "stream": False})
            self.assertEqual(200, r.status_code)
        self.assertEqual(1.0, um.get_month()["cerebras"]["calls"])

    def test_reported_usage_chunk_is_used_when_present(self):
        with _FakeProvider("usage") as srv:
            os.environ["FO_LLM_API_KEY"] = "test-key"
            os.environ["FO_LLM_BASE_URL"] = srv.base_url
            r = self._chat({"text": "Say hi", "stream": False})
            self.assertEqual(200, r.status_code)
            self.assertEqual("Copy that. We are level at three five thousand.", r.json()["reply"])
        month = um.get_month()["cerebras"]
        self.assertEqual(1.0, month["calls"])
        self.assertEqual(111.0, month["prompt_tokens"])
        self.assertEqual(22.0, month["completion_tokens"])
        self.assertEqual(133.0, month["total_tokens"])

    def test_timeout_still_meters_the_call(self):
        os.environ["FO_LLM_TIMEOUT_SECONDS"] = "0.5"
        with _FakeProvider("slow") as srv:
            os.environ["FO_LLM_API_KEY"] = "test-key"
            os.environ["FO_LLM_BASE_URL"] = srv.base_url
            r = self._chat({"text": "Say hi", "stream": False})
            self.assertEqual(504, r.status_code)
        month = um.get_month()["cerebras"]
        self.assertEqual(1.0, month["calls"])
        self.assertGreaterEqual(month["prompt_tokens"], 1.0)
        self.assertEqual(0.0, month["completion_tokens"])

    def test_upstream_http_error_counts_the_call(self):
        with _FakeProvider("error") as srv:
            os.environ["FO_LLM_API_KEY"] = "test-key"
            os.environ["FO_LLM_BASE_URL"] = srv.base_url
            r = self._chat({"text": "Say hi", "stream": False})
            self.assertEqual(502, r.status_code)
        self.assertEqual(1.0, um.get_month()["cerebras"]["calls"])

    def test_unreachable_provider_is_not_metered(self):
        os.environ["FO_LLM_API_KEY"] = "test-key"
        os.environ["FO_LLM_BASE_URL"] = f"http://127.0.0.1:{_free_port()}/v1"
        r = self._chat({"text": "Say hi", "stream": False})
        self.assertEqual(502, r.status_code)
        self.assertEqual({}, um.get_month())

    def test_meter_failure_does_not_break_the_chat(self):
        with _FakeProvider("ok") as srv:
            os.environ["FO_LLM_API_KEY"] = "test-key"
            os.environ["FO_LLM_BASE_URL"] = srv.base_url
            with mock.patch.object(um, "record_many", side_effect=RuntimeError("boom")):
                r = self._chat({"text": "Say hi", "stream": False})
            self.assertEqual(200, r.status_code)


if __name__ == "__main__":
    unittest.main()
