"""Tests for short-lived signed Pro grants in the shared entitlement guard.

DRM round 2. Covers the ORP1 grant path added to licence_guard.verify():
valid grant, expired grant, tampered grant, wrong licence/device/seat,
deactivated seat, revoked licence, optional/required/off modes, and one real
Pro route (cloud voice) plus cloud sync.

Run:  cd opsroom-website/admin-api && python -m pytest tests/test_licence_grant.py -q
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519

TMP = Path(tempfile.mkdtemp(prefix="opsroom-grant-tests-"))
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
os.environ["LICENCE_RATE_LIMIT_IP_PER_MIN"] = "100000"
os.environ["LICENCE_RATE_LIMIT_KEY_PER_MIN"] = "100000"
os.environ["LICENCE_FAIL_LIMIT_10MIN"] = "100000"
os.environ["LICENCE_FAIL_LIMIT_PER_MIN"] = "100000"
os.environ["LICENCE_REJECT_DELAY_MS"] = "0"

ADMIN_API = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ADMIN_API))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import app_licences as lic  # noqa: E402
import app_sync  # noqa: E402
import app_voice as av  # noqa: E402
import licence_guard  # noqa: E402

lic.init_db(DB_FILE)

app = FastAPI()
app.include_router(av.router)
app.include_router(app_sync.router)


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _keypair():
    private = ec.generate_private_key(ec.SECP256R1())
    der = private.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return private, der, _b64u(der)


def _db(sql: str, params: tuple = ()):
    conn = sqlite3.connect(str(DB_FILE), timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.execute(sql, params)
        conn.commit()
        return cur.fetchall()
    finally:
        conn.close()


class GrantGuardTests(unittest.TestCase):
    def setUp(self):
        licence_guard.reset_for_tests()
        lic.reset_for_tests()
        _db("DELETE FROM activations")
        _db("DELETE FROM licences")
        _db("DELETE FROM licence_alerts")
        licence_guard._fail_ip.limit = licence_guard.FAIL_LIMIT
        licence_guard._fail_key.limit = licence_guard.FAIL_LIMIT
        for name in ("LICENCE_GRANT_MODE", "LICENCE_DEVICE_PROOF"):
            os.environ.pop(name, None)
        self.client = TestClient(app)
        self._n = 0
        self.tmp = TMP

    def tearDown(self):
        licence_guard.reset_for_tests()
        for name in ("LICENCE_GRANT_MODE", "LICENCE_DEVICE_PROOF"):
            os.environ.pop(name, None)

    # -- fixtures -------------------------------------------------------------

    def _licence(self, flags=("pro.voice.cloud", "pro.cloud_logbook"), plan="pro",
                 status="active", expires_in=86400 * 30):
        self._n += 1
        key = "OR-G%03d-0000-0000-%04d" % (self._n, self._n)
        now = int(time.time())
        _db(
            "INSERT INTO licences(licence_key, licence_id, plan, flags, seats, status, created_at, expires_at, note) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (key, "lic_grant_%d" % self._n, plan, json.dumps(list(flags)), 6, status, now, now + expires_in, "grant test"),
        )
        return key

    def _row(self, key: str):
        return _db("SELECT * FROM licences WHERE licence_key=?", (key,))[0]

    def _activate(self, key: str, der: bytes, seat: int = 1):
        salt = ("%032x" % (self._n * 104729 + seat))[:32]
        device_hash = hashlib.sha256(bytes.fromhex(salt) + der).hexdigest()
        now = int(time.time())
        _db(
            "INSERT OR REPLACE INTO activations(licence_key, seat_index, device_salt, device_hash, activated_at, "
            "last_check_at, nonce, nonce_issued_at, revoked_at) VALUES (?,?,?,?,?,?,?,?,NULL)",
            (key, seat, salt, device_hash, now, now, None, None),
        )

    def _grant(self, key: str, seat: int, pk: str, **kw) -> str:
        return lic.issue_grant(self._row(key), seat, pk, **kw)

    def _voice(self, key: str, headers: dict | None = None):
        h = {"X-Licence-Key": key}
        if headers:
            h.update(headers)
        return self.client.get("/api/voice/voices", headers=h)

    def _sync(self, key: str, headers: dict | None = None):
        h = {"X-Licence-Key": key}
        if headers:
            h.update(headers)
        return self.client.get("/api/sync/status", headers=h)

    # -- happy path -----------------------------------------------------------

    def test_valid_grant_is_accepted_on_voice_and_sync(self):
        key = self._licence()
        _, der, pk = _keypair()
        self._activate(key, der, seat=1)
        grant = self._grant(key, 1, pk)
        headers = {"X-Device-Public-Key": pk, "X-Opsroom-Grant": grant}
        r = self._voice(key, headers)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["ok"])
        r = self._sync(key, headers)
        self.assertEqual(r.status_code, 200, r.text)
        payload, err = lic.verify_grant(grant)
        self.assertEqual(err, "")
        self.assertEqual(payload["typ"], "grant")
        self.assertEqual(payload["seat"], 1)
        self.assertEqual(payload["kref"], licence_guard._grant_key_ref(key))
        self.assertEqual(payload["dph"], licence_guard._grant_device_hash(pk))
        self.assertLessEqual(payload["exp"] - payload["iat"], 900)

    def test_valid_grant_with_full_device_proof_is_accepted(self):
        key = self._licence()
        priv, der, pk = _keypair()
        self._activate(key, der, seat=2)
        grant = self._grant(key, 2, pk)
        headers = licence_guard.build_proof_headers(key, priv, pk)
        headers["X-Opsroom-Grant"] = grant
        r = self._voice(key, headers)
        self.assertEqual(r.status_code, 200, r.text)

    # -- grant failures -------------------------------------------------------

    def test_expired_grant_is_refused(self):
        key = self._licence()
        _, der, pk = _keypair()
        self._activate(key, der, seat=1)
        old = self._grant(key, 1, pk, now=int(time.time()) - 3600)
        r = self._voice(key, {"X-Device-Public-Key": pk, "X-Opsroom-Grant": old})
        self.assertEqual((r.status_code, r.json()["detail"]), (403, "grant_expired"))

    def test_tampered_grant_payload_or_signature_is_refused(self):
        key = self._licence()
        _, der, pk = _keypair()
        self._activate(key, der, seat=1)
        grant = self._grant(key, 1, pk)
        prefix, body, sig = grant.split(".")
        # Flip one payload character: signature must fail.
        flipped = body[:-2] + ("A" if body[-2] != "A" else "B") + body[-1]
        bad = prefix + "." + flipped + "." + sig
        r = self._voice(key, {"X-Device-Public-Key": pk, "X-Opsroom-Grant": bad})
        self.assertEqual((r.status_code, r.json()["detail"]), (403, "bad_grant"))
        # Flip one signature character.
        bad_sig = prefix + "." + body + "." + (sig[:-2] + ("A" if sig[-2] != "A" else "B") + sig[-1])
        r = self._voice(key, {"X-Device-Public-Key": pk, "X-Opsroom-Grant": bad_sig})
        self.assertEqual((r.status_code, r.json()["detail"]), (403, "bad_grant"))
        # Garbage token and non-string token.
        for token in ("not-a-token", "ORP1.abc", "ORL1." + body + "." + sig):
            r = self._voice(key, {"X-Device-Public-Key": pk, "X-Opsroom-Grant": token})
            self.assertEqual((r.status_code, r.json()["detail"]), (403, "bad_grant"), token)

    def test_grant_from_another_licence_is_refused(self):
        key = self._licence()
        other = self._licence()
        _, der, pk = _keypair()
        self._activate(key, der, seat=1)
        self._activate(other, der, seat=1)
        grant = self._grant(other, 1, pk)
        headers = {"X-Device-Public-Key": pk, "X-Opsroom-Grant": grant}
        r = self._voice(key, headers)
        self.assertEqual((r.status_code, r.json()["detail"]), (403, "bad_grant"))

    def test_grant_for_other_device_is_refused(self):
        key = self._licence()
        _, der1, pk1 = _keypair()
        _, der2, pk2 = _keypair()
        self._activate(key, der1, seat=1)
        self._activate(key, der2, seat=2)
        grant_for_pk1 = self._grant(key, 1, pk1)
        r = self._voice(key, {"X-Device-Public-Key": pk2, "X-Opsroom-Grant": grant_for_pk1})
        self.assertEqual((r.status_code, r.json()["detail"]), (403, "bad_grant"))

    def test_grant_seat_mismatch_is_refused(self):
        key = self._licence()
        _, der1, pk1 = _keypair()
        _, der2, pk2 = _keypair()
        self._activate(key, der1, seat=1)
        self._activate(key, der2, seat=2)
        grant_wrong_seat = self._grant(key, 2, pk1)
        r = self._voice(key, {"X-Device-Public-Key": pk1, "X-Opsroom-Grant": grant_wrong_seat})
        self.assertEqual((r.status_code, r.json()["detail"]), (403, "bad_grant"))

    def test_grant_without_device_header_is_refused(self):
        key = self._licence()
        _, der, pk = _keypair()
        self._activate(key, der, seat=1)
        grant = self._grant(key, 1, pk)
        r = self._voice(key, {"X-Opsroom-Grant": grant})
        self.assertEqual((r.status_code, r.json()["detail"]), (403, "bad_grant"))

    def test_grant_for_deactivated_seat_is_refused(self):
        key = self._licence()
        _, der, pk = _keypair()
        self._activate(key, der, seat=1)
        grant = self._grant(key, 1, pk)
        _db("UPDATE activations SET revoked_at=? WHERE licence_key=?", (int(time.time()), key))
        r = self._voice(key, {"X-Device-Public-Key": pk, "X-Opsroom-Grant": grant})
        self.assertEqual((r.status_code, r.json()["detail"]), (403, "not_activated"))

    def test_grant_on_revoked_licence_is_refused(self):
        key = self._licence(status="revoked")
        _, der, pk = _keypair()
        self._activate(key, der, seat=1)
        grant = self._grant(key, 1, pk)
        r = self._voice(key, {"X-Device-Public-Key": pk, "X-Opsroom-Grant": grant})
        self.assertEqual((r.status_code, r.json()["detail"]), (403, "revoked"))

    # -- modes ----------------------------------------------------------------

    def test_optional_mode_legacy_without_grant_still_works(self):
        key = self._licence()
        _, der, pk = _keypair()
        self._activate(key, der, seat=1)
        self.assertEqual(self._voice(key).status_code, 200)
        self.assertEqual(self._voice(key, {"X-Device-Public-Key": pk}).status_code, 200)

    def test_required_mode_refuses_missing_grant_and_accepts_valid(self):
        os.environ["LICENCE_GRANT_MODE"] = "required"
        key = self._licence()
        _, der, pk = _keypair()
        self._activate(key, der, seat=1)
        r = self._voice(key, {"X-Device-Public-Key": pk})
        self.assertEqual((r.status_code, r.json()["detail"]), (403, "grant_required"))
        r = self._voice(key)
        self.assertEqual((r.status_code, r.json()["detail"]), (403, "grant_required"))
        grant = self._grant(key, 1, pk)
        r = self._voice(key, {"X-Device-Public-Key": pk, "X-Opsroom-Grant": grant})
        self.assertEqual(r.status_code, 200, r.text)

    def test_off_mode_ignores_grant_header(self):
        os.environ["LICENCE_GRANT_MODE"] = "off"
        key = self._licence()
        _, der, pk = _keypair()
        self._activate(key, der, seat=1)
        r = self._voice(key, {"X-Device-Public-Key": pk, "X-Opsroom-Grant": "garbage"})
        self.assertEqual(r.status_code, 200, r.text)

    def test_grant_mode_values(self):
        self.assertEqual(licence_guard.grant_mode(), "optional")
        for raw, expected in (("required", "required"), ("off", "off"), ("optional", "optional"),
                              ("bogus", "optional"), ("  REQUIRED ", "required")):
            os.environ["LICENCE_GRANT_MODE"] = raw
            self.assertEqual(licence_guard.grant_mode(), expected, raw)

    # -- payload helper -------------------------------------------------------

    def test_verify_grant_payload_flag_and_plan_checks(self):
        key = self._licence(flags=("pro.voice.cloud",))
        _, der, pk = _keypair()
        self._activate(key, der, seat=1)
        row = self._row(key)
        act = _db("SELECT * FROM activations WHERE licence_key=?", (key,))[0]
        payload, _ = lic.verify_grant(self._grant(key, 1, pk))
        self.assertEqual(payload["flags"], ["pro.voice.cloud"])
        # Required flag is in the grant.
        self.assertIsNone(licence_guard.verify_grant_payload(
            payload, licence_key=key, licence_id=row["licence_id"], plan="pro",
            licence_flags=["pro.voice.cloud"], required_flags=("pro.voice.cloud",),
            require_pro=False, device_public_key=pk, activation_row=act,
        ))
        # Required flag missing from the grant.
        self.assertEqual(licence_guard.verify_grant_payload(
            payload, licence_key=key, licence_id=row["licence_id"], plan="pro",
            licence_flags=["pro.voice.cloud", "pro.career"], required_flags=("pro.career",),
            require_pro=False, device_public_key=pk, activation_row=act,
        ), "flag_off")
        # Bad type / version.
        self.assertEqual(licence_guard.verify_grant_payload(
            {**payload, "typ": "licence"}, licence_key=key, licence_id=row["licence_id"], plan="pro",
            licence_flags=["pro.voice.cloud"], required_flags=(), require_pro=False,
            device_public_key=pk, activation_row=act,
        ), "bad_grant")


if __name__ == "__main__":
    unittest.main(verbosity=2)


def test_grant_mode_reads_mounted_env_file(tmp_path, monkeypatch):
    """LICENCE_GRANT_MODE can come from the mounted env file without a rebuild."""
    import licence_guard

    env_file = tmp_path / "host.env"
    env_file.write_text("# comment\nFOO=bar\nLICENCE_GRANT_MODE=required\n", encoding="utf-8")
    monkeypatch.delenv("LICENCE_GRANT_MODE", raising=False)
    monkeypatch.setenv("SERVER_ENV_FILE", str(env_file))
    assert licence_guard.grant_mode() == "required"
    env_file.write_text("LICENCE_GRANT_MODE='off'\n", encoding="utf-8")
    assert licence_guard.grant_mode() == "off"
    env_file.write_text("LICENCE_GRANT_MODE=bogus\n", encoding="utf-8")
    assert licence_guard.grant_mode() == "optional"
    monkeypatch.setenv("LICENCE_GRANT_MODE", "required")
    assert licence_guard.grant_mode() == "required"
    monkeypatch.delenv("LICENCE_GRANT_MODE", raising=False)
    monkeypatch.setenv("SERVER_ENV_FILE", str(tmp_path / "missing.env"))
    assert licence_guard.grant_mode() == "optional"
