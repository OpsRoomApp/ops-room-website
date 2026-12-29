"""Round 3 tests: limiter-rejected attempts count into the verify storm, and
the First Officer relay reads X-Opsroom-Grant (LICENCE_GRANT_MODE).

Run: cd opsroom-website/admin-api && python -m pytest tests/test_storm_and_fo_grant.py -q
"""

from __future__ import annotations

import base64
import json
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

TMP = Path(tempfile.mkdtemp(prefix="opsroom-r3-tests-"))
SIGNING = ed25519.Ed25519PrivateKey.generate()
TMP.joinpath("signing.key").write_bytes(
    SIGNING.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
)
DB_FILE = TMP / "licences.sqlite3"
NO_ENV_FILE = str(TMP / "no-mounted.env")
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
for _name in (
    "LICENCE_ABUSE_AUTO_REVOKE",
    "LICENCE_ABUSE_IP_LIMIT_10MIN",
    "LICENCE_ABUSE_DEVICES_24H",
    "LICENCE_ABUSE_CHURN_LIMIT_10MIN",
    "LICENCE_ABUSE_VFAIL_LIMIT_5MIN",
    "LICENCE_GRANT_TTL_SECONDS",
    "LICENCE_GRANT_MODE",
    "FO_LLM_MOCK",
    "FO_LLM_USAGE_DB",
    "BILLING_USAGE_DB",
    "FO_HEALTH_CACHE_SECONDS",
):
    os.environ.pop(_name, None)

ADMIN_API = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ADMIN_API))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import app_licences as lic  # noqa: E402
import fo_relay as fr  # noqa: E402

lic.SIGNING_KEY_PATH = TMP / "signing.key"

lic_app = FastAPI()
lic_app.include_router(lic.router)
lic_client = TestClient(lic_app)

fo_app = FastAPI()
fo_app.include_router(fr.router)
fo_client = TestClient(fo_app)


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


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


def _db_all(sql: str, params: tuple = ()):
    conn = sqlite3.connect(str(DB_FILE), timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def _reset() -> None:
    lic.reset_for_tests()
    for table in ("activations", "licences", "licence_alerts", "licence_challenges", "licence_telemetry"):
        try:
            _db_exec(f"DELETE FROM {table}")
        except sqlite3.Error:
            pass
    for name in (
        "LICENCE_ABUSE_AUTO_REVOKE",
        "LICENCE_ABUSE_VFAIL_LIMIT_5MIN",
        "LICENCE_RATE_LIMIT_IP_PER_MIN",
        "LICENCE_RATE_LIMIT_KEY_PER_MIN",
        "LICENCE_FAIL_LIMIT_10MIN",
    ):
        os.environ.pop(name, None)
    os.environ["LICENCE_RATE_LIMIT_IP_PER_MIN"] = "100000"
    os.environ["LICENCE_RATE_LIMIT_KEY_PER_MIN"] = "100000"
    os.environ["LICENCE_FAIL_LIMIT_10MIN"] = "100000"
    lic._reset_limiters()


def _add(key: str, licence_id: str = "lic-r3-1", seats: int = 6, flags=("pro.first_officer", "pro.voice.cloud"),
         expires_in: int = 86400 * 30, status: str = "active") -> None:
    now = int(time.time())
    _db_exec(
        "INSERT INTO licences(licence_key, licence_id, plan, flags, seats, status, created_at, expires_at, note) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (key, licence_id, "pro", json.dumps(list(flags)), seats, status, now, now + expires_in, "r3 test"),
    )


def _device():
    priv = ec.generate_private_key(ec.SECP256R1())
    der = priv.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return priv, _b64u(der)


def _activate(key: str, pub: str):
    return lic_client.post("/api/licence/activate", json={"key": key, "device_public_key": pub, "app_version": "0.96.0"})


def _bad_verify(key: str, pub: str, ip: str = "203.0.113.7"):
    return lic_client.post(
        "/api/licence/verify",
        json={"key": key, "device_public_key": pub, "nonce": "wrong", "signature": "bad"},
        headers={"X-Real-IP": ip, "User-Agent": "opsroom-r3-test"},
    )


class VerifyStormFromLimiterTests(unittest.TestCase):
    def setUp(self):
        _reset()
        self.key = lic.generate_key()
        _add(self.key, "lic-r3-storm")
        self.priv, self.pub = _device()
        self.assertEqual(_activate(self.key, self.pub).status_code, 200)
        # Key rate limit of 3 per minute: the activation used 1, so only 2 bad
        # verify calls are let through before the limiter returns 429.
        os.environ["LICENCE_RATE_LIMIT_KEY_PER_MIN"] = "3"
        os.environ["LICENCE_RATE_LIMIT_IP_PER_MIN"] = "100000"
        os.environ["LICENCE_FAIL_LIMIT_10MIN"] = "100000"
        os.environ["LICENCE_ABUSE_VFAIL_LIMIT_5MIN"] = "40"
        lic._reset_limiters()
        with lic._VFAIL_LOCK:
            lic._VFAIL.pop(self.key, None)

    def test_one_ip_limiter_rejections_trip_storm_at_40(self):
        statuses = []
        for _ in range(40):
            statuses.append(_bad_verify(self.key, self.pub).status_code)
        self.assertIn(429, statuses)
        self.assertTrue(any(s in (401, 409) for s in statuses), statuses)
        row = _db_one("SELECT status, revoke_reason FROM licences WHERE licence_key=?", (self.key,))
        self.assertEqual(row["status"], "revoked")
        self.assertEqual(row["revoke_reason"], "abuse:verify_storm")
        kinds = [r["kind"] for r in _db_all("SELECT kind FROM licence_alerts WHERE licence_key=?", (self.key,))]
        self.assertIn("verify_storm", kinds)
        self.assertIn("auto_revoked", kinds)
        self.assertEqual(_db_one("SELECT COUNT(*) AS n FROM activations WHERE licence_key=? AND revoked_at IS NULL", (self.key,))["n"], 0)
        # After the per-minute window clears, the next call is refused as revoked.
        lic._reset_limiters()
        r = _bad_verify(self.key, self.pub)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "revoked")

    def test_ten_limiter_rejections_stay_active(self):
        for _ in range(10):
            r = _bad_verify(self.key, self.pub)
            self.assertIn(r.status_code, (401, 409, 429))
        row = _db_one("SELECT status FROM licences WHERE licence_key=?", (self.key,))
        self.assertEqual(row["status"], "active")
        self.assertEqual(_db_all("SELECT * FROM licence_alerts WHERE licence_key=?", (self.key,)), [])

    def test_garbage_key_never_counts_and_creates_no_alert(self):
        for _ in range(45):
            r = lic_client.post(
                "/api/licence/verify",
                json={"key": "not-a-real-key", "device_public_key": self.pub, "nonce": "x", "signature": "y"},
                headers={"X-Real-IP": "203.0.113.9"},
            )
            self.assertIn(r.status_code, (400, 429))
        # Only the real key's entry (if any) exists; the garbage key is not tracked.
        with lic._VFAIL_LOCK:
            tracked = [k for k in lic._VFAIL.keys() if "not-a-real-key" in k.upper()]
        self.assertEqual(tracked, [])
        alerts = _db_all("SELECT * FROM licence_alerts")
        self.assertEqual(alerts, [])
        self.assertEqual(_db_one("SELECT status FROM licences WHERE licence_key=?", (self.key,))["status"], "active")

    def test_kill_switch_still_flags_without_revoking(self):
        os.environ["LICENCE_ABUSE_AUTO_REVOKE"] = "0"
        os.environ["LICENCE_ABUSE_VFAIL_LIMIT_5MIN"] = "5"
        os.environ["LICENCE_RATE_LIMIT_KEY_PER_MIN"] = "3"
        lic._reset_limiters()
        with lic._VFAIL_LOCK:
            lic._VFAIL.pop(self.key, None)
        for _ in range(8):
            _bad_verify(self.key, self.pub)
        row = _db_one("SELECT status FROM licences WHERE licence_key=?", (self.key,))
        self.assertEqual(row["status"], "active")
        kinds = [r["kind"] for r in _db_all("SELECT kind FROM licence_alerts WHERE licence_key=?", (self.key,))]
        self.assertIn("verify_storm", kinds)
        self.assertNotIn("auto_revoked", kinds)


def _fo_b64u_dec(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _fo_token(key: ed25519.Ed25519PrivateKey, *, lid: str, seat: int = 1, flags=("pro.first_officer",),
              exp_offset: int = 3600) -> tuple[str, str]:
    pub = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    payload = {
        "exp": int(time.time()) + exp_offset,
        "flags": list(flags),
        "iat": int(time.time()) - 10,
        "lid": lid,
        "plan": "pro",
        "seat": seat,
        "seats": 2,
        "v": 1,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    part = _b64u(canonical)
    sig = _b64u(key.sign(part.encode("ascii")))
    return "ORL1." + part + "." + sig, _b64u(pub)


class FoGrantTests(unittest.TestCase):
    LIC_ID = "lic-r3-fo-grant"
    KEY = "OR-R3FO-0000-0000-0001"

    def setUp(self):
        _reset()
        self._saved = {name: os.environ.get(name) for name in (
            "FO_RELAY_REQUIRE_AUTH", "FO_LLM_API_KEY", "FO_RELAY_PUBLIC_KEYS", "FO_LLM_BASE_URL",
            "FO_RELAY_ENV_FILE", "SERVER_ENV_FILE", "LICENCE_GRANT_MODE", "BILLING_USAGE_DB", "FO_LLM_MOCK",
        )}
        os.environ["FO_RELAY_REQUIRE_AUTH"] = "1"
        os.environ["FO_LLM_API_KEY"] = "sk-fo-grant-test"
        os.environ["FO_LLM_BASE_URL"] = "http://127.0.0.1:9"
        os.environ["FO_RELAY_ENV_FILE"] = NO_ENV_FILE
        os.environ["SERVER_ENV_FILE"] = NO_ENV_FILE
        os.environ["BILLING_USAGE_DB"] = str(TMP / "fo-usage.sqlite3")
        os.environ.pop("FO_LLM_MOCK", None)
        os.environ.pop("LICENCE_GRANT_MODE", None)
        _add(self.KEY, self.LIC_ID, seats=2)
        now = int(time.time())
        _db_exec(
            "INSERT INTO activations(licence_key, seat_index, device_salt, device_hash, activated_at, last_check_at, revoked_at) "
            "VALUES (?,?,?,?,?,?,NULL)",
            (self.KEY, 1, "00" * 16, "ab" * 32, now - 50, now - 50),
        )
        self.token_key = ed25519.Ed25519PrivateKey.generate()
        self.token, self.token_pub = _fo_token(self.token_key, lid=self.LIC_ID)
        os.environ["FO_RELAY_PUBLIC_KEYS"] = self.token_pub
        self.dev_priv, self.dev_pub = _device()
        self.row = {
            "licence_key": self.KEY,
            "licence_id": self.LIC_ID,
            "plan": "pro",
            "flags": json.dumps(["pro.first_officer", "pro.voice.cloud"]),
            "expires_at": now + 86400 * 30,
        }
        fr.reset_for_tests()

    def tearDown(self):
        for name, value in self._saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        fr.reset_for_tests()

    def _grant(self, row=None, *, seat: int = 1, pub: str | None = None, ttl: int = 300, now: int | None = None) -> str:
        return lic.issue_grant(row or self.row, seat, pub or self.dev_pub, ttl=ttl, now=now)

    def _chat(self, headers: dict):
        def fake_provider(messages, **kwargs):
            yield "Copy that."

        with mock.patch.object(fr, "_provider_stream", side_effect=fake_provider):
            return fo_client.post("/api/fo/chat", json={"text": "hello"}, headers=headers)

    def _headers(self, grant: str | None = None, totp: str | None = None, **extra: str) -> dict:
        h = {"X-Opsroom-Licence": totp or self.token}
        if grant is not None:
            h["X-Opsroom-Grant"] = grant
        h.update(extra)
        return h

    def test_valid_grant_accepted(self):
        grant = self._grant()
        r = self._chat(self._headers(grant))
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual("Copy that.", r.json()["reply"])

    def test_optional_mode_without_grant_still_works(self):
        r = self._chat(self._headers())
        self.assertEqual(r.status_code, 200, r.text)

    def test_required_mode_without_grant_is_refused(self):
        os.environ["LICENCE_GRANT_MODE"] = "required"
        r = self._chat(self._headers())
        self.assertEqual(r.status_code, 403, r.text)
        self.assertEqual("grant_required", r.json()["error"])
        # With a valid grant the same request passes.
        ok = self._chat(self._headers(self._grant()))
        self.assertEqual(ok.status_code, 200, ok.text)

    def test_tampered_grant_is_refused(self):
        grant = self._grant()
        parts = grant.split(".")
        payload = json.loads(_fo_b64u_dec(parts[1]).decode("utf-8"))
        payload["seat"] = 1
        payload["flags"] = ["pro.first_officer", "pro.voice.cloud", "pro.evil"]
        parts[1] = _b64u(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
        r = self._chat(self._headers(".".join(parts)))
        self.assertEqual(r.status_code, 403, r.text)
        self.assertEqual("bad_grant", r.json()["error"])
        r2 = self._chat(self._headers("ORP1.not.a-grant"))
        self.assertEqual(r2.status_code, 403)
        self.assertEqual("bad_grant", r2.json()["error"])

    def test_expired_grant_is_refused(self):
        expired = self._grant(ttl=60, now=int(time.time()) - 1000)
        r = self._chat(self._headers(expired))
        self.assertEqual(r.status_code, 403, r.text)
        self.assertEqual("grant_expired", r.json()["error"])

    def test_revoked_key_or_deactivated_seat_is_refused(self):
        grant = self._grant()
        _db_exec("UPDATE activations SET revoked_at=? WHERE licence_key=? AND seat_index=1", (int(time.time()), self.KEY))
        r = self._chat(self._headers(grant))
        self.assertEqual(r.status_code, 403, r.text)
        self.assertEqual("revoked", r.json()["error"])
        _db_exec("UPDATE activations SET revoked_at=NULL WHERE licence_key=? AND seat_index=1", (self.KEY,))
        _db_exec("UPDATE licences SET status='revoked' WHERE licence_key=?", (self.KEY,))
        r2 = self._chat(self._headers(grant))
        self.assertEqual(r2.status_code, 403, r2.text)
        self.assertEqual("revoked", r2.json()["error"])

    def test_grant_with_wrong_flag_or_other_licence_is_refused(self):
        other_flags = dict(self.row)
        other_flags["flags"] = json.dumps(["pro.voice.cloud"])
        r = self._chat(self._headers(self._grant(other_flags)))
        self.assertEqual(r.status_code, 403, r.text)
        self.assertEqual("flag_off", r.json()["error"])
        other_row = dict(self.row)
        other_row["licence_id"] = "lic-r3-other"
        r2 = self._chat(self._headers(self._grant(other_row)))
        self.assertEqual(r2.status_code, 403, r2.text)
        self.assertEqual("bad_grant", r2.json()["error"])

    def test_device_header_binding(self):
        grant = self._grant(pub=self.dev_pub)
        ok = self._chat(self._headers(grant, **{"X-Device-Public-Key": self.dev_pub}))
        self.assertEqual(ok.status_code, 200, ok.text)
        _, other_pub = _device()
        bad = self._chat(self._headers(grant, **{"X-Device-Public-Key": other_pub}))
        self.assertEqual(bad.status_code, 403, bad.text)
        self.assertEqual("bad_grant", bad.json()["error"])


if __name__ == "__main__":
    unittest.main()
