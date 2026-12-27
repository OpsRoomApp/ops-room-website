"""Round 5: gift Pro licences to current Discord members (prepared, idempotent)."""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

_BOOT_DIR = Path(tempfile.mkdtemp(prefix="gift-boot-"))
os.environ["LICENCE_DB_PATH"] = str(_BOOT_DIR / "licences.sqlite3")
os.environ["ADMIN_API_TOKEN"] = "bot-gift-test-token"
os.environ["LICENCE_DEVICE_PROOF"] = "off"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import app_gifts  # noqa: E402
import app_stripe  # noqa: E402

AUTH = {"Authorization": "Bearer bot-gift-test-token"}
MEMBERS = [
    {"discord_id": 1001, "name": "Anna"},
    {"discord_id": 1002, "name": "Ben"},
    {"discord_id": 1003, "name": "Cara"},
]


class GiftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = _BOOT_DIR / "gift-test-live.sqlite3"
        os.environ["LICENCE_DB_PATH"] = str(cls.db)
        os.environ["ADMIN_API_TOKEN"] = "bot-gift-test-token"
        cls.app = FastAPI()
        cls.app.include_router(app_gifts.router)
        cls.app.include_router(app_stripe.router)
        # Force schema creation on the temporary DB.
        conn = app_stripe._connect()
        conn.close()

    def setUp(self):
        self.db = self.__class__.db
        os.environ["LICENCE_DB_PATH"] = str(self.db)
        os.environ["ADMIN_API_TOKEN"] = "bot-gift-test-token"
        conn = sqlite3.connect(str(self.db))
        conn.row_factory = sqlite3.Row
        for table in ("pro_gifts", "stripe_orders", "activations", "licences"):
            conn.execute(f"DELETE FROM {table}")
        conn.commit()
        conn.close()
        self.client = TestClient(self.app)

    def _licence_rows(self):
        conn = sqlite3.connect(str(self.db))
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM licences ORDER BY licence_key").fetchall()
        conn.close()
        return rows

    def _add_paid(self, discord_id: int):
        conn = sqlite3.connect(str(self.db))
        conn.row_factory = sqlite3.Row
        now = int(__import__("time").time())
        key = "OR-PAID-AAAA-BBBB-CCCC"
        conn.execute(
            "INSERT INTO licences(licence_key, licence_id, plan, flags, seats, status, created_at, expires_at, note) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (key, "lic_paid_1", "pro", json.dumps(["pro.career"]), 6, "active", now, now + 86400, "Stripe cs_test"),
        )
        conn.execute(
            "INSERT INTO stripe_orders(session_id, licence_key, licence_id, status, created_at, paid_at, discord_id, revoked_at) "
            "VALUES (?,?,?,?,?,?,?,NULL)",
            ("cs_test", key, "lic_paid_1", "fulfilled", now, now, discord_id),
        )
        conn.commit()
        conn.close()

    def test_dry_run_lists_members_and_writes_nothing(self):
        r = self.client.post("/api/pro/gift/dry-run", headers=AUTH, json={"members": MEMBERS})
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["source"], "gift_members_2026_12")
        self.assertEqual(data["would_gift_count"], 3)
        self.assertEqual(data["already_count"], 0)
        self.assertEqual(
            data["would_gift"],
            [{"discord_id": 1001, "name": "Anna"}, {"discord_id": 1002, "name": "Ben"}, {"discord_id": 1003, "name": "Cara"}],
        )
        self.assertEqual(self._licence_rows(), [])
        conn = sqlite3.connect(str(self.db))
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM pro_gifts").fetchone()[0], 0)
        conn.close()

    def test_dry_run_requires_bot_token(self):
        r = self.client.post("/api/pro/gift/dry-run", json={"members": MEMBERS})
        self.assertEqual(r.status_code, 401)

    def test_apply_mints_real_pro_licences_and_is_idempotent(self):
        r = self.client.post("/api/pro/gift/apply", headers=AUTH, json={"members": MEMBERS, "source": "gift_members_2026_12"})
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["granted_count"], 3)
        self.assertEqual(data["skipped_count"], 0)
        keys = [g["licence_key"] for g in data["granted"]]
        self.assertEqual(len(set(keys)), 3)
        rows = self._licence_rows()
        self.assertEqual(len(rows), 3)
        for row in rows:
            self.assertRegex(row["licence_key"], r"^OR-[0-9A-Z]{4}-[0-9A-Z]{4}-[0-9A-Z]{4}-[0-9A-Z]{4}$")
            self.assertEqual(row["plan"], "pro")
            self.assertEqual(int(row["seats"]), 6)
            self.assertEqual(row["status"], "active")
            self.assertEqual(row["note"], "gift_members_2026_12")
            self.assertEqual(int(row["expires_at"]), app_gifts.NO_EXPIRY_TS)
            self.assertEqual(set(json.loads(row["flags"])), set(app_stripe.PRO_FLAGS))

        # Discord IDs are linked in pro_gifts.
        conn = sqlite3.connect(str(self.db))
        links = conn.execute("SELECT discord_id, licence_key, source FROM pro_gifts ORDER BY discord_id").fetchall()
        conn.close()
        self.assertEqual([row[0] for row in links], [1001, 1002, 1003])
        self.assertTrue(all(row[2] == "gift_members_2026_12" for row in links))
        self.assertEqual(sorted(row[1] for row in links), sorted(keys))

        # Repeat apply: no second licence.
        r2 = self.client.post("/api/pro/gift/apply", headers=AUTH, json={"members": MEMBERS})
        self.assertEqual(r2.status_code, 200)
        data2 = r2.json()
        self.assertEqual(data2["granted_count"], 0)
        self.assertEqual(data2["skipped_count"], 3)
        self.assertEqual(len(self._licence_rows()), 3)

        # Dry run now shows all three already have Pro.
        r3 = self.client.post("/api/pro/gift/dry-run", headers=AUTH, json={"members": MEMBERS})
        self.assertEqual(r3.json()["would_gift_count"], 0)
        self.assertEqual(r3.json()["already_count"], 3)

    def test_member_with_paid_pro_is_skipped(self):
        self._add_paid(1002)
        r = self.client.post("/api/pro/gift/apply", headers=AUTH, json={"members": MEMBERS})
        data = r.json()
        self.assertEqual(data["granted_count"], 2)
        self.assertEqual(data["skipped_count"], 1)
        self.assertEqual(data["skipped"][0]["discord_id"], 1002)
        conn = sqlite3.connect(str(self.db))
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM licences WHERE note='gift_members_2026_12'").fetchone()[0], 2)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM stripe_orders WHERE discord_id=1002").fetchone()[0], 1)
        conn.close()

    def test_status_and_members_include_gift_licence(self):
        self.client.post("/api/pro/gift/apply", headers=AUTH, json={"members": MEMBERS[:1]})
        r = self.client.get("/api/stripe/discord/status?discord_id=1001", headers=AUTH)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["pro"])
        self.assertIsNotNone(r.json()["since"])
        r2 = self.client.get("/api/stripe/discord/members", headers=AUTH)
        self.assertIn(1001, r2.json()["discord_ids"])

    def test_apply_requires_bot_token_and_valid_source(self):
        self.assertEqual(self.client.post("/api/pro/gift/apply", json={"members": MEMBERS}).status_code, 401)
        r = self.client.post("/api/pro/gift/apply", headers=AUTH, json={"members": MEMBERS, "source": "other"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self._licence_rows(), [])


if __name__ == "__main__":
    unittest.main()
