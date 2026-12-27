"""Career rank-up detection in the cloud sync push.

A career record promoted cadet -> first_officer or first_officer -> captain
queues one 'career_rank' pending action for the bot when the licence is bound
to a Discord account. Repeat pushes, missing binding and skipped steps queue
nothing.
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path

_BOOT_DIR = Path(tempfile.mkdtemp(prefix="sync-rank-boot-"))
os.environ["LICENCE_DB_PATH"] = str(_BOOT_DIR / "licences.sqlite3")
os.environ["ADMIN_API_TOKEN"] = "admin-test-token-052"
os.environ["LICENCE_DEVICE_PROOF"] = "off"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import app_sync  # noqa: E402
import licence_guard  # noqa: E402

KEY = "OR-SYNC-RANK-0000-0001"
DISCORD_ID = 4242


class SyncRankTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = FastAPI()
        cls.app.include_router(app_sync.router)

    def setUp(self):
        licence_guard.reset_for_tests()
        self.tmp = Path(tempfile.mkdtemp(prefix="sync-rank-"))
        self.db = self.tmp / "licences.sqlite3"
        self.bot_db = self.tmp / "bot.sqlite3"
        os.environ["LICENCE_DB_PATH"] = str(self.db)
        os.environ["OPS_CONTROL_DB"] = str(self.bot_db)

        now = int(time.time())
        conn = sqlite3.connect(str(self.db))
        conn.executescript(
            """
            CREATE TABLE licences (
                licence_key TEXT PRIMARY KEY,
                licence_id  TEXT NOT NULL UNIQUE,
                plan        TEXT NOT NULL DEFAULT 'pro',
                flags       TEXT NOT NULL DEFAULT '[]',
                seats       INTEGER NOT NULL DEFAULT 2,
                status      TEXT NOT NULL DEFAULT 'active',
                created_at  INTEGER NOT NULL,
                expires_at  INTEGER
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
            CREATE TABLE stripe_orders (
                session_id TEXT PRIMARY KEY,
                licence_key TEXT,
                status TEXT,
                paid_at INTEGER,
                discord_id INTEGER
            );
            """
        )
        conn.execute(
            "INSERT INTO licences(licence_key, licence_id, plan, flags, seats, status, created_at, expires_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (KEY, "lic_sync_rank", "pro", json.dumps(["pro.cloud_logbook", "pro.career"]), 6, "active", now, now + 86400),
        )
        conn.execute(
            "INSERT INTO activations(licence_key, seat_index, device_salt, device_hash, activated_at, revoked_at) "
            "VALUES (?,1,?,?,?,NULL)",
            (KEY, "0" * 32, "hash", now),
        )
        # Optional per-test Discord binding.
        self._bind_discord(conn, DISCORD_ID)
        conn.commit()
        conn.close()

        bconn = sqlite3.connect(str(self.bot_db))
        bconn.execute(
            "CREATE TABLE pending_actions ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, action_type TEXT NOT NULL, "
            "payload_json TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', "
            "created_at TEXT NOT NULL, scheduled_at TEXT, processing_started_at TEXT, "
            "processed_at TEXT, attempts INTEGER NOT NULL DEFAULT 0, error TEXT, result_json TEXT)"
        )
        bconn.commit()
        bconn.close()

        self.client = TestClient(self.app, base_url="https://testserver")

    def tearDown(self):
        licence_guard.reset_for_tests()
        os.environ.pop("OPS_CONTROL_DB", None)

    def _bind_discord(self, conn, discord_id: int) -> None:
        conn.execute("DELETE FROM stripe_orders")
        conn.execute(
            "INSERT INTO stripe_orders(session_id, licence_key, status, paid_at, discord_id) VALUES (?,?,?,?,?)",
            ("cs_test_rank", KEY, "fulfilled", int(time.time()), discord_id),
        )
        conn.commit()

    def _push(self, rank: str | None, *, updated_at: str, base_version: int):
        payload = {"profile": {"contract_rank": rank}} if rank is not None else {"profile": {}}
        body = {
            "records": [
                {
                    "kind": "career",
                    "id": "profile",
                    "base_version": base_version,
                    "deleted": False,
                    "updated_at": updated_at,
                    "payload": payload,
                }
            ]
        }
        r = self.client.post(
            "/api/sync/push", headers={"X-Licence-Key": KEY}, json=body
        )
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["ok"])
        return r.json()

    def _actions(self):
        conn = sqlite3.connect(str(self.bot_db))
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(
                "SELECT action_type, payload_json, status FROM pending_actions ORDER BY id"
            ).fetchall()
        finally:
            conn.close()
        return [(row["action_type"], json.loads(row["payload_json"]), row["status"]) for row in rows]

    def test_promotions_queue_one_career_rank_action_each(self):
        # First sync stores cadet; there is no previous rank, so no event.
        self._push("cadet", updated_at="2026-01-01T00:00:00Z", base_version=0)
        self.assertEqual(self._actions(), [])

        self._push("first_officer", updated_at="2026-01-01T00:01:00Z", base_version=1)
        actions = self._actions()
        self.assertEqual(
            actions,
            [("career_rank", {"discord_id": DISCORD_ID, "from_rank": "cadet", "to_rank": "first_officer"}, "pending")],
        )

        # Same rank again (newer stamp) must not queue a second message.
        self._push("first_officer", updated_at="2026-01-01T00:02:00Z", base_version=2)
        self.assertEqual(len(self._actions()), 1)

        self._push("captain", updated_at="2026-01-01T00:03:00Z", base_version=3)
        actions = self._actions()
        self.assertEqual(len(actions), 2)
        self.assertEqual(actions[1][0], "career_rank")
        self.assertEqual(
            actions[1][1],
            {"discord_id": DISCORD_ID, "from_rank": "first_officer", "to_rank": "captain"},
        )

        # Captain again: nothing new.
        self._push("captain", updated_at="2026-01-01T00:04:00Z", base_version=4)
        self.assertEqual(len(self._actions()), 2)

    def test_no_discord_binding_means_no_action(self):
        conn = sqlite3.connect(str(self.db))
        conn.execute("DELETE FROM stripe_orders")
        conn.commit()
        conn.close()
        self._push("cadet", updated_at="2026-01-01T00:00:00Z", base_version=0)
        self._push("first_officer", updated_at="2026-01-01T00:01:00Z", base_version=1)
        self.assertEqual(self._actions(), [])

    def test_skipped_step_and_rank_reset_queue_nothing(self):
        self._push("cadet", updated_at="2026-01-01T00:00:00Z", base_version=0)
        self._push("captain", updated_at="2026-01-01T00:01:00Z", base_version=1)
        self.assertEqual(self._actions(), [])

    def test_missing_bot_db_still_accepts_sync(self):
        os.environ["OPS_CONTROL_DB"] = str(self.tmp / "missing.sqlite3")
        self._push("cadet", updated_at="2026-01-01T00:00:00Z", base_version=0)
        self._push("first_officer", updated_at="2026-01-01T00:01:00Z", base_version=1)
        self.assertEqual(self._actions(), [])


if __name__ == "__main__":
    unittest.main()
