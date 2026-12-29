"""Regression tests for admin Discord route input guards.

Run:  python -m pytest tests/test_discord_admin_guards.py -q

Before the fix, malformed JSON and non-integer ids raised unhandled errors
(HTTP 500) on these routes. They must answer 400 with a JSON detail.
"""

from __future__ import annotations

import os
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Stub config only if it is not importable in a bare dev shell.
try:
    import config  # noqa: F401
except Exception:  # pragma: no cover
    cfg = types.ModuleType("config")
    for name in ("LOG_FILE", "SUPPORT_DB", "JWT_SECRET", "RATE_LIMIT_LOGIN_PER_MIN"):
        setattr(cfg, name, "")
    sys.modules["config"] = cfg

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import auth  # noqa: E402
import discord as discord_admin  # noqa: E402

app = FastAPI()
app.include_router(discord_admin.router)


def _client(authed: bool = True) -> TestClient:
    app.dependency_overrides.clear()
    if authed:
        app.dependency_overrides[auth.verify_session] = lambda: {"sub": "exzonom"}
    return TestClient(app)


def test_routes_require_session():
    c = _client(authed=False)
    for method, path in (
        ("POST", "/api/discord/announcement"),
        ("PUT", "/api/discord/automod-config/links"),
        ("POST", "/api/discord/staff-allowlist"),
        ("DELETE", "/api/discord/staff-allowlist"),
        ("POST", "/api/discord/tickets/1/assign"),
    ):
        r = c.request(method, path, json={})
        assert r.status_code == 401, (method, path, r.status_code)


def test_malformed_json_is_400_not_500():
    c = _client()
    cases = (
        ("post", "/api/discord/announcement"),
        ("put", "/api/discord/automod-config/links"),
        ("post", "/api/discord/staff-allowlist"),
        ("delete", "/api/discord/staff-allowlist"),
        ("post", "/api/discord/tickets/1/assign"),
        ("post", "/api/discord/beta-testers/123"),
        ("post", "/api/discord/appeals/1/review"),
    )
    for method, path in cases:
        r = c.request(method.upper(), path, content=b"{not json", headers={"Content-Type": "application/json"})
        assert r.status_code == 400, (method, path, r.status_code, r.text)
        assert "detail" in r.json()


def test_non_object_body_is_400():
    c = _client()
    for path in (
        "/api/discord/announcement",
        "/api/discord/staff-allowlist",
        "/api/discord/tickets/1/assign",
        "/api/discord/beta-testers/123",
        "/api/discord/appeals/1/review",
    ):
        r = c.post(path, json=["not", "an", "object"])
        assert r.status_code == 400, (path, r.status_code)
    r = c.put("/api/discord/automod-config/links", json=[])
    assert r.status_code == 400


def test_non_integer_fields_are_400():
    c = _client()
    r = c.post("/api/discord/announcement", json={"title": "t", "content": "c", "channel_id": "abc"})
    assert r.status_code == 400
    r = c.post("/api/discord/announcement", json={"title": "t", "content": "c", "channel_id": [1]})
    assert r.status_code == 400
    r = c.post("/api/discord/tickets/1/assign", json={"assigned_to": "abc"})
    assert r.status_code == 400
    r = c.put("/api/discord/automod-config/links", json={"threshold": "abc"})
    assert r.status_code == 400


def test_empty_automod_body_is_400():
    c = _client()
    r = c.put("/api/discord/automod-config/links", json={})
    assert r.status_code == 400
    assert "detail" in r.json()
