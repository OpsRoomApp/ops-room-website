"""Tests for the round 0.80 Admin Server page backend.

Run from opsroom-website/admin-api:
    python -m pytest tests/test_server_admin.py -q

No real secrets, Docker daemon, or external network are used. Env files,
backups, audit logs and status files live in temp folders; Docker restarts and
FreeLLMAPI are mocked or served by a local HTTP server on 127.0.0.1.
"""

from __future__ import annotations

import json
import logging
import os
import stat
import sys
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import auth  # noqa: E402
import server_admin as sa  # noqa: E402

app = FastAPI()
app.include_router(sa.router)

ENV_KEYS = (
    "STRIPE_SECRET_KEY", "STRIPE_TEST_SECRET_KEY", "STRIPE_WEBHOOK_SECRET", "AZURE_SPEECH_KEY",
    "AZURE_SPEECH_REGION", "ASSEMBLYAI_API_KEY", "RESEND_API_KEY",
    "FO_LLM_API_KEY", "FO_LLM_BASE_URL",
    "AZURE_TENANT_ID", "AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET", "AZURE_SUBSCRIPTION_ID",
)
EXTRA_ENV_KEYS = ("VOICE_ENV_FILE", "ELEVENLABS_API_KEY")


class ServerAdminTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = TemporaryDirectory(prefix="opsroom-server-admin-")
        self.root = Path(self.tmp.name)
        self.env_file = self.root / ".env"
        self.backup_dir = self.root / "backups"
        self.audit_file = self.backup_dir / "server-audit.jsonl"
        self.status_file = self.backup_dir / "server-restart.json"
        self._saved_env = {key: os.environ.get(key) for key in ENV_KEYS + EXTRA_ENV_KEYS}
        for key in ENV_KEYS + EXTRA_ENV_KEYS:
            os.environ.pop(key, None)
        os.environ.update({
            "SERVER_ENV_FILE": str(self.env_file),
            "SERVER_BACKUP_DIR": str(self.backup_dir),
            "SERVER_AUDIT_LOG": str(self.audit_file),
            "SERVER_STATUS_FILE": str(self.status_file),
            "SERVER_DOCKER_SOCKET": "/tmp/opsroom-test-docker.sock",
        })
        self.old_text = (
            "# OPS ROOM test env\n"
            "STRIPE_SECRET_KEY=sk_test_OLD_SECRET_1234567890\n"
            "# keep this comment\n"
            "AZURE_SPEECH_KEY=azure-old-secret-abcdef\n"
            "ASSEMBLYAI_API_KEY=abcd\n"
            "RESEND_API_KEY=re_old_resend_secret_9876\n"
        )
        self.env_file.write_text(self.old_text, encoding="utf-8")
        self.voice_env_text = (
            "# OPS ROOM voice test env\n"
            "AZURE_SPEECH_REGION=westeurope\n"
            "#ELEVENLABS_API_KEY\n"
            "AZURE_SPEECH_ENDPOINT=https://example.test\n"
        )
        self.voice_env = self.root / "voice.env"
        self.voice_env.write_text(self.voice_env_text, encoding="utf-8")
        os.environ["VOICE_ENV_FILE"] = str(self.voice_env)
        app.dependency_overrides.clear()
        app.dependency_overrides[auth.verify_session] = lambda: {"sub": "github:tester"}
        self.client = TestClient(app)

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        for key, value in self._saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.tmp.cleanup()

    # -- auth -----------------------------------------------------------------

    def test_requires_admin_login(self) -> None:
        app.dependency_overrides.clear()
        r = self.client.get("/api/server/status")
        self.assertEqual(401, r.status_code)
        r2 = self.client.put("/api/server/keys/STRIPE_SECRET_KEY", json={"value": "x"})
        self.assertEqual(401, r2.status_code)

    # -- masking --------------------------------------------------------------

    def test_status_lists_keys_and_masks_all_values(self) -> None:
        os.environ["STRIPE_SECRET_KEY"] = "sk_test_OLD_SECRET_1234567890"  # matches file
        r = self.client.get("/api/server/status")
        self.assertEqual(200, r.status_code)
        body = r.json()
        self.assertTrue(body["ok"])
        names = [item["name"] for item in body["keys"]]
        self.assertEqual(list(ENV_KEYS), names)
        labels = {item["name"]: item["label"] for item in body["keys"]}
        self.assertEqual("FreeLLMAPI URL", labels["FO_LLM_BASE_URL"])
        by_name = {item["name"]: item for item in body["keys"]}

        stripe = by_name["STRIPE_SECRET_KEY"]
        self.assertTrue(stripe["present"])
        self.assertTrue(stripe["masked"].endswith("7890"))
        self.assertEqual("7890", stripe["last4"])
        self.assertFalse(stripe["restart_needed"])  # file == process env

        azure = by_name["AZURE_SPEECH_KEY"]
        self.assertTrue(azure["masked"].endswith("cdef"))
        self.assertTrue(azure["restart_needed"])  # file differs from process env

        short = by_name["ASSEMBLYAI_API_KEY"]
        self.assertTrue(short["present"])
        self.assertEqual("", short["last4"])
        self.assertEqual("•" * 8, short["masked"])

        self.assertNotIn("sk_test_OLD_SECRET_1234567890", r.text)
        self.assertNotIn("azure-old-secret-abcdef", r.text)
        self.assertNotIn("re_old_resend_secret_9876", r.text)
        self.assertNotIn("abcd", r.text)
        self.assertTrue(body["restart_needed"])
        self.assertNotIn("cleareddirect-backend", json.dumps(body))

    # -- editing / backup / audit --------------------------------------------

    def test_edit_preserves_comments_backup_and_audit_without_secret(self) -> None:
        new_secret = "sk_test_NEW_SECRET_5555557777"
        r = self.client.put("/api/server/keys/STRIPE_SECRET_KEY", json={"value": new_secret})
        self.assertEqual(200, r.status_code)
        body = r.json()
        self.assertTrue(body["ok"])
        self.assertTrue(body["key"]["masked"].endswith("7777"))
        self.assertEqual("7777", body["key"]["last4"])
        self.assertTrue(body["restart_needed"])
        self.assertTrue(body["backup"].startswith(".env.bak."))
        self.assertNotIn(new_secret, r.text)
        self.assertNotIn("sk_test_OLD_SECRET_1234567890", r.text)

        backup = self.backup_dir / body["backup"]
        self.assertTrue(backup.is_file())
        self.assertEqual(self.old_text, backup.read_text(encoding="utf-8"))

        new_text = self.env_file.read_text(encoding="utf-8")
        self.assertIn("# OPS ROOM test env", new_text)
        self.assertIn("# keep this comment", new_text)
        self.assertIn("STRIPE_SECRET_KEY=" + new_secret, new_text)
        self.assertNotIn("sk_test_OLD_SECRET_1234567890", new_text)
        self.assertLess(new_text.index("STRIPE_SECRET_KEY="), new_text.index("AZURE_SPEECH_KEY="))
        self.assertLess(new_text.index("AZURE_SPEECH_KEY="), new_text.index("RESEND_API_KEY="))

        audit_lines = [line for line in self.audit_file.read_text(encoding="utf-8").splitlines() if line.strip()]
        self.assertEqual(1, len(audit_lines))
        entry = json.loads(audit_lines[0])
        self.assertEqual("SERVER_ENV_EDIT", entry["action"])
        self.assertEqual("github:tester", entry["user"])
        self.assertEqual("STRIPE_SECRET_KEY", entry["key"])
        self.assertEqual(body["backup"], entry["backup"])
        self.assertIn("time", entry)
        self.assertNotIn(new_secret, self.audit_file.read_text(encoding="utf-8"))
        self.assertNotIn("sk_test_OLD_SECRET_1234567890", self.audit_file.read_text(encoding="utf-8"))

        if os.name != "nt":
            self.assertEqual(0o600, stat.S_IMODE(os.stat(self.env_file).st_mode))
            self.assertEqual(0o600, stat.S_IMODE(os.stat(backup).st_mode))
            self.assertEqual(0o600, stat.S_IMODE(os.stat(self.audit_file).st_mode))
            self.assertEqual(0o700, stat.S_IMODE(os.stat(self.backup_dir).st_mode))

    def test_edit_appends_missing_key_and_creates_backup(self) -> None:
        r = self.client.put("/api/server/keys/FO_LLM_API_KEY", json={"value": "freellmapi-1234567890abcdef"})
        self.assertEqual(200, r.status_code)
        text = self.env_file.read_text(encoding="utf-8")
        self.assertIn("FO_LLM_API_KEY=freellmapi-1234567890abcdef", text)
        self.assertTrue(text.startswith("# OPS ROOM test env\n"))
        self.assertEqual(1, len(list(self.backup_dir.glob(".env.bak.*"))))
        self.assertNotIn("freellmapi-1234567890abcdef", r.text)

    def test_edit_rejects_unknown_key_control_chars_and_bad_body(self) -> None:
        before = self.env_file.read_bytes()
        r = self.client.put("/api/server/keys/PATH", json={"value": "x"})
        self.assertEqual(400, r.status_code)
        self.assertEqual("unknown_key", r.json()["error"])
        r2 = self.client.put("/api/server/keys/STRIPE_SECRET_KEY", json={"value": "abc\ndef"})
        self.assertEqual(400, r2.status_code)
        self.assertEqual("invalid_value", r2.json()["error"])
        r3 = self.client.put("/api/server/keys/STRIPE_SECRET_KEY", json={"value": 123})
        self.assertEqual(400, r3.status_code)
        r4 = self.client.put("/api/server/keys/STRIPE_SECRET_KEY", content=b"{bad json")
        self.assertEqual(400, r4.status_code)
        self.assertEqual(before, self.env_file.read_bytes())

    # -- ElevenLabs voice key (Voice relay section) ---------------------------

    def test_voice_key_status_is_masked_and_absent_initially(self) -> None:
        r = self.client.get("/api/server/voice-key")
        self.assertEqual(200, r.status_code)
        body = r.json()
        self.assertTrue(body["ok"])
        self.assertFalse(body["key"]["present"])
        self.assertEqual("", body["key"]["last4"])
        self.assertEqual("", body["key"]["masked"])
        self.assertFalse(body["key"]["restart_needed"])
        self.assertEqual(20, body["hot_reload_seconds"])
        self.assertNotIn("ELEVENLABS_API_KEY=", r.text)

    def test_voice_key_save_writes_file_hot_reloads_and_never_leaks_key(self) -> None:
        import app_voice
        app_voice._reset_env_cache()
        secret = "xi_fake_key_1234567890abcdefgh"
        records: list[str] = []

        class Capture(logging.Handler):
            def emit(self, record):
                records.append(self.format(record))

        handler = Capture()
        log = sa._log
        log.addHandler(handler)
        old_level = log.level
        log.setLevel(logging.INFO)
        try:
            r = self.client.put("/api/server/voice-key", json={"value": secret})
        finally:
            log.removeHandler(handler)
            log.setLevel(old_level)
        self.assertEqual(200, r.status_code, r.text)
        body = r.json()
        self.assertTrue(body["ok"])
        self.assertTrue(body["key"]["present"])
        self.assertEqual("efgh", body["key"]["last4"])
        self.assertTrue(body["key"]["masked"].endswith("efgh"))
        self.assertFalse(body["key"]["restart_needed"])
        self.assertEqual(20, body["hot_reload_seconds"])
        self.assertNotIn(secret, r.text)
        self.assertNotIn("xi_fake_key", r.text)

        # written into voice.env, preserving the other lines; backup and permissions kept
        text = self.voice_env.read_text(encoding="utf-8")
        self.assertIn("ELEVENLABS_API_KEY=" + secret, text)
        self.assertIn("AZURE_SPEECH_REGION=westeurope", text)
        self.assertIn("AZURE_SPEECH_ENDPOINT=https://example.test", text)
        self.assertIn("# OPS ROOM voice test env", text)
        self.assertTrue(body["backup"].startswith("voice.env.bak."))
        backup = self.backup_dir / body["backup"]
        self.assertTrue(backup.is_file())
        self.assertEqual(self.voice_env_text, backup.read_text(encoding="utf-8"))
        if os.name != "nt":
            self.assertEqual(0o600, stat.S_IMODE(os.stat(self.voice_env).st_mode))
            self.assertEqual(0o600, stat.S_IMODE(os.stat(backup).st_mode))

        # audit log has metadata only; the app log says only the fixed phrase
        audit_text = self.audit_file.read_text(encoding="utf-8")
        self.assertNotIn(secret, audit_text)
        self.assertIn("VOICE_ENV_EDIT", audit_text)
        joined = "\n".join(records)
        self.assertIn("elevenlabs key updated", joined)
        self.assertNotIn(secret, joined)
        self.assertNotIn("efgh", joined)

        # the relay sees the key at once (env cache reset) and lists ElevenLabs
        cfg = app_voice._voice_cfg()
        self.assertEqual(secret, cfg.get("ELEVENLABS_API_KEY"))
        self.assertIn("elevenlabs", app_voice._providers(cfg))

        # the status endpoint only ever returns the masked value
        r2 = self.client.get("/api/server/voice-key")
        self.assertEqual(200, r2.status_code)
        key2 = r2.json()["key"]
        self.assertTrue(key2["present"])
        self.assertEqual("efgh", key2["last4"])
        self.assertTrue(key2["masked"].endswith("efgh"))
        self.assertNotIn(secret, r2.text)

        # replacing the key updates one line and removes the old key
        secret2 = "xi_second_fake_key_1234567890wxyz"
        r3 = self.client.put("/api/server/voice-key", json={"value": secret2})
        self.assertEqual(200, r3.status_code, r3.text)
        self.assertNotIn(secret2, r3.text)
        self.assertEqual("wxyz", r3.json()["key"]["last4"])
        text2 = self.voice_env.read_text(encoding="utf-8")
        self.assertEqual(1, text2.count("ELEVENLABS_API_KEY=" + secret2))
        self.assertNotIn(secret, text2)
        self.assertIn("AZURE_SPEECH_REGION=westeurope", text2)
        self.assertEqual(2, len(list(self.backup_dir.glob("voice.env.bak.*"))))

    def test_voice_key_rejects_bad_values_and_requires_login(self) -> None:
        before = self.voice_env.read_bytes()
        cases = (
            ({"value": ""}, 400, "value_required"),
            ({"value": "   "}, 400, "value_required"),
            ({"value": "abc\ndef"}, 400, "invalid_value"),
            ({"value": 123}, 400, "value_required"),
            ({}, 400, "value_required"),
            ({"value": "x" * 4097}, 400, "value_too_long"),
        )
        for payload, status, error in cases:
            r = self.client.put("/api/server/voice-key", json=payload)
            self.assertEqual(status, r.status_code, payload)
            self.assertEqual(error, r.json()["error"], payload)
        bad_json = self.client.put("/api/server/voice-key", content=b"{bad json")
        self.assertEqual(400, bad_json.status_code)
        self.assertEqual(before, self.voice_env.read_bytes())

        app.dependency_overrides.clear()
        self.assertEqual(401, self.client.get("/api/server/voice-key").status_code)
        self.assertEqual(401, self.client.put("/api/server/voice-key", json={"value": "xi_unauth_12345678"}).status_code)
        self.assertEqual(before, self.voice_env.read_bytes())

    # -- restarts / whitelist -------------------------------------------------

    def test_restart_whitelist_refuses_anything_else_without_docker_call(self) -> None:
        with mock.patch.object(sa, "_docker_restart_container", side_effect=AssertionError("must not call docker")) as call:
            for bad in ("cleareddirect-backend", "cleareddirect-whisper", "opsroom-website-extra", "docker"):
                r = self.client.post(f"/api/server/restart/{bad}")
                self.assertEqual(400, r.status_code)
                self.assertEqual("container_not_allowed", r.json()["error"])
            self.assertEqual(0, call.call_count)

    def test_restart_allowed_success_and_failure_persist_last_result(self) -> None:
        with mock.patch.object(sa, "_docker_restart_container", return_value=(True, "Restarted")) as call:
            r = self.client.post("/api/server/restart/opsroom-freellmapi")
        self.assertEqual(200, r.status_code)
        self.assertTrue(r.json()["ok"])
        self.assertEqual("opsroom-freellmapi", r.json()["container"])
        call.assert_called_once_with("opsroom-freellmapi")
        saved = json.loads(self.status_file.read_text(encoding="utf-8"))
        self.assertTrue(saved["ok"])
        self.assertEqual("opsroom-freellmapi", saved["container"])
        status = self.client.get("/api/server/status").json()["last_restart"]
        self.assertTrue(status["ok"])
        self.assertEqual("opsroom-freellmapi", status["container"])
        self.assertTrue(status["time"])

        with mock.patch.object(sa, "_docker_restart_container", return_value=(False, "Docker socket error: boom")):
            r2 = self.client.post("/api/server/restart/opsroom-website")
        self.assertEqual(502, r2.status_code)
        self.assertFalse(r2.json()["ok"])
        saved2 = json.loads(self.status_file.read_text(encoding="utf-8"))
        self.assertFalse(saved2["ok"])
        self.assertIn("boom", saved2["message"])

    def test_self_restart_pending_and_reconcile_after_restart_all(self) -> None:
        with mock.patch.object(sa, "_schedule_self_restart") as schedule:
            r = self.client.post("/api/server/restart/opsroom-admin-api")
        self.assertEqual(200, r.status_code)
        self.assertTrue(r.json()["accepted"])
        self.assertEqual("pending", r.json()["status"])
        schedule.assert_called_once()
        pending = json.loads(self.status_file.read_text(encoding="utf-8"))
        self.assertEqual("pending", pending["status"])

        # Next status call after the API is back up reconciles the pending record.
        status = self.client.get("/api/server/status").json()["last_restart"]
        self.assertTrue(status["ok"])
        self.assertEqual("ok", status["status"])
        self.assertEqual("opsroom-admin-api", status["container"])

        with mock.patch.object(sa, "_docker_restart_container", return_value=(True, "Restarted")) as call, \
                mock.patch.object(sa, "_schedule_self_restart") as schedule_all:
            r2 = self.client.post("/api/server/restart-all")
        self.assertEqual(200, r2.status_code)
        body = r2.json()
        self.assertTrue(body["ok"])
        self.assertEqual("all", body["container"])
        started = [item["container"] for item in body["results"]]
        self.assertEqual(list(sa.ALLOWED_CONTAINERS), started)
        self.assertNotIn("opsroom-admin-api", [c.args[0] for c in call.call_args_list])
        schedule_all.assert_called_once()
        status2 = self.client.get("/api/server/status").json()["last_restart"]
        self.assertTrue(status2["ok"])
        self.assertEqual("all", status2["container"])
        self.assertTrue(status2["results"][-1]["ok"])

    # -- FreeLLMAPI usage passthrough ----------------------------------------

    def _mock_free_llm(self):
        seen: dict[str, str] = {}

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):  # no silence in tests
                return

            def do_GET(self):
                seen["auth"] = self.headers.get("Authorization", "")
                if self.path == "/v1/usage":
                    payload = {
                        "object": "usage",
                        "month": "2026-12",
                        "resetsAt": "2027-01-01T00:00:00.000Z",
                        "requests": 42,
                        "tokens": 12345,
                        "byPlatform": [
                            {"platform": "cerebras", "requests": 30, "tokens": 9000},
                            {"platform": "openrouter", "requests": 12, "tokens": 3345},
                        ],
                    }
                elif self.path == "/v1/providers":
                    payload = {
                        "providers": [
                            {"platform": "cerebras", "name": "Cerebras", "status": "rate_limited", "keys": 1,
                             "resume_at": "2026-12-27T12:00:00.000Z"},
                            {"platform": "openrouter", "name": "OpenRouter", "status": "invalid", "keys": 1,
                             "last_error": "401 Unauthorized from upstream", "requests_remaining_pct": 0},
                        ],
                        "counts": {"healthy": 0, "rate_limited": 1, "invalid": 1, "unknown": 0},
                    }
                else:
                    self.send_response(404)
                    self.end_headers()
                    return
                body = json.dumps(payload).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server, seen

    def test_usage_passthrough_reports_providers_and_never_returns_key(self) -> None:
        server, seen = self._mock_free_llm()
        secret = "freellmapi-usage-secret-987654"
        os.environ["FO_LLM_API_KEY"] = secret
        os.environ["FO_LLM_BASE_URL"] = f"http://127.0.0.1:{server.server_address[1]}/v1"
        try:
            r = self.client.get("/api/server/usage")
        finally:
            server.shutdown()
            server.server_close()
        self.assertEqual(200, r.status_code)
        body = r.json()
        self.assertTrue(body["ok"])
        self.assertTrue(body["available"])
        self.assertEqual(42, body["requests"])
        self.assertEqual(12345, body["tokens"])
        self.assertEqual("2026-12", body["month"])
        self.assertEqual("Bearer " + secret, seen["auth"])
        self.assertEqual([{"platform": "cerebras", "requests": 30, "tokens": 9000},
                          {"platform": "openrouter", "requests": 12, "tokens": 3345}], body["by_platform"])
        statuses = {p["platform"]: p["status"] for p in body["providers"]}
        self.assertEqual("rate_limited", statuses["cerebras"])
        self.assertEqual("invalid", statuses["openrouter"])
        self.assertEqual("401 Unauthorized from upstream", body["providers"][1]["last_error"])
        self.assertEqual({"healthy": 0, "rate_limited": 1, "invalid": 1, "unknown": 0}, body["counts"])
        self.assertNotIn(secret, r.text)

    def test_usage_down_and_missing_key_are_plain_errors(self) -> None:
        # Missing FO_LLM_API_KEY: no request, clean JSON error.
        r = self.client.get("/api/server/usage")
        self.assertEqual(200, r.status_code)
        self.assertFalse(r.json()["ok"])
        self.assertFalse(r.json()["available"])
        self.assertEqual("free_llm_not_configured", r.json()["error"])

        # FreeLLMAPI down: closed local port -> free_llm_unreachable, no crash.
        os.environ["FO_LLM_API_KEY"] = "freellmapi-test-key-123456"
        os.environ["FO_LLM_BASE_URL"] = "http://127.0.0.1:1/v1"
        r2 = self.client.get("/api/server/usage")
        self.assertEqual(200, r2.status_code)
        self.assertFalse(r2.json()["ok"])
        self.assertEqual("free_llm_unreachable", r2.json()["error"])
        self.assertNotIn("freellmapi-test-key-123456", r2.text)
    # -- round 4: Azure Speech student key slot (Voice relay section) ----------

    def test_voice_student_key_slot_masked_save_backup_and_audit(self) -> None:
        import app_voice
        app_voice._reset_env_cache()
        r0 = self.client.get("/api/server/voice-key")
        self.assertEqual(200, r0.status_code)
        body0 = r0.json()
        self.assertTrue(body0["ok"])
        self.assertFalse(body0["key"]["present"])
        self.assertFalse(body0["keys"]["azure_student"]["present"])
        self.assertEqual("", body0["keys"]["azure_student"]["last4"])
        self.assertEqual("AZURE_SPEECH_KEY_STUDENT", body0["keys"]["azure_student"]["name"])
        self.assertEqual("Azure Speech student key", body0["keys"]["azure_student"]["label"])
        self.assertIn("azure_paid", body0["keys"])
        self.assertTrue(body0["keys"]["azure_paid"]["read_only"])
        self.assertNotIn("ELEVENLABS_API_KEY=", r0.text)

        secret = "azure_student_fake_key_1234567890abcd"
        records: list[str] = []

        class Capture(logging.Handler):
            def emit(self, record):
                records.append(self.format(record))

        handler = Capture()
        log = sa._log
        log.addHandler(handler)
        old_level = log.level
        log.setLevel(logging.INFO)
        try:
            r = self.client.put("/api/server/voice-key", json={"slot": "azure_student", "value": secret})
        finally:
            log.removeHandler(handler)
            log.setLevel(old_level)
        self.assertEqual(200, r.status_code, r.text)
        body = r.json()
        self.assertTrue(body["ok"])
        self.assertEqual("azure_student", body["slot"])
        self.assertEqual("AZURE_SPEECH_KEY_STUDENT", body["key"]["name"])
        self.assertTrue(body["key"]["present"])
        self.assertEqual("abcd", body["key"]["last4"])
        self.assertTrue(body["key"]["masked"].endswith("abcd"))
        self.assertTrue(body["keys"]["azure_student"]["present"])
        self.assertFalse(body["keys"]["elevenlabs"]["present"])
        self.assertNotIn(secret, r.text)
        self.assertNotIn("azure_student_fake_key", r.text)

        text = self.voice_env.read_text(encoding="utf-8")
        self.assertIn("AZURE_SPEECH_KEY_STUDENT=" + secret, text)
        self.assertIn("AZURE_SPEECH_REGION=westeurope", text)
        self.assertIn("#ELEVENLABS_API_KEY", text)
        self.assertTrue(body["backup"].startswith("voice.env.bak."))
        backup = self.backup_dir / body["backup"]
        self.assertEqual(self.voice_env_text, backup.read_text(encoding="utf-8"))
        if os.name != "nt":
            self.assertEqual(0o600, stat.S_IMODE(os.stat(self.voice_env).st_mode))

        audit_text = self.audit_file.read_text(encoding="utf-8")
        self.assertNotIn(secret, audit_text)
        self.assertIn("VOICE_ENV_EDIT", audit_text)
        self.assertIn("AZURE_SPEECH_KEY_STUDENT", audit_text)
        joined = "\n".join(records)
        self.assertIn("azure speech student key updated", joined)
        self.assertNotIn(secret, joined)

        # the relay reads the student key at once (env cache reset) and lists Azure
        cfg = app_voice._voice_cfg()
        self.assertEqual(secret, cfg.get("AZURE_SPEECH_KEY_STUDENT"))
        self.assertIn("azure", app_voice._providers(cfg))

        # replacing removes the old value and keeps one line
        secret2 = "azure_student_fake_key_9876543210wxyz"
        r2 = self.client.put("/api/server/voice-key", json={"slot": "azure_student", "value": secret2})
        self.assertEqual(200, r2.status_code, r2.text)
        self.assertEqual("wxyz", r2.json()["key"]["last4"])
        text2 = self.voice_env.read_text(encoding="utf-8")
        self.assertEqual(1, text2.count("AZURE_SPEECH_KEY_STUDENT=" + secret2))
        self.assertNotIn(secret, text2)
        self.assertIn("#ELEVENLABS_API_KEY", text2)

        # GET returns both slots masked and never the full key
        r3 = self.client.get("/api/server/voice-key")
        self.assertNotIn(secret2, r3.text)
        self.assertTrue(r3.json()["keys"]["azure_student"]["present"])
        self.assertFalse(r3.json()["key"]["present"])
        self.assertEqual("wxyz", r3.json()["keys"]["azure_student"]["last4"])

    def test_voice_student_slot_rejects_unknown_slot_and_bad_values(self) -> None:
        before = self.voice_env.read_bytes()
        cases = (
            ({"slot": "azure_paid", "value": "x"}, 400, "unknown_slot"),
            ({"slot": 12, "value": "x"}, 400, "unknown_slot"),
            ({"slot": "azure_student", "value": ""}, 400, "value_required"),
            ({"slot": "azure_student", "value": "abc\ndef"}, 400, "invalid_value"),
            ({"slot": "azure_student"}, 400, "value_required"),
        )
        for payload, status, error in cases:
            r = self.client.put("/api/server/voice-key", json=payload)
            self.assertEqual(status, r.status_code, payload)
            self.assertEqual(error, r.json()["error"], payload)
        self.assertEqual(before, self.voice_env.read_bytes())
        r = self.client.put("/api/server/voice-key", json={"slot": "azure_student", "value": "fine-value-1234"})
        self.assertEqual(200, r.status_code, r.text)
        self.assertIn("AZURE_SPEECH_KEY_STUDENT=fine-value-1234", self.voice_env.read_text(encoding="utf-8"))
        self.assertIn("#ELEVENLABS_API_KEY", self.voice_env.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
