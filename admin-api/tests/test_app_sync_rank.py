"""Career rank-up detection in the cloud sync push (7-rank ladder payload).

A career record promoted to a higher rank queues one 'career_rank' pending
action for the bot when the licence is bound to a Discord account. The payload
carries the 7-rank ladder id, the airline name and code and the rank progress
(report text + rank card). Repeat pushes, an equal or lower rank (a new Cadet
profile), a rank reset, missing binding and a missing bot DB queue nothing.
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


def career_payload(rank_id: str, *, airline="Lufthansa", code="DLH", hours=0.0, sectors=0,
                   landings=0, quality=0.0, seniority=0.0, pace="standard") -> dict:
    """A stored career file shaped like the app (profile + totals)."""
    return {
        "profile": {
            "rank_id": rank_id,
            "airline": airline,
            "airline_code": code,
            "seniority": seniority,
        },
        "totals": {
            "block_hours": hours,
            "sectors": sectors,
            "landings": landings,
            "landing_quality": quality,
        },
        "progression_pace": pace,
    }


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

    def _push(self, payload: dict, *, updated_at: str, base_version: int, record_id: str = "profile"):
        body = {
            "records": [
                {
                    "kind": "career",
                    "id": record_id,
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

    def _public(self):
        conn = sqlite3.connect(str(self.db))
        conn.row_factory = sqlite3.Row
        try:
            row = conn.execute(
                "SELECT rank_id, airline FROM sync_career_public WHERE licence_id=?", ("lic_sync_rank",)
            ).fetchone()
            return (row["rank_id"], row["airline"]) if row else None
        except sqlite3.OperationalError:
            return None
        finally:
            conn.close()

    def test_promotions_queue_one_career_rank_action_with_airline_and_progress(self):
        # First sync stores Cadet at the entry rank: not a promotion, no event.
        self._push(career_payload("cadet"), updated_at="2026-01-01T00:00:00Z", base_version=0)
        self.assertEqual(self._actions(), [])
        self.assertEqual(self._public(), ("cadet", "Lufthansa"))

        # Cadet -> First Officer: progress to Senior First Officer with pace "standard"
        # (gates x0.5): hours 100/600, sectors 50/600, landings 40/500, quality 70/72,
        # seniority 22/30 -> min = 40/500 = 0.08.
        fo = career_payload("first_officer", hours=100, sectors=50, landings=40, quality=70, seniority=22)
        self._push(fo, updated_at="2026-01-01T00:01:00Z", base_version=1)
        actions = self._actions()
        self.assertEqual(len(actions), 1)
        kind, payload, status = actions[0]
        self.assertEqual((kind, status), ("career_rank", "pending"))
        self.assertEqual(payload, {
            "discord_id": DISCORD_ID,
            "from_rank": "cadet",
            "to_rank": "first_officer",
            "airline": "Lufthansa",
            "airline_code": "DLH",
            "progress": 0.08,
            "profiles": [
                {"rank_id": "first_officer", "airline": "Lufthansa", "airline_code": "DLH", "progress": 0.08},
            ],
        })

        # Same rank again (newer stamp) must not queue a second message.
        self._push({**fo, "updated_utc": "x"}, updated_at="2026-01-01T00:02:00Z", base_version=2)
        self.assertEqual(len(self._actions()), 1)

        # First Officer -> Captain (pace "realistic"): next rank Training Captain
        # (3500 h ref): 800/3500, 400/1800, 300/1400, 80/82, 50/70 -> min = 300/1400 = 0.2143.
        captain = career_payload("captain", hours=800, sectors=400, landings=300, quality=80, seniority=50,
                                 pace="realistic")
        self._push(captain, updated_at="2026-01-01T00:03:00Z", base_version=3)
        actions = self._actions()
        self.assertEqual(len(actions), 2)
        self.assertEqual(actions[1][0], "career_rank")
        self.assertEqual(actions[1][1], {
            "discord_id": DISCORD_ID,
            "from_rank": "first_officer",
            "to_rank": "captain",
            "airline": "Lufthansa",
            "airline_code": "DLH",
            "progress": 0.2143,
            "profiles": [
                {"rank_id": "captain", "airline": "Lufthansa", "airline_code": "DLH", "progress": 0.2143},
            ],
        })

        # Captain again: nothing new.
        self._push(captain, updated_at="2026-01-01T00:04:00Z", base_version=4)
        self.assertEqual(len(self._actions()), 2)

    def test_no_discord_binding_means_no_action(self):
        conn = sqlite3.connect(str(self.db))
        conn.execute("DELETE FROM stripe_orders")
        conn.commit()
        conn.close()
        self._push(career_payload("cadet"), updated_at="2026-01-01T00:00:00Z", base_version=0)
        fo = career_payload("first_officer", hours=100, sectors=50, landings=40, quality=70, seniority=22)
        self._push(fo, updated_at="2026-01-01T00:01:00Z", base_version=1)
        self.assertEqual(self._actions(), [])
        self.assertIsNone(self._public())

    def test_captain_jump_queues_one_action_and_rank_reset_queues_nothing(self):
        self._push(career_payload("cadet"), updated_at="2026-01-01T00:00:00Z", base_version=0)
        self.assertEqual(self._actions(), [])
        captain = career_payload("captain", hours=800, sectors=400, landings=300, quality=80, seniority=50)
        self._push(captain, updated_at="2026-01-01T00:01:00Z", base_version=1)
        actions = self._actions()
        self.assertEqual(len(actions), 1)
        self.assertEqual(actions[0][1]["from_rank"], "cadet")
        self.assertEqual(actions[0][1]["to_rank"], "captain")
        self.assertEqual(actions[0][1]["airline"], "Lufthansa")
        self.assertEqual(self._public(), ("captain", "Lufthansa"))

        # A rank reset (captain -> cadet) never posts and never lowers the public rank.
        self._push(career_payload("cadet"), updated_at="2026-01-01T00:02:00Z", base_version=2)
        self.assertEqual(len(self._actions()), 1)
        self.assertEqual(self._public(), ("captain", "Lufthansa"))

    def test_missing_bot_db_still_accepts_sync(self):
        os.environ["OPS_CONTROL_DB"] = str(self.tmp / "missing.sqlite3")
        self._push(career_payload("cadet"), updated_at="2026-01-01T00:00:00Z", base_version=0)
        fo = career_payload("first_officer", hours=100, sectors=50, landings=40, quality=70, seniority=22)
        self._push(fo, updated_at="2026-01-01T00:01:00Z", base_version=1)
        self.assertEqual(self._actions(), [])

    def test_legacy_contract_rank_career_file_uses_contract_airline(self):
        # Old career files only carry profile.contract_rank (cadet / first_officer /
        # captain) and no airline or totals; the airline comes from the app contract.
        legacy_cadet = {"profile": {"contract_rank": "cadet", "contract_id": "regional_turboprop"}}
        legacy_fo = {"profile": {"contract_rank": "first_officer", "contract_id": "regional_turboprop"}}
        self._push(legacy_cadet, updated_at="2026-01-01T00:00:00Z", base_version=0)
        self.assertEqual(self._actions(), [])
        self._push(legacy_fo, updated_at="2026-01-01T00:01:00Z", base_version=1)
        actions = self._actions()
        self.assertEqual(len(actions), 1)
        payload = actions[0][1]
        self.assertEqual(payload["to_rank"], "first_officer")
        self.assertEqual(payload["from_rank"], "cadet")
        self.assertEqual(payload["airline"], "Regional Connect")
        self.assertEqual(payload["airline_code"], "RC")
        # No totals in a legacy file: no progress value is invented.
        self.assertNotIn("progress", payload)
        self.assertEqual(payload["profiles"], [
            {"rank_id": "first_officer", "airline": "Regional Connect", "airline_code": "RC"},
        ])

    def test_new_cadet_profile_at_another_airline_is_skipped(self):
        fo = career_payload("first_officer", hours=100, sectors=50, landings=40, quality=70, seniority=22)
        self._push(fo, updated_at="2026-01-01T00:01:00Z", base_version=0)
        self.assertEqual(len(self._actions()), 1)
        self.assertEqual(self._public(), ("first_officer", "Lufthansa"))

        # A second career profile starts as Cadet at British Airways.
        cadet_ba = career_payload("cadet", airline="British Airways", code="BAW")
        self._push(cadet_ba, updated_at="2026-01-01T00:02:00Z", base_version=0, record_id="profile:ba")
        self.assertEqual(len(self._actions()), 1)
        self.assertEqual(self._public(), ("first_officer", "Lufthansa"))

        # A lower or equal rank in the new profile is skipped too.
        so_ba = career_payload("second_officer", airline="British Airways", code="BAW", hours=20, sectors=10,
                               landings=8, quality=60, seniority=12)
        self._push(so_ba, updated_at="2026-01-01T00:03:00Z", base_version=1, record_id="profile:ba")
        self.assertEqual(len(self._actions()), 1)
        self.assertEqual(self._public(), ("first_officer", "Lufthansa"))

        # A higher rank in the new profile posts once, naming its own airline.
        sfo_ba = career_payload("senior_first_officer", airline="British Airways", code="BAW", hours=700,
                                sectors=350, landings=280, quality=75, seniority=35)
        self._push(sfo_ba, updated_at="2026-01-01T00:04:00Z", base_version=2, record_id="profile:ba")
        actions = self._actions()
        self.assertEqual(len(actions), 2)
        payload = actions[1][1]
        self.assertEqual(payload["from_rank"], "first_officer")
        self.assertEqual(payload["to_rank"], "senior_first_officer")
        self.assertEqual(payload["airline"], "British Airways")
        self.assertEqual(payload["airline_code"], "BAW")
        # Both profiles travel in the payload; the highest one wins in the bot.
        self.assertEqual([p["rank_id"] for p in payload["profiles"]], ["first_officer", "senior_first_officer"])
        self.assertEqual(self._public(), ("senior_first_officer", "British Airways"))


if __name__ == "__main__":
    unittest.main()
