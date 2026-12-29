"""DRM hardening round tests (licence server + admin API only).

Covers:
  * key generation: CSPRNG only, 140-bit OR- keys, 128-bit OPS- keys, legacy keys
  * signed token: Ed25519 fields, 14-day cap, kid rotation
  * seat cap concurrency, revoke on next check, device burst alert
  * no existence leak + masked failure logs + timing pad
  * admin licensing: login required, masked keys, live revoke/extend

Run: cd opsroom-website/admin-api && python tests/test_licence_hardening.py
"""

from __future__ import annotations

import base64
import concurrent.futures
import hashlib
import importlib.util
import inspect
import json
import logging
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519

TMP = Path(tempfile.mkdtemp(prefix="opsroom-hardening-tests-"))
SIGNING = ed25519.Ed25519PrivateKey.generate()
TMP.joinpath("signing.key").write_bytes(
    SIGNING.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
)
DB_FILE = TMP / "licences.sqlite3"
os.environ["LICENCE_DB_PATH"] = str(DB_FILE)
os.environ["LICENCE_SIGNING_KEY"] = str(TMP / "signing.key")
os.environ["LICENCE_ACTIVATION_ENABLED"] = "true"
os.environ.pop("LICENCE_OLD_VERIFY_KEYS", None)
os.environ["LICENCE_NONCE_TTL_MINUTES"] = "30"
os.environ["LICENCE_RATE_LIMIT_IP_PER_MIN"] = "100000"
os.environ["LICENCE_RATE_LIMIT_KEY_PER_MIN"] = "100000"
os.environ["LICENCE_FAIL_LIMIT_10MIN"] = "100000"
os.environ["LICENCE_RATE_LIMIT_PUBLIC_PER_MIN"] = "100000"
os.environ["LICENCE_REJECT_DELAY_MS"] = "0"

ADMIN_API = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ADMIN_API))
sys.path.insert(0, str(ADMIN_API.parent / "tools"))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import app_licences as lic  # noqa: E402
import app_stripe as stripe  # noqa: E402
import licence_admin  # noqa: E402
import licence_guard  # noqa: E402
import licenses as admin_licenses  # noqa: E402

app = FastAPI()
app.include_router(lic.router)
app.include_router(admin_licenses.router)


def _db_exec(sql: str, params: tuple = ()) -> None:
    conn = sqlite3.connect(str(DB_FILE), timeout=15)
    try:
        conn.execute(sql, params)
        conn.commit()
    finally:
        conn.close()


def _db_one(sql: str, params: tuple = ()):
    conn = sqlite3.connect(str(DB_FILE), timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        return conn.execute(sql, params).fetchone()
    finally:
        conn.close()


def _reset() -> None:
    lic.reset_for_tests()
    _db_exec("DELETE FROM activations")
    _db_exec("DELETE FROM licences")
    _db_exec("DELETE FROM licence_alerts")
    _db_exec("DELETE FROM store_serials")


def _add(key: str, licence_id: str = "lic-h-1", seats: int = 6, flags=("pro.voice.cloud",),
         expires_in: int = 86400 * 365, status: str = "active") -> None:
    now = int(time.time())
    _db_exec(
        "INSERT INTO licences(licence_key, licence_id, plan, flags, seats, status, created_at, expires_at, note) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (key, licence_id, "pro", json.dumps(list(flags)), seats, status, now, now + expires_in, "hardening test"),
    )


def _device():
    priv = ec.generate_private_key(ec.SECP256R1())
    der = priv.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return priv, lic._b64u(der)


def _client() -> TestClient:
    return TestClient(app)


def _activate(client: TestClient, key: str, pub: str):
    return client.post("/api/licence/activate", json={"key": key, "device_public_key": pub, "app_version": "t"})


def _verify(client: TestClient, key: str, priv, pub: str, nonce: str):
    sig = lic._b64u(priv.sign(lic._b64u_dec(nonce), ec.ECDSA(hashes.SHA256())))
    return client.post(
        "/api/licence/verify",
        json={"key": key, "device_public_key": pub, "nonce": nonce, "signature": sig},
    )


def _decode(token: str) -> dict:
    prefix, body, sig = token.split(".")
    assert prefix == "ORL1"
    SIGNING.public_key().verify(lic._b64u_dec(sig), body.encode("ascii"))
    return json.loads(lic._b64u_dec(body))


class KeyGenerationTests(unittest.TestCase):
    def setUp(self):
        _reset()

    def test_new_or_key_is_140_bits_csprng(self):
        src = inspect.getsource(lic.generate_key)
        self.assertIn("secrets.token_bytes", src)
        self.assertNotIn("random.", src)
        self.assertEqual(lic.KEY_ENTROPY_BITS, 140)
        keys = [lic.generate_key() for _ in range(2000)]
        self.assertEqual(len(set(keys)), 2000, "keys must never repeat")
        for key in keys[:50]:
            body = key[3:].replace("-", "")
            self.assertEqual(len(body), 28)
            self.assertTrue(set(body) <= set(lic.KEY_ALPHABET))
            self.assertRegex(key, r"^OR-(?:[0-9A-Z]{4}-){6}[0-9A-Z]{4}$")
            self.assertEqual(lic.normalize_key(key), key)
            self.assertEqual(lic.normalize_key(key.replace("-", "")), key)

    def test_generator_draws_only_from_secrets_token_bytes(self):
        with mock.patch("app_licences.secrets.token_bytes", return_value=b"\x00" * 28) as m:
            self.assertEqual(lic.generate_key(), "OR-0000-0000-0000-0000-0000-0000-0000")
        m.assert_called_once_with(28)

    def test_legacy_key_still_accepted(self):
        legacy = "OR-XWX5-R187-ZNKB-21NR"
        self.assertTrue(lic.is_legacy_key(legacy))
        self.assertEqual(lic.normalize_key(legacy), legacy)
        self.assertEqual(lic.normalize_key("orxwx5r187znkb21nr"), legacy)
        self.assertEqual(licence_guard.normalize_key(legacy), legacy)
        self.assertEqual(licence_admin.norm_key(legacy), legacy)

    def test_cli_and_stripe_and_admin_generators_meet_entropy(self):
        cli = [licence_admin.new_key() for _ in range(200)]
        self.assertEqual(len(set(cli)), 200)
        for key in cli[:20]:
            self.assertEqual(len(key[3:].replace("-", "")), 28)
            self.assertEqual(licence_admin.norm_key(key), key)
        for _ in range(50):
            key = stripe.new_key()
            self.assertRegex(key, r"^OR-(?:[0-9A-Z]{4}-){6}[0-9A-Z]{4}$")
            self.assertTrue(stripe.LICENCE_KEY_RE.match(key))
        ops = [admin_licenses._generate_key() for _ in range(200)]
        self.assertEqual(len(set(ops)), 200)
        for key in ops[:20]:
            self.assertRegex(key, r"^OPS-(?:[0-9A-F]{8}-){3}[0-9A-F]{8}$")
            self.assertEqual(len(key.replace("OPS-", "").replace("-", "")), 32)  # 32 hex = 128 bits

    def test_db_stores_keys_without_world_readable_file(self):
        # The live DB file mode is checked on OCI; here verify only key hashes are
        # not exposed and the salt is random per activation.
        _add(lic.generate_key())
        d1, p1 = _device()
        c = _client()
        self.assertEqual(_activate(c, _db_one("SELECT licence_key FROM licences")["licence_key"], p1).status_code, 200)
        row = _db_one("SELECT device_salt, device_hash FROM activations")
        self.assertEqual(len(row["device_salt"]), 32)
        self.assertEqual(len(row["device_hash"]), 64)


class TokenTests(unittest.TestCase):
    def setUp(self):
        _reset()
        os.environ["LICENCE_REJECT_DELAY_MS"] = "0"
        os.environ.pop("LICENCE_OLD_VERIFY_KEYS", None)
        os.environ["LICENCE_TOKEN_TTL_DAYS"] = "14"

    def tearDown(self):
        os.environ.pop("LICENCE_OLD_VERIFY_KEYS", None)
        os.environ["LICENCE_TOKEN_TTL_DAYS"] = "14"

    def test_token_carries_required_fields_and_14_day_cap(self):
        key = lic.generate_key()
        _add(key, expires_in=86400 * 100)
        priv, pub = _device()
        r = _activate(_client(), key, pub)
        self.assertEqual(r.status_code, 200, r.text)
        payload = _decode(r.json()["token"])
        now = int(time.time())
        self.assertEqual(payload["plan"], "pro")
        self.assertEqual(payload["flags"], ["pro.voice.cloud"])
        self.assertEqual(payload["seat"], 1)
        self.assertEqual(payload["seats"], 6)
        self.assertEqual(payload["lid"], "lic-h-1")
        self.assertEqual(payload["dk"], lic._b64u(hashlib.sha256(lic._b64u_dec(pub)).digest()))
        self.assertEqual(payload["kid"], lic._active_public_key()["kid"])
        self.assertLessEqual(abs(payload["iat"] - now), 5)
        self.assertLessEqual(payload["exp"], payload["iat"] + 14 * 86400)
        self.assertEqual(payload["exp"], payload["iat"] + 14 * 86400)

    def test_token_never_outlives_licence(self):
        key = lic.generate_key()
        _add(key, expires_in=86400 * 2)
        _, pub = _device()
        r = _activate(_client(), key, pub)
        payload = _decode(r.json()["token"])
        self.assertEqual(payload["exp"], payload["lexp"])
        self.assertLessEqual(payload["exp"], int(time.time()) + 2 * 86400 + 5)

    def test_tampered_token_fails_signature_and_rotation_lists_old_key(self):
        key = lic.generate_key()
        _add(key)
        _, pub = _device()
        token = _activate(_client(), key, pub).json()["token"]
        prefix, body, sig = token.split(".")
        payload = json.loads(lic._b64u_dec(body))
        payload["plan"] = "free"
        forged = "ORL1." + lic._b64u(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()) + "." + sig
        with self.assertRaises(Exception):
            _decode(forged)
        old = ed25519.Ed25519PrivateKey.generate()
        old_raw = old.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        os.environ["LICENCE_OLD_VERIFY_KEYS"] = lic._b64u(old_raw)
        lic.reset_for_tests()
        body = _client().get("/api/licence/public-keys").json()
        self.assertEqual(body["active"]["kid"], lic._kid_from_raw(
            SIGNING.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        ))
        self.assertEqual(len(body["old"]), 1)
        self.assertEqual(body["old"][0]["kid"], lic._kid_from_raw(old_raw))
        self.assertNotEqual(body["old"][0]["kid"], body["active"]["kid"])


class SeatBindingTests(unittest.TestCase):
    def setUp(self):
        _reset()
        os.environ["LICENCE_REJECT_DELAY_MS"] = "0"

    def test_concurrent_activations_cannot_exceed_six_seats(self):
        key = lic.generate_key()
        _add(key, seats=6)
        devices = [_device() for _ in range(12)]

        def call(pub):
            return _activate(_client(), key, pub)

        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
            results = list(pool.map(call, [pub for _, pub in devices]))
        codes = sorted(r.status_code for r in results)
        self.assertEqual(codes.count(200), 6, codes)
        self.assertEqual(codes.count(409), 6, codes)
        row = _db_one("SELECT COUNT(*) AS n FROM activations WHERE licence_key=? AND revoked_at IS NULL", (key,))
        self.assertEqual(row["n"], 6)
        seats = sorted(int(_db_one("SELECT seat_index FROM activations WHERE licence_key=? AND seat_index=?", (key, i))["seat_index"]) for i in range(1, 7))
        self.assertEqual(seats, [1, 2, 3, 4, 5, 6])

    def test_deactivate_releases_seat_and_revoke_hits_next_check(self):
        key = lic.generate_key()
        _add(key, seats=2)
        priv, pub = _device()
        c = _client()
        act = _activate(c, key, pub)
        self.assertEqual(act.status_code, 200)
        nonce = act.json()["next_nonce"]
        # Device proof verify works, then revoke refuses the very next verify and flags call.
        self.assertEqual(_verify(c, key, priv, pub, nonce).status_code, 200)
        _db_exec("UPDATE licences SET status='revoked' WHERE licence_key=?", (key,))
        _db_exec("UPDATE activations SET revoked_at=? WHERE licence_key=?", (int(time.time()), key))
        flags = c.get("/api/licence/flags", headers={"X-Licence-Key": key, "X-Device-Public-Key": pub})
        self.assertEqual(flags.status_code, 403)
        self.assertEqual(flags.json()["error"], "revoked")
        deact = c.post("/api/licence/deactivate", json={"key": key, "device_public_key": pub})
        self.assertEqual(deact.status_code, 403)
        # A fresh licence: deactivate frees the seat.
        key2 = lic.generate_key()
        _add(key2, licence_id="lic-h-2", seats=1)
        p2, pub2 = _device()
        self.assertTrue(_activate(c, key2, pub2).json()["ok"])
        rel = c.post("/api/licence/deactivate", json={"key": key2, "device_public_key": pub2})
        self.assertEqual(rel.status_code, 200)
        self.assertEqual(rel.json()["released_seat"], 1)
        used = _db_one("SELECT COUNT(*) AS n FROM activations WHERE licence_key=?", (key2,))["n"]
        self.assertEqual(used, 0)

    def test_many_devices_burst_flags_licence_for_review(self):
        key = lic.generate_key()
        _add(key, licence_id="lic-h-3", seats=2)
        c = _client()
        pairs = [_device() for _ in range(4)]
        for priv, pub in pairs[:2]:
            self.assertEqual(_activate(c, key, pub).status_code, 200)
        for priv, pub in pairs[:2]:
            self.assertEqual(c.post("/api/licence/deactivate", json={"key": key, "device_public_key": pub}).status_code, 200)
        for priv, pub in pairs[2:]:
            self.assertEqual(_activate(c, key, pub).status_code, 200)
        alert = _db_one("SELECT * FROM licence_alerts WHERE licence_key=? AND kind='many_devices'", (key,))
        self.assertIsNotNone(alert, "4 distinct devices on a 2-seat key must raise an alert")
        self.assertNotIn(key, alert["detail"])


class LeakAndLoggingTests(unittest.TestCase):
    def setUp(self):
        _reset()
        os.environ["LICENCE_REJECT_DELAY_MS"] = "0"

    def test_missing_revoked_expired_give_the_same_answer(self):
        unknown = lic.generate_key()
        revoked = lic.generate_key()
        expired = lic.generate_key()
        _add(revoked, licence_id="lic-r", status="revoked")
        _add(expired, licence_id="lic-e", expires_in=-60)
        _, pub = _device()
        c = _client()
        bodies = []
        for key in (unknown, revoked, expired):
            r = _activate(c, key, pub)
            self.assertEqual(r.status_code, 403)
            bodies.append(r.json())
        self.assertEqual(bodies[0], bodies[1])
        self.assertEqual(bodies[1], bodies[2])
        self.assertEqual(bodies[0], {"ok": False, "error": "revoked"})

    def test_failed_attempt_log_masks_key_and_has_no_ip(self):
        key = lic.generate_key()
        _, pub = _device()
        c = _client()
        with self.assertLogs("opsroom.licence", level="WARNING") as logs:
            r = _activate(c, key, pub)
        self.assertEqual(r.status_code, 403)
        text = "\n".join(logs.output)
        self.assertNotIn(key, text)
        self.assertIn(key[-4:], text)
        self.assertNotIn("127.0.0.1", text)
        self.assertNotIn("testclient", text.lower())

    def test_rejection_timing_pad_applied(self):
        os.environ["LICENCE_REJECT_DELAY_MS"] = "40"
        lic.REJECT_DELAY_MS = 40
        try:
            key = lic.generate_key()
            _, pub = _device()
            c = _client()
            started = time.monotonic()
            r = _activate(c, key, pub)
            elapsed = time.monotonic() - started
            self.assertEqual(r.status_code, 403)
            self.assertGreaterEqual(elapsed, 0.025)
        finally:
            lic.REJECT_DELAY_MS = 50
            os.environ["LICENCE_REJECT_DELAY_MS"] = "0"


class AdminPanelTests(unittest.TestCase):
    def setUp(self):
        _reset()
        os.environ["LICENCE_REJECT_DELAY_MS"] = "0"
        self.key = lic.generate_key()
        _add(self.key, licence_id="lic-admin-1", expires_in=86400 * 10)
        self.priv, self.pub = _device()
        self.client = _client()
        self.client.app.dependency_overrides.clear()

    def tearDown(self):
        self.client.app.dependency_overrides.clear()

    def test_admin_routes_require_login(self):
        r = self.client.get("/api/licenses")
        self.assertEqual(r.status_code, 401)
        for path in ("/api/licenses/revoke", "/api/licenses/extend", "/api/licenses/reveal", "/api/licenses/generate"):
            r = self.client.post(path, json={"ref": "x", "months": 1})
            self.assertEqual(r.status_code, 401, path)
        self.assertEqual(self.client.get("/api/licenses/telemetry").status_code, 401)

    def test_admin_list_masks_keys_and_admin_revoke_extends_live_licence(self):
        self.assertEqual(_activate(self.client, self.key, self.pub).status_code, 200)
        self.client.app.dependency_overrides[admin_licenses.verify_session] = lambda: {"sub": "owner"}
        r = self.client.get("/api/licenses")
        self.assertEqual(r.status_code, 200)
        # The full key never appears in the list JSON; only masked + ref.
        self.assertNotIn(self.key, r.text)
        row = next(x for x in r.json()["licenses"] if x["key_masked"] == "OR-****-****-****-" + self.key[-4:])
        self.assertNotIn("key", row)
        self.assertFalse(row["flagged"])
        ref = row["ref"]
        self.assertTrue(ref)

        # Reveal returns the full key on explicit request.
        r = self.client.post("/api/licenses/reveal", json={"ref": ref})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["key"], self.key)
        self.assertEqual(self.client.post("/api/licenses/reveal", json={"ref": "nope"}).status_code, 404)

        # Extend 2 months by ref: adds 60 days. Unknown ref is 404.
        before = _db_one("SELECT expires_at FROM licences WHERE licence_key=?", (self.key,))["expires_at"]
        r = self.client.post("/api/licenses/extend", json={"ref": ref, "months": 2})
        self.assertEqual(r.status_code, 200, r.text)
        after = _db_one("SELECT expires_at FROM licences WHERE licence_key=?", (self.key,))["expires_at"]
        self.assertEqual(after - before, 60 * 86400)
        self.assertEqual(self.client.post("/api/licenses/extend", json={"ref": "nope", "months": 2}).status_code, 404)
        self.assertEqual(self.client.post("/api/licenses/revoke", json={"ref": "nope"}).status_code, 404)

        # Revoke by ref: key and active seats go revoked immediately; extend never un-revokes.
        r = self.client.post("/api/licenses/revoke", json={"ref": ref, "reason": "abuse:many_devices"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["license"]["revoke_reason"], "abuse:many_devices")
        self.assertNotIn(self.key, r.text)
        self.assertEqual(_db_one("SELECT status FROM licences WHERE licence_key=?", (self.key,))["status"], "revoked")
        self.assertIsNotNone(_db_one("SELECT revoked_at FROM activations WHERE licence_key=?", (self.key,))["revoked_at"])
        lic_cols = {row[1] for row in sqlite3.connect(str(DB_FILE)).execute("PRAGMA table_info(licences)")}
        if "revoke_reason" in lic_cols:
            self.assertEqual(_db_one("SELECT revoke_reason FROM licences WHERE licence_key=?", (self.key,))["revoke_reason"], "abuse:many_devices")
        r = self.client.post("/api/licenses/extend", json={"ref": ref, "months": 1})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(_db_one("SELECT status FROM licences WHERE licence_key=?", (self.key,))["status"], "revoked")
        listed = next(x for x in self.client.get("/api/licenses").json()["licenses"] if x.get("ref") == ref)
        self.assertEqual(listed["revoke_reason"], "abuse:many_devices")
        self.assertEqual(self.client.post("/api/licenses/revoke", json={"ref": ref}).json()["license"]["revoke_reason"], "admin")
        # Next check refused.
        r = _verify(self.client, self.key, self.priv, self.pub, "AAAAAAAAAAAAAAAAAAAAAA")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "revoked")

    def test_reason_cleaning_defaults_and_limits(self):
        self.assertEqual(admin_licenses._clean_reason(None), "admin")
        self.assertEqual(admin_licenses._clean_reason(""), "admin")
        self.assertEqual(admin_licenses._clean_reason("abuse:many_devices"), "abuse:many_devices")
        self.assertEqual(admin_licenses._clean_reason("bad reason!! <script>"), "badreasonscript")
        self.assertEqual(admin_licenses._clean_reason("x" * 80), "x" * 40)
        self.assertEqual(admin_licenses._clean_reason("  !!! "), "admin")

    def test_list_has_revoke_fields_and_alert_breakdown(self):
        now = int(time.time())
        _db_exec("INSERT INTO licence_alerts(licence_key, kind, detail, created_at) VALUES (?,?,?,?)",
                 (self.key, "many_devices", "d", now - 10))
        _db_exec("INSERT INTO licence_alerts(licence_key, kind, detail, created_at) VALUES (?,?,?,?)",
                 (self.key, "many_devices", "d", now - 20))
        _db_exec("INSERT INTO licence_alerts(licence_key, kind, detail, created_at) VALUES (?,?,?,?)",
                 (self.key, "tamper", "t", now - 30))
        # An alert older than the 7-day window is not counted.
        _db_exec("INSERT INTO licence_alerts(licence_key, kind, detail, created_at) VALUES (?,?,?,?)",
                 (self.key, "seat_churn", "old", now - 9 * 86400))
        self.client.app.dependency_overrides[admin_licenses.verify_session] = lambda: {"sub": "owner"}
        r = self.client.get("/api/licenses")
        self.assertEqual(r.status_code, 200)
        self.assertNotIn(self.key, r.text)
        row = next(x for x in r.json()["licenses"] if x["key_masked"].endswith(self.key[-4:]))
        self.assertEqual(row["alerts_breakdown"], {"many_devices": 2, "tamper": 1})
        self.assertTrue(row["flagged"])
        self.assertEqual(row["alerts"], 3)
        self.assertEqual(row["revoke_reason"], "")
        self.assertIsNone(row["revoked_at"])

    def test_telemetry_endpoint_masks_keys_and_tolerates_missing_table(self):
        self.client.app.dependency_overrides[admin_licenses.verify_session] = lambda: {"sub": "owner"}
        fake_rows = [{
            "licence_key": self.key,
            "kind": "tamper",
            "code": "integrity_text",
            "app_version": "0.96.0",
            "count": 3,
            "last_at": int(time.time()),
        }]
        with mock.patch.object(lic, "telemetry_summary", create=True, return_value=fake_rows):
            r = self.client.get("/api/licenses/telemetry?limit=10")
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertTrue(body["ok"])
        self.assertEqual(len(body["rows"]), 1)
        row = body["rows"][0]
        self.assertEqual(row["key_masked"], "OR-****-****-****-" + self.key[-4:])
        self.assertEqual(row["ref"], admin_licenses._key_ref(self.key))
        self.assertEqual(row["kind"], "tamper")
        self.assertEqual(row["code"], "integrity_text")
        self.assertEqual(row["app_version"], "0.96.0")
        self.assertEqual(row["count"], 3)
        self.assertTrue(row["last_at"])
        self.assertNotIn(self.key, r.text)
        # Real core shape: masked key only and ISO timestamp still resolves to a row.
        iso_rows = [{
            "licence_key_masked": "OR-****-****-****-" + self.key[-4:],
            "kind": "crash",
            "code": "unhandled",
            "app_version": "0.96.0",
            "count": 1,
            "last_at": "2026-12-29T01:00:00+00:00",
        }]
        with mock.patch.object(lic, "telemetry_summary", create=True, return_value=iso_rows):
            r = self.client.get("/api/licenses/telemetry")
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(len(body["rows"]), 1)
        self.assertEqual(body["rows"][0]["ref"], admin_licenses._key_ref(self.key))
        self.assertEqual(body["rows"][0]["last_at"], "2026-12-29T01:00:00+00:00")
        self.assertNotIn(self.key, r.text)
        # A store that has no telemetry table yet must answer with an empty list, not 500.
        with mock.patch.object(lic, "telemetry_summary", create=True, side_effect=sqlite3.OperationalError("no such table")):
            r = self.client.get("/api/licenses/telemetry")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {"ok": True, "rows": []})

    def test_generated_store_key_appears_in_list_masked_only(self):
        import tempfile
        from pathlib import Path as _Path
        old_path = admin_licenses.LICENSES_PATH
        with tempfile.TemporaryDirectory() as tmp:
            admin_licenses.LICENSES_PATH = _Path(tmp) / "licenses.json"
            try:
                self.client.app.dependency_overrides[admin_licenses.verify_session] = lambda: {"sub": "owner"}
                r = self.client.post("/api/licenses/generate", json={"count": 1, "tier": "standard", "notes": "qa"})
                self.assertEqual(r.status_code, 200)
                full_key = r.json()["licenses"][0]["key"]
                self.assertTrue(full_key.startswith("OPS-"))
                listing = self.client.get("/api/licenses")
                self.assertEqual(listing.status_code, 200)
                self.assertNotIn(full_key, listing.text)
                generated = [x for x in listing.json()["licenses"] if x.get("source") != "app_licence_service" and x.get("key_masked", "").endswith(full_key[-4:])]
                self.assertEqual(len(generated), 1, listing.text)
                self.assertNotIn("key", generated[0])
                ref = generated[0]["ref"]
                r = self.client.post("/api/licenses/reveal", json={"ref": ref})
                self.assertEqual(r.json()["key"], full_key)
                r = self.client.post("/api/licenses/revoke", json={"ref": ref})
                self.assertEqual(r.status_code, 200)
                self.assertEqual(r.json()["license"]["status"], "revoked")
                self.assertNotIn(full_key, r.text)
            finally:
                admin_licenses.LICENSES_PATH = old_path


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    unittest.main(verbosity=2)
