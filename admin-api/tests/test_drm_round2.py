"""DRM round 2 tests: grants, device attestation, abuse signals, telemetry.

Run: cd opsroom-website/admin-api && python -m pytest tests/test_drm_round2.py -q
"""

from __future__ import annotations

import base64
import json
import logging
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519

TMP = Path(tempfile.mkdtemp(prefix="opsroom-drm2-tests-"))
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
os.environ.pop("LICENCE_GRANT_TTL_SECONDS", None)
os.environ.pop("LICENCE_ABUSE_AUTO_REVOKE", None)
for _name in (
    "LICENCE_ABUSE_IP_LIMIT_10MIN",
    "LICENCE_ABUSE_DEVICES_24H",
    "LICENCE_ABUSE_CHURN_LIMIT_10MIN",
    "LICENCE_ABUSE_VFAIL_LIMIT_5MIN",
    "FO_LLM_USAGE_DB",
):
    os.environ.pop(_name, None)

ADMIN_API = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ADMIN_API))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import app_licences as lic  # noqa: E402

app = FastAPI()
app.include_router(lic.router)
client = TestClient(app)


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64u_dec(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _db_exec(sql: str, params: tuple = (), commit: bool = True) -> None:
    conn = sqlite3.connect(str(DB_FILE), timeout=15)
    try:
        conn.execute(sql, params)
        if commit:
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
    for table in ("activations", "licences", "licence_alerts", "licence_challenges", "licence_telemetry"):
        try:
            _db_exec(f"DELETE FROM {table}")
        except sqlite3.Error:
            pass
    for name in (
        "LICENCE_ABUSE_AUTO_REVOKE",
        "LICENCE_ABUSE_IP_LIMIT_10MIN",
        "LICENCE_ABUSE_DEVICES_24H",
        "LICENCE_ABUSE_CHURN_LIMIT_10MIN",
        "LICENCE_ABUSE_VFAIL_LIMIT_5MIN",
    ):
        os.environ.pop(name, None)


def _add(key: str, licence_id: str = "lic-r2-1", seats: int = 6, flags=("pro.first_officer", "pro.voice.cloud"),
         expires_in: int = 86400 * 30, status: str = "active", plan: str = "pro") -> None:
    now = int(time.time())
    _db_exec(
        "INSERT INTO licences(licence_key, licence_id, plan, flags, seats, status, created_at, expires_at, note) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (key, licence_id, plan, json.dumps(list(flags)), seats, status, now, now + expires_in, "drm2 test"),
    )


def _device():
    priv = ec.generate_private_key(ec.SECP256R1())
    der = priv.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return priv, _b64u(der)


def _activate(key: str, pub: str):
    return client.post("/api/licence/activate", json={"key": key, "device_public_key": pub, "app_version": "0.96.0"})


def _grant_proof(priv, key: str, pub: str, timestamp=None, nonce=None) -> dict:
    ts = str(int(time.time()) if timestamp is None else timestamp)
    n = _b64u(os.urandom(24)) if nonce is None else nonce
    msg = ("OR-Grant\n" + key + "\n" + pub + "\n" + ts + "\n" + n).encode("ascii")
    sig = _b64u(priv.sign(msg, ec.ECDSA(hashes.SHA256())))
    return {"key": key, "device_public_key": pub, "timestamp": ts, "nonce": n, "signature": sig}


def _signed_nonce(priv, nonce_bytes: bytes) -> str:
    return _b64u(priv.sign(nonce_bytes, ec.ECDSA(hashes.SHA256())))


_INTEGRITY_BUILD = {
    "version": "0.99.0-test",
    "opsroom_dll_sha256": "a" * 64,
    "windows_dll_sha256": "b" * 64,
    "native_core_sha256": "c" * 64,
}


def _allowed_builds() -> None:
    os.environ["OPSROOM_ALLOWED_BUILDS"] = json.dumps([_INTEGRITY_BUILD])


def _integrity_proof(priv, key: str, pub: str, report=None, ok: bool = True, timestamp=None, nonce=None) -> dict:
    ts = str(int(time.time()) if timestamp is None else timestamp)
    n = _b64u(os.urandom(24)) if nonce is None else nonce
    rep = {
        "opsroom_dll_sha256": _INTEGRITY_BUILD["opsroom_dll_sha256"],
        "windows_dll_sha256": _INTEGRITY_BUILD["windows_dll_sha256"],
        "native_core_sha256": _INTEGRITY_BUILD["native_core_sha256"],
        "tamper_ok": ok,
        "local_integrity_ok": ok,
        "native_ok": ok,
    }
    if report:
        rep.update(report)
    checks_ok = bool(rep["tamper_ok"] and rep["local_integrity_ok"] and rep["native_ok"])
    msg = (
        "OR-Integrity\n" + key + "\n" + pub + "\n" + ts + "\n" + n + "\n"
        + rep["opsroom_dll_sha256"] + "\n" + rep["native_core_sha256"] + "\n"
        + ("1" if checks_ok else "0")
    ).encode("ascii")
    sig = _b64u(priv.sign(msg, ec.ECDSA(hashes.SHA256())))
    return {"key": key, "device_public_key": pub, "timestamp": ts, "nonce": n, "signature": sig,
            "app_version": "0.99.0", "report": rep}


def _report_integrity(priv, key: str, pub: str) -> int:
    _allowed_builds()
    return client.post("/api/licence/integrity", json=_integrity_proof(priv, key, pub)).status_code


def _attest(client_, key: str, priv, pub: str, challenge: dict, counter: int, override_sig: str | None = None):
    sig = override_sig if override_sig is not None else lic.build_attest_signature(priv, key, pub, challenge["jti"], counter)
    return client_.post(
        "/api/licence/attest",
        json={"key": key, "device_public_key": pub, "jti": challenge["jti"], "counter": counter, "signature": sig},
    )


def _new_challenge(key: str, pub: str) -> dict:
    r = client.post("/api/licence/attest/challenge", json={"key": key, "device_public_key": pub})
    assert r.status_code == 200, r.text
    return r.json()


class MigrationTests(unittest.TestCase):
    def test_old_database_upgrades_in_place(self):
        old = TMP / "old_schema.sqlite3"
        conn = sqlite3.connect(str(old))
        try:
            conn.executescript(
                """
                CREATE TABLE licences (
                    licence_key TEXT PRIMARY KEY, licence_id TEXT NOT NULL UNIQUE,
                    plan TEXT NOT NULL DEFAULT 'pro', flags TEXT NOT NULL DEFAULT '[]',
                    seats INTEGER NOT NULL DEFAULT 6, status TEXT NOT NULL DEFAULT 'active',
                    created_at INTEGER NOT NULL, expires_at INTEGER NOT NULL, note TEXT);
                CREATE TABLE activations (
                    licence_key TEXT NOT NULL, seat_index INTEGER NOT NULL,
                    device_salt TEXT NOT NULL, device_hash TEXT NOT NULL,
                    activated_at INTEGER NOT NULL, last_check_at INTEGER, nonce TEXT,
                    nonce_issued_at INTEGER, revoked_at INTEGER,
                    PRIMARY KEY (licence_key, seat_index));
                CREATE TABLE licence_alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, licence_key TEXT NOT NULL,
                    kind TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '', created_at INTEGER NOT NULL);
                INSERT INTO licences VALUES ('OR-AAAA-BBBB-CCCC-DDDD', 'lic-old', 'pro', '[]', 6, 'active', 1, 9999999999, 'old');
                """
            )
            conn.commit()
        finally:
            conn.close()
        lic.init_db(old)
        conn = sqlite3.connect(str(old))
        conn.row_factory = sqlite3.Row
        try:
            lic_cols = {r[1] for r in conn.execute("PRAGMA table_info(licences)")}
            act_cols = {r[1] for r in conn.execute("PRAGMA table_info(activations)")}
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            row = conn.execute("SELECT * FROM licences WHERE licence_key='OR-AAAA-BBBB-CCCC-DDDD'").fetchone()
        finally:
            conn.close()
        for col in ("revoke_reason", "revoked_at"):
            self.assertIn(col, lic_cols)
        for col in ("device_fp", "attest_counter", "last_attest_at"):
            self.assertIn(col, act_cols)
        self.assertIn("licence_challenges", tables)
        self.assertIn("licence_telemetry", tables)
        self.assertEqual(row["note"], "old")
        self.assertIsNone(row["revoke_reason"])
        # Running again is a no-op.
        lic.init_db(old)


class GrantTests(unittest.TestCase):
    def setUp(self):
        _reset()
        self.key = lic.generate_key()
        _add(self.key, "lic-r2-grant")
        self.priv, self.pub = _device()
        self.assertEqual(_activate(self.key, self.pub).status_code, 200)
        # Round 0.99.0: /grant needs a fresh passing integrity report for the activation.
        self.assertEqual(_report_integrity(self.priv, self.key, self.pub), 200)

    def test_grant_issue_and_verify(self):
        r = client.post("/api/licence/grant", json=_grant_proof(self.priv, self.key, self.pub))
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["seat"], 1)
        self.assertEqual(body["plan"], "pro")
        self.assertIn("pro.first_officer", body["flags"])
        self.assertLessEqual(body["ttl"], 300)
        self.assertGreaterEqual(body["ttl"], 60)
        self.assertIn("pro.first_officer", body["flags"])
        payload, err = lic.verify_grant(body["grant"])
        self.assertEqual(err, "")
        assert payload is not None
        self.assertEqual(payload["typ"], "grant")
        self.assertEqual(payload["lid"], "lic-r2-grant")
        self.assertEqual(payload["seat"], 1)
        self.assertEqual(payload["kref"], lic._key_ref(self.key))
        self.assertEqual(payload["dph"], lic._device_pub_hash(self.pub))
        # Signature checks against the active public key.
        parts = body["grant"].split(".")
        self.assertEqual(parts[0], "ORP1")
        SIGNING.public_key().verify(_b64u_dec(parts[2]), ("ORP1\n" + parts[1]).encode("ascii"))

    def test_grant_replay_and_bad_proofs(self):
        proof = _grant_proof(self.priv, self.key, self.pub)
        self.assertEqual(client.post("/api/licence/grant", json=proof).status_code, 200)
        replay = client.post("/api/licence/grant", json=proof)
        self.assertEqual(replay.status_code, 409)
        self.assertEqual(replay.json()["error"], "replayed")
        bad = _grant_proof(self.priv, self.key, self.pub)
        bad["signature"] = _b64u(os.urandom(70))
        r = client.post("/api/licence/grant", json=bad)
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json()["error"], "bad_signature")
        stale = _grant_proof(self.priv, self.key, self.pub, timestamp=int(time.time()) - 900)
        r = client.post("/api/licence/grant", json=stale)
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json()["error"], "stale_timestamp")

    def test_grant_uniform_revoked_for_missing_revoked_expired(self):
        self.assertEqual(client.post("/api/licence/grant", json=_grant_proof(self.priv, lic.generate_key(), self.pub)).status_code, 403)
        revoked = lic.generate_key()
        _add(revoked, "lic-r2-rev", status="revoked")
        expired = lic.generate_key()
        _add(expired, "lic-r2-exp", expires_in=-60)
        bodies = []
        for key in (lic.generate_key(), revoked, expired):
            p, pub = _device()
            _activate(key, pub) if False else None
            r = client.post("/api/licence/grant", json=_grant_proof(p, key, pub))
            self.assertEqual(r.status_code, 403, (key, r.text))
            bodies.append(r.json())
        self.assertEqual(bodies[0], bodies[1])
        self.assertEqual(bodies[1], bodies[2])
        self.assertEqual(bodies[0], {"ok": False, "error": "revoked"})

    def test_grant_requires_pro_and_active_seat(self):
        free_key = lic.generate_key()
        _add(free_key, "lic-r2-free", flags=(), plan="free")
        p, pub = _device()
        self.assertEqual(_activate(free_key, pub).status_code, 200)
        r = client.post("/api/licence/grant", json=_grant_proof(p, free_key, pub))
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "pro_required")
        # Deactivate releases the seat: grant is refused.
        self.assertEqual(
            client.post("/api/licence/deactivate", json={"key": self.key, "device_public_key": self.pub}).status_code,
            200,
        )
        r = client.post("/api/licence/grant", json=_grant_proof(self.priv, self.key, self.pub))
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "not_activated")

    def test_verify_grant_rejects_tamper_expiry_and_wrong_token(self):
        good = lic.issue_grant(
            {"licence_key": self.key, "licence_id": "lic-r2-grant", "plan": "pro",
             "flags": '["pro.first_officer"]', "expires_at": int(time.time()) + 3600},
            1, self.pub,
        )
        self.assertEqual(lic.verify_grant(good)[1], "")
        # Tampered payload.
        prefix, part, sig = good.split(".")
        payload = json.loads(_b64u_dec(part))
        payload["flags"].append("pro.injected")
        forged = prefix + "." + _b64u(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()) + "." + sig
        self.assertEqual(lic.verify_grant(forged), (None, "bad_grant"))
        # Expired.
        old = lic.issue_grant(
            {"licence_key": self.key, "licence_id": "lic-r2-grant", "plan": "pro",
             "flags": '["pro"]', "expires_at": int(time.time()) + 3600},
            1, self.pub, now=int(time.time()) - 600, ttl=60,
        )
        self.assertEqual(lic.verify_grant(old), (None, "grant_expired"))
        # Signed with a different Ed25519 key.
        other = ed25519.Ed25519PrivateKey.generate()
        body = _b64u(json.dumps({"typ": "grant", "v": 1, "lid": "x", "flags": ["pro"], "exp": int(time.time()) + 300}).encode())
        wrong = "ORP1." + body + "." + _b64u(other.sign(("ORP1\n" + body).encode()))
        self.assertEqual(lic.verify_grant(wrong), (None, "bad_grant"))
        # Another token type and garbage.
        self.assertEqual(lic.verify_grant("ORL1.abc.def"), (None, "bad_grant"))
        self.assertEqual(lic.verify_grant("not-a-token"), (None, "bad_grant"))
        self.assertEqual(lic.verify_grant(None), (None, "bad_grant"))

    def test_grant_ttl_clamps_and_not_beyond_licence(self):
        soon = lic.generate_key()
        _add(soon, "lic-r2-soon", expires_in=90)
        p, pub = _device()
        self.assertEqual(_activate(soon, pub).status_code, 200)
        self.assertEqual(_report_integrity(p, soon, pub), 200)
        r = client.post("/api/licence/grant", json=_grant_proof(p, soon, pub))
        self.assertEqual(r.status_code, 200)
        payload, _ = lic.verify_grant(r.json()["grant"])
        licence_exp = int(_db_one("SELECT expires_at FROM licences WHERE licence_key=?", (soon,))["expires_at"])
        self.assertLessEqual(payload["exp"], licence_exp)
        self.assertEqual(lic._grant_ttl(10), 60)
        self.assertEqual(lic._grant_ttl(5000), 900)
        old = lic.issue_grant(
            {"licence_key": self.key, "licence_id": "lic-r2-grant", "plan": "pro", "flags": "[]",
             "expires_at": int(time.time()) + 3600},
            1, self.pub,
        )
        # max_age grant has short default ttl (300 s)
        payload, _ = lic.verify_grant(old)
        self.assertEqual(payload["exp"] - payload["iat"], 300)

    def test_grant_signed_by_old_verify_key_is_accepted(self):
        old_priv = ed25519.Ed25519PrivateKey.generate()
        old_raw = old_priv.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        env = _b64u(old_raw) + "@" + str(int(time.time()) + 3600)
        os.environ["LICENCE_OLD_VERIFY_KEYS"] = env
        try:
            lic._old_verify_cache = None
            payload = {"typ": "grant", "v": 1, "lid": "lic-old", "flags": ["pro"], "exp": int(time.time()) + 300}
            part = _b64u(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode())
            token = "ORP1." + part + "." + _b64u(old_priv.sign(("ORP1\n" + part).encode()))
            got, err = lic.verify_grant(token)
            self.assertEqual(err, "")
            self.assertEqual(got["lid"], "lic-old")
        finally:
            os.environ.pop("LICENCE_OLD_VERIFY_KEYS", None)
            lic._old_verify_cache = None
            lic.reset_for_tests()


class AttestationTests(unittest.TestCase):
    def setUp(self):
        _reset()
        self.key = lic.generate_key()
        _add(self.key, "lic-r2-att")
        self.priv, self.pub = _device()
        self.assertEqual(_activate(self.key, self.pub).status_code, 200)

    def test_challenge_is_signed_and_single_use(self):
        ch = _new_challenge(self.key, self.pub)
        self.assertTrue(ch["ok"])
        self.assertTrue(ch["server_sig"].startswith("ORC1."))
        parts = ch["server_sig"].split(".")
        SIGNING.public_key().verify(_b64u_dec(parts[2]), ("ORC1\n" + parts[1]).encode("ascii"))
        payload = json.loads(_b64u_dec(parts[1]))
        self.assertEqual(payload["typ"], "challenge")
        self.assertEqual(payload["jti"], ch["jti"])
        self.assertEqual(payload["challenge"], ch["challenge"])
        r = _attest(client, self.key, self.priv, self.pub, ch, 1)
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["counter"], 1)
        self.assertTrue(body["attestation"].startswith("ORC1."))
        ap = body["attestation"].split(".")
        SIGNING.public_key().verify(_b64u_dec(ap[2]), ("ORC1\n" + ap[1]).encode("ascii"))
        rcpt = json.loads(_b64u_dec(ap[1]))
        self.assertEqual(rcpt["typ"], "attest")
        self.assertEqual(rcpt["counter"], 1)
        # Replay of the same challenge is refused.
        again = _attest(client, self.key, self.priv, self.pub, ch, 2)
        self.assertEqual(again.status_code, 409)
        self.assertEqual(again.json()["error"], "bad_challenge")

    def test_counter_must_strictly_increase(self):
        self.assertEqual(_attest(client, self.key, self.priv, self.pub, _new_challenge(self.key, self.pub), 5).status_code, 200)
        for same in (5, 4, 0):
            r = _attest(client, self.key, self.priv, self.pub, _new_challenge(self.key, self.pub), same)
            self.assertEqual(r.status_code, 409, same)
            self.assertEqual(r.json()["error"], "counter_rollback")
        self.assertEqual(_attest(client, self.key, self.priv, self.pub, _new_challenge(self.key, self.pub), 6).status_code, 200)
        row = _db_one("SELECT attest_counter, last_attest_at FROM activations WHERE licence_key=? AND seat_index=1", (self.key,))
        self.assertEqual(row["attest_counter"], 6)
        self.assertIsNotNone(row["last_attest_at"])
        # Re-activating the same device keeps the monotonic counter.
        self.assertEqual(_activate(self.key, self.pub).status_code, 200)
        r = _attest(client, self.key, self.priv, self.pub, _new_challenge(self.key, self.pub), 6)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["error"], "counter_rollback")

    def test_bad_signature_expired_and_mismatch(self):
        ch = _new_challenge(self.key, self.pub)
        r = _attest(client, self.key, self.priv, self.pub, ch, 1, override_sig=_b64u(os.urandom(70)))
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json()["error"], "bad_signature")
        # The failed attempt did not burn the challenge: the correct one works.
        self.assertEqual(_attest(client, self.key, self.priv, self.pub, ch, 1).status_code, 200)
        # Expired challenge.
        ch2 = _new_challenge(self.key, self.pub)
        _db_exec("UPDATE licence_challenges SET expires_at=? WHERE jti=?", (int(time.time()) - 10, ch2["jti"]))
        r = _attest(client, self.key, self.priv, self.pub, ch2, 2)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["error"], "bad_challenge")
        # Challenge for key A used with a different licence/device (key B).
        key_b = lic.generate_key()
        _add(key_b, "lic-r2-b")
        p_b, pub_b = _device()
        self.assertEqual(_activate(key_b, pub_b).status_code, 200)
        ch_a = _new_challenge(self.key, self.pub)
        r = _attest(client, key_b, p_b, pub_b, ch_a, 1)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "revoked")

    def test_revoked_missing_and_unknown_have_no_oracle(self):
        # Unknown key still gets a signed challenge, then refused on attest.
        unknown = lic.generate_key()
        p, pub = _device()
        ch = _new_challenge(unknown, pub)
        self.assertTrue(ch["ok"])
        r = _attest(client, unknown, p, pub, ch, 1)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "revoked")
        # Revoked licence.
        lic.revoke_licence(self.key)
        ch2 = _new_challenge(self.key, self.pub)
        r = _attest(client, self.key, self.priv, self.pub, ch2, 2)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "revoked")

    def test_manual_revoke_records_reason(self):
        self.assertTrue(lic.revoke_licence(self.key))
        row = _db_one("SELECT status, revoke_reason, revoked_at FROM licences WHERE licence_key=?", (self.key,))
        self.assertEqual(row["status"], "revoked")
        self.assertEqual(row["revoke_reason"], "admin")
        self.assertIsNotNone(row["revoked_at"])


class AbuseTests(unittest.TestCase):
    def setUp(self):
        _reset()
        self.key = lic.generate_key()
        _add(self.key, "lic-r2-abuse", seats=6)
        self.priv, self.pub = _device()
        self.assertEqual(_activate(self.key, self.pub).status_code, 200)

    def _alerts(self, kind: str | None = None):
        if kind is None:
            return _db_query("SELECT * FROM licence_alerts WHERE licence_key=? ORDER BY id", (self.key,))
        return _db_query("SELECT * FROM licence_alerts WHERE licence_key=? AND kind=? ORDER BY id", (self.key, kind))

    def test_many_ips_flags_but_does_not_revoke(self):
        os.environ["LICENCE_ABUSE_IP_LIMIT_10MIN"] = "3"
        for n in range(4):
            r = client.post(
                "/api/licence/verify",
                json={"key": self.key, "device_public_key": self.pub, "nonce": "x", "signature": "y"},
                headers={"X-Real-IP": f"203.0.113.{10 + n}"},
            )
            self.assertIn(r.status_code, (409, 401))
        # Use successful requests (flags) from distinct addresses for the alert.
        _reset_ip_only()
        for n in range(4):
            r = client.get(
                "/api/licence/flags",
                headers={"X-Licence-Key": self.key, "X-Device-Public-Key": self.pub, "X-Real-IP": f"198.51.100.{n + 1}"},
            )
            self.assertEqual(r.status_code, 200, r.text)
        alerts = self._alerts("many_ips")
        self.assertEqual(len(alerts), 1)
        detail = alerts[0]["detail"]
        self.assertNotIn("198.51.100", detail)
        self.assertEqual(_db_one("SELECT status FROM licences WHERE licence_key=?", (self.key,))["status"], "active")

    def test_seat_churn_auto_revokes_with_reason(self):
        os.environ["LICENCE_ABUSE_CHURN_LIMIT_10MIN"] = "5"
        p2, pub2 = _device()
        # 1 activate already happened in setUp (event 1).
        # deactivate (2), activate (3), deactivate (4), activate (5) -> auto-revoke on the 5th.
        self.assertEqual(client.post("/api/licence/deactivate", json={"key": self.key, "device_public_key": self.pub}).status_code, 200)
        self.assertEqual(_activate(self.key, pub2).status_code, 200)
        self.assertEqual(client.post("/api/licence/deactivate", json={"key": self.key, "device_public_key": pub2}).status_code, 200)
        r = _activate(self.key, pub2)
        # The activation that trips the counter is answered as revoked.
        self.assertEqual(r.status_code, 403, r.text)
        self.assertEqual(r.json()["error"], "revoked")
        row = _db_one("SELECT status, revoke_reason FROM licences WHERE licence_key=?", (self.key,))
        self.assertEqual(row["status"], "revoked")
        self.assertTrue(str(row["revoke_reason"]).startswith("abuse:"))
        kinds = [a["kind"] for a in self._alerts()]
        self.assertIn("seat_churn", kinds)
        self.assertIn("auto_revoked", kinds)
        self.assertEqual(_db_one("SELECT COUNT(*) AS n FROM activations WHERE licence_key=? AND revoked_at IS NULL", (self.key,))["n"], 0)

    def test_many_devices_24h_auto_revokes(self):
        key = lic.generate_key()
        _add(key, "lic-r2-dev", seats=10)
        os.environ["LICENCE_ABUSE_DEVICES_24H"] = "7"
        codes = []
        for _ in range(7):
            p, pub = _device()
            codes.append(_activate(key, pub).status_code)
        self.assertEqual(codes[:6], [200] * 6)
        self.assertEqual(codes[6], 403)
        row = _db_one("SELECT status, revoke_reason FROM licences WHERE licence_key=?", (key,))
        self.assertEqual(row["status"], "revoked")
        self.assertEqual(row["revoke_reason"], "abuse:many_devices")
        kinds = [r["kind"] for r in _db_query("SELECT kind FROM licence_alerts WHERE licence_key=?", (key,))]
        self.assertIn("many_devices_24h", kinds)
        self.assertIn("auto_revoked", kinds)

    def test_verify_storm_auto_revokes(self):
        os.environ["LICENCE_ABUSE_VFAIL_LIMIT_5MIN"] = "5"
        codes = []
        for _ in range(5):
            r = client.post(
                "/api/licence/verify",
                json={"key": self.key, "device_public_key": self.pub, "nonce": "wrong", "signature": "bad"},
            )
            codes.append(r.status_code)
        self.assertTrue(all(c in (401, 409) for c in codes), codes)
        row = _db_one("SELECT status, revoke_reason FROM licences WHERE licence_key=?", (self.key,))
        self.assertEqual(row["status"], "revoked")
        self.assertEqual(row["revoke_reason"], "abuse:verify_storm")
        kinds = [a["kind"] for a in self._alerts()]
        self.assertIn("verify_storm", kinds)
        self.assertIn("auto_revoked", kinds)
        # Next request refused as revoked.
        r = client.post("/api/licence/verify", json={"key": self.key, "device_public_key": self.pub, "nonce": "x", "signature": "y"})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "revoked")

    def test_kill_switch_flags_without_revoking(self):
        os.environ["LICENCE_ABUSE_AUTO_REVOKE"] = "0"
        os.environ["LICENCE_ABUSE_CHURN_LIMIT_10MIN"] = "5"
        for _ in range(4):
            self.assertEqual(client.post("/api/licence/deactivate", json={"key": self.key, "device_public_key": self.pub}).status_code, 200)
            self.assertEqual(_activate(self.key, self.pub).status_code, 200)
        row = _db_one("SELECT status FROM licences WHERE licence_key=?", (self.key,))
        self.assertEqual(row["status"], "active")
        kinds = [a["kind"] for a in self._alerts()]
        self.assertIn("seat_churn", kinds)
        self.assertNotIn("auto_revoked", kinds)


def _db_query(sql: str, params: tuple = ()):
    conn = sqlite3.connect(str(DB_FILE), timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def _reset_ip_only() -> None:
    with lic._IP_LOCK:
        lic._IP_SEEN.clear()


class TelemetryTests(unittest.TestCase):
    def setUp(self):
        _reset()
        self.key = lic.generate_key()
        _add(self.key, "lic-r2-tele")
        self.priv, self.pub = _device()
        self.assertEqual(_activate(self.key, self.pub).status_code, 200)

    def _send(self, events, key=None, priv=None, pub=None, nonce_bytes=None, sig=None, app_version="0.96.0", raw=None):
        key = key or self.key
        priv = priv or self.priv
        pub = pub or self.pub
        nb = nonce_bytes or os.urandom(24)
        body = {
            "key": key,
            "device_public_key": pub,
            "nonce": _b64u(nb),
            "signature": sig if sig is not None else _signed_nonce(priv, nb),
            "app_version": app_version,
            "events": events,
        }
        if raw is not None:
            return client.post("/api/licence/telemetry", content=raw, headers={"Content-Type": "application/json"})
        return client.post("/api/licence/telemetry", json=body)

    def test_accepts_and_aggregates_without_personal_data(self):
        r = self._send(
            [
                {"type": "tamper", "code": "dbg_attach_12"},
                {"type": "crash", "code": "bad<>code!"},
                {"type": "bogus", "code": "ignored"},
                {"type": "clock", "code": "rolled_back"},
            ]
        )
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["accepted"], 3)
        rows = {(_r["kind"], _r["code"]): _r for _r in _db_query("SELECT * FROM licence_telemetry WHERE licence_key=?", (self.key,))}
        self.assertEqual(rows[("tamper", "dbg_attach_12")]["count"], 1)
        self.assertEqual(rows[("crash", "none")]["count"], 1)
        self.assertEqual(rows[("clock", "rolled_back")]["count"], 1)
        self.assertNotIn(("bogus", "ignored"), rows)
        alert = _db_one("SELECT * FROM licence_alerts WHERE licence_key=? AND kind='tamper'", (self.key,))
        self.assertIsNotNone(alert)
        self.assertEqual(alert["detail"], "telemetry")
        # Second report increments.
        self.assertEqual(self._send([{"type": "tamper", "code": "dbg_attach_12"}]).status_code, 200)
        row = _db_one("SELECT count FROM licence_telemetry WHERE licence_key=? AND kind='tamper' AND code='dbg_attach_12'", (self.key,))
        self.assertEqual(row["count"], 2)
        summary = lic.telemetry_summary(self.key)
        self.assertTrue(summary)
        self.assertTrue(all("licence_key_masked" in s for s in summary))
        self.assertNotIn(self.key, json.dumps(summary))
        self.assertEqual(
            sorted((s["kind"], s["code"], s["count"]) for s in lic.telemetry_summary()),
            sorted((s["kind"], s["code"], s["count"]) for s in summary),
        )

    def test_rejects_bad_signature_unknown_and_removed_device(self):
        nb = os.urandom(24)
        r = self._send([{"type": "tamper", "code": "x"}], nonce_bytes=nb, sig=_b64u(os.urandom(70)))
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json()["error"], "bad_signature")
        unknown = lic.generate_key()
        p, pub = _device()
        r = self._send([{"type": "tamper", "code": "x"}], key=unknown, priv=p, pub=pub)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "revoked")
        # Deactivated device no longer reports.
        self.assertEqual(client.post("/api/licence/deactivate", json={"key": self.key, "device_public_key": self.pub}).status_code, 200)
        r = self._send([{"type": "tamper", "code": "x"}])
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "revoked")

    def test_limits_events_count_and_body_size(self):
        events = [{"type": "crash", "code": f"c{i}"} for i in range(25)]
        r = self._send(events)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["accepted"], 16)
        big = json.dumps({"key": self.key, "events": [{"type": "crash", "code": "x" * 5000}]}).encode()
        r = self._send([], raw=big)
        self.assertEqual(r.status_code, 400)
        r = self._send([{"type": "nope", "code": "x"}])
        self.assertEqual(r.status_code, 400)
        r = self._send("not-a-list")
        self.assertEqual(r.status_code, 400)

    def test_revoked_licence_with_known_device_still_reports(self):
        lic.revoke_licence(self.key)
        r = self._send([{"type": "integrity", "code": "file_changed"}])
        self.assertEqual(r.status_code, 200, r.text)
        alert = _db_one("SELECT * FROM licence_alerts WHERE licence_key=? AND kind='tamper'", (self.key,))
        self.assertIsNotNone(alert)


class NoLeakTests(unittest.TestCase):
    def setUp(self):
        _reset()
        self.key = lic.generate_key()
        _add(self.key, "lic-r2-leak")

    def test_failed_grant_log_masks_key_and_has_no_ip(self):
        priv, pub = _device()
        self.assertEqual(_activate(self.key, pub).status_code, 200)
        proof = _grant_proof(priv, self.key, pub)
        proof["signature"] = _b64u(os.urandom(70))
        with self.assertLogs("opsroom.licence", level="WARNING") as logs:
            r = client.post("/api/licence/grant", json=proof, headers={"X-Real-IP": "203.0.113.55"})
        self.assertEqual(r.status_code, 401)
        text = "\n".join(logs.output)
        self.assertNotIn(self.key, text)
        self.assertIn(self.key[-4:], text)
        self.assertNotIn("203.0.113.55", text)
        self.assertNotIn(proof["nonce"], text)


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    unittest.main(verbosity=2)
