"""Tests for the licence <-> STT relay token link (admin-api/stt_relay_link.py,
stt_relay_api.py and the licence/payment hooks).

Run from opsroom-website/admin-api:
    python -m unittest tests.test_stt_relay_link

Temp licence DB + temp relay DB (created with the OLD relay schema to prove the
migration).  No network, no real keys, no relay process needed.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import auth  # noqa: E402
import licence_guard  # noqa: E402
import stt_relay_api  # noqa: E402
import stt_relay_link as link  # noqa: E402

RELAY_SRC = Path(__file__).resolve().parents[2] / "deploy" / "stt-relay" / "relay.py"

OLD_RELAY_SCHEMA = """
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

LICENCE_SCHEMA = """
CREATE TABLE licences (
    licence_key TEXT PRIMARY KEY,
    licence_id  TEXT NOT NULL UNIQUE,
    plan        TEXT NOT NULL DEFAULT 'pro',
    flags       TEXT NOT NULL DEFAULT '[]',
    seats       INTEGER NOT NULL DEFAULT 6,
    status      TEXT NOT NULL DEFAULT 'active',
    created_at  INTEGER NOT NULL,
    expires_at  INTEGER NOT NULL,
    note        TEXT
);
CREATE TABLE activations (
    licence_key    TEXT NOT NULL,
    seat_index     INTEGER NOT NULL,
    device_salt    TEXT NOT NULL,
    device_hash    TEXT NOT NULL,
    activated_at   INTEGER NOT NULL,
    last_check_at  INTEGER,
    nonce          TEXT,
    nonce_issued_at INTEGER,
    revoked_at     INTEGER,
    PRIMARY KEY (licence_key, seat_index)
);
"""

ENV_KEYS = ("LICENCE_DB_PATH", "STT_RELAY_DB", "STT_MONTHLY_MINUTES", "STT_BURST_SECONDS",
            "STT_RELAY_PUBLIC_URL", "LICENCE_DEVICE_PROOF")


class SttRelayLinkTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="opsroom-stt-link-")
        self.root = Path(self.tmp.name)
        self.lic_db = self.root / "licences.sqlite3"
        self.relay_db = self.root / "relay.db"
        self._saved_env = {key: os.environ.get(key) for key in ENV_KEYS}
        os.environ["LICENCE_DB_PATH"] = str(self.lic_db)
        os.environ["STT_RELAY_DB"] = str(self.relay_db)
        os.environ.pop("STT_MONTHLY_MINUTES", None)
        os.environ.pop("STT_BURST_SECONDS", None)
        os.environ["STT_RELAY_PUBLIC_URL"] = "https://relay.example.test/"
        os.environ.pop("LICENCE_DEVICE_PROOF", None)
        licence_guard.reset_for_tests()
        conn = sqlite3.connect(str(self.lic_db))
        conn.executescript(LICENCE_SCHEMA)
        conn.commit()
        conn.close()
        conn = sqlite3.connect(str(self.relay_db))
        conn.executescript(OLD_RELAY_SCHEMA)
        conn.commit()
        conn.close()
        self.n = 0

    def tearDown(self) -> None:
        for key, value in self._saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        licence_guard.reset_for_tests()
        self.tmp.cleanup()

    # -- helpers ---------------------------------------------------------------

    def _licence(self, plan="pro", flags=("pro.stt.cloud",), status="active", expires_in=86400,
                 note="", activate=True) -> tuple[str, str]:
        self.n += 1
        key = "OR-T%03d-0000-0000-%04d" % (self.n, self.n)
        ident = "lic_test_%04d" % self.n
        now = int(time.time())
        conn = sqlite3.connect(str(self.lic_db))
        conn.execute(
            "INSERT INTO licences(licence_key, licence_id, plan, flags, seats, status, created_at, expires_at, note) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (key, ident, plan, json.dumps(list(flags)), 2, status, now, now + expires_in, note),
        )
        if activate:
            salt = "00" * 16
            conn.execute(
                "INSERT OR REPLACE INTO activations(licence_key, seat_index, device_salt, device_hash, "
                "activated_at, last_check_at, nonce, nonce_issued_at, revoked_at) VALUES (?,?,?,?,?,?,NULL,NULL,NULL)",
                (key, 1, salt, hashlib.sha256(bytes.fromhex(salt)).hexdigest(), now, now),
            )
        conn.commit()
        conn.close()
        return key, ident

    def _relay(self, sql: str, params: tuple = ()):
        conn = sqlite3.connect(str(self.relay_db))
        conn.row_factory = sqlite3.Row
        try:
            cur = conn.execute(sql, params)
            rows = cur.fetchall()
            conn.commit()
            return rows
        finally:
            conn.close()

    def _lic_db(self, sql: str, params: tuple = ()):
        conn = sqlite3.connect(str(self.lic_db))
        conn.row_factory = sqlite3.Row
        try:
            cur = conn.execute(sql, params)
            rows = cur.fetchall()
            conn.commit()
            return rows
        finally:
            conn.close()

    def _seed_usage(self, token: str, seconds: float, started_at: float, ok: int = 1) -> None:
        rows = self._relay("SELECT id FROM tokens WHERE token_hash=?", (link._hash_token(token),))
        self.assertEqual(1, len(rows))
        self._relay(
            "INSERT INTO usage_log(token_id, mode, started_at, ended_at, seconds, ok, error, customer_id, "
            "session_duration_seconds) VALUES (?,?,?,?,?,?,?,?,?)",
            (int(rows[0]["id"]), "stream", started_at, started_at + seconds, seconds, ok, "",
             "lic", seconds),
        )

    # -- tests -----------------------------------------------------------------

    def test_migration_and_mint_idempotent(self) -> None:
        key, ident = self._licence(note="Pilot One <a@b.test>")
        result = link.sync_licence(key)
        self.assertTrue(result["ok"])
        self.assertEqual("active", result["state"])
        self.assertEqual("minted", result["reason"])
        self.assertEqual(ident, result["licence_id"])

        tokens = self._relay("SELECT * FROM tokens")
        self.assertEqual(1, len(tokens))
        row = tokens[0]
        self.assertEqual("lic:" + ident, row["name"])
        self.assertEqual(ident, row["licence_id"])
        self.assertEqual(120, int(row["monthly_minutes"]))
        self.assertEqual(60, int(row["minute_seconds"]))
        self.assertIsNone(row["revoked_at"])

        mapping = link.token_for_licence(ident)
        self.assertIsNotNone(mapping)
        token = mapping["token"]
        self.assertTrue(token.startswith("opsr_"))
        self.assertEqual(48, len(token) - len("opsr_"))
        self.assertEqual(link._hash_token(token), row["token_hash"])
        self.assertEqual(int(row["id"]), mapping["relay_token_id"])

        # Second sync: same token, no second row.
        again = link.sync_licence(key)
        self.assertEqual("active", again["state"])
        self.assertEqual("unchanged", again["reason"])
        self.assertEqual(1, len(self._relay("SELECT * FROM tokens")))
        self.assertEqual(token, link.token_for_licence(ident)["token"])

        # verify/idempotent by licence id as well
        by_id = link.sync_licence_id(ident)
        self.assertEqual("active", by_id["state"])
        self.assertEqual(1, len(self._relay("SELECT * FROM tokens")))

    def test_unknown_or_missing_store_is_safe(self) -> None:
        self.assertEqual("none", link.sync_licence("OR-NOPE-0000-0000-0000")["state"])
        os.environ["STT_RELAY_DB"] = str(self.root / "missing" / "relay.db")
        key, _ident = self._licence()
        result = link.sync_licence(key)
        self.assertTrue(result["ok"])  # never raises into the hook
        self.assertEqual("error", result["state"])
        self.assertEqual("relay_store_unavailable", result["reason"])
        self.assertFalse((self.root / "missing").exists())  # never creates a relay DB
        self.assertFalse(link.relay_store_ok())
        self.assertEqual({}, link.usage_for_month())

    def test_usage_month_and_report(self) -> None:
        key, ident = self._licence(note="")
        link.sync_licence(key)
        token = link.token_for_licence(ident)["token"]
        now = time.time()
        month_start, month_end = link.month_bounds(now)
        self._seed_usage(token, 300.0, now - 30)                      # this month, ok
        self._seed_usage(token, 120.0, now - 20, ok=0)                # capped session, counted like the relay cap
        self._seed_usage(token, 500.0, month_start - 3600)            # last month, not counted
        self._seed_usage(token, 240.0, month_end + 10)                # next month, not counted

        usage = link.usage_for_month()
        self.assertIn(ident, usage)
        self.assertAlmostEqual(420.0, usage[ident]["used_seconds"], places=2)
        self.assertAlmostEqual(7.0, usage[ident]["used_minutes"], places=2)

        report = link.licence_usage_report()
        self.assertTrue(report["ok"])
        self.assertTrue(report["relay_store"])
        self.assertEqual(1, len(report["licences"]))
        item = report["licences"][0]
        self.assertEqual(ident, item["licence_id"])
        self.assertEqual(120, item["monthly_minutes"])
        self.assertAlmostEqual(7.0, item["used_minutes"], places=2)
        self.assertAlmostEqual(113.0, item["remaining_minutes"], places=2)
        self.assertEqual("active", item["relay_token"])
        self.assertTrue(item["pro_active"])
        self.assertEqual(month_end, item["resets_at"])
        self.assertEqual("..." + key[-4:], item["key_masked"])
        blob = json.dumps(report)
        self.assertNotIn(key, blob)
        self.assertNotIn(token, blob)
        self.assertEqual(1, report["totals"]["with_token"])
        self.assertAlmostEqual(5.0, report["totals"]["used_minutes"], places=2)

    def test_revoke_restore_and_non_pro(self) -> None:
        key, ident = self._licence()
        link.sync_licence(key)
        token = link.token_for_licence(ident)["token"]
        self.assertTrue(link.revoke_for_licence_key(key))
        row = self._relay("SELECT revoked_at FROM tokens WHERE licence_id=?", (ident,))[0]
        self.assertIsNotNone(row["revoked_at"])
        self.assertIsNotNone(link.token_for_licence(ident)["revoked_at"])
        self.assertFalse(link.revoke_for_licence_key(key))  # already revoked, no change

        # Licence active again -> same token restored.
        restored = link.sync_licence(key)
        self.assertEqual("active", restored["state"])
        self.assertEqual("restored", restored["reason"])
        row = self._relay("SELECT revoked_at, token_hash FROM tokens WHERE licence_id=?", (ident,))[0]
        self.assertIsNone(row["revoked_at"])
        self.assertEqual(link._hash_token(token), row["token_hash"])
        self.assertIsNone(link.token_for_licence(ident)["revoked_at"])

        # Licence status revoked -> sync revokes the token.
        self._lic_db("UPDATE licences SET status='revoked' WHERE licence_id=?", (ident,))
        res = link.sync_licence(key)
        self.assertEqual("revoked", res["state"])
        self.assertIsNotNone(self._relay("SELECT revoked_at FROM tokens WHERE licence_id=?", (ident,))[0]["revoked_at"])

        # Expired Pro licence revokes too.
        key2, ident2 = self._licence(expires_in=-10)
        res2 = link.sync_licence(key2)
        self.assertEqual("none", res2["state"])  # never minted for an expired licence
        self.assertEqual([], self._relay("SELECT * FROM tokens WHERE licence_id=?", (ident2,)))

        # Non-Pro plan never gets a token.
        key3, ident3 = self._licence(plan="standard", flags=())
        res3 = link.sync_licence(key3)
        self.assertEqual("none", res3["state"])
        self.assertEqual([], self._relay("SELECT * FROM tokens WHERE licence_id=?", (ident3,)))

        # Pro flag without plan pro still qualifies.
        key4, ident4 = self._licence(plan="standard", flags=("pro.first_officer",))
        self.assertEqual("active", link.sync_licence(key4)["state"])

    def test_set_monthly_cap(self) -> None:
        key, ident = self._licence()
        link.sync_licence(key)
        result = link.set_monthly_cap(ident, 90)
        self.assertTrue(result["ok"])
        self.assertEqual(90, result["monthly_minutes"])
        self.assertEqual(90, int(self._relay("SELECT monthly_minutes FROM tokens WHERE licence_id=?", (ident,))[0][0]))
        self.assertEqual(90, link.token_for_licence(ident)["monthly_minutes"])
        self.assertEqual("bad_minutes", link.set_monthly_cap(ident, 0)["reason"])
        self.assertEqual("bad_minutes", link.set_monthly_cap(ident, True)["reason"])
        self.assertEqual("bad_minutes", link.set_monthly_cap(ident, "x")["reason"])
        self.assertEqual("bad_minutes", link.set_monthly_cap(ident, 100001)["reason"])
        self.assertEqual("token_not_found", link.set_monthly_cap("lic_no_such", 60)["reason"])
        report = link.licence_usage_report()
        self.assertEqual(90, report["licences"][0]["monthly_minutes"])

    def test_reconcile(self) -> None:
        key_a, ident_a = self._licence()
        key_b, ident_b = self._licence(status="revoked")
        key_c, ident_c = self._licence(plan="standard", flags=())
        link.sync_licence(key_a)
        # Simulate a token that exists in the relay for an active Pro licence but has no mapping.
        self._relay(
            "INSERT INTO tokens(name, token_hash, created_at, revoked_at, daily_minutes, minute_seconds, "
            "licence_id, monthly_minutes) VALUES (?,?,?,NULL,120,60,?,120)",
            ("lic:" + ident_b, link._hash_token("opsr_old"), time.time(), ident_b),
        )
        # Orphan mapping (licence no longer exists).
        self._lic_db(
            "INSERT INTO stt_relay_tokens(licence_id, licence_key, token, relay_token_id, name, monthly_minutes, "
            "created_at, revoked_at, updated_at) VALUES (?,?,?,?,?,?,?,NULL,?)",
            ("lic_gone", "OR-GONE", "opsr_gone", 99, "lic:lic_gone", 120, int(time.time()), int(time.time())),
        )
        result = link.reconcile()
        self.assertTrue(result["ok"])
        self.assertEqual(4, result["checked"])  # 3 licences + 1 orphan mapping
        self.assertEqual(1, result["active"])
        self.assertEqual(2, result["revoked"])
        self.assertEqual(1, result["none"])
        self.assertEqual(0, result["errors"])
        self.assertIsNotNone(self._relay("SELECT revoked_at FROM tokens WHERE licence_id=?", (ident_b,))[0]["revoked_at"])
        self.assertIsNone(self._relay("SELECT revoked_at FROM tokens WHERE licence_id=?", (ident_a,))[0]["revoked_at"])
        self.assertEqual([], self._relay("SELECT * FROM tokens WHERE licence_id=?", (ident_c,)))

    def test_hooks_revoke_in_app_licences(self) -> None:
        import app_licences as lic

        key, ident = self._licence()
        link.sync_licence(key)
        self.assertIsNone(self._relay("SELECT revoked_at FROM tokens WHERE licence_id=?", (ident,))[0]["revoked_at"])
        saved_path = lic.DB_PATH
        lic.DB_PATH = self.lic_db
        try:
            self.assertTrue(lic.revoke_licence(key))
        finally:
            lic.DB_PATH = saved_path
        self.assertIsNotNone(self._relay("SELECT revoked_at FROM tokens WHERE licence_id=?", (ident,))[0]["revoked_at"])

    def test_app_endpoint(self) -> None:
        app = FastAPI()
        app.include_router(stt_relay_api.licence_router)
        client = TestClient(app)

        key, ident = self._licence()
        resp = client.get("/api/licence/stt-relay", headers={"X-Licence-Key": key})
        self.assertEqual(200, resp.status_code, resp.text)
        body = resp.json()
        self.assertTrue(body["ok"])
        self.assertEqual("assemblyai", body["provider"])
        self.assertTrue(body["configured"])
        self.assertTrue(body["token"].startswith("opsr_"))
        self.assertEqual("https://relay.example.test", body["relay_url"])
        self.assertEqual(ident, body["licence_id"])
        self.assertEqual(120, body["monthly_minutes"])
        self.assertEqual(60, body["minute_seconds"])
        self.assertEqual(0.0, body["used_minutes"])
        self.assertEqual(120.0, body["remaining_minutes"])
        self.assertFalse(body["over_cap"])
        self.assertEqual("local", body["fallback"])
        # Token minted on first use and stable on the second call.
        self.assertEqual(body["token"], client.get("/api/licence/stt-relay", headers={"X-Licence-Key": key}).json()["token"])

        # Over the monthly cap: still 200 with over_cap true, remaining 0.
        self._seed_usage(body["token"], 7200.0, time.time() - 60)
        over = client.get("/api/licence/stt-relay", headers={"X-Licence-Key": key}).json()
        self.assertTrue(over["over_cap"])
        self.assertEqual(0.0, over["remaining_minutes"])
        self.assertEqual(120.0, over["used_minutes"])

        # Non-Pro licence refused.
        key_std, _ = self._licence(plan="standard", flags=())
        bad = client.get("/api/licence/stt-relay", headers={"X-Licence-Key": key_std})
        self.assertEqual(403, bad.status_code)
        self.assertEqual("flag_off", bad.json()["code"])
        self.assertFalse(bad.json()["ok"])

        # Unknown key refused.
        unknown = client.get("/api/licence/stt-relay", headers={"X-Licence-Key": "OR-NOPE-0000-0000-0000"})
        self.assertEqual(403, unknown.status_code)
        self.assertEqual("invalid_key", unknown.json()["code"])

        # No relay store: 200, configured false, empty token.
        os.environ["STT_RELAY_DB"] = str(self.root / "absent" / "relay.db")
        key2, _ = self._licence()
        off = client.get("/api/licence/stt-relay", headers={"X-Licence-Key": key2})
        self.assertEqual(200, off.status_code)
        self.assertFalse(off.json()["configured"])
        self.assertEqual("", off.json()["token"])
        self.assertEqual(120.0, off.json()["remaining_minutes"])

    def test_admin_routes(self) -> None:
        key, ident = self._licence(note="Admin view")
        link.sync_licence(key)
        token = link.token_for_licence(ident)["token"]
        self._seed_usage(token, 600.0, time.time() - 5)
        app = FastAPI()
        app.include_router(stt_relay_api.router)
        app.dependency_overrides[auth.verify_session] = lambda: {"sub": "github:tester"}
        client = TestClient(app)

        resp = client.get("/api/stt/admin/usage")
        self.assertEqual(200, resp.status_code, resp.text)
        body = resp.json()
        self.assertEqual(1, len(body["licences"]))
        self.assertEqual(10.0, body["licences"][0]["used_minutes"])
        self.assertAlmostEqual(10.0, body["totals"]["used_minutes"], places=2)

        month = time.strftime("%Y-%m", time.gmtime())
        self.assertEqual(200, client.get("/api/stt/admin/usage", params={"month": month}).status_code)
        self.assertEqual(400, client.get("/api/stt/admin/usage", params={"month": "2026-13"}).status_code)
        self.assertEqual("bad_month", client.get("/api/stt/admin/usage", params={"month": "nope"}).json()["code"])

        cap = client.post("/api/stt/admin/cap", json={"licence_id": ident, "monthly_minutes": 60})
        self.assertEqual(200, cap.status_code, cap.text)
        self.assertEqual(60, cap.json()["monthly_minutes"])
        self.assertEqual(60, int(self._relay("SELECT monthly_minutes FROM tokens WHERE licence_id=?", (ident,))[0][0]))

        ref = hashlib.sha256(("opsroom-licence:" + key.upper()).encode("utf-8")).hexdigest()[:16]
        by_ref = client.post("/api/stt/admin/cap", json={"ref": ref, "monthly_minutes": 45})
        self.assertEqual(200, by_ref.status_code, by_ref.text)
        self.assertEqual(404, client.post("/api/stt/admin/cap", json={"ref": "0000000000000000", "monthly_minutes": 45}).status_code)
        self.assertEqual(400, client.post("/api/stt/admin/cap", json={"licence_id": ident, "monthly_minutes": -1}).status_code)

        sync = client.post("/api/stt/admin/sync")
        self.assertEqual(200, sync.status_code)
        self.assertTrue(sync.json()["ok"])

        app.dependency_overrides.clear()
        self.assertEqual(401, client.get("/api/stt/admin/usage").status_code)

    def test_relay_caps_on_minted_token(self) -> None:
        """When the relay module has the monthly cap, the minted token obeys it."""
        if not RELAY_SRC.is_file():
            self.skipTest("relay.py not present")
        spec = importlib.util.spec_from_file_location("opsroom_relay_for_test", RELAY_SRC)
        relay = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = relay
        try:
            spec.loader.exec_module(relay)
        except Exception as exc:  # noqa: BLE001
            self.skipTest("relay.py not importable: %s" % type(exc).__name__)
        store = relay.Store(str(self.relay_db))
        try:
            key, ident = self._licence()
            link.sync_licence(key)
            token = link.token_for_licence(ident)["token"]
            row = store.resolve(token)
            self.assertIsNotNone(row)
            if "monthly_minutes" not in row.keys():
                self.skipTest("relay.py monthly cap not present yet")
            self.assertEqual(120, int(row["monthly_minutes"]))
            self.assertEqual(ident, row["licence_id"])
            allowed, reason = relay.check_caps(store, row, time.time(), need=1.0)
            self.assertEqual("", reason)
            self.assertGreater(allowed, 0)
            self._seed_usage(token, 7200.0, time.time() - 30)
            allowed, reason = relay.check_caps(store, row, time.time(), need=1.0)
            self.assertEqual("monthly_cap_reached", reason)
            self.assertLess(allowed, 0)
            # Revoked token no longer resolves as valid (revoked_at set).
            link.revoke_for_licence_key(key)
            row2 = store.resolve(token)
            self.assertIsNotNone(row2["revoked_at"])
        finally:
            store.close()


if __name__ == "__main__":
    unittest.main()
