"""Tests for the Pro Discord role linking + refund/chargeback revoke (app_stripe).

Run:  cd opsroom-website/admin-api && python tests/test_app_stripe_discord.py

No network is used: app_stripe._stripe_post and app_stripe._stripe_get are
replaced by fakes.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path

_BOOT_DIR = Path(tempfile.mkdtemp(prefix="stripe-discord-boot-"))
os.environ["LICENCE_DB_PATH"] = str(_BOOT_DIR / "licences.sqlite3")
for _name in ("RESEND_API_KEY", "BREVO_API_KEY", "SMTP_HOST", "STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(_name, None)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import app_stripe as st  # noqa: E402

WEBHOOK_SECRET = "whsec_test_secret_discord"
BOT_TOKEN = "bot-secret-token-discord"
SESSION_ID = "cs_live_discord_1"
KEY = "OR-AAAA-BBBB-CCCC-DDDD"
DISCORD_ID = 123456789012345678


def _sign(raw: bytes, secret: str = WEBHOOK_SECRET, timestamp: int | None = None) -> str:
    t = str(int(timestamp if timestamp is not None else time.time()))
    signed = t.encode("ascii") + b"." + raw
    digest = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
    return f"t={t},v1={digest}"


def _charge_event(session_id: str, payment_intent: str = "pi_live_1", *, refunded: bool = True, amount_refunded: int = 2499) -> bytes:
    payload = {
        "id": "evt_charge_refund",
        "type": "charge.refunded",
        "data": {
            "object": {
                "id": "ch_live_1",
                "object": "charge",
                "payment_intent": payment_intent,
                "refunded": refunded,
                "amount_refunded": amount_refunded,
            }
        },
    }
    return json.dumps(payload).encode("utf-8")


def _dispute_event(kind: str, payment_intent: str = "pi_live_1", status: str = "needs_response") -> bytes:
    payload = {
        "id": "evt_dispute",
        "type": kind,
        "data": {
            "object": {
                "id": "dp_live_1",
                "object": "dispute",
                "payment_intent": payment_intent,
                "status": status,
            }
        },
    }
    return json.dumps(payload).encode("utf-8")


def _live_session(session_id: str = SESSION_ID, *, livemode: bool = True, payment_status: str = "paid",
                  amount_total: int = 2499, currency: str = "eur", pi_status: str = "succeeded",
                  refunded: bool = False, amount_refunded: int = 0, disputed: bool = False) -> dict:
    return {
        "id": session_id,
        "object": "checkout.session",
        "livemode": livemode,
        "payment_status": payment_status,
        "amount_total": amount_total,
        "currency": currency,
        "payment_intent": {
            "id": "pi_live_1",
            "status": pi_status,
            "latest_charge": {
                "id": "ch_live_1",
                "refunded": refunded,
                "amount_refunded": amount_refunded,
                "disputed": disputed,
            },
        },
    }


class ProDiscordTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="stripe-discord-test-")
        self.db = Path(self.tmp) / "licences.sqlite3"
        self.bot_db = Path(self.tmp) / "ops-control.db"
        self._make_bot_db()
        self._env: dict[str, str | None] = {}
        for name, value in (
            ("LICENCE_DB_PATH", str(self.db)),
            ("STRIPE_SECRET_KEY", "sk_live_fake"),
            ("STRIPE_WEBHOOK_SECRET", WEBHOOK_SECRET),
            ("STRIPE_PRICE_CENTS", None),
            ("STRIPE_CURRENCY", None),
            ("LICENCE_PRO_DAYS", None),
            ("PUBLIC_BASE_URL", "https://opsroom.live"),
            ("RESEND_API_KEY", None),
            ("BREVO_API_KEY", None),
            ("SMTP_HOST", None),
            ("ADMIN_API_TOKEN", BOT_TOKEN),
            ("OPS_CONTROL_DB", str(self.bot_db)),
            ("OPS_CONTROL_DB_PATH", None),
        ):
            self._env[name] = os.environ.get(name)
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        st.reset_for_tests()

        self.stripe_gets: list[str] = []
        self.session_reply: dict | Exception = _live_session()
        self.stripe_list_reply: dict = {"data": []}

        def fake_get(path: str) -> dict:
            self.stripe_gets.append(path)
            if path.startswith("/checkout/sessions?"):
                return self.stripe_list_reply
            if isinstance(self.session_reply, Exception):
                raise self.session_reply
            return self.session_reply

        self._orig_get = st._stripe_get
        self._orig_post = st._stripe_post
        st._stripe_get = fake_get
        st._stripe_post = lambda path, form, idempotency_key="": {"id": SESSION_ID, "url": "https://checkout.stripe.com/x"}

        self.app = FastAPI()
        self.app.include_router(st.router)
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        st._stripe_get = self._orig_get
        st._stripe_post = self._orig_post
        st.reset_for_tests()
        for name, value in self._env.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

    # -- helpers ----------------------------------------------------------

    def _make_bot_db(self) -> None:
        conn = sqlite3.connect(str(self.bot_db))
        conn.executescript(
            """
            CREATE TABLE pending_actions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                action_type TEXT NOT NULL,
                payload_json TEXT,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL,
                scheduled_at TEXT,
                processing_started_at TEXT,
                processed_at TEXT,
                attempts INTEGER NOT NULL DEFAULT 0,
                error TEXT,
                result_json TEXT
            );
            """
        )
        conn.commit()
        conn.close()

    def _rows(self, sql: str, args: tuple = (), db: Path | None = None) -> list[sqlite3.Row]:
        conn = sqlite3.connect(str(db or self.db))
        conn.row_factory = sqlite3.Row
        try:
            return conn.execute(sql, args).fetchall()
        finally:
            conn.close()

    def _pending_actions(self) -> list[dict]:
        rows = self._rows("SELECT * FROM pending_actions ORDER BY id", db=self.bot_db)
        out = []
        for r in rows:
            payload = json.loads(r["payload_json"] or "{}")
            out.append({"action_type": r["action_type"], "status": r["status"], "payload": payload})
        return out

    def _make_order(self, *, status: str = "fulfilled", session_id: str = SESSION_ID, key: str = KEY,
                    discord_id: int | None = None, payment_intent: str = "pi_live_1",
                    licence_note: str | None = None, licence_status: str = "active",
                    revoked_at: int | None = None, revoked_reason: str = "", paid_at: int | None = None) -> None:
        now = int(time.time())
        paid = paid_at if paid_at is not None else now
        conn = st._connect()
        try:
            if status == "fulfilled" and key:
                note = licence_note if licence_note is not None else ("Stripe " + session_id[:64])
                conn.execute(
                    "INSERT OR REPLACE INTO licences(licence_key, licence_id, plan, flags, seats, status, created_at, expires_at, note) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (key, "lic_" + session_id[-4:], "pro", json.dumps(["pro.voice.cloud"]), 6, licence_status, paid, paid + 86400 * 100, note),
                )
            conn.execute(
                "INSERT OR REPLACE INTO stripe_orders(session_id, claim_token, email, customer_name, amount_cents, currency, "
                "status, licence_key, licence_id, delivery, delivery_detail, created_at, paid_at, claimed_at, payment_intent, "
                "discord_id, discord_claimed_at, revoked_at, revoked_reason, stripe_verified_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    session_id, None, "buyer@example.com", "", 2499, "eur", status,
                    key or None, "lic_" + session_id[-4:] if key else None, "logged", "", now,
                    paid if status == "fulfilled" else None, None, payment_intent, discord_id, None,
                    revoked_at, revoked_reason, None,
                ),
            )
            conn.commit()
        finally:
            conn.close()

    def _redeem(self, key: str = KEY, discord_id: int = DISCORD_ID, token: str = BOT_TOKEN):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        return self.client.post("/api/stripe/discord/redeem", json={"key": key, "discord_id": discord_id}, headers=headers)

    def _webhook(self, raw: bytes):
        return self.client.post(
            "/api/stripe/webhook",
            content=raw,
            headers={"Stripe-Signature": _sign(raw), "Content-Type": "application/json"},
        )

    def _status(self, discord_id: int = DISCORD_ID, token: str = BOT_TOKEN):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        return self.client.get(f"/api/stripe/discord/status?discord_id={discord_id}", headers=headers)

    def _members(self, token: str = BOT_TOKEN):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        return self.client.get("/api/stripe/discord/members", headers=headers)


class RedeemTests(ProDiscordTestCase):
    def test_all_bot_endpoints_require_auth(self):
        self.assertEqual(self._redeem(token="").status_code, 401)
        self.assertEqual(self._redeem(token="wrong").status_code, 401)
        self.assertEqual(self._status(token="").status_code, 401)
        self.assertEqual(self._status(token="wrong").status_code, 401)
        self.assertEqual(self._members(token="").status_code, 401)
        self.assertEqual(self._members(token="wrong").status_code, 401)
        os.environ.pop("ADMIN_API_TOKEN", None)
        self.assertEqual(self._redeem(token="").status_code, 401)

    def test_bad_input(self):
        self.assertEqual(self._redeem(key="not-a-key").status_code, 400)
        r = self.client.post("/api/stripe/discord/redeem", json={"key": KEY, "discord_id": "abc"}, headers={"Authorization": f"Bearer {BOT_TOKEN}"})
        self.assertEqual(r.status_code, 400)
        r = self.client.post("/api/stripe/discord/redeem", json={"key": KEY, "discord_id": True}, headers={"Authorization": f"Bearer {BOT_TOKEN}"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self._status(discord_id=0).status_code, 400)

    def test_unknown_key(self):
        r = self._redeem()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {"ok": False, "error": "not_found"})
        self.assertEqual(self.stripe_gets, [])

    def test_pending_order_not_fulfilled(self):
        self._make_order(status="pending", key=KEY, payment_intent="")
        r = self._redeem()
        self.assertEqual(r.json(), {"ok": False, "error": "not_fulfilled"})
        self.assertEqual(self._rows("SELECT discord_id FROM stripe_orders")[0]["discord_id"], None)

    def test_redeem_binds_discord_id_once(self):
        self._make_order()
        r = self._redeem()
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertTrue(body["ok"])
        self.assertTrue(body["granted"])
        self.assertFalse(body["already"])
        self.assertEqual(body["discord_id"], DISCORD_ID)
        self.assertEqual(body["session_id"], SESSION_ID)
        self.assertEqual(len(self.stripe_gets), 1)
        self.assertIn("expand[]=payment_intent.latest_charge", self.stripe_gets[0])
        row = self._rows("SELECT * FROM stripe_orders WHERE session_id=?", (SESSION_ID,))[0]
        self.assertEqual(row["discord_id"], DISCORD_ID)
        self.assertIsNotNone(row["discord_claimed_at"])
        self.assertIsNotNone(row["stripe_verified_at"])

        # Same user again: idempotent, no new Stripe call needed.
        r2 = self._redeem()
        self.assertEqual(r2.json(), {"ok": True, "granted": True, "already": True, "discord_id": DISCORD_ID})
        self.assertEqual(len(self.stripe_gets), 1)

        # Another Discord account cannot take the same key.
        r3 = self._redeem(discord_id=DISCORD_ID + 1)
        self.assertEqual(r3.json(), {"ok": False, "error": "already_claimed"})
        row = self._rows("SELECT discord_id FROM stripe_orders WHERE session_id=?", (SESSION_ID,))[0]
        self.assertEqual(row["discord_id"], DISCORD_ID)

    def test_expired_licence_is_not_pro_and_cannot_redeem(self):
        self._make_order()
        conn = st._connect()
        conn.execute("UPDATE licences SET expires_at=? WHERE licence_key=?", (int(time.time()) - 10, KEY))
        conn.commit()
        conn.close()
        self.assertEqual(self._status().json()["pro"], False)
        self.assertEqual(self._members().json()["discord_ids"], [])
        r = self._redeem()
        self.assertEqual(r.json(), {"ok": False, "error": "expired"})
        self.assertIsNone(self._rows("SELECT discord_id FROM stripe_orders")[0]["discord_id"])

    def test_redeem_refunded_order_rejected(self):
        now = int(time.time())
        self._make_order(status="refunded", revoked_at=now, revoked_reason="refunded")
        conn = st._connect()
        conn.execute("UPDATE licences SET status='revoked' WHERE licence_key=?", (KEY,))
        conn.commit()
        conn.close()
        r = self._redeem()
        self.assertEqual(r.json(), {"ok": False, "error": "revoked"})
        self.assertEqual(self.stripe_gets, [])

    def test_redeem_revoked_licence_rejected(self):
        self._make_order(licence_status="revoked")
        r = self._redeem()
        self.assertEqual(r.json(), {"ok": False, "error": "revoked"})

    def test_redeem_test_mode_payment_rejected(self):
        self._make_order()
        self.session_reply = _live_session(livemode=False)
        r = self._redeem()
        self.assertEqual(r.json(), {"ok": False, "error": "test_mode"})
        self.assertIsNone(self._rows("SELECT discord_id FROM stripe_orders")[0]["discord_id"])

    def test_redeem_unpaid_session_rejected(self):
        self._make_order()
        self.session_reply = _live_session(payment_status="unpaid")
        self.assertEqual(self._redeem().json(), {"ok": False, "error": "not_paid"})
        self.session_reply = _live_session(pi_status="processing")
        self.assertEqual(self._redeem().json(), {"ok": False, "error": "not_paid"})
        self.assertIsNone(self._rows("SELECT discord_id FROM stripe_orders")[0]["discord_id"])

    def test_redeem_amount_or_currency_mismatch_rejected(self):
        self._make_order()
        self.session_reply = _live_session(amount_total=999)
        self.assertEqual(self._redeem().json(), {"ok": False, "error": "not_paid"})
        self._make_order()
        self.session_reply = _live_session(currency="usd")
        self.assertEqual(self._redeem().json(), {"ok": False, "error": "not_paid"})
        self.assertIsNone(self._rows("SELECT discord_id FROM stripe_orders")[0]["discord_id"])

    def test_redeem_refunded_or_disputed_charge_rejected(self):
        self._make_order()
        self.session_reply = _live_session(refunded=True, amount_refunded=2499)
        self.assertEqual(self._redeem().json(), {"ok": False, "error": "revoked"})
        self.session_reply = _live_session(disputed=True)
        self.assertEqual(self._redeem().json(), {"ok": False, "error": "revoked"})
        self.assertIsNone(self._rows("SELECT discord_id FROM stripe_orders")[0]["discord_id"])

    def test_redeem_stripe_not_configured_or_unreachable(self):
        self._make_order()
        os.environ.pop("STRIPE_SECRET_KEY", None)
        self.assertEqual(self._redeem().json(), {"ok": False, "error": "verify_unavailable"})
        os.environ["STRIPE_SECRET_KEY"] = "sk_live_fake"
        self.session_reply = st.StripeError("stripe_unreachable")
        self.assertEqual(self._redeem().json(), {"ok": False, "error": "verify_unavailable"})
        self.session_reply = {"id": "cs_other", "livemode": True}
        self.assertEqual(self._redeem().json(), {"ok": False, "error": "verify_unavailable"})
        self.assertIsNone(self._rows("SELECT discord_id FROM stripe_orders")[0]["discord_id"])

    def test_manually_edited_rows_never_grant(self):
        # Row forged in the DB: Stripe has no such paid session.
        self._make_order(session_id="cs_live_forged", key="OR-1111-2222-3333-4444")
        self.session_reply = st.StripeError("stripe_http_404")
        r = self._redeem(key="OR-1111-2222-3333-4444")
        self.assertEqual(r.json(), {"ok": False, "error": "verify_unavailable"})
        # Licence note not created by Stripe fulfilment (hand-issued licence).
        self._make_order(session_id="cs_live_manual", key="OR-5555-6666-7777-8888", licence_note="manual grant")
        self.session_reply = _live_session(session_id="cs_live_manual")
        r = self._redeem(key="OR-5555-6666-7777-8888")
        self.assertEqual(r.json(), {"ok": False, "error": "revoked"})
        self.assertEqual(self._rows("SELECT COUNT(*) AS n FROM stripe_orders WHERE discord_id IS NOT NULL")[0]["n"], 0)

    def test_key_case_insensitive(self):
        self._make_order()
        r = self._redeem(key=KEY.lower())
        self.assertTrue(r.json()["ok"])


class StatusTests(ProDiscordTestCase):
    def test_status_and_members_track_active_pro(self):
        self._make_order()
        r = self._status()
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["pro"])
        self.assertEqual(self._members().json()["discord_ids"], [])

        self.assertTrue(self._redeem().json()["ok"])
        body = self._status().json()
        self.assertTrue(body["pro"])
        self.assertEqual(body["discord_id"], DISCORD_ID)
        self.assertIsInstance(body["since"], int)
        self.assertEqual(self._members().json()["discord_ids"], [DISCORD_ID])

        # Another buyer gets a second active row; both listed, sorted.
        self._make_order(session_id="cs_live_discord_2", key="OR-ZZZZ-YYYY-XXXX-WWWW", discord_id=DISCORD_ID + 5)
        self.assertEqual(self._members().json()["discord_ids"], [DISCORD_ID, DISCORD_ID + 5])
        self.assertTrue(self._status(discord_id=DISCORD_ID + 5).json()["pro"])

    def test_refund_clears_status(self):
        self._make_order()
        self._redeem()
        raw = _charge_event(SESSION_ID)
        self.assertEqual(self._webhook(raw).status_code, 200)
        self.assertFalse(self._status().json()["pro"])
        self.assertEqual(self._members().json()["discord_ids"], [])


class ReversalWebhookTests(ProDiscordTestCase):
    def test_refund_revokes_order_licence_and_queues_remove(self):
        self._make_order(discord_id=DISCORD_ID)
        r = self._webhook(_charge_event(SESSION_ID))
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["received"])
        order = self._rows("SELECT * FROM stripe_orders WHERE session_id=?", (SESSION_ID,))[0]
        self.assertEqual(order["status"], "refunded")
        self.assertEqual(order["revoked_reason"], "refunded")
        self.assertIsNotNone(order["revoked_at"])
        self.assertEqual(self._rows("SELECT status FROM licences")[0]["status"], "revoked")
        actions = self._pending_actions()
        self.assertEqual(len(actions), 1)
        self.assertEqual(actions[0]["action_type"], "pro_role")
        self.assertEqual(actions[0]["status"], "pending")
        self.assertEqual(actions[0]["payload"]["discord_id"], DISCORD_ID)
        self.assertEqual(actions[0]["payload"]["action"], "remove")
        self.assertEqual(actions[0]["payload"]["reason"], "order_refunded")
        self.assertEqual(actions[0]["payload"]["session_id"], SESSION_ID)

        # Repeat delivery: still one action, no state change.
        r2 = self._webhook(_charge_event(SESSION_ID))
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(len(self._pending_actions()), 1)

    def test_dispute_created_marks_charged_back(self):
        self._make_order(discord_id=DISCORD_ID)
        r = self._webhook(_dispute_event("charge.dispute.created"))
        self.assertEqual(r.status_code, 200, r.text)
        order = self._rows("SELECT * FROM stripe_orders WHERE session_id=?", (SESSION_ID,))[0]
        self.assertEqual(order["status"], "charged_back")
        self.assertEqual(order["revoked_reason"], "charged_back")
        self.assertEqual(self._rows("SELECT status FROM licences")[0]["status"], "revoked")
        actions = self._pending_actions()
        self.assertEqual(len(actions), 1)
        self.assertEqual(actions[0]["payload"]["action"], "remove")
        self.assertEqual(actions[0]["payload"]["reason"], "order_charged_back")

    def test_refund_without_discord_link_revokes_but_queues_nothing(self):
        self._make_order()
        self.assertEqual(self._webhook(_charge_event(SESSION_ID)).status_code, 200)
        self.assertEqual(self._rows("SELECT status FROM stripe_orders")[0]["status"], "refunded")
        self.assertEqual(self._pending_actions(), [])

    def test_zero_amount_refund_event_is_ignored(self):
        self._make_order(discord_id=DISCORD_ID)
        self.assertEqual(self._webhook(_charge_event(SESSION_ID, refunded=False, amount_refunded=0)).status_code, 200)
        self.assertEqual(self._rows("SELECT status FROM stripe_orders")[0]["status"], "fulfilled")
        self.assertEqual(self._pending_actions(), [])

    def test_payment_intent_resolved_via_stripe_when_not_stored(self):
        self._make_order(discord_id=DISCORD_ID, payment_intent="")
        self.stripe_list_reply = {"data": [{"id": SESSION_ID}]}
        r = self._webhook(_charge_event(SESSION_ID, payment_intent="pi_old_legacy"))
        self.assertEqual(r.status_code, 200)
        self.assertIn("/checkout/sessions?payment_intent=pi_old_legacy&limit=1", self.stripe_gets)
        self.assertEqual(self._rows("SELECT status FROM stripe_orders")[0]["status"], "refunded")
        self.assertEqual(len(self._pending_actions()), 1)

    def test_unknown_payment_intent_is_noop(self):
        self._make_order()
        r = self._webhook(_charge_event(SESSION_ID, payment_intent="pi_unknown"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self._rows("SELECT status FROM stripe_orders")[0]["status"], "fulfilled")
        self.assertEqual(self._pending_actions(), [])

    def test_dispute_won_restores_pro_and_queues_add(self):
        self._make_order(discord_id=DISCORD_ID)
        self._webhook(_dispute_event("charge.dispute.created"))
        self.assertEqual(self._rows("SELECT status FROM stripe_orders")[0]["status"], "charged_back")
        r = self._webhook(_dispute_event("charge.dispute.closed", status="won"))
        self.assertEqual(r.status_code, 200)
        order = self._rows("SELECT * FROM stripe_orders WHERE session_id=?", (SESSION_ID,))[0]
        self.assertEqual(order["status"], "fulfilled")
        self.assertEqual(order["revoked_reason"], "")
        self.assertIsNone(order["revoked_at"])
        self.assertEqual(self._rows("SELECT status FROM licences")[0]["status"], "active")
        actions = self._pending_actions()
        self.assertEqual([a["payload"]["action"] for a in actions], ["remove", "add"])
        self.assertEqual(actions[1]["payload"]["reason"], "dispute_won")

    def test_dispute_closed_lost_keeps_role_removed(self):
        self._make_order(discord_id=DISCORD_ID)
        self._webhook(_dispute_event("charge.dispute.created"))
        r = self._webhook(_dispute_event("charge.dispute.closed", status="lost"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self._rows("SELECT status FROM stripe_orders")[0]["status"], "charged_back")
        self.assertEqual(len(self._pending_actions()), 1)

    def test_refund_then_redeem_is_rejected(self):
        self._make_order(discord_id=DISCORD_ID)
        self._webhook(_charge_event(SESSION_ID))
        r = self._redeem()
        self.assertEqual(r.json(), {"ok": False, "error": "revoked"})

    def test_bad_signature_still_rejected_for_reversal_events(self):
        self._make_order(discord_id=DISCORD_ID)
        raw = _charge_event(SESSION_ID)
        r = self.client.post("/api/stripe/webhook", content=raw, headers={"Stripe-Signature": "t=1,v1=bad"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self._rows("SELECT status FROM stripe_orders")[0]["status"], "fulfilled")


if __name__ == "__main__":
    unittest.main(verbosity=2)
