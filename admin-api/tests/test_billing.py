"""Tests for the Admin Billing page backend (admin-api/billing.py).

Run from opsroom-website/admin-api:
    python -m pytest tests/test_billing.py -q

No network, no real keys and no real billing data are used. Stripe is replaced
by ``billing._http_get``; the manual costs file, audit log and backups live in
a temporary folder.
"""

from __future__ import annotations

import json
import os
import sqlite3
import stat
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import auth  # noqa: E402
import billing  # noqa: E402
import usage_meter  # noqa: E402

app = FastAPI()
app.include_router(billing.router)

LIVE_KEY = "sk_live_BILLING_SECRET_1234567890"
TEST_KEY = "sk_test_BILLING_SECRET_abcdefgh"
NOW = datetime(2026, 12, 10, 12, 0, 0, tzinfo=timezone.utc)
LIVE_KEY_ENV = (
    "STRIPE_SECRET_KEY", "STRIPE_TEST_SECRET_KEY", "BILLING_DATA_FILE",
    "BILLING_USAGE_DB", "STT_RELAY_DB", "BILLING_RATES_FILE",
    "AZURE_TENANT_ID", "AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET", "AZURE_SUBSCRIPTION_ID",
    "BILLING_RATE_CEREBRAS_INPUT_USD_PER_MTOK", "BILLING_RATE_AZURE_SPEECH_USD_PER_MCHARS",
)


def _txn(txn_id: str, amount: int, fee: int, net: int, *, kind: str = "charge", livemode: bool = True, currency: str = "eur") -> dict:
    return {
        "id": txn_id,
        "object": "balance_transaction",
        "amount": amount,
        "fee": fee,
        "net": net,
        "currency": currency,
        "type": kind,
        "livemode": livemode,
        "created": int(NOW.timestamp()),
    }


class FakeStripe:
    """Fake billing._http_get with pagination and per-key responses."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict]] = []
        self.fail: set[str] = set()
        self.pages: dict[str, list[list[dict]]] = {}
        self.after_index: dict[str, int] = {}

    def __call__(self, secret: str, path: str, params: dict) -> dict:
        self.calls.append((secret, path, dict(params)))
        if secret in self.fail:
            raise billing.StripeError("stripe_unreachable")
        pages = self.pages.get(secret) or [[]]
        after = params.get("starting_after")
        index = self.after_index.get(after, 0) if after else 0
        items = pages[index] if index < len(pages) else []
        return {"object": "list", "data": items, "has_more": index + 1 < len(pages)}


class BillingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="opsroom-billing-")
        self.root = Path(self.tmp.name)
        self.data_file = self.root / "billing-costs.json"
        self.audit_file = self.root / "server-audit.jsonl"
        self._saved_env = {key: os.environ.get(key) for key in LIVE_KEY_ENV}
        os.environ.pop("STRIPE_SECRET_KEY", None)
        os.environ.pop("STRIPE_TEST_SECRET_KEY", None)
        os.environ["BILLING_DATA_FILE"] = str(self.data_file)
        os.environ["SERVER_AUDIT_LOG"] = str(self.audit_file)
        os.environ["SERVER_BACKUP_DIR"] = str(self.root)
        # Usage meter, STT relay store and rates start empty/private per test.
        self.usage_db = self.root / "billing-usage.sqlite3"
        self.relay_db = self.root / "relay.db"
        os.environ["BILLING_USAGE_DB"] = str(self.usage_db)
        os.environ["STT_RELAY_DB"] = str(self.relay_db)
        os.environ["BILLING_RATES_FILE"] = str(self.root / "billing-rates.json")
        for key in ("AZURE_TENANT_ID", "AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET", "AZURE_SUBSCRIPTION_ID",
                    "BILLING_RATE_CEREBRAS_INPUT_USD_PER_MTOK", "BILLING_RATE_AZURE_SPEECH_USD_PER_MCHARS"):
            os.environ.pop(key, None)
        usage_meter.reset_for_tests()
        billing._reset_azure_feed_cache()

        self.stripe = FakeStripe()
        self.stripe.pages[LIVE_KEY] = [
            [_txn("bt_live_1", 2499, 120, 2379, livemode=True)],
            [
                _txn("bt_live_2", 2499, 120, 2379, livemode=True),
                _txn("bt_live_3", -2499, -120, -2379, kind="refund", livemode=True),
                # A test-mode row in the live key response must never reach live totals.
                _txn("bt_live_leak", 9999, 500, 9499, livemode=False),
            ],
        ]
        self.stripe.after_index = {"bt_live_1": 1}
        self.stripe.pages[TEST_KEY] = [[
            _txn("bt_test_1", 2499, 120, 2379, livemode=False),
            _txn("bt_test_2", 1000, 50, 950, livemode=False),
            # A live-mode row in the test key response must never reach test totals.
            _txn("bt_test_leak", 5000, 200, 4800, livemode=True),
        ]]

        self._orig_http_get = billing._http_get
        billing._http_get = self.stripe
        self._orig_now = billing._now
        billing._now = lambda: NOW

        app.dependency_overrides.clear()
        app.dependency_overrides[auth.verify_session] = lambda: {"sub": "github:tester"}
        self.client = TestClient(app)

    def tearDown(self) -> None:
        billing._http_get = self._orig_http_get
        billing._now = self._orig_now
        usage_meter.reset_for_tests()
        billing._reset_azure_feed_cache()
        app.dependency_overrides.clear()
        for key, value in self._saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.tmp.cleanup()

    def _with_keys(self) -> None:
        os.environ["STRIPE_SECRET_KEY"] = LIVE_KEY
        os.environ["STRIPE_TEST_SECRET_KEY"] = TEST_KEY

    def _summary(self) -> dict:
        resp = self.client.get("/api/billing/summary")
        self.assertEqual(200, resp.status_code, resp.text)
        body = resp.json()
        self.assertTrue(body["ok"])
        return body

    # -- auth -----------------------------------------------------------------

    def test_requires_admin_login(self) -> None:
        app.dependency_overrides.clear()
        self.assertEqual(401, self.client.get("/api/billing/summary").status_code)
        self.assertEqual(
            401,
            self.client.put("/api/billing/costs", json={"currency": "EUR", "items": {}}).status_code,
        )

    # -- live vs test separation and real fee data ---------------------------

    def test_sales_live_and_test_are_separate_and_fees_come_from_stripe(self) -> None:
        self._with_keys()
        body = self._summary()

        live = body["sales"]["live"]
        test = body["sales"]["test"]
        self.assertTrue(live["available"])
        self.assertTrue(test["available"])
        self.assertFalse(live["is_test"])
        self.assertTrue(test["is_test"])

        live_block = live["by_currency"][0]
        test_block = test["by_currency"][0]
        self.assertEqual("eur", live_block["currency"])
        self.assertEqual(24.99, live_block["gross"])  # 2 charges minus 1 refund, test row ignored
        self.assertEqual(1.20, live_block["fees"])  # from real fee fields, refund fee reversed
        self.assertEqual(23.79, live_block["net"])
        self.assertEqual(2, live_block["count"])
        self.assertEqual(1, live_block["refunds"])

        self.assertEqual("eur", test_block["currency"])
        self.assertEqual(34.99, test_block["gross"])  # test rows only, live-mode row ignored
        self.assertEqual(1.70, test_block["fees"])
        self.assertEqual(33.29, test_block["net"])
        self.assertEqual(2, test_block["count"])
        self.assertEqual(0, test_block["refunds"])

        # Neither side contains the other side's numbers.
        self.assertNotEqual(live_block["gross"], test_block["gross"])
        self.assertNotIn(34.99, [b["gross"] for b in live["by_currency"]])
        self.assertNotIn(24.99, [b["gross"] for b in test["by_currency"]])

        # Month window and pagination.
        live_calls = [call for call in self.stripe.calls if call[0] == LIVE_KEY]
        self.assertEqual(2, len(live_calls))
        self.assertEqual("/balance_transactions", live_calls[0][1])
        self.assertEqual(int(datetime(2026, 12, 1, tzinfo=timezone.utc).timestamp()), live_calls[0][2]["created[gte]"])
        self.assertEqual(int(datetime(2027, 1, 1, tzinfo=timezone.utc).timestamp()), live_calls[0][2]["created[lt]"])
        self.assertEqual("bt_live_1", live_calls[1][2]["starting_after"])

    def test_projection_maths(self) -> None:
        self._with_keys()
        body = self._summary()
        self.assertEqual("2026-12", body["month"])
        self.assertEqual({"day": 10, "days_in_month": 31, "days_left": 21}, body["as_of"])
        self.assertIn("day 10", body["formula"])
        self.assertIn("31 days", body["formula"])

        live = body["sales"]["live"]["by_currency"][0]
        self.assertEqual(77.47, live["projected"]["gross"])  # 24.99 / 10 * 31
        self.assertEqual(3.72, live["projected"]["fees"])  # 1.20 / 10 * 31
        self.assertEqual(73.75, live["projected"]["net"])  # 23.79 / 10 * 31
        self.assertEqual(6, live["projected"]["count"])  # 2 / 10 * 31 rounded

        test = body["sales"]["test"]["by_currency"][0]
        self.assertEqual(108.47, test["projected"]["gross"])  # 34.99 / 10 * 31
        self.assertEqual(5.27, test["projected"]["fees"])
        self.assertEqual(103.2, test["projected"]["net"])
        self.assertEqual(6, test["projected"]["count"])

        # Projection helper edges: day 1 projects 31 days of run rate; last day equals month to date.
        self.assertEqual(310.0, billing._project(10.0, 1, 31))
        self.assertEqual(10.0, billing._project(10.0, 31, 31))
        self.assertIsNone(billing._project(None, 10, 31))

        items = body["expenses"]["items"]
        self.assertEqual(["stripe_fees", "cerebras", "assemblyai", "azure", "elevenlabs", "oci"], [i["id"] for i in items])
        fees = items[0]
        self.assertEqual("auto", fees["kind"])
        self.assertEqual(1.20, fees["live"])
        self.assertEqual(3.72, fees["projected"])
        self.assertTrue(fees["set"])
        self.assertFalse(items[1]["set"])
        self.assertIsNone(items[1]["live"])
        self.assertIsNone(items[1]["projected"])
        self.assertEqual([{"currency": "EUR", "live": 1.2, "projected": 3.72, "items_set": 1}], body["expenses"]["totals"])

    # -- manual costs save ----------------------------------------------------

    def test_manual_costs_save_round_trip_and_totals(self) -> None:
        self._with_keys()
        before = self._summary()
        self.assertEqual("EUR", before["settings"]["currency"])
        self.assertEqual({item_id: None for item_id in billing.MANUAL_IDS}, before["settings"]["items"])

        def cost(amount, currency="EUR"):
            return {"amount": amount, "currency": currency}

        resp = self.client.put("/api/billing/costs", json={
            "items": {"cerebras": cost(20), "assemblyai": cost(5), "azure": None, "oci": cost(30)},
        })
        self.assertEqual(200, resp.status_code, resp.text)
        saved = resp.json()
        self.assertTrue(saved["ok"])
        self.assertEqual(
            {"cerebras": cost(20.0), "assemblyai": cost(5.0), "azure": None, "elevenlabs": None, "oci": cost(30.0)},
            saved["settings"]["items"],
        )
        self.assertEqual("github:tester", saved["settings"]["updated_by"])
        self.assertTrue(saved["settings"]["updated_at"])

        self.assertTrue(self.data_file.is_file())
        if os.name != "nt":
            self.assertEqual(0o600, stat.S_IMODE(os.stat(self.data_file).st_mode))
        disk = json.loads(self.data_file.read_text(encoding="utf-8"))
        self.assertEqual({"amount": 20.0, "currency": "EUR"}, disk["items"]["cerebras"])
        self.assertIsNone(disk["items"]["azure"])
        self.assertNotIn(LIVE_KEY, self.data_file.read_text(encoding="utf-8"))
        self.assertNotIn(TEST_KEY, self.data_file.read_text(encoding="utf-8"))

        after = self._summary()
        items = {i["id"]: i for i in after["expenses"]["items"]}
        self.assertEqual(20.0, items["cerebras"]["live"])
        self.assertEqual(62.0, items["cerebras"]["projected"])  # 20 / 10 * 31
        self.assertEqual(5.0, items["assemblyai"]["live"])
        self.assertEqual(15.5, items["assemblyai"]["projected"])
        self.assertFalse(items["azure"]["set"])
        self.assertEqual(30.0, items["oci"]["live"])
        self.assertEqual(93.0, items["oci"]["projected"])
        self.assertEqual("EUR", items["cerebras"]["currency"])

        # Yearly fixed costs are separate from the monthly totals and survive a monthly save.
        yearly = {i["id"]: i for i in after["expenses"]["yearly"]["items"]}
        self.assertEqual("opsroom.live", yearly["domain"]["name"])
        self.assertEqual(53.08, yearly["domain"]["amount"])
        self.assertEqual("EUR", yearly["domain"]["currency"])
        self.assertEqual("2027-07-25", yearly["domain"]["next_charge"])
        self.assertFalse(yearly["domain"]["auto_renew"])
        self.assertEqual(
            [{"currency": "EUR", "yearly": 53.08, "items_set": 1}],
            after["expenses"]["yearly"]["totals"],
        )

        # Total: Stripe fees + every set manual cost in EUR.
        self.assertEqual(
            [{"currency": "EUR", "live": 56.2, "projected": 174.22, "items_set": 4}],
            after["expenses"]["totals"],
        )

        audit_lines = [line for line in self.audit_file.read_text(encoding="utf-8").splitlines() if line.strip()]
        self.assertEqual(1, len(audit_lines))
        entry = json.loads(audit_lines[0])
        self.assertEqual("BILLING_COSTS_EDIT", entry["action"])
        self.assertEqual("github:tester", entry["user"])
        self.assertEqual(["cerebras", "assemblyai", "oci"], entry["set_items"])
        self.assertNotIn(LIVE_KEY, self.audit_file.read_text(encoding="utf-8"))
        self.assertNotIn(TEST_KEY, self.audit_file.read_text(encoding="utf-8"))

    def test_clearing_a_cost_sets_not_set(self) -> None:
        resp = self.client.put("/api/billing/costs", json={"items": {"cerebras": {"amount": 12.345, "currency": "EUR"}}})
        self.assertEqual(200, resp.status_code)
        self.assertEqual({"amount": 12.35, "currency": "EUR"}, resp.json()["settings"]["items"]["cerebras"])
        resp2 = self.client.put("/api/billing/costs", json={"items": {"cerebras": None}})
        self.assertEqual(200, resp2.status_code)
        self.assertIsNone(resp2.json()["settings"]["items"]["cerebras"])
        body = self._summary()
        cerebras = {i["id"]: i for i in body["expenses"]["items"]}["cerebras"]
        self.assertFalse(cerebras["set"])
        self.assertIsNone(cerebras["live"])

    def test_save_rejects_bad_input_without_changing_the_file(self) -> None:
        body = {"items": {"cerebras": {"amount": 20, "currency": "EUR"}}}
        self.assertEqual(200, self.client.put("/api/billing/costs", json=body).status_code)
        before = self.data_file.read_bytes()

        cases = [
            ({"currency": "JPY", "items": {}}, 400, "invalid_currency"),
            ({"items": {"nope": {"amount": 1, "currency": "EUR"}}}, 400, "unknown_item"),
            ({"items": {"cerebras": 12}}, 400, "invalid_amount"),
            ({"items": {"cerebras": True}}, 400, "invalid_amount"),
            ({"items": {"cerebras": {"amount": "12", "currency": "EUR"}}}, 400, "invalid_amount"),
            ({"items": {"cerebras": {"amount": -1, "currency": "EUR"}}}, 400, "invalid_amount"),
            ({"items": {"cerebras": {"amount": 2_000_000, "currency": "EUR"}}}, 400, "invalid_amount"),
            ({"items": {"cerebras": {"amount": 1, "currency": "JPY"}}}, 400, "invalid_currency"),
            ({"items": [1, 2]}, 400, "invalid_items"),
        ]
        for payload, status, code in cases:
            resp = self.client.put("/api/billing/costs", json=payload)
            self.assertEqual(status, resp.status_code, payload)
            self.assertEqual(code, resp.json()["error"], payload)

        raw_cases = [
            b"{bad json",
            b'{"items":{"cerebras": NaN}}',
            b'{"items":{"cerebras":{"amount": NaN, "currency": "EUR"}}}',
            b'{"items":{"cerebras":{"amount": Infinity, "currency": "EUR"}}}',
            b"[]",
        ]
        for raw in raw_cases:
            resp = self.client.put("/api/billing/costs", content=raw, headers={"Content-Type": "application/json"})
            self.assertEqual(400, resp.status_code, raw)
            self.assertFalse(resp.json()["ok"])

        self.assertEqual(before, self.data_file.read_bytes())

    def test_each_manual_cost_keeps_its_own_currency(self) -> None:
        self._with_keys()
        resp = self.client.put("/api/billing/costs", json={
            "items": {
                "cerebras": {"amount": 20, "currency": "EUR"},
                "oci": {"amount": 30, "currency": "USD"},
            },
        })
        self.assertEqual(200, resp.status_code)
        # A later save in USD for one item must not relabel the EUR item.
        resp = self.client.put("/api/billing/costs", json={"items": {"azure": {"amount": 10, "currency": "USD"}}})
        self.assertEqual(200, resp.status_code)
        body = self._summary()
        items = {i["id"]: i for i in body["expenses"]["items"]}
        self.assertEqual("EUR", items["cerebras"]["currency"])
        self.assertEqual(20.0, items["cerebras"]["live"])
        self.assertEqual("USD", items["oci"]["currency"])
        self.assertEqual(30.0, items["oci"]["live"])
        self.assertEqual("USD", items["azure"]["currency"])
        self.assertEqual("EUR", items["stripe_fees"]["currency"])
        self.assertEqual("EUR", body["expenses"]["yearly"]["items"][0]["currency"])
        totals = {t["currency"]: t for t in body["expenses"]["totals"]}
        self.assertEqual({"EUR", "USD"}, set(totals))
        # Per-currency totals never add different currencies together.
        self.assertEqual({"currency": "EUR", "live": 21.2, "projected": 65.72, "items_set": 2}, totals["EUR"])
        self.assertEqual({"currency": "USD", "live": 40.0, "projected": 124.0, "items_set": 2}, totals["USD"])

    def test_reads_older_file_with_plain_numbers(self) -> None:
        self.data_file.write_text(
            json.dumps({"currency": "USD", "items": {"cerebras": 15, "azure": None}}), encoding="utf-8"
        )
        body = self._summary()
        items = {i["id"]: i for i in body["expenses"]["items"]}
        self.assertEqual({"amount": 15.0, "currency": "USD"}, body["settings"]["items"]["cerebras"])
        self.assertEqual("USD", items["cerebras"]["currency"])
        self.assertEqual(15.0, items["cerebras"]["live"])

    def test_yearly_domain_reading_overrides_from_file(self) -> None:
        self.data_file.write_text(
            json.dumps({
                "currency": "EUR",
                "items": {},
                "yearly": {
                    "domain": {
                        "name": "opsroom.live",
                        "amount": 53.08,
                        "currency": "EUR",
                        "next_charge": "2027-07-25",
                        "auto_renew": False,
                    }
                },
            }),
            encoding="utf-8",
        )
        body = self._summary()
        domain = body["expenses"]["yearly"]["items"][0]
        self.assertEqual("opsroom.live", domain["name"])
        self.assertEqual(53.08, domain["amount"])
        self.assertEqual("2027-07-25", domain["next_charge"])
        self.assertEqual((datetime(2027, 7, 25).date() - NOW.date()).days, domain["days_until"])
        self.assertFalse(domain["auto_renew"])
        self.assertIn("Automatic renewal is off", domain["note"])
        self.assertEqual([{"currency": "EUR", "yearly": 53.08, "items_set": 1}], body["expenses"]["yearly"]["totals"])
        # Monthly totals do not include the yearly domain cost.
        self.assertEqual([], body["expenses"]["totals"])

    # -- keys, masking and errors --------------------------------------------

    def test_missing_keys_show_not_set_and_never_leak(self) -> None:
        body = self._summary()
        for mode in ("live", "test"):
            side = body["sales"][mode]
            self.assertFalse(side["available"])
            self.assertEqual("stripe_key_not_set", side["reason"])
            self.assertFalse(side["key"]["present"])
            self.assertEqual("", side["key"]["masked"])
        fees = body["expenses"]["items"][0]
        self.assertEqual("stripe_fees", fees["id"])
        self.assertFalse(fees["set"])
        self.assertIsNone(fees["live"])
        self.assertEqual([], body["expenses"]["totals"])
        self.assertEqual([], self.stripe.calls)

        # Saving manual costs still works with no Stripe keys.
        resp = self.client.put("/api/billing/costs", json={"items": {"oci": {"amount": 30, "currency": "EUR"}}})
        self.assertEqual(200, resp.status_code)

    def test_masked_keys_never_return_or_log_secrets(self) -> None:
        self._with_keys()
        resp = self.client.get("/api/billing/summary")
        self.assertEqual(200, resp.status_code)
        text = resp.text
        self.assertNotIn(LIVE_KEY, text)
        self.assertNotIn(TEST_KEY, text)
        self.assertNotIn("BILLING_SECRET", text)
        body = resp.json()
        live_key = body["sales"]["live"]["key"]
        test_key = body["sales"]["test"]["key"]
        self.assertTrue(live_key["present"])
        self.assertEqual("STRIPE_SECRET_KEY", live_key["name"])
        self.assertEqual("7890", live_key["last4"])
        self.assertTrue(live_key["masked"].endswith("7890"))
        self.assertTrue(test_key["present"])
        self.assertEqual("STRIPE_TEST_SECRET_KEY", test_key["name"])
        self.assertEqual("efgh", test_key["last4"])
        self.assertTrue(test_key["masked"].endswith("efgh"))

        resp2 = self.client.put("/api/billing/costs", json={"items": {"cerebras": {"amount": 1, "currency": "EUR"}}})
        self.assertNotIn(LIVE_KEY, resp2.text)
        self.assertNotIn(TEST_KEY, resp2.text)
        self.assertNotIn("BILLING_SECRET", self.audit_file.read_text(encoding="utf-8"))

    def test_test_key_falls_back_to_main_key_when_main_is_test(self) -> None:
        os.environ["STRIPE_SECRET_KEY"] = TEST_KEY
        body = self._summary()
        self.assertFalse(body["sales"]["live"]["available"])
        self.assertEqual("stripe_key_not_set", body["sales"]["live"]["reason"])
        self.assertTrue(body["sales"]["test"]["available"])
        self.assertEqual("STRIPE_SECRET_KEY", body["sales"]["test"]["key"]["name"])
        self.assertEqual(34.99, body["sales"]["test"]["by_currency"][0]["gross"])
        self.assertEqual({TEST_KEY}, {call[0] for call in self.stripe.calls})
        self.assertNotIn(TEST_KEY, json.dumps(body))

    def test_stripe_error_is_plain_and_keeps_manual_costs(self) -> None:
        self._with_keys()
        self.assertEqual(200, self.client.put("/api/billing/costs", json={"items": {"cerebras": {"amount": 20, "currency": "EUR"}}}).status_code)
        self.stripe.fail.add(LIVE_KEY)
        resp = self.client.get("/api/billing/summary")
        self.assertEqual(200, resp.status_code)
        body = resp.json()
        self.assertTrue(body["ok"])
        self.assertFalse(body["sales"]["live"]["available"])
        self.assertEqual("stripe_unreachable", body["sales"]["live"]["reason"])
        self.assertEqual([], body["sales"]["live"]["by_currency"])
        self.assertTrue(body["sales"]["test"]["available"])  # test side is independent
        fees = body["expenses"]["items"][0]
        self.assertFalse(fees["set"])
        self.assertIsNone(fees["live"])
        self.assertIn("not available", fees["note"])
        # Manual cost still shows and totals still work.
        totals = body["expenses"]["totals"]
        self.assertEqual([{"currency": "EUR", "live": 20.0, "projected": 62.0, "items_set": 1}], totals)
        self.assertNotIn(LIVE_KEY, resp.text)

    def test_stripe_http_error_code_is_reported_safely(self) -> None:
        self._with_keys()

        def failing(secret: str, path: str, params: dict) -> dict:
            if secret == LIVE_KEY:
                raise billing.StripeError("stripe_http_401")
            return FakeStripe.__call__(self.stripe, secret, path, params)

        billing._http_get = failing
        body = self._summary()
        self.assertEqual("stripe_http_401", body["sales"]["live"]["reason"])
        self.assertNotIn(LIVE_KEY, json.dumps(body))

    def test_billing_router_is_registered_in_main(self) -> None:
        main_text = (Path(__file__).resolve().parent.parent / "main.py").read_text(encoding="utf-8")
        self.assertIn("import billing", main_text)
        self.assertIn("app.include_router(billing.router)", main_text)

    # -- usage metering, projection, rates, Azure feed -----------------------

    def test_usage_metered_costs_project_to_month_end(self) -> None:
        # NOW is day 10 of 31. 1M input + 1M output tokens = 0.35 + 0.75 = 1.10 USD.
        usage_meter.record_many("cerebras", {"calls": 4, "prompt_tokens": 1_000_000, "completion_tokens": 1_000_000})
        usage_meter.record_many("azure_speech", {"calls": 2, "characters": 2_000_000, "seconds": 100.0})
        body = self._summary()
        usage = {item["id"]: item for item in body["usage"]["providers"]}
        self.assertEqual(4, usage["cerebras"]["metrics"]["calls"])
        self.assertAlmostEqual(1.10, usage["cerebras"]["cost_mtd"], places=4)
        self.assertAlmostEqual(3.41, usage["cerebras"]["projected_cost"], places=2)  # 1.10 * 31 / 10
        self.assertAlmostEqual(30.0, usage["azure"]["cost_mtd"], places=2)  # 2M chars * $15/M
        self.assertAlmostEqual(93.0, usage["azure"]["projected_cost"], places=2)
        self.assertEqual("USD", usage["azure"]["currency"])
        # No STT relay store in this test: AssemblyAI is not metered.
        self.assertFalse(usage["assemblyai"]["has_usage"])
        self.assertFalse(body["usage"]["assemblyai_store"])
        # Metered costs join the expense rows and the USD total.
        items = {item["id"]: item for item in body["expenses"]["items"]}
        self.assertEqual("usage", items["cerebras"]["kind"])
        self.assertTrue(items["cerebras"]["set"])
        self.assertEqual(1.10, items["cerebras"]["live"])
        self.assertEqual(3.41, items["cerebras"]["projected"])
        self.assertEqual(30.0, items["azure"]["live"])
        totals = {t["currency"]: t for t in body["expenses"]["totals"]}
        self.assertAlmostEqual(31.10, totals["USD"]["live"], places=2)
        self.assertAlmostEqual(31.10, body["usage"]["totals"][0]["cost_mtd"], places=2)

    def test_hand_override_replaces_metered_cost(self) -> None:
        usage_meter.record_many("cerebras", {"calls": 4, "prompt_tokens": 1_000_000, "completion_tokens": 0})
        resp = self.client.put("/api/billing/costs", json={"items": {"cerebras": {"amount": 7.5, "currency": "EUR"}}})
        self.assertEqual(200, resp.status_code)
        body = self._summary()
        items = {item["id"]: item for item in body["expenses"]["items"]}
        self.assertEqual("manual", items["cerebras"]["kind"])
        self.assertEqual(7.5, items["cerebras"]["live"])
        self.assertEqual("EUR", items["cerebras"]["currency"])
        self.assertTrue(items["cerebras"]["override"])
        # The metered figure is still shown in the usage section.
        usage = {item["id"]: item for item in body["usage"]["providers"]}
        self.assertAlmostEqual(0.35, usage["cerebras"]["cost_mtd"], places=4)
        totals = {t["currency"]: t for t in body["expenses"]["totals"]}
        self.assertEqual(7.5, totals["EUR"]["live"])
        self.assertNotIn("USD", totals)

    def test_rates_are_configurable_from_file_and_env(self) -> None:
        (self.root / "billing-rates.json").write_text(
            json.dumps({"cerebras_input_usd_per_mtok": 1.0, "cerebras_output_usd_per_mtok": 2.0}), encoding="utf-8"
        )
        os.environ["BILLING_RATE_AZURE_SPEECH_USD_PER_MCHARS"] = "20"
        usage_meter.record_many("cerebras", {"calls": 1, "prompt_tokens": 1_000_000, "completion_tokens": 1_000_000})
        usage_meter.record_many("azure_speech", {"calls": 1, "characters": 1_000_000, "seconds": 0.0})
        body = self._summary()
        self.assertEqual(1.0, body["usage"]["rates"]["cerebras_input_usd_per_mtok"])
        self.assertEqual(20.0, body["usage"]["rates"]["azure_speech_usd_per_mchars"])
        usage = {item["id"]: item for item in body["usage"]["providers"]}
        self.assertAlmostEqual(3.0, usage["cerebras"]["cost_mtd"], places=4)
        self.assertAlmostEqual(20.0, usage["azure"]["cost_mtd"], places=2)

    def _relay_db(self, rows: list[tuple]) -> None:
        conn = sqlite3.connect(str(self.relay_db))
        conn.execute(
            "CREATE TABLE usage_log (id INTEGER PRIMARY KEY, token_id INTEGER, mode TEXT, started_at REAL, "
            "ended_at REAL, seconds REAL, ok INTEGER, error TEXT, customer_id TEXT, session_duration_seconds REAL)"
        )
        for row in rows:
            conn.execute(
                "INSERT INTO usage_log(token_id, mode, started_at, ended_at, seconds, ok, error, customer_id, session_duration_seconds) "
                "VALUES (1, ?, ?, ?, ?, ?, '', ?, ?)", row,
            )
        conn.commit()
        conn.close()

    def test_assemblyai_minutes_come_from_relay_store(self) -> None:
        ts = int(NOW.timestamp())
        self._relay_db([
            ("stream", ts - 3600, ts - 3480, 100.0, 1, "customer-a", 120.0),  # 120 s session
            ("stream", ts - 300, ts - 240, 55.0, 1, "customer-b", 60.0),       # 60 s session
            ("file", ts - 600, ts - 598, 180.0, 1, "customer-a", 2.0),        # 3 min of audio
            ("stream", ts - 30, ts - 10, 0.0, 0, "customer-a", 20.0),          # failed, ignored
            ("stream", ts - 40 * 86400, ts - 40 * 86400 + 60, 60.0, 1, "customer-a", 60.0),  # last month, ignored
        ])
        body = self._summary()
        usage = {item["id"]: item for item in body["usage"]["providers"]}
        ai = usage["assemblyai"]
        self.assertTrue(ai["has_usage"])
        self.assertEqual(3.0, ai["metrics"]["minutes_stream"])
        self.assertEqual(3.0, ai["metrics"]["minutes_file"])
        self.assertEqual(3, ai["metrics"]["sessions"])
        self.assertEqual(2, ai["metrics"]["customers"])
        # 3 min stream / 60 * 0.30 + 3 min file / 60 * 0.21 = 0.015 + 0.0105 = 0.0255
        self.assertAlmostEqual(0.0255, ai["cost_mtd"], places=4)
        self.assertAlmostEqual(0.08, ai["projected_cost"], places=2)
        self.assertTrue(body["usage"]["assemblyai_store"])

    def test_relay_store_without_new_columns_still_reads_audio_seconds(self) -> None:
        ts = int(NOW.timestamp())
        conn = sqlite3.connect(str(self.relay_db))
        conn.execute(
            "CREATE TABLE usage_log (id INTEGER PRIMARY KEY, token_id INTEGER, mode TEXT, started_at REAL, "
            "ended_at REAL, seconds REAL, ok INTEGER, error TEXT)"
        )
        conn.execute(
            "INSERT INTO usage_log(token_id, mode, started_at, ended_at, seconds, ok, error) VALUES (1, 'file', ?, ?, 600.0, 1, '')",
            (ts - 100, ts - 90),
        )
        conn.commit()
        conn.close()
        body = self._summary()
        usage = {item["id"]: item for item in body["usage"]["providers"]}
        self.assertEqual(10.0, usage["assemblyai"]["metrics"]["minutes_file"])
        self.assertEqual(0, usage["assemblyai"]["metrics"]["customers"])

    def test_azure_feed_is_optional_and_never_blocks(self) -> None:
        body = self._summary()
        feed = body["azure_feed"]
        self.assertFalse(feed["configured"])
        self.assertFalse(feed["available"])
        self.assertEqual("not_set", feed["reason"])
        self.assertIn("AZURE_TENANT_ID", feed["missing"])
        self.assertEqual(200, self.client.get("/api/billing/summary").status_code)

    def test_azure_feed_reads_costs_with_service_principal(self) -> None:
        os.environ["AZURE_TENANT_ID"] = "tenant-test"
        os.environ["AZURE_CLIENT_ID"] = "client-test"
        os.environ["AZURE_CLIENT_SECRET"] = "azure-feed-SECRET-123456"
        os.environ["AZURE_SUBSCRIPTION_ID"] = "sub-test"
        calls: list[tuple[str, dict]] = []

        def fake_post(url: str, *, data=None, json_body=None, headers=None, timeout=6.0):
            calls.append((url, {"data": data, "json": json_body, "headers": headers, "timeout": timeout}))
            if url.endswith("/oauth2/v2.0/token"):
                return 200, {"access_token": "token-abc"}
            return 200, {
                "properties": {
                    "columns": [{"name": "Cost"}, {"name": "Currency"}, {"name": "ServiceName"}],
                    "rows": [[12.5, "USD", "Foundry Tools"], [3.25, "USD", "Storage"], [1.0, "USD", "Foundry Tools"]],
                }
            }

        orig_post = billing._http_post
        billing._http_post = fake_post
        try:
            body = self._summary()
            feed = body["azure_feed"]
            self.assertTrue(feed["configured"])
            self.assertTrue(feed["available"])
            self.assertEqual("USD", feed["currency"])
            self.assertAlmostEqual(16.75, feed["amount"], places=2)
            self.assertEqual("Foundry Tools", feed["by_service"][0]["service"])
            self.assertAlmostEqual(13.5, feed["by_service"][0]["amount"], places=2)
            self.assertEqual(2, len(calls))
            self.assertIn("Bearer token-abc", calls[1][1]["headers"]["Authorization"])
            # The cost response is cached: a second summary does not call Azure again.
            self._summary()
            self.assertEqual(2, len(calls))
            # No secret leaks into the API payload or the audit file.
            raw = json.dumps(body)
            self.assertNotIn("azure-feed-SECRET-123456", raw)
            self.assertNotIn("token-abc", raw)
        finally:
            billing._http_post = orig_post

    def test_azure_feed_failure_keeps_the_page_working(self) -> None:
        os.environ["AZURE_TENANT_ID"] = "tenant-test"
        os.environ["AZURE_CLIENT_ID"] = "client-test"
        os.environ["AZURE_CLIENT_SECRET"] = "azure-feed-SECRET-123456"
        os.environ["AZURE_SUBSCRIPTION_ID"] = "sub-test"

        def failing_post(url: str, **kwargs):
            raise RuntimeError("network down")

        orig_post = billing._http_post
        billing._http_post = failing_post
        try:
            body = self._summary()
            self.assertEqual("azure_feed_unreachable", body["azure_feed"]["reason"])
            self.assertFalse(body["azure_feed"]["available"])
            self.assertNotIn("azure-feed-SECRET-123456", json.dumps(body))
            self.assertTrue(body["ok"])
        finally:
            billing._http_post = orig_post


if __name__ == "__main__":
    unittest.main(verbosity=2)
