"""Security round 2 (2026-12-30): admin logout revocation and audit entries."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="admin-sec2-"))
os.environ["JWT_SECRET"] = "test-jwt-secret-round2"
os.environ["ADMIN_SESSION_DB"] = str(_TMP / "sessions.sqlite3")
os.environ["APPROVED_GITHUB_USERS"] = "alice"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import audit  # noqa: E402
import auth  # noqa: E402
import licenses  # noqa: E402


class SessionRevokeTests(unittest.TestCase):
    def setUp(self):
        self.app = FastAPI()
        self.app.include_router(auth.router)
        self.client = TestClient(self.app)
        self._orig_allowed = auth.allowlist.is_allowed
        auth.allowlist.is_allowed = lambda provider, ident: True

    def tearDown(self):
        auth.allowlist.is_allowed = self._orig_allowed

    def test_logout_revokes_copied_token(self):
        token = auth._create_token("github:alice", "")
        headers = {"Cookie": f"{auth.SESSION_COOKIE}={token}"}
        r = self.client.get("/api/auth/session", headers=headers)
        self.assertTrue(r.json()["authenticated"], r.text)
        r = self.client.post("/api/auth/logout", headers=headers)
        self.assertEqual(r.status_code, 204)
        # A copy of the same JWT must now be refused.
        r = self.client.get("/api/auth/session", headers=headers)
        self.assertFalse(r.json()["authenticated"], r.text)
        # A different session token stays valid.
        other = auth._create_token("github:alice", "")
        r = self.client.get("/api/auth/session", headers={"Cookie": f"{auth.SESSION_COOKIE}={other}"})
        self.assertTrue(r.json()["authenticated"], r.text)


class AuditWriteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="audit-sec2-"))
        self._orig_path = audit._AUDIT_LOG_PATH
        audit._AUDIT_LOG_PATH = self.tmp / "audit.jsonl"

    def tearDown(self):
        audit._AUDIT_LOG_PATH = self._orig_path

    def test_license_reveal_writes_masked_audit_entry(self):
        fake = "OR-AAAA-BBBB-CCCC-DDDD"
        orig = licenses._resolve_ref
        licenses._resolve_ref = lambda ref: fake
        try:
            result = asyncio.run(licenses.reveal_license({"ref": "abc"}, {"sub": "github:alice"}))
        finally:
            licenses._resolve_ref = orig
        self.assertEqual(result["key"], fake)
        raw = audit._AUDIT_LOG_PATH.read_text(encoding="utf-8")
        self.assertNotIn(fake, raw)
        entry = json.loads(raw.strip().splitlines()[-1])
        self.assertEqual(entry["action"], "license_reveal")
        self.assertEqual(entry["user"], "github:alice")
        self.assertIn("t", entry)
        self.assertIn("****", entry["key_masked"])


if __name__ == "__main__":
    unittest.main()
