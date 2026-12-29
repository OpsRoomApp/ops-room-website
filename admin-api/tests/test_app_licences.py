"""Tests for the licence service (admin-api/app_licences.py) round 0.57.0.

Run: python tests/test_app_licences.py   (also works with pytest)
Temp DB + temp signing key; no network. Covers activate/verify/flags/
deactivate, nonce TTL + replay, rate + failure limiters, signing key rotation
and public-keys, entitlement_for / verify_device_proof helpers and revocation.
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

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519

TMP = Path(tempfile.mkdtemp(prefix="opsroom-licence-tests-"))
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
os.environ["LICENCE_RATE_LIMIT_IP_PER_MIN"] = "1000"
os.environ["LICENCE_RATE_LIMIT_KEY_PER_MIN"] = "1000"
os.environ["LICENCE_FAIL_LIMIT_10MIN"] = "1000"
os.environ["LICENCE_RATE_LIMIT_PUBLIC_PER_MIN"] = "1000"
os.environ["LICENCE_REJECT_DELAY_MS"] = "0"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import app_licences as lic  # noqa: E402

app = FastAPI()
app.include_router(lic.router)
client = TestClient(app)

KEY = "OR-AAAA-BBBB-CCCC-DDDD"
FLAG = "pro.voice.cloud"


def _db_exec(sql: str, params: tuple = ()) -> None:
    conn = sqlite3.connect(str(DB_FILE), timeout=10)
    try:
        conn.execute(sql, params)
        conn.commit()
    finally:
        conn.close()


def _db_one(sql: str, params: tuple = ()):
    conn = sqlite3.connect(str(DB_FILE), timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        return conn.execute(sql, params).fetchone()
    finally:
        conn.close()


def _reset_state() -> None:
    lic.reset_for_tests()
    _db_exec("DELETE FROM activations")
    _db_exec("DELETE FROM licences")
    _db_exec("DELETE FROM store_serials")


def _add_licence(
    key: str = KEY,
    licence_id: str = "lic-test-1",
    plan: str = "pro",
    flags: tuple = (FLAG,),
    seats: int = 2,
    status: str = "active",
    expires_in: int = 86400 * 30,
) -> None:
    now = int(time.time())
    _db_exec(
        "INSERT INTO licences(licence_key, licence_id, plan, flags, seats, status, created_at, expires_at) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (key, licence_id, plan, json.dumps(list(flags)), seats, status, now, now + expires_in),
    )


def _device():
    priv = ec.generate_private_key(ec.SECP256R1())
    der = priv.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return priv, lic._b64u(der)


def _sign(priv, data: bytes) -> str:
    return lic._b64u(priv.sign(data, ec.ECDSA(hashes.SHA256())))


def _activate(key: str, device_pub: str):
    return client.post(
        "/api/licence/activate",
        json={"key": key, "device_public_key": device_pub, "app_version": "test"},
    )


def _verify(key: str, priv, device_pub: str, nonce: str, sign_priv=None):
    raw = lic._b64u_dec(nonce)
    sig = _sign(sign_priv or priv, raw)
    return client.post(
        "/api/licence/verify",
        json={"key": key, "device_public_key": device_pub, "nonce": nonce, "signature": sig},
    )


def _decode_token(token: str) -> dict:
    prefix, body, sig = token.split(".")
    assert prefix == "ORL1"
    SIGNING.public_key().verify(lic._b64u_dec(sig), body.encode("ascii"))
    return json.loads(lic._b64u_dec(body))


def _proof(priv, key: str, device_pub: str, nonce: str, timestamp: int | None = None) -> tuple[str, str, str]:
    ts = int(time.time()) if timestamp is None else timestamp
    msg = lic._proof_message(lic.normalize_key(key), device_pub, str(ts), nonce)
    return str(ts), nonce, _sign(priv, msg)


class Base(unittest.TestCase):
    def setUp(self):
        _reset_state()
        _add_licence()

    def tearDown(self):
        os.environ.pop("LICENCE_OLD_VERIFY_KEYS", None)
        os.environ.pop("LICENCE_OLD_VERIFY_DAYS", None)
        os.environ["LICENCE_NONCE_TTL_MINUTES"] = "30"
        os.environ["LICENCE_RATE_LIMIT_IP_PER_MIN"] = "1000"
        os.environ["LICENCE_RATE_LIMIT_KEY_PER_MIN"] = "1000"
        os.environ["LICENCE_FAIL_LIMIT_10MIN"] = "1000"
        os.environ["LICENCE_RATE_LIMIT_PUBLIC_PER_MIN"] = "1000"
        lic.reset_for_tests()


class TestActivateVerifyFlow(Base):
    def test_activate_returns_signed_token_with_kid(self):
        priv, pub = _device()
        r = _activate(KEY, pub)
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["licence"]["seat"], 1)
        self.assertEqual(body["licence"]["plan"], "pro")
        payload = _decode_token(body["token"])
        self.assertEqual(payload["v"], 1)
        self.assertEqual(payload["lid"], "lic-test-1")
        self.assertEqual(payload["flags"], [FLAG])
        active = lic._active_public_key()
        self.assertEqual(payload["kid"], active["kid"])
        self.assertRegex(body["next_nonce"], lic.PROOF_NONCE_RE)
        self.assertEqual(body["grace_days"], 14)

    def test_verify_rotates_nonce_and_blocks_replay(self):
        priv, pub = _device()
        nonce = _activate(KEY, pub).json()["next_nonce"]
        r = _verify(KEY, priv, pub, nonce)
        self.assertEqual(r.status_code, 200, r.text)
        new_nonce = r.json()["next_nonce"]
        self.assertNotEqual(new_nonce, nonce)
        replay = _verify(KEY, priv, pub, nonce)
        self.assertEqual(replay.status_code, 409)
        self.assertEqual(replay.json()["error"], "bad_nonce")
        again = _verify(KEY, priv, pub, new_nonce)
        self.assertEqual(again.status_code, 200, again.text)

    def test_wrong_signature_does_not_rotate_nonce(self):
        priv, pub = _device()
        other, _other_pub = _device()
        nonce = _activate(KEY, pub).json()["next_nonce"]
        bad = _verify(KEY, priv, pub, nonce, sign_priv=other)
        self.assertEqual(bad.status_code, 401)
        self.assertEqual(bad.json()["error"], "bad_signature")
        good = _verify(KEY, priv, pub, nonce)
        self.assertEqual(good.status_code, 200, good.text)

    def test_expired_nonce_rejected(self):
        priv, pub = _device()
        nonce = _activate(KEY, pub).json()["next_nonce"]
        _db_exec(
            "UPDATE activations SET nonce_issued_at=? WHERE licence_key=?",
            (int(time.time()) - 3600, KEY),
        )
        stale = _verify(KEY, priv, pub, nonce)
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(stale.json()["error"], "bad_nonce")
        # The client recovers by activating again; the fresh nonce works.
        fresh = _activate(KEY, pub).json()["next_nonce"]
        ok = _verify(KEY, priv, pub, fresh)
        self.assertEqual(ok.status_code, 200, ok.text)

    def test_six_seats_activate_and_seventh_is_refused(self):
        _add_licence(key="OR-6666-6666-6666-6666", licence_id="lic-test-6", seats=6)
        devices = [_device() for _ in range(7)]
        results = [_activate("OR-6666-6666-6666-6666", pub) for _, pub in devices]
        for i in range(6):
            body = results[i].json()
            self.assertTrue(body["ok"], body)
            self.assertEqual(body["licence"]["seats"], 6)
            self.assertEqual(body["licence"]["seat"], i + 1)
        seventh = results[6]
        self.assertEqual(seventh.status_code, 409)
        self.assertEqual(seventh.json()["error"], "seats_exhausted")
        used = _db_one("SELECT COUNT(*) AS n FROM activations WHERE licence_key=? AND revoked_at IS NULL", ("OR-6666-6666-6666-6666",))
        self.assertEqual(used["n"], 6)

    def test_existing_two_seat_licence_keeps_its_own_limit(self):
        # Licences created before round 0.62.0 keep seats=2: seat 3 is still refused.
        _add_licence(key="OR-2222-2222-2222-2222", licence_id="lic-test-2", seats=2)
        p1, pub1 = _device()
        p2, pub2 = _device()
        p3, pub3 = _device()
        self.assertTrue(_activate("OR-2222-2222-2222-2222", pub1).json()["ok"])
        self.assertTrue(_activate("OR-2222-2222-2222-2222", pub2).json()["ok"])
        third = _activate("OR-2222-2222-2222-2222", pub3)
        self.assertEqual(third.status_code, 409)
        self.assertEqual(third.json()["error"], "seats_exhausted")

    def test_two_seats_and_deactivate_releases_seat(self):
        d1, p1 = _device()
        d2, p2 = _device()
        d3, p3 = _device()
        self.assertTrue(_activate(KEY, p1).json()["ok"])
        self.assertTrue(_activate(KEY, p2).json()["ok"])
        full = _activate(KEY, p3)
        self.assertEqual(full.status_code, 409)
        self.assertEqual(full.json()["error"], "seats_exhausted")
        rel = client.post("/api/licence/deactivate", json={"key": KEY, "device_public_key": p1})
        self.assertEqual(rel.status_code, 200, rel.text)
        self.assertEqual(rel.json()["released_seat"], 1)
        third = _activate(KEY, p3)
        self.assertEqual(third.status_code, 200, third.text)

    def test_flags_requires_active_seat(self):
        priv, pub = _device()
        no_seat = client.get("/api/licence/flags", headers={"X-Licence-Key": KEY, "X-Device-Public-Key": pub})
        self.assertEqual(no_seat.status_code, 403)
        self.assertEqual(no_seat.json()["error"], "revoked")
        self.assertTrue(_activate(KEY, pub).json()["ok"])
        ok = client.get("/api/licence/flags", headers={"X-Licence-Key": KEY, "X-Device-Public-Key": pub})
        self.assertEqual(ok.status_code, 200, ok.text)
        self.assertEqual(ok.json()["flags"], [FLAG])

    def test_revoked_and_expired_licences_refused(self):
        priv, pub = _device()
        self.assertTrue(_activate(KEY, pub).json()["ok"])
        self.assertTrue(lic.revoke_licence(KEY))
        self.assertFalse(lic.revoke_licence("OR-ZZZZ-ZZZZ-ZZZZ-ZZZZ"))
        for path, payload in (
            ("/activate", {"key": KEY, "device_public_key": pub, "app_version": "t"}),
        ):
            r = client.post("/api/licence" + path, json=payload)
            self.assertEqual(r.status_code, 403)
            self.assertEqual(r.json()["error"], "revoked")
        flags = client.get("/api/licence/flags", headers={"X-Licence-Key": KEY, "X-Device-Public-Key": pub})
        self.assertEqual(flags.status_code, 403)
        self.assertEqual(flags.json()["error"], "revoked")
        # The activation row was revoked as well.
        row = _db_one("SELECT revoked_at FROM activations WHERE licence_key=?", (KEY,))
        self.assertIsNotNone(row["revoked_at"])

        _reset_state()
        _add_licence(expires_in=-10)
        last = _activate(KEY, pub)
        self.assertEqual(last.status_code, 403)
        # An expired key gives the same answer as a revoked or unknown key.
        self.assertEqual(last.json()["error"], "revoked")


class TestLimits(Base):
    def test_ip_limit_returns_429(self):
        os.environ["LICENCE_RATE_LIMIT_IP_PER_MIN"] = "3"
        lic.reset_for_tests()
        for _ in range(3):
            r = client.post("/api/licence/activate", json={})
            self.assertEqual(r.status_code, 400)
        blocked = client.post("/api/licence/activate", json={})
        self.assertEqual(blocked.status_code, 429)
        self.assertEqual(blocked.json()["error"], "rate_limited")
        self.assertEqual(blocked.headers.get("retry-after"), "60")

    def test_failure_limit_blocks_even_valid_requests(self):
        os.environ["LICENCE_FAIL_LIMIT_10MIN"] = "2"
        lic.reset_for_tests()
        _, pub = _device()
        bad_key = "OR-ZZZZ-ZZZZ-ZZZZ-ZZZZ"
        for _ in range(2):
            r = _activate(bad_key, pub)
            self.assertEqual(r.status_code, 403)
            self.assertEqual(r.json()["error"], "revoked")
        blocked = _activate(KEY, pub)
        self.assertEqual(blocked.status_code, 429)
        self.assertEqual(blocked.json()["error"], "rate_limited")

    def test_success_does_not_count_as_failure(self):
        os.environ["LICENCE_FAIL_LIMIT_10MIN"] = "2"
        lic.reset_for_tests()
        _, pub = _device()
        self.assertTrue(_activate(KEY, pub).json()["ok"])
        for _ in range(4):
            r = client.get("/api/licence/flags", headers={"X-Licence-Key": KEY, "X-Device-Public-Key": pub})
            self.assertEqual(r.status_code, 200, r.text)


class TestSigningKeyRotation(Base):
    def test_public_keys_lists_active_key(self):
        r = client.get("/api/licence/public-keys")
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["old"], [])
        raw = SIGNING.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        self.assertEqual(body["active"]["public_key"], lic._b64u(raw))
        self.assertEqual(body["active"]["kid"], lic._kid_from_raw(raw))
        ping = client.get("/api/licence/ping").json()
        self.assertEqual(ping["kid"], body["active"]["kid"])
        self.assertEqual(ping["old_keys"], 0)

    def test_old_keys_window_filters_expired_keys(self):
        old_key = ed25519.Ed25519PrivateKey.generate()
        old_raw = old_key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        now = int(time.time())
        os.environ["LICENCE_OLD_VERIFY_KEYS"] = (
            f"{lic._b64u(old_raw)}@{(now - 60)}, {lic._b64u(raw_other := ed25519.Ed25519PrivateKey.generate().public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))}@{(now + 86400)}"
        )
        r = client.get("/api/licence/public-keys")
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(len(body["old"]), 1)
        self.assertEqual(body["old"][0]["kid"], lic._kid_from_raw(raw_other))
        self.assertGreater(body["old"][0]["verify_until_ts"], now)
        self.assertEqual(client.get("/api/licence/ping").json()["old_keys"], 1)

    def test_old_key_default_window_uses_days(self):
        old_key = ed25519.Ed25519PrivateKey.generate()
        old_raw = old_key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        os.environ["LICENCE_OLD_VERIFY_KEYS"] = lic._b64u(old_raw)
        os.environ["LICENCE_OLD_VERIFY_DAYS"] = "2"
        lic.reset_for_tests()
        body = client.get("/api/licence/public-keys").json()
        self.assertEqual(len(body["old"]), 1)
        delta = body["old"][0]["verify_until_ts"] - int(time.time())
        self.assertTrue(170000 <= delta <= 172800 + 5, delta)

    def test_missing_signing_key_returns_503(self):
        lic.SIGNING_KEY_PATH = TMP / "missing.key"
        lic.reset_for_tests()
        try:
            _, pub = _device()
            r = _activate(KEY, pub)
            self.assertEqual(r.status_code, 503)
            self.assertEqual(r.json()["error"], "signing_key_missing")
            pk = client.get("/api/licence/public-keys")
            self.assertEqual(pk.status_code, 503)
        finally:
            lic.SIGNING_KEY_PATH = TMP / "signing.key"
            lic.reset_for_tests()


class TestEntitlementHelpers(Base):
    def test_backfill_existing_pro_row_receives_new_flags_in_flags_and_token(self):
        _reset_state()
        _add_licence(flags=("pro.voice.cloud",))
        import app_stripe as stripe

        # Startup migration path: init_db backfills existing active Pro rows.
        lic.init_db(DB_FILE)
        row = _db_one("SELECT flags FROM licences WHERE licence_key=?", (KEY,))
        stored = json.loads(row["flags"])
        for flag in ("pro.fleet", "pro.taxi_guidance", "pro.diversion"):
            self.assertIn(flag, stored)
        # Running it again is idempotent.
        lic.init_db(DB_FILE)
        self.assertEqual(stripe.backfill_pro_flags(str(DB_FILE)), 0)

        _, pub = _device()
        activated = _activate(KEY, pub)
        self.assertEqual(activated.status_code, 200, activated.text)
        for flag in ("pro.fleet", "pro.taxi_guidance", "pro.diversion"):
            self.assertIn(flag, activated.json()["licence"]["flags"])
            self.assertIn(flag, _decode_token(activated.json()["token"])["flags"])
        flags_view = client.get("/api/licence/flags", headers={"X-Licence-Key": KEY, "X-Device-Public-Key": pub})
        self.assertEqual(flags_view.status_code, 200, flags_view.text)
        for flag in ("pro.fleet", "pro.taxi_guidance", "pro.diversion"):
            self.assertIn(flag, flags_view.json()["flags"])

    def test_entitlement_requires_active_seat_and_flag(self):
        row, err = lic.entitlement_for(KEY, [FLAG])
        self.assertIsNone(row)
        self.assertEqual(err, "no_active_seat")
        _, pub = _device()
        self.assertTrue(_activate(KEY, pub).json()["ok"])
        row, err = lic.entitlement_for(KEY, [FLAG])
        self.assertIsNone(err)
        self.assertEqual(row["licence_id"], "lic-test-1")
        self.assertEqual(row["flags"], [FLAG])
        self.assertEqual(row["seats_in_use"], 1)
        _, err = lic.entitlement_for(KEY, ["pro.streamer_kit"])
        self.assertEqual(err, "flag_off")
        _, err = lic.entitlement_for("not-a-key", [FLAG])
        self.assertEqual(err, "invalid_key")
        _, err = lic.entitlement_for("OR-ZZZZ-ZZZZ-ZZZZ-ZZZZ", [FLAG])
        self.assertEqual(err, "invalid_key")
        self.assertTrue(lic.revoke_licence(KEY, revoke_activations=False))
        _, err = lic.entitlement_for(KEY, [FLAG])
        self.assertEqual(err, "revoked")

    def test_entitlement_expired(self):
        _reset_state()
        _add_licence(expires_in=-5)
        _, err = lic.entitlement_for(KEY, [FLAG])
        self.assertEqual(err, "expired")

    def test_proof_helper_ok_replay_and_errors(self):
        priv, pub = _device()
        self.assertTrue(_activate(KEY, pub).json()["ok"])
        nonce = lic._b64u(os.urandom(16))
        ts, n, sig = _proof(priv, KEY, pub, nonce)
        proof, err = lic.verify_device_proof(KEY, pub, ts, n, sig)
        self.assertIsNone(err)
        self.assertEqual(proof["seat"], 1)
        self.assertEqual(proof["licence_id"], "lic-test-1")
        replay, err = lic.verify_device_proof(KEY, pub, ts, n, sig)
        self.assertIsNone(replay)
        self.assertEqual(err, "replayed")

        nonce2 = lic._b64u(os.urandom(16))
        ts2, n2, sig2 = _proof(priv, KEY, pub, nonce2, timestamp=int(time.time()) - 1000)
        _, err = lic.verify_device_proof(KEY, pub, ts2, n2, sig2)
        self.assertEqual(err, "stale_timestamp")

        ts3, n3, _ = _proof(priv, KEY, pub, lic._b64u(os.urandom(16)))
        _, err = lic.verify_device_proof(KEY, pub, ts3, n3, "AAAA")
        self.assertEqual(err, "bad_signature")

        _, other_pub = _device()
        ts4, n4, sig4 = _proof(priv, KEY, other_pub, lic._b64u(os.urandom(16)))
        _, err = lic.verify_device_proof(KEY, other_pub, ts4, n4, sig4)
        self.assertEqual(err, "not_activated")

        _, err = lic.verify_device_proof(KEY, pub, "abc", "short", "sig")
        self.assertEqual(err, "bad_request")

    def test_proof_message_exact_format(self):
        msg = lic._proof_message("OR-AAAA-BBBB-CCCC-DDDD", "PUBKEY", "1766000000", "NONCE1234567890ab")
        self.assertEqual(msg, b"OR-Pro\nOR-AAAA-BBBB-CCCC-DDDD\nPUBKEY\n1766000000\nNONCE1234567890ab")

    def test_activation_gate_blocks_new_seat_but_allows_existing_seat_refresh(self):
        priv, pub = _device()
        self.assertEqual(_activate(KEY, pub).status_code, 200)
        os.environ["LICENCE_ACTIVATION_ENABLED"] = "false"
        try:
            # Same PC refreshes its nonce (existing active seat): allowed.
            r = _activate(KEY, pub)
            self.assertEqual(r.status_code, 200, r.text)
            self.assertTrue(r.json()["ok"])
            # New PC / first activation: refused with activation_closed.
            _, other = _device()
            r2 = _activate(KEY, other)
            self.assertEqual(r2.status_code, 403)
            self.assertEqual(r2.json()["error"], "activation_closed")
            # Default is closed when the env var is absent.
            os.environ.pop("LICENCE_ACTIVATION_ENABLED", None)
            r3 = _activate(KEY, other)
            self.assertEqual(r3.status_code, 403)
            self.assertEqual(r3.json()["error"], "activation_closed")
        finally:
            os.environ["LICENCE_ACTIVATION_ENABLED"] = "true"

    def test_verify_keeps_working_when_activation_closed(self):
        priv, pub = _device()
        r = _activate(KEY, pub)
        nonce = r.json()["next_nonce"]
        os.environ["LICENCE_ACTIVATION_ENABLED"] = "false"
        try:
            rv = _verify(KEY, priv, pub, nonce)
            self.assertEqual(rv.status_code, 200, rv.text)
            self.assertTrue(rv.json()["ok"])
        finally:
            os.environ["LICENCE_ACTIVATION_ENABLED"] = "true"

    def test_error_status_map(self):
        self.assertEqual(lic.entitlement_error_status("bad_signature"), 401)
        self.assertEqual(lic.entitlement_error_status("replayed"), 409)
        self.assertEqual(lic.entitlement_error_status("flag_off"), 403)
        self.assertEqual(lic.entitlement_error_status(None), 403)


if __name__ == "__main__":
    unittest.main(verbosity=2)
