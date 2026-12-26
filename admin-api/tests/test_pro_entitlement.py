"""Tests for the shared Pro endpoint entitlement guard (round 0.57.0).

Covers app_voice, app_sync, app_live, app_provotes and licence_guard:
seat enforcement (activation required), Pro flag entitlement, device proof
signature / timestamp / nonce replay, LICENCE_DEVICE_PROOF modes and the
failure rate limiter.

Run:  cd opsroom-website/admin-api && python tests/test_pro_entitlement.py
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

# Use a throwaway licence DB before importing the API modules (app_provotes
# reads LICENCE_DB_PATH at import time for its default DB_PATH).
_BOOT_DIR = Path(tempfile.mkdtemp(prefix="pro-guard-boot-"))
os.environ["LICENCE_DB_PATH"] = str(_BOOT_DIR / "licences.sqlite3")
os.environ["ADMIN_API_TOKEN"] = "admin-test-token-052"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402

import app_live  # noqa: E402
import app_provotes as apv  # noqa: E402
import app_sync  # noqa: E402
import app_voice as av  # noqa: E402
import licence_guard  # noqa: E402


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _keypair():
    private = ec.generate_private_key(ec.SECP256R1())
    der = private.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return private, der, _b64u(der)


class GuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = FastAPI()
        cls.app.include_router(av.router)
        cls.app.include_router(app_sync.router)
        cls.app.include_router(app_live.router)
        cls.app.include_router(apv.router)

    def setUp(self):
        licence_guard.reset_for_tests()
        self._limit_ip = licence_guard._fail_ip.limit
        self._limit_key = licence_guard._fail_key.limit
        licence_guard._fail_ip.limit = licence_guard.FAIL_LIMIT
        licence_guard._fail_key.limit = licence_guard.FAIL_LIMIT
        os.environ.pop("LICENCE_DEVICE_PROOF", None)
        self.tmp = Path(tempfile.mkdtemp(prefix="pro-guard-"))
        self.db = self.tmp / "licences.sqlite3"
        os.environ["LICENCE_DB_PATH"] = str(self.db)
        apv.DB_PATH = self.db
        conn = sqlite3.connect(str(self.db))
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS licences (
                licence_key TEXT PRIMARY KEY,
                licence_id  TEXT NOT NULL UNIQUE,
                plan        TEXT NOT NULL DEFAULT 'pro',
                flags       TEXT NOT NULL DEFAULT '[]',
                seats       INTEGER NOT NULL DEFAULT 2,
                status      TEXT NOT NULL DEFAULT 'active',
                created_at  INTEGER NOT NULL,
                expires_at  INTEGER NOT NULL,
                note        TEXT
            );
            CREATE TABLE IF NOT EXISTS activations (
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
            """
        )
        conn.commit()
        conn.close()
        apv.init_db(self.db)
        self.client = TestClient(self.app)
        self._n = 0

    def tearDown(self):
        licence_guard.reset_for_tests()
        licence_guard._fail_ip.limit = self._limit_ip
        licence_guard._fail_key.limit = self._limit_key
        os.environ.pop("LICENCE_DEVICE_PROOF", None)

    # -- fixtures -------------------------------------------------------------

    def _licence(self, flags=("pro.first_officer", "pro.voice.cloud"), plan="pro", status="active", expires_in=86400):
        self._n += 1
        key = "OR-T%03d-0000-0000-%04d" % (self._n, self._n)
        now = int(time.time())
        conn = sqlite3.connect(str(self.db))
        conn.execute(
            "INSERT INTO licences(licence_key, licence_id, plan, flags, seats, status, created_at, expires_at) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (key, "lic_%s" % key.lower().replace("-", "_"), plan, json.dumps(list(flags)), 2, status, now, now + expires_in),
        )
        conn.commit()
        conn.close()
        return key

    def _activate(self, key, der: bytes, seat: int = 1):
        salt = ("%032x" % (self._n * 7919 + seat))[:32]
        device_hash = hashlib.sha256(bytes.fromhex(salt) + der).hexdigest()
        now = int(time.time())
        conn = sqlite3.connect(str(self.db))
        conn.execute(
            "INSERT OR REPLACE INTO activations(licence_key, seat_index, device_salt, device_hash, activated_at, "
            "last_check_at, nonce, nonce_issued_at, revoked_at) VALUES (?,?,?,?,?,?,?,?,NULL)",
            (key, seat, salt, device_hash, now, now, None, None),
        )
        conn.commit()
        conn.close()

    def _voice(self, key, headers=None):
        h = {"X-Licence-Key": key}
        if headers:
            h.update(headers)
        return self.client.get("/api/voice/voices", headers=h)

    def _proof(self, key, private, pk_b64u, **kw):
        return licence_guard.build_proof_headers(key, private, pk_b64u, **kw)

    # -- seat enforcement -----------------------------------------------------

    def test_valid_active_licence_with_activation_is_allowed(self):
        key = self._licence()
        _, der, _ = _keypair()
        self._activate(key, der)
        r = self._voice(key)
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["ok"])

    def test_licence_without_activation_is_refused(self):
        key = self._licence()
        r = self._voice(key)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["detail"], "not_activated")

    def test_revoked_activation_is_refused(self):
        key = self._licence()
        _, der, _ = _keypair()
        self._activate(key, der)
        conn = sqlite3.connect(str(self.db))
        conn.execute("UPDATE activations SET revoked_at=? WHERE licence_key=?", (int(time.time()), key))
        conn.commit()
        conn.close()
        r = self._voice(key)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["detail"], "not_activated")

    def test_revoked_expired_invalid_key_are_refused(self):
        revoked = self._licence(status="revoked")
        expired = self._licence(expires_in=-10)
        _, der, _ = _keypair()
        for k in (revoked, expired):
            self._activate(k, der)
        r = self._voice(revoked)
        self.assertEqual((r.status_code, r.json()["detail"]), (403, "revoked"))
        r = self._voice(expired)
        self.assertEqual((r.status_code, r.json()["detail"]), (403, "expired"))
        r = self._voice("OR-NOPE-0000-0000-0000")
        self.assertEqual((r.status_code, r.json()["detail"]), (403, "invalid_key"))
        r = self.client.get("/api/voice/voices")
        self.assertEqual(r.status_code, 403)

    def test_missing_flag_is_refused(self):
        key = self._licence(flags=("pro.cloud_logbook",))
        _, der, _ = _keypair()
        self._activate(key, der)
        r = self._voice(key)
        self.assertEqual((r.status_code, r.json()["detail"]), (403, "flag_off"))

    # -- device proof ---------------------------------------------------------

    def test_valid_proof_is_accepted(self):
        key = self._licence()
        priv, der, pk = _keypair()
        self._activate(key, der)
        r = self._voice(key, self._proof(key, priv, pk))
        self.assertEqual(r.status_code, 200)

    def test_proof_bad_signature_is_refused(self):
        key = self._licence()
        priv, der, pk = _keypair()
        self._activate(key, der)
        headers = self._proof(key, priv, pk)
        # Sign with a different key so the signature cannot verify.
        other_priv, _, _ = _keypair()
        headers["X-Licence-Signature"] = self._proof(key, other_priv, pk)["X-Licence-Signature"]
        r = self._voice(key, headers)
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json()["detail"], "bad_signature")

    def test_proof_replayed_nonce_is_refused(self):
        key = self._licence()
        priv, der, pk = _keypair()
        self._activate(key, der)
        headers = self._proof(key, priv, pk)
        self.assertEqual(self._voice(key, headers).status_code, 200)
        r = self._voice(key, headers)
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json()["detail"], "replay")

    def test_proof_stale_timestamp_is_refused(self):
        key = self._licence()
        priv, der, pk = _keypair()
        self._activate(key, der)
        headers = self._proof(key, priv, pk, timestamp=int(time.time()) - 3600)
        r = self._voice(key, headers)
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json()["detail"], "stale_timestamp")

    def test_proof_device_key_not_matching_activation_is_refused(self):
        key = self._licence()
        priv, der, pk = _keypair()
        self._activate(key, der)
        other_priv, _, other_pk = _keypair()
        headers = self._proof(key, other_priv, other_pk)
        r = self._voice(key, headers)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["detail"], "not_activated")

    def test_partial_proof_headers_are_refused(self):
        key = self._licence()
        priv, der, pk = _keypair()
        self._activate(key, der)
        headers = self._proof(key, priv, pk)
        del headers["X-Licence-Signature"]
        r = self._voice(key, headers)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["detail"], "bad_device_proof")

    def test_required_mode_refuses_missing_proof_and_accepts_valid(self):
        key = self._licence()
        priv, der, pk = _keypair()
        self._activate(key, der)
        os.environ["LICENCE_DEVICE_PROOF"] = "required"
        r = self._voice(key)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["detail"], "device_proof_required")
        r = self._voice(key, self._proof(key, priv, pk))
        self.assertEqual(r.status_code, 200)

    def test_optional_mode_allows_missing_proof(self):
        key = self._licence()
        _, der, _ = _keypair()
        self._activate(key, der)
        os.environ["LICENCE_DEVICE_PROOF"] = "optional"
        self.assertEqual(self._voice(key).status_code, 200)

    def test_off_mode_keeps_seat_check_but_ignores_proof(self):
        key = self._licence()
        os.environ["LICENCE_DEVICE_PROOF"] = "off"
        # Seat check still refuses a licence with no activation.
        r = self._voice(key)
        self.assertEqual((r.status_code, r.json()["detail"]), (403, "not_activated"))
        _, der, _ = _keypair()
        self._activate(key, der)
        bad_headers = {
            "X-Device-Public-Key": "bad",
            "X-Licence-Timestamp": "0",
            "X-Licence-Nonce": "bad",
            "X-Licence-Signature": "bad",
        }
        self.assertEqual(self._voice(key, bad_headers).status_code, 200)

    # -- sync / live ----------------------------------------------------------

    def test_sync_requires_activation_and_flag(self):
        key = self._licence(flags=("pro.cloud_logbook",))
        _, der, _ = _keypair()
        self._activate(key, der)
        r = self.client.get("/api/sync/status", headers={"X-Licence-Key": key})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["ok"])

        no_seat = self._licence(flags=("pro.cloud_logbook",))
        r = self.client.get("/api/sync/status", headers={"X-Licence-Key": no_seat})
        self.assertEqual((r.status_code, r.json()["detail"]), (403, "not_activated"))

        wrong_flag = self._licence(flags=("pro.career",))
        self._activate(wrong_flag, der)
        r = self.client.get("/api/sync/status", headers={"X-Licence-Key": wrong_flag})
        self.assertEqual((r.status_code, r.json()["detail"]), (403, "flag_off"))

    def test_live_requires_activation_and_flag(self):
        key = self._licence(flags=("pro.streamer_kit",))
        _, der, _ = _keypair()
        self._activate(key, der)
        r = self.client.post("/api/live/pages", headers={"X-Licence-Key": key}, json={})
        # Auth passed: the request reaches payload validation (400), not 403.
        self.assertEqual(r.status_code, 400)

        no_seat = self._licence(flags=("pro.streamer_kit",))
        r = self.client.post("/api/live/pages", headers={"X-Licence-Key": no_seat}, json={})
        self.assertEqual((r.status_code, r.json()["detail"]), (403, "not_activated"))

        wrong_flag = self._licence(flags=("pro.career",))
        self._activate(wrong_flag, der)
        r = self.client.post("/api/live/pages", headers={"X-Licence-Key": wrong_flag}, json={})
        self.assertEqual((r.status_code, r.json()["detail"]), (403, "flag_off"))

    # -- pro roadmap votes ----------------------------------------------------

    def test_provotes_requires_pro_licence_and_bound_device(self):
        free = self._licence(plan="free", flags=())
        _, der, pk = _keypair()
        self._activate(free, der)
        r = self.client.get("/api/pro/roadmap/me", headers={"X-Licence-Key": free, "X-Device-Public-Key": pk})
        self.assertEqual((r.status_code, r.json()["error"]), (403, "flag_off"))

        pro = self._licence(plan="pro", flags=("pro.career",))
        self._activate(pro, der)
        r = self.client.get("/api/pro/roadmap/me", headers={"X-Licence-Key": pro, "X-Device-Public-Key": pk})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["ok"])

        # Missing device key header.
        r = self.client.get("/api/pro/roadmap/me", headers={"X-Licence-Key": pro})
        self.assertEqual((r.status_code, r.json()["error"]), (400, "bad_request"))

        # Other device than the activated seat.
        other_priv, _, other_pk = _keypair()
        r = self.client.get("/api/pro/roadmap/me", headers={"X-Licence-Key": pro, "X-Device-Public-Key": other_pk})
        self.assertEqual((r.status_code, r.json()["error"]), (403, "not_activated"))

        # Unactivated Pro licence.
        pro_no_seat = self._licence(plan="pro", flags=("pro.career",))
        r = self.client.get(
            "/api/pro/roadmap/me", headers={"X-Licence-Key": pro_no_seat, "X-Device-Public-Key": pk}
        )
        self.assertEqual((r.status_code, r.json()["error"]), (403, "not_activated"))

    def test_pro_roadmap_public_list_stays_public(self):
        r = self.client.get("/api/pro/roadmap")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["ok"])

    # -- rate limiting --------------------------------------------------------

    def test_failed_auth_is_rate_limited(self):
        licence_guard._fail_ip.limit = 3
        licence_guard._fail_key.limit = 100
        for _ in range(3):
            r = self._voice("OR-NOPE-0000-0000-0001")
            self.assertEqual(r.status_code, 403)
        r = self._voice("OR-NOPE-0000-0000-0002")
        self.assertEqual(r.status_code, 429)
        self.assertEqual(r.json()["detail"], "rate_limited")
        self.assertEqual(r.headers.get("retry-after"), "60")

    def test_successful_calls_are_not_failure_counted(self):
        key = self._licence()
        _, der, _ = _keypair()
        self._activate(key, der)
        licence_guard._fail_ip.limit = 2
        for _ in range(5):
            self.assertEqual(self._voice(key).status_code, 200)


if __name__ == "__main__":
    unittest.main(verbosity=2)
