"""Tests for the ElevenLabs cost line and the per-licence monthly summary.

Run from opsroom-website/admin-api:
    python -m unittest tests.test_elevenlabs_billing

No network, no real keys. Usage goes to a temporary usage meter DB, the voice and
licence stores live in a temporary folder, and ElevenLabs/Azure HTTP is replaced.
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import tempfile
import types
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app_voice as av  # noqa: E402
import billing  # noqa: E402
import usage_meter  # noqa: E402

NOW = datetime(2026, 12, 10, 12, 0, 0, tzinfo=timezone.utc)
ENV_KEYS = (
    "BILLING_DATA_FILE", "BILLING_USAGE_DB", "STT_RELAY_DB", "BILLING_RATES_FILE",
    "LICENCE_DB_PATH", "SERVER_AUDIT_LOG", "SERVER_BACKUP_DIR",
    "STRIPE_SECRET_KEY", "STRIPE_TEST_SECRET_KEY",
    "AZURE_TENANT_ID", "AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET", "AZURE_SUBSCRIPTION_ID",
    "VOICE_ENV_FILE", "BILLING_RATE_ELEVENLABS_CREDITS_PER_CHAR_DEFAULT",
)


def _usage_item(items: list[dict], item_id: str) -> dict:
    return {item["id"]: item for item in items}[item_id]


class ElevenLabsBillingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="opsroom-eleven-")
        self.root = Path(self.tmp.name)
        self._saved_env = {key: os.environ.get(key) for key in ENV_KEYS}
        for key in ENV_KEYS:
            os.environ.pop(key, None)
        os.environ["BILLING_DATA_FILE"] = str(self.root / "billing-costs.json")
        os.environ["BILLING_USAGE_DB"] = str(self.root / "billing-usage.sqlite3")
        os.environ["STT_RELAY_DB"] = str(self.root / "missing-relay.db")
        os.environ["BILLING_RATES_FILE"] = str(self.root / "billing-rates.json")
        os.environ["LICENCE_DB_PATH"] = str(self.root / "licences.sqlite3")
        os.environ["SERVER_AUDIT_LOG"] = str(self.root / "server-audit.jsonl")
        os.environ["SERVER_BACKUP_DIR"] = str(self.root)
        os.environ["VOICE_ENV_FILE"] = str(self.root / "voice.env")
        usage_meter.reset_for_tests()
        billing._reset_azure_feed_cache()
        self._orig_now = billing._now
        billing._now = lambda: NOW

    def tearDown(self) -> None:
        billing._now = self._orig_now
        usage_meter.reset_for_tests()
        billing._reset_azure_feed_cache()
        for key, value in self._saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.tmp.cleanup()

    # -- usage item maths ------------------------------------------------------

    def test_elevenlabs_item_uses_per_model_credit_rates(self) -> None:
        rates = billing._rates()
        raw = {"elevenlabs": {
            "calls": 2,
            "characters": 450,
            "model:eleven_flash_v2_5": 200,
            "model:eleven_multilingual_v2": 250,
        }}
        item = _usage_item(billing._usage_items("2026-12", rates, raw, None, 10, 31), "elevenlabs")
        self.assertEqual("ElevenLabs", item["label"])
        self.assertTrue(item["has_usage"])
        # 200 Flash chars x 0.5 credit + 250 Multilingual chars x 1.0 credit = 350 credits.
        self.assertEqual(2, item["metrics"]["calls"])
        self.assertEqual(450, item["metrics"]["characters"])
        self.assertAlmostEqual(350.0, item["metrics"]["credits"], places=2)
        self.assertEqual({"eleven_flash_v2_5": 200, "eleven_multilingual_v2": 250}, item["metrics"]["by_model"])
        # Plan share: 350 / 131,000 credits x $22 = 0.0588 USD month to date, projected x 31 / 10.
        self.assertAlmostEqual(350.0 / 131000.0 * 22.0, item["cost_mtd"], places=4)
        self.assertAlmostEqual(350.0 / 131000.0 * 22.0 * 31.0 / 10.0, item["projected_cost"], places=2)
        self.assertIn("billing-rates.json", item["note"])

    def test_elevenlabs_v3_v4_turbo_conversational_rates(self) -> None:
        rates = billing._rates()
        self.assertEqual(0.5, billing._elevenlabs_credit_rate("eleven_flash_v2_5", rates))
        self.assertEqual(0.5, billing._elevenlabs_credit_rate("eleven_turbo_v2_5", rates))
        self.assertEqual(1.0, billing._elevenlabs_credit_rate("eleven_multilingual_v2", rates))
        self.assertEqual(1.0, billing._elevenlabs_credit_rate("eleven_v3", rates))
        self.assertEqual(1.0, billing._elevenlabs_credit_rate("eleven_v4", rates))
        self.assertEqual(0.5, billing._elevenlabs_credit_rate("eleven_v3_conversational", rates))
        raw = {"elevenlabs": {
            "calls": 4, "characters": 400,
            "model:eleven_flash_v2_5": 100,
            "model:eleven_turbo_v2_5": 100,
            "model:eleven_multilingual_v2": 100,
            "model:eleven_v3": 100,
        }}
        item = _usage_item(billing._usage_items("2026-12", rates, raw, None, 10, 31), "elevenlabs")
        # 50 + 50 + 100 + 100 = 300 credits, not a flat 1 credit per character.
        self.assertAlmostEqual(300.0, item["metrics"]["credits"], places=2)

    def test_unknown_model_and_unlabelled_characters_use_default_rate(self) -> None:
        rates = billing._rates()
        raw = {"elevenlabs": {
            "calls": 3, "characters": 150,
            "model:eleven_unknown_model": 100,
            # 50 characters were recorded without a model metric (older rows).
        }}
        item = _usage_item(billing._usage_items("2026-12", rates, raw, None, 10, 31), "elevenlabs")
        self.assertEqual({"eleven_unknown_model": 100}, item["metrics"]["by_model"])
        self.assertAlmostEqual(150.0 * 1.0, item["metrics"]["credits"], places=2)

    def test_elevenlabs_without_usage_is_not_set(self) -> None:
        rates = billing._rates()
        item = _usage_item(billing._usage_items("2026-12", rates, {}, None, 10, 31), "elevenlabs")
        self.assertFalse(item["has_usage"])
        self.assertEqual(0.0, item["cost_mtd"])
        self.assertEqual(0, item["metrics"]["characters"])
        self.assertEqual(0.0, item["metrics"]["credits"])

    # -- configurable rates ----------------------------------------------------

    def test_rates_override_from_file_and_env(self) -> None:
        (self.root / "billing-rates.json").write_text(json.dumps({
            "elevenlabs_usd_per_month": 44.0,
            "elevenlabs_credits_per_month": 1000,
            "elevenlabs_credits_per_char_flash": 0.25,
            "assemblyai_stream_usd_per_hour": 0.5,
        }), encoding="utf-8")
        os.environ["BILLING_RATE_ELEVENLABS_CREDITS_PER_CHAR_DEFAULT"] = "2"
        rates = billing._rates()
        self.assertEqual(44.0, rates["elevenlabs_usd_per_month"])
        self.assertEqual(1000.0, rates["elevenlabs_credits_per_month"])
        self.assertEqual(0.25, rates["elevenlabs_credits_per_char_flash"])
        self.assertEqual(2.0, rates["elevenlabs_credits_per_char_default"])
        raw = {"elevenlabs": {"calls": 2, "characters": 150, "model:eleven_flash_v2_5": 100, "model:other": 50}}
        item = _usage_item(billing._usage_items("2026-12", rates, raw, None, 10, 31), "elevenlabs")
        # 100 x 0.25 + 50 x 2.0 = 125 credits; cost = 125 / 1000 x 44 = 5.5 USD.
        self.assertAlmostEqual(125.0, item["metrics"]["credits"], places=2)
        self.assertAlmostEqual(5.5, item["cost_mtd"], places=4)
        self.assertAlmostEqual(17.05, item["projected_cost"], places=2)

    # -- app_voice metering ----------------------------------------------------

    def test_eleven_synthesize_meters_success_once_and_failures_not(self) -> None:
        calls: list[tuple[str, bytes]] = []
        wav = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 40
        pcm = b"\x01\x02" * 2400
        responses: list[tuple[int, bytes]] = []

        def fake_post(url, headers, body, timeout=15.0):
            calls.append((url, body))
            status, data = responses.pop(0)
            return status, {}, data

        orig_post = av._post
        av._post = fake_post
        try:
            # 1) pcm_24000 response wrapped into WAV -> metered once with the model id.
            responses.append((200, pcm))
            out = av._eleven_synthesize("Hello world.", "voice-1", model="eleven_flash_v2_5")
            self.assertTrue(out[:4] == b"RIFF")
            meter = usage_meter.get_month()["elevenlabs"]
            self.assertEqual(12.0, meter["characters"])
            self.assertEqual(1.0, meter["calls"])
            self.assertEqual(12.0, meter["model:eleven_flash_v2_5"])

            # 2) WAV passthrough response -> metered again, for the hero model.
            responses.append((200, wav))
            out2 = av._eleven_synthesize("Hero line.", "voice-1", model="eleven_multilingual_v2")
            self.assertEqual(wav, out2)
            meter = usage_meter.get_month()["elevenlabs"]
            self.assertEqual(12.0 + 10.0, meter["characters"])
            self.assertEqual(2.0, meter["calls"])
            self.assertEqual(10.0, meter["model:eleven_multilingual_v2"])

            # 3) HTTP failure and empty body -> ProviderError, nothing metered.
            responses.append((500, b""))
            with self.assertRaises(av.ProviderError):
                av._eleven_synthesize("Should not count.", "voice-1", model="eleven_flash_v2_5")
            responses.append((200, b""))
            with self.assertRaises(av.ProviderError):
                av._eleven_synthesize("Should not count.", "voice-1", model="eleven_flash_v2_5")
            meter = usage_meter.get_month()["elevenlabs"]
            self.assertEqual(22.0, meter["characters"])
            self.assertEqual(2.0, meter["calls"])
            self.assertEqual(4, len(calls))  # two successes + two failures reached the provider
        finally:
            av._post = orig_post

    # -- monthly per-licence TTS characters ------------------------------------

    def _seed_voice_db(self, rows: list[tuple[str, str, int, int]]) -> None:
        path = av._ensure_db()
        conn = sqlite3.connect(str(path))
        try:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS licences (licence_key TEXT PRIMARY KEY, licence_id TEXT, "
                "plan TEXT, flags TEXT, seats INTEGER, status TEXT, created_at INTEGER, expires_at INTEGER, note TEXT)"
            )
            conn.execute(
                "INSERT OR REPLACE INTO licences(licence_key, licence_id, plan, flags, seats, status, created_at, expires_at, note) "
                "VALUES ('OR-TEST-AAAA1111', 'lic_a', 'pro', '[]', 2, 'active', 0, 0, 'pilot-a')"
            )
            conn.execute(
                "INSERT OR REPLACE INTO licences(licence_key, licence_id, plan, flags, seats, status, created_at, expires_at, note) "
                "VALUES ('OR-TEST-BBBB2222', 'lic_b', 'pro', '[]', 2, 'active', 0, 0, 'pilot-b')"
            )
            for licence_id, day, chars, requests in rows:
                conn.execute(
                    "INSERT INTO voice_usage(licence_id, day, chars, requests) VALUES(?,?,?,?) "
                    "ON CONFLICT(licence_id, day) DO UPDATE SET chars = chars + excluded.chars, "
                    "requests = requests + excluded.requests",
                    (licence_id, day, chars, requests),
                )
            conn.commit()
        finally:
            conn.close()

    def test_monthly_licence_tts_sums_only_the_month(self) -> None:
        self._seed_voice_db([
            ("lic_a", "2026-12-01", 100, 1),
            ("lic_a", "2026-12-09", 250, 2),
            ("lic_b", "2026-12-09", 40, 1),
            ("lic_a", "2026-11-30", 999, 9),  # last month, ignored
        ])
        rows = av.monthly_licence_tts("2026-12")
        by_id = {row["licence_id"]: row for row in rows}
        self.assertEqual({"lic_a", "lic_b"}, set(by_id))
        self.assertEqual(350, by_id["lic_a"]["characters"])
        self.assertEqual(3, by_id["lic_a"]["requests"])
        self.assertEqual("pro", by_id["lic_a"]["plan"])
        self.assertEqual("active", by_id["lic_a"]["status"])
        self.assertEqual("pilot-a", by_id["lic_a"]["label"])
        self.assertEqual(40, by_id["lic_b"]["characters"])
        self.assertEqual([], av.monthly_licence_tts("2026-10"))
        self.assertEqual([], av.monthly_licence_tts("bad"))

    def test_monthly_licence_tts_without_store_returns_empty(self) -> None:
        os.environ["LICENCE_DB_PATH"] = str(self.root / "no-such-dir" / "licences.sqlite3")
        self.assertEqual([], av.monthly_licence_tts("2026-12"))
        self.assertFalse((self.root / "no-such-dir").exists())  # no side effect on read

    # -- build_summary per-licence merge ---------------------------------------

    def test_summary_merges_stt_and_tts_without_relay_module(self) -> None:
        saved = sys.modules.get("stt_relay_link")
        sys.modules["stt_relay_link"] = None  # type: ignore[assignment]  # simulate a missing module
        try:
            body = billing.build_summary(NOW)
            licences = body["usage"]["licences"]
            self.assertEqual("2026-12", licences["month"])
            self.assertFalse(licences["relay_store"])
            self.assertEqual([], licences["items"])
            self.assertEqual({"licences": 0, "stt_minutes": 0.0, "tts_characters": 0, "tts_requests": 0}, licences["totals"])
            self.assertIn("elevenlabs", [p["id"] for p in body["usage"]["providers"]])
        finally:
            if saved is None:
                sys.modules.pop("stt_relay_link", None)
            else:
                sys.modules["stt_relay_link"] = saved

    def test_summary_merges_stt_and_tts_rows_per_licence(self) -> None:
        self._seed_voice_db([
            ("lic_a", "2026-12-02", 400, 5),
            ("lic_c", "2026-12-03", 50, 1),
        ])
        fake = types.ModuleType("stt_relay_link")

        def licence_usage_report(month=None):
            self.assertEqual("2026-12", month)
            return {
                "month": "2026-12",
                "relay_store": True,
                "totals": {},
                "licences": [
                    {"licence_id": "lic_a", "key_masked": "...1111", "label": "pilot-a", "plan": "pro",
                     "status": "active", "monthly_minutes": 120, "used_minutes": 12.5, "remaining_minutes": 107.5},
                    {"licence_id": "lic_b", "key_masked": "...2222", "label": "pilot-b", "plan": "pro",
                     "status": "revoked", "monthly_minutes": 120, "used_minutes": 0.0, "remaining_minutes": 120.0},
                    {"licence_id": "", "key_masked": "...xxxx", "label": "broken", "plan": "pro",
                     "status": "active", "monthly_minutes": 120, "used_minutes": 1.0, "remaining_minutes": 119.0},
                ],
            }

        fake.licence_usage_report = licence_usage_report  # type: ignore[attr-defined]
        saved = sys.modules.get("stt_relay_link")
        sys.modules["stt_relay_link"] = fake
        try:
            body = billing.build_summary(NOW)
        finally:
            if saved is None:
                sys.modules.pop("stt_relay_link", None)
            else:
                sys.modules["stt_relay_link"] = saved
        licences = body["usage"]["licences"]
        self.assertTrue(licences["relay_store"])
        items = licences["items"]
        # Sorted by STT minutes, then TTS characters, then label.
        self.assertEqual(["lic_a", "lic_c", "lic_b"], [item["licence_id"] for item in items])
        by_id = {item["licence_id"]: item for item in items}
        a, b, c = by_id["lic_a"], by_id["lic_b"], by_id["lic_c"]
        self.assertEqual("pilot-a", a["label"])
        self.assertEqual("...1111", a["key_masked"])
        self.assertEqual(12.5, a["stt_used_minutes"])
        self.assertEqual(120, a["stt_cap_minutes"])
        self.assertEqual(107.5, a["stt_remaining_minutes"])
        self.assertEqual(400, a["tts_characters"])  # merged from the voice store
        self.assertEqual(5, a["tts_requests"])
        self.assertEqual(0.0, b["stt_used_minutes"])
        self.assertEqual("revoked", b["status"])
        self.assertEqual(0, b["tts_characters"])
        self.assertEqual(50, c["tts_characters"])  # TTS only, no STT row
        self.assertEqual(0.0, c["stt_used_minutes"])
        self.assertEqual({"licences": 3, "stt_minutes": 12.5, "tts_characters": 450, "tts_requests": 6}, licences["totals"])

    def test_summary_survives_broken_relay_module(self) -> None:
        fake = types.ModuleType("stt_relay_link")

        def broken(month=None):
            raise RuntimeError("relay store exploded")

        fake.licence_usage_report = broken  # type: ignore[attr-defined]
        saved = sys.modules.get("stt_relay_link")
        sys.modules["stt_relay_link"] = fake
        try:
            body = billing.build_summary(NOW)
        finally:
            if saved is None:
                sys.modules.pop("stt_relay_link", None)
            else:
                sys.modules["stt_relay_link"] = saved
        self.assertTrue(body["ok"])
        self.assertEqual([], body["usage"]["licences"]["items"])
        self.assertEqual(0, body["usage"]["licences"]["totals"]["licences"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
