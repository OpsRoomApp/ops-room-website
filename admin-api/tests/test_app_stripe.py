"""Tests for the Stripe checkout backend and the licence delivery mail (round 0.58.0).

Run:  cd opsroom-website/admin-api && python tests/test_app_stripe.py

No network is used: the Stripe API call is replaced by app_stripe._stripe_post,
and the mail provider is left unconfigured so delivery falls back to the
orders table (delivery='logged').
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

_BOOT_DIR = Path(tempfile.mkdtemp(prefix="stripe-boot-"))
os.environ["LICENCE_DB_PATH"] = str(_BOOT_DIR / "licences.sqlite3")
for _name in ("RESEND_API_KEY", "BREVO_API_KEY", "SMTP_HOST", "STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(_name, None)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import app_mail  # noqa: E402
import app_stripe as st  # noqa: E402
import auth  # noqa: E402

WEBHOOK_SECRET = "whsec_test_secret_058"


def _sign(raw: bytes, secret: str = WEBHOOK_SECRET, timestamp: int | None = None) -> str:
    t = str(int(timestamp if timestamp is not None else time.time()))
    signed = t.encode("ascii") + b"." + raw
    digest = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
    return f"t={t},v1={digest}"


def _event(session_id: str, *, paid: bool = True, email: str = "buyer@example.com", claim: str = "", name: str = "", session_name: str = "") -> bytes:
    payload = {
        "id": "evt_test_1",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": session_id,
                "object": "checkout.session",
                "payment_status": "paid" if paid else "unpaid",
                "amount_total": 2499,
                "currency": "eur",
                "customer_details": ({"email": email, "name": name} if name else {"email": email}),
                **({"customer_name": session_name} if session_name else {}),
                "metadata": {"claim_token": claim} if claim else {},
            }
        },
    }
    return json.dumps(payload).encode("utf-8")


class StripeTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="stripe-test-")
        self.db = Path(self.tmp) / "licences.sqlite3"
        self._env: dict[str, str | None] = {}
        for name, value in (
            ("LICENCE_DB_PATH", str(self.db)),
            ("PRO_CHECKOUT_ENABLED", "true"),
            ("STRIPE_SECRET_KEY", "sk_test_fake_058"),
            ("STRIPE_WEBHOOK_SECRET", WEBHOOK_SECRET),
            ("STRIPE_PRICE_CENTS", None),
            ("STRIPE_CURRENCY", None),
            ("LICENCE_PRO_DAYS", None),
            ("PUBLIC_BASE_URL", "https://opsroom.live"),
            ("RESEND_API_KEY", None),
            ("BREVO_API_KEY", None),
            ("SMTP_HOST", None),
        ):
            self._env[name] = os.environ.get(name)
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        st.reset_for_tests()

        self.stripe_calls: list[tuple[str, dict]] = []

        def fake_stripe(path: str, form: dict, idempotency_key: str = "") -> dict:
            self.stripe_calls.append((path, dict(form)))
            if path == "/checkout/sessions":
                return {"id": "cs_test_058", "url": "https://checkout.stripe.com/c/pay/cs_test_058"}
            raise st.StripeError("unexpected path")

        self._orig_post = st._stripe_post
        st._stripe_post = fake_stripe

        self.app = FastAPI()
        self.app.include_router(st.router)
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        st._stripe_post = self._orig_post
        st.reset_for_tests()
        for name, value in self._env.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

    def _rows(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        conn = st._connect()  # ensures the schema exists
        try:
            return conn.execute(sql, args).fetchall()
        finally:
            conn.close()

    def _checkout(self, **body) -> dict:
        r = self.client.post("/api/stripe/checkout", json=body)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()


class CheckoutTests(StripeTestCase):
    def test_disabled_when_key_missing(self):
        os.environ.pop("STRIPE_SECRET_KEY", None)
        r = self.client.post("/api/stripe/checkout", json={})
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.json()["error"], "stripe_not_configured")

    def test_checkout_creates_pending_order_and_session(self):
        data = self._checkout(email="Buyer@Example.com", claim_token="claim-token-1234567890")
        self.assertTrue(data["ok"])
        self.assertEqual(data["session_id"], "cs_test_058")
        self.assertIn("checkout.stripe.com", data["url"])
        path, form = self.stripe_calls[0]
        self.assertEqual(path, "/checkout/sessions")
        self.assertEqual(form["mode"], "payment")
        self.assertEqual(form["line_items[0][price_data][unit_amount]"], "2499")
        self.assertEqual(form["line_items[0][price_data][currency]"], "eur")
        self.assertEqual(form["line_items[0][price_data][tax_behavior]"], "inclusive")
        self.assertEqual(form["automatic_tax[enabled]"], "true")
        self.assertEqual(form["success_url"], "https://opsroom.live/pro/thanks?session_id={CHECKOUT_SESSION_ID}")
        self.assertEqual(form["cancel_url"], "https://opsroom.live/pro")
        self.assertEqual(form["customer_email"], "Buyer@Example.com")
        self.assertEqual(form["metadata[claim_token]"], "claim-token-1234567890")
        orders = self._rows("SELECT * FROM stripe_orders WHERE session_id=?", ("cs_test_058",))
        self.assertEqual(len(orders), 1)
        self.assertEqual(orders[0]["status"], "pending")
        self.assertEqual(orders[0]["amount_cents"], 2499)

    def test_checkout_closed_when_flag_off_or_missing(self):
        for value in (None, "false", "0"):
            if value is None:
                os.environ.pop("PRO_CHECKOUT_ENABLED", None)
            else:
                os.environ["PRO_CHECKOUT_ENABLED"] = value
            r = self.client.post("/api/stripe/checkout", json={})
            self.assertEqual(r.status_code, 503, r.text)
            self.assertEqual(r.json(), {"ok": False, "error": "checkout_closed"})
            st_body = self.client.get("/api/stripe/status").json()
            self.assertTrue(st_body["ok"])
            self.assertFalse(st_body["enabled"])
            self.assertFalse(st_body["sales_open"])
            self.assertEqual(st_body["mode"], "test")
            self.assertEqual(st_body["price"], "24.99 EUR")
        self.assertEqual(len(self.stripe_calls), 0)
        self.assertEqual(len(self._rows("SELECT * FROM stripe_orders")), 0)

    def test_bad_claim_token_rejected(self):
        r = self.client.post("/api/stripe/checkout", json={"claim_token": "short"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["error"], "bad_claim_token")

    def test_bad_email_rejected(self):
        r = self.client.post("/api/stripe/checkout", json={"email": "nope"})
        self.assertEqual(r.status_code, 400)

    def test_https_required(self):
        r = self.client.post("/api/stripe/checkout", json={}, headers={"X-Forwarded-Proto": "http"})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "https_required")

    def test_invalid_json_body_rejected_without_creating_a_session(self):
        # QA overnight: malformed bodies must not create live Stripe sessions.
        for kwargs in (
            {"content": b"{bad", "headers": {"Content-Type": "application/json"}},
            {"content": b"", "headers": {"Content-Type": "application/json"}},
            {"json": [1, 2, 3]},
            {"content": "email=a%40b.com", "headers": {"Content-Type": "application/x-www-form-urlencoded"}},
        ):
            r = self.client.post("/api/stripe/checkout", **kwargs)
            self.assertEqual(r.status_code, 400, r.text)
            self.assertEqual(r.json()["error"], "bad_request")
        self.assertEqual(len(self.stripe_calls), 0)
        self.assertEqual(len(self._rows("SELECT * FROM stripe_orders")), 0)


class WebhookTests(StripeTestCase):
    def test_bad_signature_rejected(self):
        raw = _event("cs_test_058")
        r = self.client.post("/api/stripe/webhook", content=raw, headers={"Stripe-Signature": "t=1,v1=deadbeef"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["error"], "bad_signature")
        self.assertEqual(len(self._rows("SELECT * FROM stripe_orders")), 0)

    def test_stale_timestamp_rejected(self):
        raw = _event("cs_test_058")
        r = self.client.post(
            "/api/stripe/webhook",
            content=raw,
            headers={"Stripe-Signature": _sign(raw, timestamp=int(time.time()) - 900)},
        )
        self.assertEqual(r.status_code, 400)

    def test_webhook_creates_one_licence_and_is_idempotent(self):
        self._checkout(email="buyer@example.com")
        raw = _event("cs_test_058", email="buyer@example.com")
        r = self.client.post(
            "/api/stripe/webhook",
            content=raw,
            headers={"Stripe-Signature": _sign(raw), "Content-Type": "application/json"},
        )
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["received"])
        licences = self._rows("SELECT * FROM licences")
        self.assertEqual(len(licences), 1)
        lic = licences[0]
        self.assertRegex(lic["licence_key"], r"^OR-(?:[0-9A-Z]{4}-){3,6}[0-9A-Z]{4}$")
        self.assertEqual(lic["plan"], "pro")
        self.assertEqual(lic["seats"], 6)
        self.assertEqual(lic["status"], "active")
        flags = json.loads(lic["flags"])
        self.assertIn("pro.first_officer", flags)
        self.assertIn("pro.voice.cloud", flags)
        self.assertGreater(lic["expires_at"], int(time.time()) + 3000 * 86400)
        self.assertEqual(lic["note"], "Stripe cs_test_058")

        order = self._rows("SELECT * FROM stripe_orders WHERE session_id='cs_test_058'")[0]
        self.assertEqual(order["status"], "fulfilled")
        self.assertEqual(order["licence_key"], lic["licence_key"])
        self.assertEqual(order["delivery"], "logged")  # no mail provider configured: key kept in admin panel
        self.assertIsNotNone(order["paid_at"])

        # Duplicate delivery of the same webhook: no second key, no error.
        r2 = self.client.post(
            "/api/stripe/webhook",
            content=raw,
            headers={"Stripe-Signature": _sign(raw), "Content-Type": "application/json"},
        )
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(len(self._rows("SELECT * FROM licences")), 1)
        self.assertEqual(len(self._rows("SELECT * FROM stripe_orders")), 1)

    def test_replay_of_completed_after_refund_never_mints_a_new_key(self):
        # QA overnight live bug: a Stripe redelivery of checkout.session.completed after
        # a refund minted a fresh active licence and set the order back to fulfilled.
        self._checkout(email="buyer@example.com")
        payload = {
            "id": "evt_test_refund",
            "type": "checkout.session.completed",
            "data": {"object": {
                "id": "cs_test_058", "object": "checkout.session", "payment_status": "paid",
                "amount_total": 2499, "currency": "eur",
                "customer_details": {"email": "buyer@example.com"},
                "payment_intent": "pi_test_refund_1",
            }},
        }
        raw = json.dumps(payload).encode("utf-8")
        r = self.client.post("/api/stripe/webhook", content=raw, headers={"Stripe-Signature": _sign(raw)})
        self.assertEqual(r.status_code, 200, r.text)
        first_key = self._rows("SELECT licence_key FROM licences")[0]["licence_key"]
        refund = json.dumps({
            "id": "evt_test_refund_charge", "type": "charge.refunded",
            "data": {"object": {"id": "ch_test_refund_1", "payment_intent": "pi_test_refund_1", "refunded": True, "amount_refunded": 2499}},
        }).encode("utf-8")
        r = self.client.post("/api/stripe/webhook", content=refund, headers={"Stripe-Signature": _sign(refund)})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self._rows("SELECT status FROM licences WHERE licence_key=?", (first_key,))[0]["status"], "revoked")
        # Replay the original paid event twice (Stripe retry after refund).
        for _ in range(2):
            raw = json.dumps(payload).encode("utf-8")
            r = self.client.post("/api/stripe/webhook", content=raw, headers={"Stripe-Signature": _sign(raw)})
            self.assertEqual(r.status_code, 200, r.text)
        licences = self._rows("SELECT * FROM licences")
        self.assertEqual(len(licences), 1)
        self.assertEqual(licences[0]["licence_key"], first_key)
        self.assertEqual(licences[0]["status"], "revoked")
        order = self._rows("SELECT * FROM stripe_orders WHERE session_id='cs_test_058'")[0]
        self.assertEqual(order["status"], "refunded")
        self.assertEqual(order["licence_key"], first_key)
        self.assertIsNotNone(order["revoked_at"])
        # The public thank-you lookup hides the key of a refunded order.
        r = self.client.get("/api/stripe/order", params={"session_id": "cs_test_058"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["paid"])
        self.assertIsNone(r.json()["licence_key"])

    def test_unpaid_session_not_fulfilled(self):
        self._checkout()
        raw = _event("cs_test_058", paid=False)
        r = self.client.post("/api/stripe/webhook", content=raw, headers={"Stripe-Signature": _sign(raw)})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json().get("pending"))
        self.assertEqual(len(self._rows("SELECT * FROM licences")), 0)
        self.assertEqual(self._rows("SELECT status FROM stripe_orders")[0]["status"], "pending")

    def test_webhook_rejects_wrong_amount_currency_and_mode(self):
        self._checkout()
        cases = (
            ("amount_total", 100, "bad_amount"),
            ("currency", "usd", "bad_currency"),
            ("livemode", True, "bad_livemode"),
            ("mode", "subscription", "bad_mode"),
        )
        for field, value, error in cases:
            payload = json.loads(_event("cs_test_058"))
            payload["data"]["object"][field] = value
            raw = json.dumps(payload).encode("utf-8")
            r = self.client.post(
                "/api/stripe/webhook",
                content=raw,
                headers={"Stripe-Signature": _sign(raw)},
            )
            self.assertEqual(r.status_code, 400, (field, r.text))
            self.assertEqual(r.json()["error"], error, field)
        self.assertEqual(len(self._rows("SELECT * FROM licences")), 0)

    def test_mail_sent_when_provider_configured(self):
        sent: list[dict] = []

        def fake_post(url, headers, payload, timeout=10.0):
            sent.append({"url": url, "headers": headers, "payload": payload})
            return 200, "{}"

        orig = app_mail._post_json
        app_mail._post_json = fake_post
        try:
            os.environ["RESEND_API_KEY"] = "re_test_058"
            self._checkout(email="buyer@example.com")
            raw = _event("cs_test_058", email="buyer@example.com")
            r = self.client.post("/api/stripe/webhook", content=raw, headers={"Stripe-Signature": _sign(raw)})
            self.assertEqual(r.status_code, 200)
        finally:
            app_mail._post_json = orig
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0]["url"], app_mail.RESEND_URL)
        payload = sent[0]["payload"]
        self.assertEqual(payload["to"], ["buyer@example.com"])
        self.assertEqual(payload["reply_to"], "support@opsroom.live")
        self.assertIn("support@opsroom.live", payload["from"])
        key = self._rows("SELECT licence_key FROM licences")[0]["licence_key"]
        self.assertIn(key, payload["text"])
        self.assertIn("6 PCs", payload["text"])
        self.assertIn("/pro/thanks?session_id=cs_test_058", payload["text"])
        # Round 0.61.0: the HTML part is the branded table template.
        self.assertEqual(payload["subject"], "Your OPS ROOM Pro licence key")
        self.assertIn(key, payload["html"])
        self.assertIn('href="https://opsroom.live/pro/thanks?session_id=cs_test_058"', payload["html"])
        self.assertIn("support@opsroom.live", payload["html"])
        order = self._rows("SELECT delivery FROM stripe_orders")[0]
        self.assertEqual(order["delivery"], "sent")

    def test_mail_failure_keeps_order_fulfilled(self):
        def broken_post(url, headers, payload, timeout=10.0):
            raise RuntimeError("smtp down")

        orig = app_mail._post_json
        app_mail._post_json = broken_post
        try:
            os.environ["RESEND_API_KEY"] = "re_test_058"
            self._checkout(email="buyer@example.com")
            raw = _event("cs_test_058", email="buyer@example.com")
            r = self.client.post("/api/stripe/webhook", content=raw, headers={"Stripe-Signature": _sign(raw)})
            self.assertEqual(r.status_code, 200)
        finally:
            app_mail._post_json = orig
        order = self._rows("SELECT * FROM stripe_orders WHERE session_id='cs_test_058'")[0]
        self.assertEqual(order["status"], "fulfilled")
        self.assertEqual(order["delivery"], "failed")
        self.assertTrue(order["licence_key"].startswith("OR-"))

    def test_webhook_not_configured(self):
        os.environ.pop("STRIPE_WEBHOOK_SECRET", None)
        raw = _event("cs_test_058")
        r = self.client.post("/api/stripe/webhook", content=raw, headers={"Stripe-Signature": _sign(raw)})
        self.assertEqual(r.status_code, 503)


class OrderClaimStatusTests(StripeTestCase):
    def _fulfil(self, claim: str = "") -> str:
        self._checkout(email="buyer@example.com", claim_token=claim) if claim else self._checkout(email="buyer@example.com")
        raw = _event("cs_test_058", email="buyer@example.com", claim=claim)
        r = self.client.post("/api/stripe/webhook", content=raw, headers={"Stripe-Signature": _sign(raw)})
        self.assertEqual(r.status_code, 200)
        return self._rows("SELECT licence_key FROM stripe_orders WHERE session_id='cs_test_058'")[0]["licence_key"]

    def test_order_hides_key_before_payment_and_shows_after(self):
        self._checkout(email="buyer@example.com")
        r = self.client.get("/api/stripe/order?session_id=cs_test_058")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["paid"])
        self.assertIsNone(r.json()["licence_key"])
        self.assertEqual(r.json()["email"], "b***@example.com")

        raw = _event("cs_test_058", email="buyer@example.com")
        self.client.post("/api/stripe/webhook", content=raw, headers={"Stripe-Signature": _sign(raw)})
        r2 = self.client.get("/api/stripe/order?session_id=cs_test_058")
        key = r2.json()["licence_key"]
        self.assertTrue(r2.json()["paid"])
        self.assertTrue(key.startswith("OR-"))
        self.assertFalse(r2.json()["key_returned"])
        # Security round 2: a second lookup with the same session ID gets no key.
        r3 = self.client.get("/api/stripe/order?session_id=cs_test_058")
        self.assertEqual(r3.status_code, 200)
        self.assertTrue(r3.json()["paid"])
        self.assertIsNone(r3.json()["licence_key"])
        self.assertIsNone(r3.json()["licence_id"])
        self.assertTrue(r3.json()["key_returned"])
        self.assertEqual(self.client.get("/api/stripe/order?session_id=cs_missing").status_code, 404)

    def test_claim_flow(self):
        token = "app-claim-token-058-abcdef"
        r0 = self.client.get("/api/stripe/claim?token=" + token)
        self.assertEqual(r0.json()["status"], "pending")
        key = self._fulfil(claim=token)
        r1 = self.client.get("/api/stripe/claim?token=" + token)
        body = r1.json()
        self.assertEqual(body["status"], "ready")
        self.assertEqual(body["licence_key"], key)
        self.assertEqual(body["plan"], "pro")
        self.assertEqual(body["seats"], 6)
        r2 = self.client.post("/api/stripe/claim/ack", json={"token": token})
        self.assertTrue(r2.json()["ok"])
        order = self._rows("SELECT claimed_at FROM stripe_orders WHERE session_id='cs_test_058'")[0]
        self.assertIsNotNone(order["claimed_at"])

    def test_claim_post_body_token(self):
        # Round 0.99.0 privacy: the new client posts the claim token in the body, not the URL.
        token = "app-claim-token-099-abcdef"
        r0 = self.client.post("/api/stripe/claim", json={"token": token})
        self.assertEqual(r0.status_code, 200)
        self.assertEqual(r0.json()["status"], "pending")
        key = self._fulfil(claim=token)
        r1 = self.client.post("/api/stripe/claim", json={"token": token})
        body = r1.json()
        self.assertEqual(body["status"], "ready")
        self.assertEqual(body["licence_key"], key)
        self.assertEqual(self.client.post("/api/stripe/claim", json={"token": "x"}).status_code, 400)
        self.assertEqual(self.client.post("/api/stripe/claim", json={}).status_code, 400)

    def test_claim_bad_token(self):
        self.assertEqual(self.client.get("/api/stripe/claim?token=x").status_code, 400)
        self.assertEqual(self.client.post("/api/stripe/claim/ack", json={"token": "x"}).status_code, 400)

    def test_status_mode(self):
        r = self.client.get("/api/stripe/status")
        body = r.json()
        self.assertTrue(body["enabled"])
        self.assertTrue(body["sales_open"])
        self.assertEqual(body["mode"], "test")
        self.assertEqual(body["price"], "24.99 EUR")
        self.assertNotIn("19.99", body["price"])
        os.environ["STRIPE_SECRET_KEY"] = "sk_live_fake"
        self.assertEqual(self.client.get("/api/stripe/status").json()["mode"], "live")
        os.environ.pop("STRIPE_SECRET_KEY", None)
        body = self.client.get("/api/stripe/status").json()
        self.assertFalse(body["enabled"])
        self.assertEqual(body["mode"], "none")


class AdminTests(StripeTestCase):
    def test_admin_requires_session(self):
        self.assertEqual(self.client.get("/api/stripe/orders").status_code, 401)
        self.assertEqual(self.client.post("/api/stripe/orders/cs_test_058/resend-email").status_code, 401)
        self.assertEqual(self.client.get("/api/stripe/orders/cs_test_058/licence-key").status_code, 401)

    def test_admin_lists_orders_and_resends(self):
        self._checkout(email="buyer@example.com")
        raw = _event("cs_test_058", email="buyer@example.com")
        self.client.post("/api/stripe/webhook", content=raw, headers={"Stripe-Signature": _sign(raw)})
        self.app.dependency_overrides[auth.verify_session] = lambda: {"sub": "github:exzonom"}
        try:
            r = self.client.get("/api/stripe/orders")
            self.assertEqual(r.status_code, 200)
            orders = r.json()["orders"]
            self.assertEqual(len(orders), 1)
            self.assertEqual(orders[0]["status"], "fulfilled")
            # The list never carries the full key; only masked + has_licence_key.
            self.assertNotIn("licence_key", orders[0])
            self.assertTrue(orders[0]["has_licence_key"])
            self.assertTrue(orders[0]["licence_key_masked"].startswith("OR-"))
            self.assertEqual(orders[0]["email"], "buyer@example.com")
            secret_key = self._rows("SELECT licence_key FROM stripe_orders WHERE session_id='cs_test_058'")[0]["licence_key"]
            self.assertNotIn(secret_key, r.text)
            # Explicit reveal returns the full key for this one order.
            rk = self.client.get("/api/stripe/orders/cs_test_058/licence-key")
            self.assertEqual(rk.status_code, 200)
            self.assertEqual(rk.json()["licence_key"], secret_key)
            self.assertEqual(self.client.get("/api/stripe/orders/nope/licence-key").status_code, 404)

            # Resend with no provider configured: honest logged result.
            r2 = self.client.post("/api/stripe/orders/cs_test_058/resend-email")
            self.assertEqual(r2.status_code, 200)
            self.assertFalse(r2.json()["sent"])
            self.assertEqual(r2.json()["delivery"], "logged")

            # Resend with a provider: sent.
            sent: list[dict] = []

            def fake_post(url, headers, payload, timeout=10.0):
                sent.append(payload)
                return 200, "{}"

            orig = app_mail._post_json
            app_mail._post_json = fake_post
            try:
                os.environ["RESEND_API_KEY"] = "re_test_058"
                r3 = self.client.post("/api/stripe/orders/cs_test_058/resend-email")
                self.assertTrue(r3.json()["sent"])
            finally:
                app_mail._post_json = orig
            self.assertEqual(len(sent), 1)
            # Round 0.61.0: the admin resend uses the same branded template.
            key = self._rows("SELECT licence_key FROM stripe_orders WHERE session_id='cs_test_058'")[0]["licence_key"]
            self.assertEqual(sent[0]["subject"], "Your OPS ROOM Pro licence key")
            self.assertIn(key, sent[0]["html"])
            self.assertIn("Open your Pro page", sent[0]["html"])
            self.assertIn("support@opsroom.live", sent[0]["html"])
            self.assertIn("https://opsroom.live/pro/thanks?session_id=cs_test_058", sent[0]["html"])
            self.assertIn(key, sent[0]["text"])
            self.assertEqual(self.client.post("/api/stripe/orders/nope/resend-email").status_code, 404)
        finally:
            self.app.dependency_overrides.clear()

    def test_resend_email_refused_for_revoked_order(self):
        self._checkout(email="buyer@example.com")
        raw = _event("cs_test_058", email="buyer@example.com")
        self.client.post("/api/stripe/webhook", content=raw, headers={"Stripe-Signature": _sign(raw)})
        conn = st._connect()
        conn.execute("UPDATE stripe_orders SET status='refunded', revoked_at=? WHERE session_id='cs_test_058'", (int(time.time()),))
        conn.commit()
        conn.close()
        self.app.dependency_overrides[auth.verify_session] = lambda: {"sub": "github:exzonom"}
        try:
            r = self.client.post("/api/stripe/orders/cs_test_058/resend-email")
            self.assertEqual(r.status_code, 409)
            self.assertEqual(r.json()["error"], "revoked")
        finally:
            self.app.dependency_overrides.clear()


class MailTemplateTests(unittest.TestCase):
    """Round 0.61.0: the branded licence-key mail template."""

    KEY = "OR-TEST-7H2K-9Q4M"
    SID = "cs_test_tpl_061"

    def _build(self):
        return app_mail.build_key_email(self.KEY, self.SID, "https://opsroom.live")

    def test_subject_and_key_in_html_and_plain_text(self):
        subject, text, body = self._build()
        self.assertEqual(subject, "Your OPS ROOM Pro licence key")
        self.assertIn(self.KEY, body)
        self.assertIn(self.KEY, text)
        self.assertIn("Pro is €24.99 once. Not a subscription. Up to 6 PCs.", body)
        self.assertIn("Pro is €24.99 once. Not a subscription. Up to 6 PCs.", text)
        self.assertIn("To activate: open OPS ROOM, open Licence &amp; Pro, paste the key and press ACTIVATE.", body)
        self.assertIn("To activate: open OPS ROOM, open Licence & Pro, paste the key and press ACTIVATE.", text)
        self.assertIn("press DEACTIVATE THIS PC on the old PC first", body)
        self.assertIn("press DEACTIVATE THIS PC on the old PC first", text)

    def test_html_fills_button_and_support_address(self):
        _, text, body = self._build()
        button_url = "https://opsroom.live/pro/thanks?session_id=" + self.SID
        self.assertIn('href="' + button_url + '"', body)
        self.assertIn(">Open your Pro page</a>", body)
        self.assertEqual(body.count("<a "), 2)  # one button, one support mailto
        self.assertIn("mailto:support@opsroom.live", body)
        self.assertIn(">support@opsroom.live</a>", body)
        self.assertNotIn("Free stays free", body)
        self.assertNotIn("one-time licence", body)
        self.assertIn(button_url, text)
        self.assertIn("support@opsroom.live", text)

    def test_html_is_a_table_layout_with_inline_css_and_no_external_resources(self):
        _, text, body = self._build()
        self.assertTrue(body.startswith("<!doctype html>"))
        self.assertIn('<table role="presentation"', body)
        self.assertIn('bgcolor="#ffffff"', body)
        self.assertIn('bgcolor="#f3f4f6"', body)
        # Light mail tokens: pale page, white card, dark text, dark button.
        for token in ("#f3f4f6", "#ffffff", "#e1e5eb", "#111827", "#374151", "#4b5563", "#6b7280", "#f7f8fa", "#d6dbe2", "#e5e7eb"):
            self.assertIn(token, body)
        self.assertIn("max-width:600px", body)
        self.assertNotIn("#0a0b0d", body)
        self.assertNotIn("color-scheme", body)
        # No external stylesheet / font / script.
        self.assertNotIn("<link", body)
        self.assertNotIn("@import", body)
        self.assertNotIn("fonts.googleapis", body)
        self.assertNotIn("font-family:Inter", body)
        self.assertNotIn("<script", body)
        # Key box uses a monospace stack.
        self.assertIn("font-family:'Courier New',Courier,Consolas,monospace", body)
        # One small logo from our own site, no tracking pixel.
        self.assertEqual(body.count("<img "), 1)
        self.assertIn('src="https://opsroom.live/opsroom-mail-mark-dark.png"', body)
        self.assertIn('width="40" height="40" alt="OPS ROOM"', body)
        self.assertNotIn("opsroom-mark-128", body)
        self.assertNotIn("opsroom-mark-128", text)
        # Calm layout: no caps tags, no letter-spaced labels, no bullet list, no bright fill.
        self.assertNotIn("PRO LICENCE", body)
        self.assertNotIn("PRO INCLUDES", body)
        self.assertNotIn("letter-spacing:1.5px", body)
        self.assertNotIn("letter-spacing:2px", body)
        self.assertNotIn("&bull;", body)
        self.assertNotIn("#00e5ff", body)
        self.assertIn("Licence key", body)
        self.assertNotIn('width="1"', body)
        self.assertNotIn('height="1"', body)
        # No emoji.
        self.assertTrue(all(ord(ch) < 0x2500 for ch in body))
        self.assertTrue(all(ord(ch) < 0x2500 for ch in _))  # plain text has no emoji either


class MailPersonalAndSeatsTests(StripeTestCase):
    """Round 0.62.0: personal greeting, Pro highlights, 6 PC rule, name from Stripe."""

    def test_first_name_greeting_or_plain_hi(self):
        subject, text, body = app_mail.build_key_email("OR-AAAA-BBBB-CCCC-DDDD", "cs_1", "https://opsroom.live", "Anna Mueller")
        self.assertIn("Hi Anna,", body)
        self.assertIn("Hi Anna,", text)
        self.assertNotIn("Mueller", body)
        self.assertNotIn("Mueller", text)
        self.assertIn("Thanks for buying OPS ROOM Pro. Your licence key is below.", body)
        self.assertIn("Thanks for buying OPS ROOM Pro. Your licence key is below.", text)
        for name in ("", "   ", "  "):
            _, t2, h2 = app_mail.build_key_email("OR-AAAA-BBBB-CCCC-DDDD", "cs_1", "https://opsroom.live", name)
            self.assertIn(">Hi,</p>", h2)
            self.assertNotIn("Hi ,", h2)
            self.assertTrue(t2.startswith("Hi,\n"))
            self.assertNotIn("Mueller", h2 + t2)

    def test_pro_highlights_are_listed_in_html_and_text(self):
        _, text, body = app_mail.build_key_email("OR-K", "cs_2", "https://opsroom.live")
        expected = [
            "First officer and cabin crew voices",
            "Per-airline packs: 6 free, 140 more with Pro",
            "Pilot career",
            "Cloud logbook",
            "Streamer kit",
        ]
        self.assertEqual(list(app_mail.PRO_HIGHLIGHTS), expected)
        for line in expected:
            self.assertIn(line, body)
            self.assertIn(line, text)
            self.assertEqual(body.count(line), 1)
        self.assertNotIn("PRO INCLUDES", body)
        self.assertNotIn("Pro includes:", text)
        self.assertNotIn("Azure", body + text)
        self.assertNotIn("&bull;", body)
        self.assertNotIn("  - " + app_mail.PRO_HIGHLIGHTS[0], text)
        # Every highlighted item maps to a real Pro flag in the tier catalog.
        self.assertIn("pro.voice.cloud", st.PRO_FLAGS)
        self.assertIn("pro.first_officer", st.PRO_FLAGS)
        self.assertIn("pro.cabin_simulation", st.PRO_FLAGS)
        self.assertIn("pro.career", st.PRO_FLAGS)
        self.assertIn("pro.cloud_logbook", st.PRO_FLAGS)
        self.assertIn("pro.streamer_kit", st.PRO_FLAGS)
        self.assertIn("pro.theme_packs", st.PRO_FLAGS)
        # Nothing unproven is claimed.
        body_text = body.replace("<", " <")
        for banned in ("GSX", "Black Box", "Early access", "Theme packs", "Roadmap", "Azure", "Google", "Amazon", "Microsoft", "unlocks all"):
            self.assertNotIn(banned, " ".join(expected))
            self.assertNotIn(banned, body_text)
            self.assertNotIn(banned, text)

    def test_new_key_has_6_seats_and_webhook_name_reaches_the_mail(self):
        sent: list[dict] = []

        def fake_post(url, headers, payload, timeout=10.0):
            sent.append(payload)
            return 200, "{}"

        orig = app_mail._post_json
        app_mail._post_json = fake_post
        try:
            os.environ["RESEND_API_KEY"] = "re_test_062"
            self._checkout(email="anna@example.com")
            raw = _event("cs_test_062", email="anna@example.com", name="Anna Mueller")
            r = self.client.post("/api/stripe/webhook", content=raw, headers={"Stripe-Signature": _sign(raw)})
            self.assertEqual(r.status_code, 200)
        finally:
            app_mail._post_json = orig
        lic = self._rows("SELECT * FROM licences")[0]
        self.assertEqual(lic["seats"], 6)
        order = self._rows("SELECT * FROM stripe_orders WHERE session_id='cs_test_062'")[0]
        self.assertEqual(order["customer_name"], "Anna Mueller")
        self.assertEqual(len(sent), 1)
        self.assertIn("Hi Anna,", sent[0]["html"])
        self.assertIn("Hi Anna,", sent[0]["text"])
        self.assertIn("Up to 6 PCs", sent[0]["html"])
        claim = self.client.get("/api/stripe/order?session_id=cs_test_062").json()
        self.assertEqual(claim["licence_key"], lic["licence_key"])

    def test_session_customer_name_is_used_and_resend_keeps_the_name(self):
        self._checkout(email="bob@example.com")
        raw = _event("cs_test_063", email="bob@example.com", session_name="Bob Smith")
        self.client.post("/api/stripe/webhook", content=raw, headers={"Stripe-Signature": _sign(raw)})
        order = self._rows("SELECT * FROM stripe_orders WHERE session_id='cs_test_063'")[0]
        self.assertEqual(order["customer_name"], "Bob Smith")
        # Second webhook for the same session (retry, now with a different name) keeps the first name.
        raw2 = _event("cs_test_063", email="bob@example.com", name="Someone Else")
        self.client.post("/api/stripe/webhook", content=raw2, headers={"Stripe-Signature": _sign(raw2)})
        order2 = self._rows("SELECT * FROM stripe_orders WHERE session_id='cs_test_063'")[0]
        self.assertEqual(order2["customer_name"], "Bob Smith")
        self.assertEqual(len(self._rows("SELECT * FROM licences")), 1)

        sent: list[dict] = []

        def fake_post(url, headers, payload, timeout=10.0):
            sent.append(payload)
            return 200, "{}"

        orig = app_mail._post_json
        app_mail._post_json = fake_post
        self.app.dependency_overrides[auth.verify_session] = lambda: {"sub": "github:exzonom"}
        try:
            os.environ["RESEND_API_KEY"] = "re_test_062"
            r = self.client.post("/api/stripe/orders/cs_test_063/resend-email")
            self.assertTrue(r.json()["sent"])
        finally:
            app_mail._post_json = orig
            self.app.dependency_overrides.clear()
        self.assertEqual(len(sent), 1)
        self.assertIn("Hi Bob,", sent[0]["html"])
        self.assertIn("Up to 6 PCs", sent[0]["html"])
        self.assertIn("Per-airline packs: 6 free, 140 more with Pro", sent[0]["html"])
        self.assertNotIn("Azure", sent[0]["html"])
        self.assertIn("opsroom-mail-mark-dark.png", sent[0]["html"])


class ProFlagsBackfillTest(unittest.TestCase):
    def test_backfill_existing_active_pro_rows_gets_new_flags_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "licences.sqlite3"
            old_env = os.environ.get("LICENCE_DB_PATH")
            os.environ["LICENCE_DB_PATH"] = str(db)
            st.reset_for_tests()
            try:
                conn = st._connect()
                now = int(time.time())
                rows = [
                    ("OR-AAA1-BBBB-CCCC-DDDD", "lic-old-active", "pro", ["pro.voice.cloud", "pro.keep_me"], "active", now + 86400),
                    ("OR-AAA2-BBBB-CCCC-DDDD", "lic-old-revoked", "pro", ["pro.voice.cloud"], "revoked", now + 86400),
                    ("OR-AAA3-BBBB-CCCC-DDDD", "lic-old-expired", "pro", ["pro.voice.cloud"], "active", now - 10),
                    ("OR-AAA4-BBBB-CCCC-DDDD", "lic-free-row", "free", [], "active", now + 86400),
                ]
                for key, lid, plan, flags, status, expires in rows:
                    conn.execute(
                        "INSERT INTO licences(licence_key, licence_id, plan, flags, seats, status, created_at, expires_at, note) "
                        "VALUES (?,?,?,?,6,?,?,?,?)",
                        (key, lid, plan, json.dumps(flags), status, now - 100, expires, "legacy"),
                    )
                conn.commit()
                conn.close()

                changed = st.backfill_pro_flags(str(db))
                self.assertEqual(changed, 1)
                check = sqlite3.connect(str(db))
                check.row_factory = sqlite3.Row
                try:
                    by_key = {r["licence_key"]: json.loads(r["flags"]) for r in check.execute("SELECT licence_key, flags FROM licences")}
                finally:
                    check.close()
                active = by_key["OR-AAA1-BBBB-CCCC-DDDD"]
                for flag in st.PRO_FLAGS:
                    self.assertIn(flag, active)
                self.assertIn("pro.keep_me", active)
                for key in ("OR-AAA2-BBBB-CCCC-DDDD", "OR-AAA3-BBBB-CCCC-DDDD"):
                    self.assertEqual(by_key[key], ["pro.voice.cloud"])
                self.assertEqual(by_key["OR-AAA4-BBBB-CCCC-DDDD"], [])
                # Running the migration again changes nothing.
                self.assertEqual(st.backfill_pro_flags(str(db)), 0)
            finally:
                st.reset_for_tests()
                if old_env is None:
                    os.environ.pop("LICENCE_DB_PATH", None)
                else:
                    os.environ["LICENCE_DB_PATH"] = old_env


class RateLimitTests(StripeTestCase):
    def test_checkout_rate_limited(self):
        for _ in range(10):
            self.assertEqual(self.client.post("/api/stripe/checkout", json={}).status_code, 200)
        r = self.client.post("/api/stripe/checkout", json={})
        self.assertEqual(r.status_code, 429)


if __name__ == "__main__":
    unittest.main(verbosity=2)
