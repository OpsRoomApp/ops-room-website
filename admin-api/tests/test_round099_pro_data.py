"""Round 0.99.0 tests: server-checked integrity reports and the sealed Pro data vault.

Run alone: cd opsroom-website/admin-api && python -m pytest tests/test_round099_pro_data.py -q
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

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

TMP = Path(tempfile.mkdtemp(prefix="opsroom-r099-tests-"))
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
os.environ.pop("LICENCE_INTEGRITY_MAX_AGE_SECONDS", None)
os.environ.pop("OPSROOM_ALLOWED_BUILDS", None)
os.environ.pop("OPSROOM_ALLOWED_BUILDS_FILE", None)
for _name in (
    "LICENCE_ABUSE_IP_LIMIT_10MIN",
    "LICENCE_ABUSE_DEVICES_24H",
    "LICENCE_ABUSE_CHURN_LIMIT_10MIN",
    "LICENCE_ABUSE_VFAIL_LIMIT_5MIN",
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

BUILD = {
    "version": "0.99.0-test",
    "opsroom_dll_sha256": "1" * 64,
    "windows_dll_sha256": "2" * 64,
    "native_core_sha256": "3" * 64,
}
ALL_FLAGS = (
    "pro.theme_packs",
    "pro.career",
    "pro.cloud_logbook",
    "pro.first_officer",
)


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64u_dec(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _db(sql: str, params: tuple = ()) -> None:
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


def _reset(allowed: bool = True) -> None:
    lic.reset_for_tests()
    for table in ("activations", "licences", "licence_alerts", "licence_challenges", "licence_telemetry", "sync_records"):
        try:
            _db(f"DELETE FROM {table}")
        except sqlite3.Error:
            pass
    if allowed:
        os.environ["OPSROOM_ALLOWED_BUILDS"] = json.dumps([BUILD])
    else:
        os.environ.pop("OPSROOM_ALLOWED_BUILDS", None)
    os.environ.pop("LICENCE_INTEGRITY_MAX_AGE_SECONDS", None)


def _add(key: str, licence_id: str, flags=ALL_FLAGS, seats: int = 6, plan: str = "pro",
         expires_in: int = 86400 * 30, status: str = "active") -> None:
    now = int(time.time())
    _db(
        "INSERT INTO licences(licence_key, licence_id, plan, flags, seats, status, created_at, expires_at, note) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (key, licence_id, plan, json.dumps(list(flags)), seats, status, now, now + expires_in, "r099 test"),
    )


def _device():
    priv = ec.generate_private_key(ec.SECP256R1())
    der = priv.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return priv, _b64u(der)


def _activate(key: str, pub: str):
    return client.post("/api/licence/activate", json={"key": key, "device_public_key": pub, "app_version": "0.99.0"})


def _sign(priv, text: str) -> str:
    return _b64u(priv.sign(text.encode("ascii"), ec.ECDSA(hashes.SHA256())))


def _integrity_body(priv, key: str, pub: str, *, report=None, ok: bool = True, timestamp=None, nonce=None) -> dict:
    ts = str(int(time.time()) if timestamp is None else timestamp)
    n = _b64u(os.urandom(24)) if nonce is None else nonce
    rep = {
        "opsroom_dll_sha256": BUILD["opsroom_dll_sha256"],
        "windows_dll_sha256": BUILD["windows_dll_sha256"],
        "native_core_sha256": BUILD["native_core_sha256"],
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
    )
    return {
        "key": key,
        "device_public_key": pub,
        "timestamp": ts,
        "nonce": n,
        "signature": _sign(priv, msg),
        "app_version": "0.99.0",
        "report": rep,
    }


def _post_integrity(priv, key: str, pub: str, **kw):
    return client.post("/api/licence/integrity", json=_integrity_body(priv, key, pub, **kw))


def _grant_body(priv, key: str, pub: str, nonce=None) -> dict:
    ts = str(int(time.time()))
    n = _b64u(os.urandom(24)) if nonce is None else nonce
    return {
        "key": key,
        "device_public_key": pub,
        "timestamp": ts,
        "nonce": n,
        "signature": _sign(priv, "OR-Grant\n" + key + "\n" + pub + "\n" + ts + "\n" + n),
    }


def _grant(priv, key: str, pub: str) -> str:
    r = client.post("/api/licence/grant", json=_grant_body(priv, key, pub))
    assert r.status_code == 200, r.text
    return r.json()["grant"]


def _data_body(priv, key: str, pub: str, dataset: str, *, nonce=None, timestamp=None) -> dict:
    ts = str(int(time.time()) if timestamp is None else timestamp)
    n = _b64u(os.urandom(24)) if nonce is None else nonce
    return {
        "key": key,
        "device_public_key": pub,
        "timestamp": ts,
        "nonce": n,
        "dataset": dataset,
        "signature": _sign(priv, "OR-Data\n" + key + "\n" + pub + "\n" + ts + "\n" + n + "\n" + dataset),
    }


def _data(priv, key: str, pub: str, dataset: str, grant: str | None, **kw):
    headers = {"X-Opsroom-Grant": grant} if grant is not None else {}
    return client.post("/api/licence/data", json=_data_body(priv, key, pub, dataset, **kw), headers=headers)


def _decrypt(grant: str, dataset: str, body: dict):
    key = lic._pro_data_key(grant)
    ct = _b64u_dec(body["ciphertext"])
    nonce = _b64u_dec(body["nonce"])
    plain = AESGCM(key).decrypt(nonce, ct, dataset.encode("ascii"))
    return json.loads(plain.decode("utf-8"))


def _sync_table() -> None:
    _db(
        "CREATE TABLE IF NOT EXISTS sync_records ("
        "licence_id TEXT NOT NULL, kind TEXT NOT NULL, record_id TEXT NOT NULL, "
        "version INTEGER NOT NULL, updated_at TEXT NOT NULL, deleted INTEGER NOT NULL DEFAULT 0, "
        "payload_json TEXT, replaced_at TEXT, PRIMARY KEY (licence_id, kind, record_id))"
    )


def _sync(kind: str, record_id: str, payload, licence_id: str = "lic-r099-pro", version: int = 1) -> None:
    _sync_table()
    _db(
        "INSERT OR REPLACE INTO sync_records(licence_id, kind, record_id, version, updated_at, deleted, payload_json, replaced_at) "
        "VALUES (?,?,?,?,?,?,?,NULL)",
        (licence_id, kind, record_id, version, "2026-12-29T12:00:00Z", 0, json.dumps(payload)),
    )


class Base(unittest.TestCase):
    def setUp(self):
        _reset()
        self.key = lic.generate_key()
        _add(self.key, "lic-r099-pro")
        self.priv, self.pub = _device()
        self.assertTrue(200 == _activate(self.key, self.pub).status_code)

    def tearDown(self):
        os.environ.pop("OPSROOM_ALLOWED_BUILDS", None)
        os.environ.pop("OPSROOM_ALLOWED_BUILDS_FILE", None)


class IntegrityTests(Base):
    def test_good_report_is_accepted_and_stored(self):
        r = _post_integrity(self.priv, self.key, self.pub)
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertTrue(body["ok"] and body["build_ok"] and body["integrity_ok"])
        self.assertEqual(body["next_after_seconds"], 600)
        row = _db_one("SELECT integrity_ok, integrity_at, integrity_build FROM activations WHERE licence_key=?", (self.key,))
        self.assertEqual(row["integrity_ok"], 1)
        self.assertIsNotNone(row["integrity_at"])
        self.assertEqual(row["integrity_build"], BUILD["opsroom_dll_sha256"])

    def test_bad_build_hash_is_refused_and_stored_as_failed(self):
        r = _post_integrity(self.priv, self.key, self.pub, report={"opsroom_dll_sha256": "f" * 64})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "build_mismatch")
        row = _db_one("SELECT integrity_ok FROM activations WHERE licence_key=?", (self.key,))
        self.assertEqual(row["integrity_ok"], 0)

    def test_reported_check_failure_is_refused(self):
        r = _post_integrity(self.priv, self.key, self.pub, report={"tamper_ok": False})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "integrity_failed")
        row = _db_one("SELECT integrity_ok FROM activations WHERE licence_key=?", (self.key,))
        self.assertEqual(row["integrity_ok"], 0)

    def test_tampered_signature_is_refused_before_storage(self):
        body = _integrity_body(self.priv, self.key, self.pub)
        body["signature"] = _b64u(os.urandom(70))
        r = client.post("/api/licence/integrity", json=body)
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json()["error"], "bad_signature")
        row = _db_one("SELECT integrity_at FROM activations WHERE licence_key=?", (self.key,))
        self.assertIsNone(row["integrity_at"])

    def test_signed_ok_flag_cannot_be_flipped_after_signing(self):
        body = _integrity_body(self.priv, self.key, self.pub, ok=True)
        body["report"]["tamper_ok"] = False
        r = client.post("/api/licence/integrity", json=body)
        self.assertEqual(r.status_code, 401)

    def test_replay_is_refused(self):
        body = _integrity_body(self.priv, self.key, self.pub)
        self.assertEqual(client.post("/api/licence/integrity", json=body).status_code, 200)
        r = client.post("/api/licence/integrity", json=body)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["error"], "replayed")

    def test_stale_timestamp_and_bad_shape(self):
        r = _post_integrity(self.priv, self.key, self.pub, timestamp=int(time.time()) - 900)
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json()["error"], "stale_timestamp")
        body = _integrity_body(self.priv, self.key, self.pub)
        body["report"]["native_ok"] = "yes"
        self.assertEqual(client.post("/api/licence/integrity", json=body).status_code, 400)
        body = _integrity_body(self.priv, self.key, self.pub)
        body["report"]["opsroom_dll_sha256"] = "xyz"
        self.assertEqual(client.post("/api/licence/integrity", json=body).status_code, 400)

    def test_unknown_key_revoked_and_other_device_are_uniform_revoked(self):
        p2, pub2 = _device()
        r1 = _post_integrity(p2, self.key, pub2)
        self.assertEqual(r1.status_code, 403)
        self.assertEqual(r1.json(), {"ok": False, "error": "revoked"})
        unknown = lic.generate_key()
        r2 = _post_integrity(p2, unknown, pub2)
        self.assertEqual(r2.json(), {"ok": False, "error": "revoked"})
        lic.revoke_licence(self.key)
        r3 = _post_integrity(self.priv, self.key, self.pub)
        self.assertEqual(r3.json(), {"ok": False, "error": "revoked"})

    def test_missing_or_empty_allow_list_fails_closed(self):
        _reset(allowed=False)
        key = lic.generate_key()
        _add(key, "lic-r099-nolist")
        priv, pub = _device()
        self.assertEqual(_activate(key, pub).status_code, 200)
        os.environ["OPSROOM_ALLOWED_BUILDS_FILE"] = str(TMP / "missing_builds.json")
        r = _post_integrity(priv, key, pub)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "build_mismatch")
        empty = TMP / "empty_builds.json"
        empty.write_text("[]", encoding="utf-8")
        os.environ["OPSROOM_ALLOWED_BUILDS_FILE"] = str(empty)
        r = _post_integrity(priv, key, pub)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "build_mismatch")

    def test_builds_file_is_read_when_env_is_absent(self):
        os.environ.pop("OPSROOM_ALLOWED_BUILDS", None)
        path = TMP / "builds.json"
        path.write_text(json.dumps({"builds": [BUILD]}), encoding="utf-8")
        os.environ["OPSROOM_ALLOWED_BUILDS_FILE"] = str(path)
        r = _post_integrity(self.priv, self.key, self.pub)
        self.assertEqual(r.status_code, 200, r.text)

    def test_repo_pro_builds_json_is_an_empty_list(self):
        data = json.loads((ADMIN_API / "pro_builds.json").read_text(encoding="utf-8"))
        self.assertEqual(data, [])


class GrantIntegrityTests(Base):
    def test_grant_refused_without_integrity_then_allowed_then_expired_state(self):
        r = client.post("/api/licence/grant", json=_grant_body(self.priv, self.key, self.pub))
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "integrity_required")
        self.assertEqual(_post_integrity(self.priv, self.key, self.pub).status_code, 200)
        g = client.post("/api/licence/grant", json=_grant_body(self.priv, self.key, self.pub))
        self.assertEqual(g.status_code, 200, g.text)
        # Age the stored report beyond LICENCE_INTEGRITY_MAX_AGE_SECONDS.
        _db("UPDATE activations SET integrity_at=? WHERE licence_key=?", (int(time.time()) - 700, self.key))
        g2 = client.post("/api/licence/grant", json=_grant_body(self.priv, self.key, self.pub))
        self.assertEqual(g2.status_code, 403)
        self.assertEqual(g2.json()["error"], "integrity_required")

    def test_patched_build_gets_no_grant(self):
        r = _post_integrity(self.priv, self.key, self.pub, report={"opsroom_dll_sha256": "e" * 64})
        self.assertEqual(r.status_code, 403)
        g = client.post("/api/licence/grant", json=_grant_body(self.priv, self.key, self.pub))
        self.assertEqual(g.status_code, 403)
        self.assertEqual(g.json()["error"], "integrity_required")


class DataVaultTests(Base):
    def setUp(self):
        super().setUp()
        self.assertEqual(_post_integrity(self.priv, self.key, self.pub).status_code, 200)
        self.grant_token = _grant(self.priv, self.key, self.pub)

    def test_packs_dataset_decrypts_with_grant_key(self):
        r = _data(self.priv, self.key, self.pub, "packs", self.grant_token)
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["dataset"], "packs")
        self.assertEqual(body["alg"], "A256GCM-ORP1")
        self.assertEqual(r.headers.get("cache-control"), "no-store")
        plain = _decrypt(self.grant_token, "packs", body)
        themes = {p["id"]: p for p in plain["theme_packs"]}
        self.assertEqual(set(themes), {"ocean", "ember", "violet", "rose", "forest"})
        self.assertEqual(themes["ocean"]["name"], "Ocean")
        self.assertEqual(themes["ocean"]["base"], "#2bb5ad")
        self.assertEqual(themes["forest"]["edge"], "#0c1811")
        self.assertIsInstance(plain["content_packs"], list)
        # The ciphertext is not the plaintext and no raw key/token leaks into the body.
        self.assertNotIn("Ocean", json.dumps(body))
        self.assertNotIn(self.key, json.dumps(body))

    def test_career_profiles_dataset_returns_synced_records(self):
        _sync("career", "profile", {"profile": {"name": "Line Pilot"}, "totals": {"hours": 12}})
        _sync("career_profile", "prof-2", {"name": "Cargo"})
        _sync("flight", "flight-1", {"id": "flight-1"}, licence_id="other-lic")
        r = _data(self.priv, self.key, self.pub, "career_profiles", self.grant_token)
        self.assertEqual(r.status_code, 200, r.text)
        plain = _decrypt(self.grant_token, "career_profiles", r.json())
        ids = {rec["id"] for rec in plain["records"]}
        self.assertEqual(ids, {"profile", "prof-2"})
        rec = next(x for x in plain["records"] if x["id"] == "profile")
        self.assertEqual(rec["kind"], "career")
        self.assertEqual(rec["payload"]["totals"]["hours"], 12)

    def test_logbook_dataset_returns_only_flights_of_this_licence(self):
        _sync("flight", "f1", {"id": "f1", "status": "completed"})
        _sync("flight", "f2", {"id": "f2", "status": "completed"})
        _sync("career", "profile", {"profile": {}})
        _sync("flight", "fx", {"id": "fx"}, licence_id="other-lic")
        r = _data(self.priv, self.key, self.pub, "logbook", self.grant_token)
        self.assertEqual(r.status_code, 200, r.text)
        plain = _decrypt(self.grant_token, "logbook", r.json())
        ids = {rec["id"] for rec in plain["records"]}
        self.assertEqual(ids, {"f1", "f2"})

    def test_missing_grant_is_refused(self):
        r = _data(self.priv, self.key, self.pub, "packs", None)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "grant_required")

    def test_tampered_or_foreign_grant_is_refused(self):
        parts = self.grant_token.split(".")
        payload = json.loads(_b64u_dec(parts[1]))
        payload["flags"] = payload["flags"] + ["pro.theme_packs"]
        forged = "ORP1." + _b64u(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()) + "." + parts[2]
        r = _data(self.priv, self.key, self.pub, "packs", forged)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "bad_grant")
        r = _data(self.priv, self.key, self.pub, "packs", "ORP1.garbage.sig")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "bad_grant")

    def test_expired_grant_is_refused(self):
        old = lic.issue_grant(
            {"licence_key": self.key, "licence_id": "lic-r099-pro", "plan": "pro",
             "flags": json.dumps(list(ALL_FLAGS)), "expires_at": int(time.time()) + 3600},
            1, self.pub, ttl=60, now=int(time.time()) - 120,
        )
        r = _data(self.priv, self.key, self.pub, "packs", old)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "grant_expired")

    def test_grant_of_another_device_or_licence_is_refused(self):
        p2, pub2 = _device()
        self.assertEqual(_activate(self.key, pub2).status_code, 200)
        self.assertEqual(_post_integrity(p2, self.key, pub2).status_code, 200)
        r = _data(p2, self.key, pub2, "packs", self.grant_token)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "bad_grant")
        # Grant for another licence used with this licence key.
        other = lic.generate_key()
        _add(other, "lic-r099-other")
        p3, pub3 = _device()
        self.assertEqual(_activate(other, pub3).status_code, 200)
        self.assertEqual(_post_integrity(p3, other, pub3).status_code, 200)
        other_grant = _grant(p3, other, pub3)
        r2 = _data(self.priv, self.key, self.pub, "packs", other_grant)
        self.assertEqual(r2.status_code, 403)
        self.assertEqual(r2.json()["error"], "bad_grant")

    def test_missing_required_flag_is_refused(self):
        key = lic.generate_key()
        _add(key, "lic-r099-nocareer", flags=("pro.theme_packs",))
        priv, pub = _device()
        self.assertEqual(_activate(key, pub).status_code, 200)
        self.assertEqual(_post_integrity(priv, key, pub).status_code, 200)
        tok = _grant(priv, key, pub)
        ok = _data(priv, key, pub, "packs", tok)
        self.assertEqual(ok.status_code, 200, ok.text)
        denied = _data(priv, key, pub, "career_profiles", tok)
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(denied.json()["error"], "pro_required")

    def test_free_user_gets_no_grant_and_no_data(self):
        free = lic.generate_key()
        _add(free, "lic-r099-free", flags=(), plan="free")
        priv, pub = _device()
        self.assertEqual(_activate(free, pub).status_code, 200)
        self.assertEqual(_post_integrity(priv, free, pub).status_code, 200)
        g = client.post("/api/licence/grant", json=_grant_body(priv, free, pub))
        self.assertEqual(g.status_code, 403)
        self.assertEqual(g.json()["error"], "pro_required")
        d = _data(priv, free, pub, "packs", self.grant_token)
        self.assertEqual(d.status_code, 403)

    def test_grant_does_not_decrypt_after_integrity_expires(self):
        _db("UPDATE activations SET integrity_at=? WHERE licence_key=?", (int(time.time()) - 700, self.key))
        r = _data(self.priv, self.key, self.pub, "packs", self.grant_token)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "integrity_required")

    def test_device_signature_nonce_and_staleness(self):
        body = _data_body(self.priv, self.key, self.pub, "packs")
        body["signature"] = _b64u(os.urandom(70))
        r = client.post("/api/licence/data", json=body, headers={"X-Opsroom-Grant": self.grant_token})
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json()["error"], "bad_signature")
        body = _data_body(self.priv, self.key, self.pub, "packs")
        body["signature"] = _sign(self.priv, "OR-Data\n" + self.key + "\n" + self.pub + "\n" + body["timestamp"] + "\n" + body["nonce"] + "\nlogbook")
        r = client.post("/api/licence/data", json=body, headers={"X-Opsroom-Grant": self.grant_token})
        self.assertEqual(r.status_code, 401)
        stale = _data_body(self.priv, self.key, self.pub, "packs", timestamp=int(time.time()) - 900)
        r = client.post("/api/licence/data", json=stale, headers={"X-Opsroom-Grant": self.grant_token})
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json()["error"], "stale_timestamp")
        body = _data_body(self.priv, self.key, self.pub, "packs")
        headers = {"X-Opsroom-Grant": self.grant_token}
        self.assertEqual(client.post("/api/licence/data", json=body, headers=headers).status_code, 200)
        replay = client.post("/api/licence/data", json=body, headers=headers)
        self.assertEqual(replay.status_code, 409)
        self.assertEqual(replay.json()["error"], "replayed")

    def test_unknown_dataset_is_bad_request(self):
        r = _data(self.priv, self.key, self.pub, "secrets", self.grant_token)
        self.assertEqual(r.status_code, 400)

    def test_wrong_ciphertext_key_fails(self):
        r = _data(self.priv, self.key, self.pub, "packs", self.grant_token)
        body = r.json()
        other_key = lic._pro_data_key(self.grant_token + "x")
        nonce = _b64u_dec(body["nonce"])
        ct = _b64u_dec(body["ciphertext"])
        with self.assertRaises(Exception):
            AESGCM(other_key).decrypt(nonce, ct, b"packs")

    def test_revoked_licence_kills_grant_at_once(self):
        self.assertTrue(lic.revoke_licence(self.key))
        r = _data(self.priv, self.key, self.pub, "packs", self.grant_token)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "revoked")

    def test_deactivated_seat_is_refused(self):
        self.assertEqual(
            client.post("/api/licence/deactivate", json={"key": self.key, "device_public_key": self.pub}).status_code,
            200,
        )
        r = _data(self.priv, self.key, self.pub, "packs", self.grant_token)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "not_activated")


class NoLeakTests(Base):
    def test_integrity_and_data_logs_mask_key_and_hide_tokens(self):
        import logging

        _reset()
        key = lic.generate_key()
        _add(key, "lic-r099-leak")
        priv, pub = _device()
        self.assertEqual(_activate(key, pub).status_code, 200)
        with self.assertLogs("opsroom.licence", level="WARNING") as logs:
            bad = _integrity_body(priv, key, pub, report={"opsroom_dll_sha256": "d" * 64})
            client.post("/api/licence/integrity", json=bad)
            good = _post_integrity(priv, key, pub)
            self.assertEqual(good.status_code, 200)
            grant = _grant(priv, key, pub)
            self.assertEqual(_data(priv, key, pub, "packs", None).status_code, 403)
        text = "\n".join(logs.output)
        self.assertNotIn(key, text)
        self.assertIn(key[-4:], text)
        self.assertNotIn("ORP1", text)
        self.assertNotIn("ORC1", text)
        self.assertNotIn("ORL1", text)
        self.assertNotIn(priv.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo).hex(), text)
        self.assertNotIn(grant.split(".")[1], text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
