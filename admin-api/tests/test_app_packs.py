"""Tests for the content packs API (admin-api/app_packs.py) and the pack builder
(opsroom-website/tools/pack_builder.py), round 0.58.0.

Run:  cd opsroom-website/admin-api && python tests/test_app_packs.py
"""

from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
import os
import sqlite3
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

_BOOT_DIR = Path(tempfile.mkdtemp(prefix="packs-boot-"))
os.environ["LICENCE_DB_PATH"] = str(_BOOT_DIR / "licences.sqlite3")
os.environ["PACKS_DIR"] = str(_BOOT_DIR / "packs")
os.environ["PACK_URL_SECRET"] = "test-pack-url-secret-058"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402

import app_licences  # noqa: E402
import app_packs  # noqa: E402
import licence_guard  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("pack_builder", REPO / "tools" / "pack_builder.py")
pack_builder = importlib.util.module_from_spec(_spec)
assert _spec and _spec.loader
_spec.loader.exec_module(pack_builder)  # type: ignore[union-attr]

KEY = "OR-PACK-TEST-0001-0002"
FREE_ID = "default-announcements"
PRO_ID = "airline-bg"


def _keypair():
    private = ec.generate_private_key(ec.SECP256R1())
    der = private.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return private, der


class PacksTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = FastAPI()
        cls.app.include_router(app_packs.router)
        cls.client = TestClient(cls.app)

    def setUp(self):
        app_packs.reset_for_tests()
        licence_guard.reset_for_tests()
        self.tmp = Path(tempfile.mkdtemp(prefix="packs-case-"))
        self.packs_dir = self.tmp / "packs"
        self.packs_dir.mkdir()
        os.environ["PACKS_DIR"] = str(self.packs_dir)
        os.environ["PACK_URL_SECRET"] = "test-pack-url-secret-058"
        os.environ["LICENCE_DEVICE_PROOF"] = "optional"
        db = self.tmp / "licences.sqlite3"
        os.environ["LICENCE_DB_PATH"] = str(db)
        app_licences.init_db(db)
        # Two real zips in the packs folder.
        for fname, pid, tier in (
            ("default-announcements-1.0.0.zip", FREE_ID, "free"),
            ("airline-bg-1.2.0.zip", PRO_ID, "pro"),
        ):
            path = self.packs_dir / fname
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("readme.txt", pid)
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
            self._add_manifest_entry(
                {
                    "id": pid, "name": pid, "summary": "s", "version": fname.split("-")[-1].replace(".zip", ""),
                    "file": fname, "size": path.stat().st_size, "sha256": sha,
                    "tier": tier, "rights": "owned", "updated_at": "2026-12-26T00:00:00Z",
                }
            )

    def _add_manifest_entry(self, entry):
        path = self.packs_dir / "manifest.json"
        data = json.loads(path.read_text()) if path.exists() else {"packs": []}
        data["packs"] = [p for p in data["packs"] if p["id"] != entry["id"]] + [entry]
        path.write_text(json.dumps(data))

    def _licence(self, key=KEY, status="active", flags=("pro.career",), plan="pro", expires=None, activate=True):
        db = Path(os.environ["LICENCE_DB_PATH"])
        conn = sqlite3.connect(str(db))
        now = int(time.time())
        conn.execute(
            "INSERT OR REPLACE INTO licences(licence_key, licence_id, plan, flags, seats, status, created_at, expires_at, note) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (key, "lic-" + key[-8:], plan, json.dumps(list(flags)), 2, status, now - 10,
             int(expires if expires is not None else now + 86400), ""),
        )
        conn.execute("DELETE FROM activations WHERE licence_key=?", (key,))
        dev_headers = {}
        if activate:
            private, der = _keypair()
            salt = "00112233445566778899aabbccddeeff"
            device_hash = hashlib.sha256(bytes.fromhex(salt) + der).hexdigest()
            conn.execute(
                "INSERT INTO activations(licence_key, seat_index, device_salt, device_hash, activated_at, revoked_at) "
                "VALUES (?,?,?,?,?,NULL)",
                (key, 1, salt, device_hash, now),
            )
            b64u = base64.urlsafe_b64encode(der).rstrip(b"=").decode()
            dev_headers = licence_guard.build_proof_headers(key, private, b64u)
        conn.commit()
        conn.close()
        return dev_headers

    # ------------------------------------------------------------------ manifest / download

    def test_manifest_lists_free_and_pro(self):
        r = self.client.get("/api/packs/manifest")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["count"], 2)
        by_id = {p["id"]: p for p in body["packs"]}
        self.assertEqual(by_id[FREE_ID]["url"], "/packs/default-announcements-1.0.0.zip")
        self.assertFalse(by_id[FREE_ID]["requires_licence"])
        self.assertIsNone(by_id[PRO_ID]["url"])
        self.assertTrue(by_id[PRO_ID]["requires_licence"])

    def test_manifest_missing_is_empty(self):
        (self.packs_dir / "manifest.json").unlink()
        r = self.client.get("/api/packs/manifest")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["packs"], [])

    def test_free_download_needs_no_licence(self):
        r = self.client.post("/api/packs/download", json={"id": FREE_ID})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["tier"], "free")
        self.assertEqual(body["url"], "/packs/default-announcements-1.0.0.zip")

    def test_pro_download_without_licence_is_403(self):
        r = self.client.post("/api/packs/download", json={"id": PRO_ID})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "invalid_key")

    def test_pro_download_with_revoked_or_expired_or_non_pro_is_403(self):
        self._licence(status="revoked")
        r = self.client.post("/api/packs/download", json={"id": PRO_ID}, headers={"X-Licence-Key": KEY})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "revoked")
        self._licence(status="active", expires=int(time.time()) - 5)
        r = self.client.post("/api/packs/download", json={"id": PRO_ID}, headers={"X-Licence-Key": KEY})
        self.assertEqual(r.json()["error"], "expired")
        self._licence(plan="free", flags=())
        r = self.client.post("/api/packs/download", json={"id": PRO_ID}, headers={"X-Licence-Key": KEY})
        self.assertEqual(r.json()["error"], "flag_off")

    def test_pro_download_needs_active_seat(self):
        self._licence(activate=False)
        r = self.client.post("/api/packs/download", json={"id": PRO_ID}, headers={"X-Licence-Key": KEY})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "not_activated")

    def test_pro_download_with_valid_licence_returns_signed_url(self):
        headers = self._licence()
        r = self.client.post("/api/packs/download", json={"id": PRO_ID}, headers=headers)
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["tier"], "pro")
        self.assertTrue(body["url"].startswith("/api/packs/file/"))
        self.assertGreater(body["expires_at"], int(time.time()))
        # The signed URL serves the file through nginx X-Accel-Redirect.
        token = body["url"].rsplit("/", 1)[-1]
        f = self.client.get("/api/packs/file/" + token)
        self.assertEqual(f.status_code, 200)
        self.assertEqual(f.headers.get("x-accel-redirect"), "/_packs/airline-bg-1.2.0.zip")
        self.assertIn("airline-bg-1.2.0.zip", f.headers.get("content-disposition", ""))

    def test_file_rejects_bad_expired_and_tampered_tokens(self):
        self._licence()
        r = self.client.post("/api/packs/download", json={"id": PRO_ID}, headers={"X-Licence-Key": KEY})
        token = r.json()["url"].rsplit("/", 1)[-1]
        # Tampered signature
        bad = token[:-2] + ("AA" if not token.endswith("AA") else "BB")
        self.assertEqual(self.client.get("/api/packs/file/" + bad).status_code, 403)
        # Expired token
        expired = app_packs.make_token(PRO_ID, int(time.time()) - 10)
        e = self.client.get("/api/packs/file/" + expired)
        self.assertEqual(e.status_code, 403)
        self.assertEqual(e.json()["error"], "expired")
        # Garbage token
        self.assertEqual(self.client.get("/api/packs/file/not-a-token").status_code, 403)

    def test_unknown_and_bad_ids(self):
        r = self.client.post("/api/packs/download", json={"id": "nope"})
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r.json()["error"], "unknown_pack")
        r = self.client.post("/api/packs/download", json={"id": "../etc/passwd"})
        self.assertEqual(r.status_code, 400)
        r = self.client.post("/api/packs/download", json={})
        self.assertEqual(r.status_code, 400)

    def test_file_missing_on_disk_is_404(self):
        token = app_packs.make_token(FREE_ID)
        (self.packs_dir / "default-announcements-1.0.0.zip").unlink()
        r = self.client.get("/api/packs/file/" + token)
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r.json()["error"], "file_missing")

    def test_pro_download_with_device_proof_headers(self):
        headers = self._licence()
        self.assertTrue(headers)
        r = self.client.post("/api/packs/download", json={"id": PRO_ID}, headers=headers)
        self.assertEqual(r.status_code, 200)
        # A replayed proof nonce is refused.
        r2 = self.client.post("/api/packs/download", json={"id": PRO_ID}, headers=headers)
        self.assertEqual(r2.status_code, 401)
        self.assertEqual(r2.json()["error"], "replay")

    def test_https_required(self):
        r = self.client.get("/api/packs/manifest", headers={"X-Forwarded-Proto": "http"})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "https_required")


class PackBuilderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="pack-builder-"))
        self.src = self.tmp / "src"
        (self.src / "sub").mkdir(parents=True)
        (self.src / "a.ogg").write_bytes(b"one")
        (self.src / "sub" / "b.ogg").write_bytes(b"two")
        (self.src / "skip.bak").write_bytes(b"bak")
        (self.src / "node_modules").mkdir()
        (self.src / "node_modules" / "x.js").write_bytes(b"x")
        self.out = self.tmp / "out"

    def test_build_creates_deterministic_zip_and_manifest(self):
        entry = pack_builder.build_pack(
            self.src, "demo-pack", "Demo pack", "A demo", "1.0.0", "free", "owned", self.out
        )
        zip_path = self.out / "demo-pack-1.0.0.zip"
        self.assertTrue(zip_path.is_file())
        self.assertEqual(entry["sha256"], hashlib.sha256(zip_path.read_bytes()).hexdigest())
        self.assertEqual(entry["size"], zip_path.stat().st_size)
        self.assertEqual(entry["tier"], "free")
        self.assertEqual(entry["rights"], "owned")
        with zipfile.ZipFile(zip_path) as archive:
            names = archive.namelist()
        self.assertEqual(names, ["a.ogg", "sub/b.ogg"])  # sorted, no .bak, no node_modules
        manifest = json.loads((self.out / "manifest.json").read_text())
        self.assertEqual([p["id"] for p in manifest["packs"]], ["demo-pack"])
        # A second build with the same version and same bytes is a no-op.
        again = pack_builder.build_pack(
            self.src, "demo-pack", "Demo pack", "A demo", "1.0.0", "free", "owned", self.out
        )
        self.assertEqual(again["sha256"], entry["sha256"])

    def test_refuses_unclear_rights(self):
        with self.assertRaises(ValueError):
            pack_builder.build_pack(self.src, "demo-pack", "Demo", "", "1.0.0", "free", "unclear", self.out)
        self.assertFalse((self.out / "manifest.json").exists())

    def test_refuses_same_version_with_different_bytes(self):
        pack_builder.build_pack(self.src, "demo-pack", "Demo", "", "1.0.0", "free", "owned", self.out)
        (self.src / "a.ogg").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            pack_builder.build_pack(self.src, "demo-pack", "Demo", "", "1.0.0", "free", "owned", self.out)
        entry = pack_builder.build_pack(self.src, "demo-pack", "Demo", "", "1.0.1", "pro", "owned", self.out)
        self.assertEqual(entry["version"], "1.0.1")
        manifest = json.loads((self.out / "manifest.json").read_text())
        self.assertEqual(len(manifest["packs"]), 1)
        self.assertEqual(manifest["packs"][0]["version"], "1.0.1")

    def test_remove_pack(self):
        pack_builder.build_pack(self.src, "demo-pack", "Demo", "", "1.0.0", "free", "owned", self.out)
        self.assertTrue(pack_builder.remove_pack(self.out, "demo-pack"))
        self.assertFalse((self.out / "demo-pack-1.0.0.zip").exists())
        manifest = json.loads((self.out / "manifest.json").read_text())
        self.assertEqual(manifest["packs"], [])
        self.assertFalse(pack_builder.remove_pack(self.out, "demo-pack"))

    def test_cli_refuses_unclear_rights(self):
        code = pack_builder.main(
            ["--folder", str(self.src), "--id", "demo", "--name", "Demo", "--version", "1.0.0",
             "--tier", "free", "--rights", "unclear", "--packs-dir", str(self.out)]
        )
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
