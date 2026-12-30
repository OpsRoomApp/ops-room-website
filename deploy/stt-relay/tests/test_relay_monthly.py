"""Round 2 relay tests: per-licence monthly caps, 60 s burst, usage report and over-cap codes.

Run from opsroom-website/deploy/stt-relay:
    python -m unittest discover -s tests -p "test_relay_monthly.py" -t .
or:
    python tests/test_relay_monthly.py
"""
from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import struct
import sys
import tempfile
import time
import unittest
from pathlib import Path

_RELAY_DIR = Path(__file__).resolve().parents[1]
if str(_RELAY_DIR) not in sys.path:
    sys.path.insert(0, str(_RELAY_DIR))

import relay  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from starlette.websockets import WebSocketDisconnect  # noqa: E402

ADMIN_KEY = "test-admin-key"
TOKEN = "opsr_" + "ab" * 24


def _wav(seconds: float = 1.0, rate: int = 16000) -> bytes:
    data = b"\x00\x00" * int(rate * seconds)
    header = b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVEfmt " + struct.pack(
        "<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16
    ) + b"data" + struct.pack("<I", len(data))
    return header + data


def _insert_usage(store: relay.Store, token_id: int, started_at: float, seconds: float, ok: bool = True) -> None:
    store.record_usage(token_id, "stream", started_at, started_at + seconds, seconds, ok,
                       "cap_reached" if not ok else "", customer_id="lic:test")


class StoreMonthlyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "relay.db")
        self.store = relay.Store(self.path)

    def tearDown(self) -> None:
        try:
            self.store.close()
        except Exception:
            pass

    def test_migration_of_old_schema_db(self) -> None:
        old_path = os.path.join(self.tmp.name, "old.db")
        conn = sqlite3.connect(old_path)
        conn.executescript(
            """
            CREATE TABLE tokens(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                token_hash TEXT NOT NULL UNIQUE,
                created_at REAL NOT NULL,
                revoked_at REAL,
                daily_minutes INTEGER NOT NULL,
                minute_seconds INTEGER NOT NULL
            );
            CREATE TABLE usage_log(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                token_id INTEGER NOT NULL,
                mode TEXT NOT NULL,
                started_at REAL NOT NULL,
                ended_at REAL NOT NULL,
                seconds REAL NOT NULL,
                ok INTEGER NOT NULL,
                error TEXT NOT NULL DEFAULT ''
            );
            """
        )
        conn.execute(
            "INSERT INTO tokens(name, token_hash, created_at, daily_minutes, minute_seconds) VALUES(?,?,?,?,?)",
            ("legacy-user", relay.hash_token("opsr_old"), time.time(), 120, 60),
        )
        conn.commit()
        conn.close()

        store = relay.Store(old_path)
        try:
            cols = {row[1] for row in store._db.execute("PRAGMA table_info(tokens)")}
            self.assertIn("licence_id", cols)
            self.assertIn("monthly_minutes", cols)
            ucols = {row[1] for row in store._db.execute("PRAGMA table_info(usage_log)")}
            self.assertIn("customer_id", ucols)
            self.assertIn("session_duration_seconds", ucols)
            row = store.resolve("opsr_old")
            self.assertIsNotNone(row)
            self.assertEqual(row["monthly_minutes"], 120)
            self.assertEqual(row["licence_id"], "")
            report = relay.token_report(store, row)
            self.assertEqual(report["monthly_minutes"], 120)
            self.assertEqual(report["usage"]["monthly_cap_seconds"], 7200)
            tid, token = store.create_token("lic:lic_new", 120, 60, licence_id="lic_new")
            row2 = store.resolve(token)
            self.assertEqual(row2["licence_id"], "lic_new")
            self.assertEqual(relay.token_report(store, row2)["monthly_minutes"], 120)
        finally:
            store.close()

    def test_report_math_and_default_cap(self) -> None:
        tid, token = self.store.create_token("lic:lic_a", 120, 60, licence_id="lic_a")
        now = time.time()
        row = self.store.resolve(token)
        _insert_usage(self.store, tid, now - 0.5, 30.0)
        report = relay.token_report(self.store, row, now)
        self.assertEqual(report["licence_id"], "lic_a")
        self.assertEqual(report["monthly_minutes"], 120)
        usage = report["usage"]
        self.assertEqual(usage["month"], time.strftime("%Y-%m", time.gmtime(now)))
        self.assertAlmostEqual(usage["month_seconds"], 30.0, places=2)
        self.assertAlmostEqual(usage["month_minutes"], 0.5, places=2)
        self.assertEqual(usage["monthly_cap_seconds"], 7200)
        self.assertEqual(usage["daily_cap_seconds"], 7200)
        self.assertAlmostEqual(usage["month_remaining_seconds"], 7170.0, places=1)
        self.assertAlmostEqual(usage["month_remaining_minutes"], 119.5, places=2)
        _start, nxt = relay.month_bounds(now)
        self.assertEqual(usage["resets_at"], round(nxt, 3))
        self.assertEqual(usage["minute_cap_seconds"], 60)

    def test_previous_month_usage_does_not_count(self) -> None:
        tid, token = self.store.create_token("lic:lic_b", 1, 60, licence_id="lic_b")
        now = 1_800_000_000.0  # fixed instant inside a UTC month
        month_start, _nxt = relay.month_bounds(now)
        _insert_usage(self.store, tid, month_start - 3600.0, 600.0)  # last month, 10 min
        _insert_usage(self.store, tid, month_start + 10.0, 10.0)  # this month, 10 s
        row = self.store.resolve(token)
        report = relay.token_report(self.store, row, now)
        self.assertAlmostEqual(report["usage"]["month_seconds"], 10.0, places=2)
        allowed, reason = relay.check_caps(self.store, row, now, need=1.0)
        self.assertEqual(reason, "")
        self.assertAlmostEqual(allowed, 50.0, places=1)
        # Next month the 10 s of this month do not count either (cap 60 s, burst free).
        next_month = relay.month_bounds(now)[1] + 5.0
        row = self.store.resolve(token)
        allowed2, reason2 = relay.check_caps(self.store, row, next_month, need=1.0)
        self.assertEqual(reason2, "")
        self.assertAlmostEqual(allowed2, 60.0, places=1)

    def test_burst_limit_60s_per_minute(self) -> None:
        tid, token = self.store.create_token("lic:lic_c", 120, 60, licence_id="lic_c")
        now = time.time()
        _insert_usage(self.store, tid, now - 10.0, 60.0)
        row = self.store.resolve(token)
        allowed, reason = relay.check_caps(self.store, row, now, need=1.0)
        self.assertEqual(allowed, -1.0)
        self.assertEqual(reason, "minute_cap_reached")
        # Old burst outside the rolling 60 s window does not block.
        tid2, token2 = self.store.create_token("lic:lic_c2", 120, 60, licence_id="lic_c2")
        _insert_usage(self.store, tid2, now - 130.0, 60.0)
        row2 = self.store.resolve(token2)
        allowed2, reason2 = relay.check_caps(self.store, row2, now, need=1.0)
        self.assertEqual(reason2, "")
        self.assertGreater(allowed2, 0.0)

    def test_monthly_cap_reached_and_priority(self) -> None:
        tid, token = self.store.create_token("lic:lic_d", 1, 60, licence_id="lic_d")
        now = time.time()
        row = self.store.resolve(token)
        self.assertEqual(relay.check_caps(self.store, row, now, need=1.0)[1], "")
        _insert_usage(self.store, tid, now - 100.0, 60.0)  # 1 of 1 minute, outside burst window
        row = self.store.resolve(token)
        allowed, reason = relay.check_caps(self.store, row, now, need=1.0)
        self.assertEqual((allowed, reason), (-1.0, "monthly_cap_reached"))
        # Both limits exceeded: the monthly cap is reported first.
        _insert_usage(self.store, tid, now - 5.0, 0.5)
        row = self.store.resolve(token)
        self.assertEqual(relay.check_caps(self.store, row, now, need=1.0)[1], "monthly_cap_reached")

    def test_set_monthly_cap(self) -> None:
        _tid, token = self.store.create_token("lic:lic_e", 120, 60, licence_id="lic_e")
        self.assertTrue(self.store.set_monthly_cap("lic:lic_e", 30))
        row = self.store.resolve(token)
        report = relay.token_report(self.store, row)
        self.assertEqual(report["monthly_minutes"], 30)
        self.assertEqual(report["usage"]["monthly_cap_seconds"], 1800)
        self.assertTrue(self.store.set_monthly_cap(str(row["id"]), 45))
        self.assertEqual(relay.token_report(self.store, self.store.resolve(token))["monthly_minutes"], 45)
        self.assertFalse(self.store.set_monthly_cap("nobody", 45))

    def test_usage_survives_reopen_and_revoke(self) -> None:
        tid, token = self.store.create_token("lic:lic_f", 120, 60, licence_id="lic_f")
        now = time.time()
        _insert_usage(self.store, tid, now - 2.0, 42.0)
        self.store.close()
        reopened = relay.Store(self.path)
        try:
            row = reopened.resolve(token)
            self.assertIsNotNone(row)
            report = relay.token_report(reopened, row, now)
            self.assertAlmostEqual(report["usage"]["month_seconds"], 42.0, places=2)
            self.assertEqual(report["usage"]["month_minutes"], 0.7)
            self.assertTrue(reopened.revoke_token("lic:lic_f"))
            self.assertIsNotNone(reopened.resolve(token)["revoked_at"])
        finally:
            reopened.close()


class FakeUpstream:
    """Minimal AssemblyAI v3 streaming stand-in for relay.open_upstream."""

    def __init__(self) -> None:
        self.sent: list[object] = []
        self.terminated = asyncio.Event()
        self.closed = False

    async def send(self, payload) -> None:
        self.sent.append(payload)
        if isinstance(payload, str) and "Terminate" in payload:
            self.terminated.set()

    def __aiter__(self):
        return self._gen()

    async def _gen(self):
        yield json.dumps({"type": "Begin", "id": "sess-1", "configuration": {"model": "mock"}})
        try:
            await asyncio.wait_for(self.terminated.wait(), timeout=3.0)
        except asyncio.TimeoutError:
            pass
        yield json.dumps({"type": "Turn", "end_of_turn": True, "turn_order": 0,
                          "transcript": "roger", "words": [{"text": "roger", "start": 0, "end": 500,
                                                            "confidence": 0.9}]})
        yield json.dumps({"type": "Termination"})

    async def close(self) -> None:
        self.closed = True


class ApiMonthlyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cfg = relay.Config(
            assembly_key="test-assembly-key",
            admin_key=ADMIN_KEY,
            db_path=os.path.join(self.tmp.name, "relay.db"),
            default_monthly_minutes=120,
            default_minute_seconds=60,
            max_stream_seconds=900.0,
        )
        self.store = relay.Store(self.cfg.db_path)
        self.addCleanup(self.store.close)
        self.app = relay.create_app(self.cfg, self.store)
        self.client = TestClient(self.app)
        self.admin = {"x-admin-key": ADMIN_KEY}

    def _token(self, name: str, monthly: int, minute: int, licence_id: str = "") -> str:
        _tid, token = self.store.create_token(name, monthly, minute, licence_id=licence_id)
        return token

    def test_healthz_and_admin_token_routes(self) -> None:
        r = self.client.get("/healthz")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["version"], "1.1.0")
        self.assertEqual(body["monthly_minutes_default"], 120)
        self.assertEqual(body["minute_seconds_default"], 60)

        self.assertEqual(self.client.post("/admin/tokens", json={"name": "x"}).status_code, 401)
        r = self.client.post("/admin/tokens", headers=self.admin,
                             json={"name": "lic:lic_1", "licence_id": "lic_1", "monthly_minutes": 90})
        self.assertEqual(r.status_code, 201, r.text)
        created = r.json()
        self.assertEqual(created["monthly_minutes"], 90)
        self.assertEqual(created["minute_seconds"], 60)
        self.assertEqual(created["licence_id"], "lic_1")
        self.assertTrue(created["token"].startswith("opsr_"))

        r = self.client.post("/admin/tokens", headers=self.admin,
                             json={"name": "legacy-style", "daily_minutes": 30})
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json()["monthly_minutes"], 30)

        r = self.client.post("/admin/tokens", headers=self.admin,
                             json={"name": "bad-cap", "monthly_minutes": 0})
        self.assertEqual(r.status_code, 400)

        listed = self.client.get("/admin/tokens", headers=self.admin).json()["tokens"]
        by_name = {t["name"]: t for t in listed}
        self.assertEqual(by_name["lic:lic_1"]["licence_id"], "lic_1")
        self.assertEqual(by_name["lic:lic_1"]["monthly_minutes"], 90)
        self.assertEqual(by_name["lic:lic_1"]["usage"]["monthly_cap_seconds"], 5400)

        # PATCH cap
        r = self.client.patch("/admin/tokens/lic:lic_1/cap", headers=self.admin, json={"monthly_minutes": 45})
        self.assertEqual(r.status_code, 200, r.text)
        patched = r.json()
        self.assertEqual(patched["monthly_minutes"], 45)
        self.assertEqual(patched["usage"]["monthly_cap_seconds"], 2700)
        self.assertEqual(self.client.patch("/admin/tokens/lic:lic_1/cap", headers=self.admin,
                                           json={"monthly_minutes": 0}).status_code, 400)
        self.assertEqual(self.client.patch("/admin/tokens/lic:lic_1/cap", headers=self.admin,
                                           json={"monthly_minutes": "50"}).status_code, 400)
        self.assertEqual(self.client.patch("/admin/tokens/unknown/cap", headers=self.admin,
                                           json={"monthly_minutes": 50}).status_code, 404)
        self.assertEqual(self.client.patch("/admin/tokens/lic:lic_1/cap", json={"monthly_minutes": 50}).status_code, 401)

        # /v1/usage exposes licence, month and cap fields
        tok = created["token"]
        usage = self.client.get("/v1/usage", headers={"authorization": "Bearer " + tok}).json()
        self.assertEqual(usage["licence_id"], "lic_1")
        self.assertEqual(usage["usage"]["monthly_cap_seconds"], 2700)
        self.assertIn("month_remaining_minutes", usage["usage"])
        self.assertIn("resets_at", usage["usage"])

    def test_file_over_monthly_cap_returns_429_code(self) -> None:
        token = self._token("lic:lic_file", 1, 60, licence_id="lic_file")
        row = self.store.resolve(token)
        now = time.time()
        _insert_usage(self.store, row["id"], now - 120.0, 60.0)
        r = self.client.post("/v1/transcribe", headers={"authorization": "Bearer " + token},
                             content=_wav(1.0), params={"language": "en"})
        self.assertEqual(r.status_code, 429, r.text)
        body = r.json()
        self.assertEqual(body["ok"], False)
        self.assertEqual(body["code"], "monthly_cap_reached")
        self.assertEqual(body["detail"], relay.CLOUD_LIMIT_TEXT)
        self.assertEqual(body["usage"]["monthly_cap_seconds"], 60)
        self.assertEqual(body["usage"]["month_remaining_seconds"], 0)

    def test_file_over_burst_returns_minute_code(self) -> None:
        token = self._token("lic:lic_burst", 120, 60, licence_id="lic_burst")
        row = self.store.resolve(token)
        now = time.time()
        _insert_usage(self.store, row["id"], now - 5.0, 60.0)
        r = self.client.post("/v1/transcribe", headers={"authorization": "Bearer " + token}, content=_wav(1.0))
        self.assertEqual(r.status_code, 429, r.text)
        self.assertEqual(r.json()["code"], "minute_cap_reached")
        self.assertEqual(r.json()["detail"], relay.CLOUD_LIMIT_TEXT)

    def _ws_messages(self, token: str) -> tuple[list[dict], int | None]:
        messages: list[dict] = []
        close_code = None
        with self.client.websocket_connect("/v1/stream?token=" + token) as ws:
            try:
                while True:
                    message = ws.receive()
                    if message.get("type") == "websocket.close":
                        close_code = message.get("code")
                        break
                    if message.get("text"):
                        messages.append(json.loads(message["text"]))
            except WebSocketDisconnect as exc:
                close_code = exc.code
        return messages, close_code

    def test_websocket_over_monthly_cap_error_and_4429(self) -> None:
        token = self._token("lic:lic_ws", 1, 60, licence_id="lic_ws")
        row = self.store.resolve(token)
        _insert_usage(self.store, row["id"], time.time() - 120.0, 60.0)
        messages, close_code = self._ws_messages(token)
        self.assertTrue(messages)
        first = messages[0]
        self.assertEqual(first["type"], "error")
        self.assertEqual(first["code"], "monthly_cap_reached")
        self.assertEqual(first["message"], relay.CLOUD_LIMIT_TEXT)
        self.assertEqual(close_code, relay.CLOSE_CAP)

    def test_websocket_revoked_and_unknown_tokens(self) -> None:
        token = self._token("lic:lic_rev", 120, 60, licence_id="lic_rev")
        self.assertTrue(self.store.revoke_token("lic:lic_rev"))
        messages, close_code = self._ws_messages(token)
        self.assertEqual(messages[0]["code"], "revoked")
        self.assertEqual(close_code, relay.CLOSE_REVOKED)
        messages, close_code = self._ws_messages("opsr_not_a_token")
        self.assertEqual(messages[0]["code"], "unauthorized")
        self.assertEqual(close_code, relay.CLOSE_UNAUTHORIZED)
        r = self.client.get("/v1/usage", headers={"authorization": "Bearer " + token})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["code"], "revoked")

    def test_websocket_mid_stream_burst_cap(self) -> None:
        token = self._token("lic:lic_mid", 10, 60, licence_id="lic_mid")
        fake = FakeUpstream()

        async def fake_open_upstream(url, headers, timeout):
            return fake

        original = relay.open_upstream
        relay.open_upstream = fake_open_upstream
        self.addCleanup(lambda: setattr(relay, "open_upstream", original))

        chunk = b"\x00\x00" * 16000 * 7  # 7 s of 16 kHz mono PCM per chunk
        messages: list[dict] = []
        close_code = None
        with self.client.websocket_connect("/v1/stream?token=" + token) as ws:
            for _ in range(12):
                ws.send_bytes(chunk)
            try:
                while True:
                    message = ws.receive()
                    if message.get("type") == "websocket.close":
                        close_code = message.get("code")
                        break
                    if message.get("text"):
                        messages.append(json.loads(message["text"]))
            except WebSocketDisconnect as exc:
                close_code = exc.code
        errors = [m for m in messages if m.get("type") == "error"]
        done = [m for m in messages if m.get("type") == "done"]
        self.assertTrue(errors, messages)
        self.assertEqual(errors[-1]["code"], "minute_cap_reached")
        self.assertEqual(errors[-1]["message"], relay.CLOUD_LIMIT_TEXT)
        self.assertTrue(done, messages)
        self.assertTrue(done[-1]["cap_reached"])
        self.assertEqual(done[-1]["cap_code"], "minute_cap_reached")
        self.assertEqual(close_code, relay.CLOSE_CAP)
        # 60 s of audio was accepted (burst limit) and billed; the month report shows it.
        row = self.store.resolve(token)
        report = relay.token_report(self.store, row)
        self.assertGreaterEqual(report["usage"]["month_seconds"], 59.0)
        self.assertLessEqual(report["usage"]["month_seconds"], 61.0)
        usage_rows = self.store.recent_usage(row["id"], 5)
        self.assertEqual(usage_rows[0]["error"], "minute_cap_reached")

    def test_websocket_normal_stream_under_cap(self) -> None:
        token = self._token("lic:lic_ok", 120, 60, licence_id="lic_ok")
        fake = FakeUpstream()

        async def fake_open_upstream(url, headers, timeout):
            return fake

        original = relay.open_upstream
        relay.open_upstream = fake_open_upstream
        self.addCleanup(lambda: setattr(relay, "open_upstream", original))
        chunk = b"\x00\x00" * 16000 * 2  # 2 s
        messages: list[dict] = []
        close_code = None
        with self.client.websocket_connect("/v1/stream?token=" + token) as ws:
            ws.send_bytes(chunk)
            ws.send_text(json.dumps({"type": "Terminate"}))
            try:
                while True:
                    message = ws.receive()
                    if message.get("type") == "websocket.close":
                        close_code = message.get("code")
                        break
                    if message.get("text"):
                        messages.append(json.loads(message["text"]))
            except WebSocketDisconnect as exc:
                close_code = exc.code
        done = [m for m in messages if m.get("type") == "done"]
        self.assertTrue(done, messages)
        self.assertFalse(done[-1]["cap_reached"])
        self.assertEqual(done[-1]["cap_code"], "")
        self.assertEqual(done[-1]["text"], "roger")
        self.assertEqual(close_code, 1000)
        row = self.store.resolve(token)
        self.assertAlmostEqual(relay.token_report(self.store, row)["usage"]["month_seconds"], 2.0, places=1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
