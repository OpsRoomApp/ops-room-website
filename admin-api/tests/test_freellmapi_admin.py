"""Tests for the round 0.80 FreeLLMAPI dashboard proxy and provider manager.

Run from opsroom-website/admin-api:
    python -m pytest tests/test_freellmapi_admin.py -q

A local mock FreeLLMAPI server implements the v0.16.88 endpoints used by
admin-api. No real keys, Docker daemon or external network are touched.
"""

from __future__ import annotations

import json
import os
import stat
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI, HTTPException  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import auth  # noqa: E402
import freellmapi_admin as flm  # noqa: E402
import server_admin as sa  # noqa: E402

app = FastAPI()
app.include_router(sa.router)
app.include_router(flm.router)
app.include_router(flm.dashboard_router)

UNIFIED_KEY = "freellmapi-unified-secret-0123456789ABCD"
SESSION_TOKEN = "flm-dashboard-session-token-abc"


def _mask(value: str) -> str:
    return "••••••••" + value[-4:]


class MockFreeLLM:
    """Tiny in-memory FreeLLMAPI v0.16.88 mock."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.needs_setup = True
        self.setup_code = "SETUP-CODE-123"
        self.email = ""
        self.password = ""
        self.tokens = set()
        self.keys: list[dict] = []
        self.next_id = 1
        self.requests: list[dict] = []
        self.proxy_hits = 0
        self.providers = [
            {"platform": "cerebras", "name": "Cerebras", "keyless": False, "kind": "chat"},
            {"platform": "openrouter", "name": "OpenRouter", "keyless": False, "kind": "chat"},
            {"platform": "nvidia", "name": "NVIDIA", "keyless": False, "kind": "chat"},
            {"platform": "cloudflare", "name": "Cloudflare", "keyless": False, "kind": "chat"},
            {"platform": "kilo", "name": "Kilo Gateway", "keyless": True, "kind": "chat"},
            {"platform": "ovh", "name": "OVH AI Endpoints", "keyless": True, "kind": "chat"},
            {"platform": "aihorde", "name": "AI Horde", "keyless": True, "kind": "chat"},
        ]
        mock = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                return

            def _json(self, status: int, payload, headers: dict | None = None) -> None:
                body = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                for key, value in (headers or {}).items():
                    self.send_header(key, value)
                self.end_headers()
                self.wfile.write(body)

            def _text(self, status: int, body: str, content_type: str, headers: dict | None = None) -> None:
                data = body.encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(data)))
                for key, value in (headers or {}).items():
                    self.send_header(key, value)
                self.end_headers()
                self.wfile.write(data)

            def _body(self):
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                if not raw:
                    return {}
                try:
                    return json.loads(raw.decode("utf-8"))
                except Exception:
                    return {}

            def _token(self) -> str:
                header = self.headers.get("Authorization", "")
                return header[7:].strip() if header.lower().startswith("bearer ") else ""

            def _authed(self) -> bool:
                return self._token() in mock.tokens

            def _record(self, method: str) -> None:
                with mock.lock:
                    mock.requests.append({
                        "method": method,
                        "path": self.path,
                        "auth": self.headers.get("Authorization", ""),
                        "cookie": self.headers.get("Cookie", ""),
                    })

            def do_GET(self):
                self._record("GET")
                path = self.path.split("?", 1)[0]
                if path == "/api/ping":
                    self._json(200, {"status": "ok"})
                elif path == "/api/auth/status":
                    self._json(200, {
                        "needsSetup": mock.needs_setup,
                        "authenticated": self._authed(),
                        "email": mock.email if self._authed() else None,
                    })
                elif path == "/api/keys/providers":
                    if not self._authed():
                        self._json(401, {"error": {"message": "Authentication required"}})
                        return
                    out = []
                    for p in mock.providers:
                        rows = [k for k in mock.keys if k["platform"] == p["platform"]]
                        out.append({
                            **p,
                            "configured": bool(rows),
                            "keyCount": len(rows),
                            "enabledKeyCount": sum(1 for k in rows if k["enabled"]),
                        })
                    self._json(200, {"providers": out, "summary": {"total": len(out)}})
                elif path == "/api/keys":
                    if not self._authed():
                        self._json(401, {"error": {"message": "Authentication required"}})
                        return
                    self._json(200, [
                        {
                            "id": k["id"],
                            "platform": k["platform"],
                            "label": k["label"],
                            "maskedKey": _mask(k["key"]),
                            "status": "unknown",
                            "enabled": k["enabled"],
                            "keyless": k.get("keyless", False),
                        }
                        for k in mock.keys
                    ])
                elif path == "/api/settings/api-key":
                    if not self._authed():
                        self._json(401, {"error": {"message": "Authentication required"}})
                        return
                    self._json(200, {"apiKey": UNIFIED_KEY})
                elif path == "/":
                    mock.proxy_hits += 1
                    self._text(200, '<!doctype html><html><head><link href="/assets/app.js"></head>'
                                    '<body><a href="/api/keys">keys</a></body></html>', "text/html")
                elif path == "/assets/app.js":
                    self._text(200, "const u='/api/keys';const a='/assets/x.js';"
                                    "const b=function(){basename:`/`};"
                                    "m=function(e){return`/`+e};", "application/javascript")
                elif path == "/redirect":
                    self.send_response(302)
                    self.send_header("Location", "/after-login?x=1")
                    self.send_header("Set-Cookie", "flm=abc; Path=/; Domain=opsroom-freellmapi:3001; HttpOnly; SameSite=Lax")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                elif path == "/api/echo":
                    self._json(200, {
                        "auth": self.headers.get("Authorization", ""),
                        "cookie": self.headers.get("Cookie", ""),
                        "path": self.path,
                    })
                else:
                    self._json(404, {"error": {"message": "not found"}})

            def do_POST(self):
                self._record("POST")
                path = self.path.split("?", 1)[0]
                body = self._body()
                if path == "/api/auth/setup":
                    if not mock.needs_setup:
                        self._json(409, {"error": {"message": "Setup already completed", "type": "setup_complete"}})
                        return
                    if body.get("setupCode") != mock.setup_code:
                        self._json(403, {"error": {"message": "setup code required", "type": "setup_code_required"}})
                        return
                    mock.needs_setup = False
                    mock.email = body.get("email", "")
                    mock.password = body.get("password", "")
                    mock.tokens.add(SESSION_TOKEN)
                    self._json(201, {"token": SESSION_TOKEN, "email": mock.email})
                    return
                if path == "/api/auth/login":
                    if body.get("email") == mock.email and body.get("password") == mock.password:
                        mock.tokens.add(SESSION_TOKEN)
                        self._json(200, {"token": SESSION_TOKEN, "email": mock.email})
                    else:
                        self._json(401, {"error": {"message": "Invalid email or password"}})
                    return
                if path == "/api/keys":
                    if not self._authed():
                        self._json(401, {"error": {"message": "Authentication required"}})
                        return
                    platform = body.get("platform", "")
                    key = body.get("key", "")
                    provider = next((p for p in mock.providers if p["platform"] == platform), None)
                    if provider is None:
                        self._json(400, {"error": {"message": f"Invalid platform '{platform}'"}})
                        return
                    if not key and not provider.get("keyless"):
                        self._json(400, {"error": {"message": "key is required"}})
                        return
                    stored = key or "no-key"
                    entry = {
                        "id": mock.next_id, "platform": platform, "key": stored,
                        "label": "", "enabled": True, "keyless": not bool(key),
                    }
                    mock.next_id += 1
                    mock.keys.append(entry)
                    self._json(201, {
                        "id": entry["id"], "platform": platform, "maskedKey": _mask(stored),
                        "status": "unknown", "enabled": True,
                    })
                    return
                self._json(404, {"error": {"message": "not found"}})

            def do_PATCH(self):
                self._record("PATCH")
                path = self.path.split("?", 1)[0]
                body = self._body()
                if not self._authed():
                    self._json(401, {"error": {"message": "Authentication required"}})
                    return
                if path.startswith("/api/keys/platform/"):
                    platform = path.rsplit("/", 1)[-1]
                    enabled = body.get("enabled")
                    if not isinstance(enabled, bool):
                        self._json(400, {"error": {"message": "enabled must be a boolean"}})
                        return
                    updated = 0
                    for row in mock.keys:
                        if row["platform"] == platform:
                            row["enabled"] = enabled
                            updated += 1
                    self._json(200, {"success": True, "enabled": enabled, "updatedKeys": updated})
                    return
                if path.startswith("/api/keys/"):
                    try:
                        key_id = int(path.rsplit("/", 1)[-1])
                    except ValueError:
                        self._json(400, {"error": {"message": "Invalid key ID"}})
                        return
                    row = next((k for k in mock.keys if k["id"] == key_id), None)
                    if row is None:
                        self._json(404, {"error": {"message": "Key not found"}})
                        return
                    if "key" in body:
                        row["key"] = body["key"]
                        row["keyless"] = False
                    if "enabled" in body:
                        row["enabled"] = bool(body["enabled"])
                    self._json(200, {"success": True, "maskedKey": _mask(row["key"])})
                    return
                self._json(404, {"error": {"message": "not found"}})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def base_v1(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}/v1"

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


class FreeLLMAdminTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = TemporaryDirectory(prefix="opsroom-flm-admin-")
        self.root = Path(self.tmp.name)
        self.env_file = self.root / ".env"
        self.backup_dir = self.root / "backups"
        self.audit_file = self.backup_dir / "server-audit.jsonl"
        self.status_file = self.backup_dir / "server-restart.json"
        self.session_file = self.backup_dir / "freellmapi-session.json"
        self.saved_env = {k: os.environ.get(k) for k in (
            "FO_LLM_API_KEY", "FO_LLM_BASE_URL", "SERVER_ENV_FILE", "SERVER_BACKUP_DIR",
            "SERVER_AUDIT_LOG", "SERVER_STATUS_FILE", "SERVER_DOCKER_SOCKET",
            "FREELLMAPI_SESSION_FILE", "FREELLMAPI_ADMIN_EMAIL", "FREELLMAPI_PROXY_RATE_LIMIT_PER_MIN",
            "FREELLMAPI_ACTION_RATE_LIMIT_PER_MIN",
        )}
        for key in self.saved_env:
            os.environ.pop(key, None)
        self.env_file.write_text(
            "# test env\nSTRIPE_SECRET_KEY=sk_test_OLD_SECRET_1234567890\n",
            encoding="utf-8",
        )
        os.environ.update({
            "SERVER_ENV_FILE": str(self.env_file),
            "SERVER_BACKUP_DIR": str(self.backup_dir),
            "SERVER_AUDIT_LOG": str(self.audit_file),
            "SERVER_STATUS_FILE": str(self.status_file),
            "SERVER_DOCKER_SOCKET": "/tmp/opsroom-test-docker.sock",
            "FREELLMAPI_SESSION_FILE": str(self.session_file),
            "FREELLMAPI_ADMIN_EMAIL": "opsroom-admin@opsroom.live",
            "FREELLMAPI_ACTION_RATE_LIMIT_PER_MIN": "60",
        })
        self.mock = MockFreeLLM()
        os.environ["FO_LLM_BASE_URL"] = self.mock.base_v1
        flm._reset_rate_limits()
        app.dependency_overrides.clear()
        app.dependency_overrides[auth.verify_session] = lambda: {"sub": "github:tester"}
        self.client = TestClient(app)

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        self.mock.close()
        for key, value in self.saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.tmp.cleanup()

    def _complete_setup(self) -> None:
        r = self.client.post("/api/server/freellmapi/setup", json={"setup_code": "SETUP-CODE-123"})
        self.assertEqual(200, r.status_code, r.text)
        self.assertTrue(r.json()["ok"])
        self.assertTrue(self.session_file.is_file())
        self.assertNotIn(SESSION_TOKEN, r.text)
        self.assertNotIn("password", r.text.lower())

    # -- unauthenticated -------------------------------------------------------

    def test_unauthenticated_access_is_refused_before_upstream(self) -> None:
        app.dependency_overrides.clear()
        # API routes
        for method, path, kwargs in (
            ("get", "/api/server/freellmapi/status", {}),
            ("post", "/api/server/freellmapi/setup", {"json": {"setup_code": "x"}}),
            ("post", "/api/server/freellmapi/providers/cerebras/key", {"json": {"key": "sk-x"}}),
            ("post", "/api/server/freellmapi/providers/cerebras/toggle", {"json": {"enabled": True}}),
            ("post", "/api/server/freellmapi/unified-key/reveal", {}),
            ("post", "/api/server/freellmapi/use-unified-key", {}),
        ):
            r = getattr(self.client, method)(path, **kwargs)
            self.assertEqual(401, r.status_code, path)
        # Dashboard HTML navigation -> admin login; API/XHR -> 401 JSON.
        r = self.client.get("/freellmapi/", headers={"Accept": "text/html,application/xhtml+xml"}, follow_redirects=False)
        self.assertEqual(302, r.status_code)
        self.assertEqual("/login", r.headers["location"])
        self.assertEqual(0, self.mock.proxy_hits)
        r_api = self.client.get("/freellmapi/api/keys", headers={"Accept": "application/json"})
        self.assertEqual(401, r_api.status_code)
        self.assertFalse(r_api.json()["ok"])
        r_post = self.client.post("/freellmapi/api/keys", json={"platform": "cerebras", "key": "sk-x"})
        self.assertEqual(401, r_post.status_code)
        self.assertEqual(0, self.mock.proxy_hits)
        # No request reached the upstream at all.
        self.assertEqual([], self.mock.requests)

    # -- setup -----------------------------------------------------------------

    def test_setup_requires_code_when_logs_have_none(self) -> None:
        with mock.patch.object(flm, "_read_setup_code_from_logs", return_value=""):
            r = self.client.post("/api/server/freellmapi/setup", json={})
        self.assertEqual(400, r.status_code)
        self.assertEqual("setup_code_required", r.json()["error"])
        self.assertTrue(self.mock.needs_setup)
        self.assertFalse(self.session_file.exists())

    def test_setup_completes_server_side_with_code_and_stores_private_session(self) -> None:
        r = self.client.post("/api/server/freellmapi/setup", json={"setup_code": "wrong-code"})
        self.assertEqual(400, r.status_code)
        self.assertEqual("setup_code_required", r.json()["error"])
        self._complete_setup()
        self.assertFalse(self.mock.needs_setup)
        saved = json.loads(self.session_file.read_text(encoding="utf-8"))
        self.assertEqual(SESSION_TOKEN, saved["token"])
        self.assertEqual("opsroom-admin@opsroom.live", saved["email"])
        self.assertTrue(saved["password"])
        audit_text = self.audit_file.read_text(encoding="utf-8")
        self.assertIn("FREELLMAPI_SETUP", audit_text)
        self.assertNotIn(SESSION_TOKEN, audit_text)
        self.assertNotIn(saved["password"], audit_text)
        if os.name != "nt":
            self.assertEqual(0o600, stat.S_IMODE(os.stat(self.session_file).st_mode))
        status = self.client.get("/api/server/freellmapi/status").json()
        self.assertTrue(status["ok"])
        self.assertFalse(status["setup_needed"])
        self.assertTrue(status["unified_key"]["present"])
        self.assertTrue(status["unified_key"]["masked"].endswith("ABCD"))
        self.assertNotIn(UNIFIED_KEY, json.dumps(status))
        platforms = [p["platform"] for p in status["providers"]]
        for expected in ("cerebras", "openrouter", "nvidia", "cloudflare", "kilo", "ovh", "aihorde"):
            self.assertIn(expected, platforms)
        kilo = next(p for p in status["providers"] if p["platform"] == "kilo")
        self.assertTrue(kilo["keyless"])

    def test_setup_auto_reads_code_from_container_logs(self) -> None:
        with mock.patch.object(flm, "_read_setup_code_from_logs", return_value="SETUP-CODE-123") as reader:
            r = self.client.post("/api/server/freellmapi/setup", json={})
        self.assertEqual(200, r.status_code, r.text)
        self.assertTrue(r.json()["ok"])
        reader.assert_called_once()
        self.assertFalse(self.mock.needs_setup)

    # -- provider keys / toggles ----------------------------------------------

    def test_add_replace_masks_key_and_audit_has_no_secret(self) -> None:
        self._complete_setup()
        secret1 = "sk-cerebras-secret-1111222233334444"
        secret2 = "sk-cerebras-replacement-9999888877776666"
        r = self.client.post("/api/server/freellmapi/providers/cerebras/key", json={"key": secret1})
        self.assertEqual(200, r.status_code, r.text)
        body = r.json()
        self.assertEqual("add", body["mode"])
        self.assertTrue(body["key"]["masked"].endswith("4444"))
        self.assertNotIn(secret1, r.text)
        self.assertNotIn(secret1, str(self.mock.requests))
        self.assertEqual(1, len(self.mock.keys))

        r2 = self.client.post("/api/server/freellmapi/providers/cerebras/key", json={"key": secret2})
        self.assertEqual(200, r2.status_code, r2.text)
        body2 = r2.json()
        self.assertEqual("replace", body2["mode"])
        self.assertTrue(body2["key"]["masked"].endswith("6666"))
        self.assertNotIn(secret2, r2.text)
        self.assertEqual(1, len(self.mock.keys))
        self.assertEqual(secret2, self.mock.keys[0]["key"])

        status = self.client.get("/api/server/freellmapi/status")
        self.assertNotIn(secret1, status.text)
        self.assertNotIn(secret2, status.text)
        cerebras = next(p for p in status.json()["providers"] if p["platform"] == "cerebras")
        self.assertTrue(cerebras["configured"])
        self.assertTrue(cerebras["enabled"])
        self.assertTrue(cerebras["keys"][0]["masked_key"].endswith("6666"))
        audit_text = self.audit_file.read_text(encoding="utf-8")
        for secret in (secret1, secret2):
            self.assertNotIn(secret, audit_text)
        self.assertIn("FREELLMAPI_PROVIDER_KEY", audit_text)
        self.assertEqual(2, audit_text.count("FREELLMAPI_PROVIDER_KEY"))

    def test_toggle_provider_and_keyless_enable(self) -> None:
        self._complete_setup()
        # Keyed provider without a key cannot be enabled.
        r = self.client.post("/api/server/freellmapi/providers/openrouter/toggle", json={"enabled": True})
        self.assertEqual(400, r.status_code)
        self.assertEqual("key_required", r.json()["error"])
        # Add then disable/enable.
        self.client.post("/api/server/freellmapi/providers/openrouter/key", json={"key": "sk-or-1234567890abcdef"})
        r2 = self.client.post("/api/server/freellmapi/providers/openrouter/toggle", json={"enabled": False})
        self.assertEqual(200, r2.status_code, r2.text)
        self.assertFalse(r2.json()["enabled"])
        self.assertFalse(self.mock.keys[0]["enabled"])
        r3 = self.client.post("/api/server/freellmapi/providers/openrouter/toggle", json={"enabled": True})
        self.assertEqual(200, r3.status_code, r3.text)
        self.assertTrue(self.mock.keys[0]["enabled"])
        # Keyless provider: enable creates sentinel, disable toggles it.
        r4 = self.client.post("/api/server/freellmapi/providers/kilo/toggle", json={"enabled": True})
        self.assertEqual(200, r4.status_code, r4.text)
        self.assertEqual(1, r4.json()["updated_keys"])
        kilo = next(k for k in self.mock.keys if k["platform"] == "kilo")
        self.assertTrue(kilo["enabled"])
        self.assertTrue(kilo["keyless"])
        r5 = self.client.post("/api/server/freellmapi/providers/kilo/toggle", json={"enabled": False})
        self.assertEqual(200, r5.status_code)
        self.assertFalse(kilo["enabled"])
        # Unknown/non-managed provider refused.
        r6 = self.client.post("/api/server/freellmapi/providers/not-real/key", json={"key": "sk-x-12345678"})
        self.assertEqual(400, r6.status_code)
        self.assertEqual("provider_not_allowed", r6.json()["error"])

    def test_provider_key_validation_and_upstream_error_redaction(self) -> None:
        self._complete_setup()
        r = self.client.post("/api/server/freellmapi/providers/cerebras/key", json={"key": ""})
        self.assertEqual(400, r.status_code)
        r2 = self.client.post("/api/server/freellmapi/providers/cerebras/key", json={"key": "abc\ndef"})
        self.assertEqual(400, r2.status_code)
        # Upstream 400 message that echoes the key is redacted.
        def fake_api(method, path, json_body=None, timeout=0):
            if method == "GET" and path == "/api/keys/providers":
                r = mock.Mock(status_code=200)
                r.json.return_value = {"providers": [{"platform": "cerebras", "name": "Cerebras", "keyless": False}]}
                return r
            if method == "GET" and path == "/api/keys":
                r = mock.Mock(status_code=200)
                r.json.return_value = []
                return r
            r = mock.Mock(status_code=400)
            r.json.return_value = {"error": {"message": "bad key super-secret-echo-123456"}}
            return r
        with mock.patch.object(flm, "_api_call", side_effect=fake_api):
            r3 = self.client.post("/api/server/freellmapi/providers/cerebras/key", json={"key": "super-secret-echo-123456"})
        self.assertEqual(400, r3.status_code)
        self.assertNotIn("super-secret-echo-123456", r3.text)

    # -- unified key -----------------------------------------------------------

    def test_unified_reveal_is_masked_in_status_and_use_action_writes_env_and_restarts(self) -> None:
        self._complete_setup()
        status = self.client.get("/api/server/freellmapi/status")
        self.assertNotIn(UNIFIED_KEY, status.text)
        self.assertFalse(status.json()["unified_key"]["in_env"])
        reveal = self.client.post("/api/server/freellmapi/unified-key/reveal")
        self.assertEqual(200, reveal.status_code, reveal.text)
        self.assertEqual(UNIFIED_KEY, reveal.json()["api_key"])
        self.assertEqual("no-store", reveal.headers["cache-control"])
        self.assertNotIn(UNIFIED_KEY, self.audit_file.read_text(encoding="utf-8"))

        with mock.patch.object(sa, "_schedule_self_restart") as schedule:
            used = self.client.post("/api/server/freellmapi/use-unified-key")
        self.assertEqual(200, used.status_code, used.text)
        body = used.json()
        self.assertTrue(body["ok"])
        self.assertTrue(body["wrote"])
        self.assertTrue(body["restart_requested"])
        self.assertEqual("pending", body["status"])
        self.assertEqual("opsroom-admin-api", body["container"])
        self.assertTrue(body["key"]["masked"].endswith("ABCD"))
        self.assertNotIn(UNIFIED_KEY, used.text)
        schedule.assert_called_once()
        env_text = self.env_file.read_text(encoding="utf-8")
        self.assertIn("FO_LLM_API_KEY=" + UNIFIED_KEY, env_text)
        # The relay/usage read the mounted env file, so the key is active even
        # though Docker restart kept the old container env.
        import fo_relay  # noqa: E402
        cfg = fo_relay._config()
        self.assertEqual(UNIFIED_KEY, cfg["key"])
        self.assertTrue(cfg["configured"])
        self.assertFalse(sa._key_restart_needed("FO_LLM_API_KEY", sa._parse_env_text(env_text)))
        self.assertEqual(UNIFIED_KEY, sa._effective_value("FO_LLM_API_KEY", sa._file_values()))
        self.assertEqual(1, len(list(self.backup_dir.glob(".env.bak.*"))))
        if os.name != "nt":
            self.assertEqual(0o600, stat.S_IMODE(os.stat(self.env_file).st_mode))
        audit_text = self.audit_file.read_text(encoding="utf-8")
        self.assertIn('"key":"FO_LLM_API_KEY"', audit_text)
        self.assertNotIn(UNIFIED_KEY, audit_text)
        self.assertIn("opsroom-admin-api", self.status_file.read_text(encoding="utf-8"))

    # -- dashboard proxy -------------------------------------------------------

    def _login_proxy(self):
        self._complete_setup()
        original = flm.verify_session
        flm.verify_session = lambda request: {"sub": "github:tester"}  # type: ignore[assignment]
        self.addCleanup(lambda: setattr(flm, "verify_session", original))

    def test_logged_in_proxy_rewrites_paths_redirects_cookies_and_injects_sidebar_session(self) -> None:
        self._login_proxy()
        self.mock.proxy_hits = 0
        html = self.client.get("/freellmapi/", headers={"Accept": "text/html", "Cookie": "opsroom_admin_session=secret-admin-jwt"})
        self.assertEqual(200, html.status_code, html.text)
        self.assertIn('href="/freellmapi/assets/app.js"', html.text)
        self.assertIn('href="/freellmapi/api/keys"', html.text)
        self.assertNotIn("/freellmapi/freellmapi/", html.text)
        self.assertEqual("no-store", html.headers["cache-control"])
        js = self.client.get("/freellmapi/assets/app.js")
        self.assertEqual(200, js.status_code)
        self.assertIn("'/freellmapi/api/keys'", js.text)
        self.assertIn("'/freellmapi/assets/x.js'", js.text)
        self.assertIn("basename:`/freellmapi`", js.text)
        self.assertIn("m=function(e){return`/freellmapi/`+e}", js.text)
        self.assertNotIn("m=function(e){return`/freellmapi//`+e}", js.text)
        redirect = self.client.get("/freellmapi/redirect", follow_redirects=False)
        self.assertEqual(302, redirect.status_code)
        self.assertEqual("/freellmapi/after-login?x=1", redirect.headers["location"])
        cookie = redirect.headers["set-cookie"]
        self.assertIn("Path=/freellmapi/", cookie)
        self.assertNotIn("Domain=", cookie)
        echo = self.client.get("/freellmapi/api/echo?x=1", headers={"Cookie": "opsroom_admin_session=secret-admin-jwt"})
        self.assertEqual(200, echo.status_code, echo.text)
        payload = echo.json()
        self.assertEqual("Bearer " + SESSION_TOKEN, payload["auth"])
        self.assertEqual("", payload["cookie"])
        self.assertEqual("/api/echo?x=1", payload["path"])
        # The admin cookie never went upstream.
        for hit in self.mock.requests:
            self.assertNotIn("opsroom_admin_session", hit.get("cookie", ""))
        # API through the proxy uses the server-side dashboard token.
        keys = self.client.get("/freellmapi/api/keys")
        self.assertEqual(200, keys.status_code)
        self.assertEqual([], keys.json())

    def test_proxy_rate_limit_and_setup_redirect(self) -> None:
        self._login_proxy()
        os.environ["FREELLMAPI_PROXY_RATE_LIMIT_PER_MIN"] = "2"
        flm._reset_rate_limits()
        self.assertEqual(200, self.client.get("/freellmapi/").status_code)
        self.assertEqual(200, self.client.get("/freellmapi/").status_code)
        limited = self.client.get("/freellmapi/")
        self.assertEqual(429, limited.status_code)
        self.assertEqual("60", limited.headers["retry-after"])

    def test_logged_in_navigation_redirects_to_server_when_free_llm_setup_missing(self) -> None:
        original = flm.verify_session
        flm.verify_session = lambda request: {"sub": "github:tester"}  # type: ignore[assignment]
        self.addCleanup(lambda: setattr(flm, "verify_session", original))
        r = self.client.get("/freellmapi/", headers={"Accept": "text/html"}, follow_redirects=False)
        self.assertEqual(302, r.status_code)
        self.assertEqual("/server", r.headers["location"])
        self.assertEqual(0, self.mock.proxy_hits)


if __name__ == "__main__":
    unittest.main(verbosity=2)
