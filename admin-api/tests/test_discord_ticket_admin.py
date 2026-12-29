"""Regression tests for admin Discord ticket actions.

Close / reopen / assign must queue a pending action for the bot so Discord is
updated too, and must answer 404 for a ticket that does not exist.
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import auth  # noqa: E402
import discord as discord_admin  # noqa: E402

app = FastAPI()
app.include_router(discord_admin.router)


def _setup_db() -> Path:
    tmp = tempfile.mkdtemp(prefix="ticket-admin-")
    db = Path(tmp) / "ops-control.db"
    conn = sqlite3.connect(str(db))
    conn.executescript(
        """
        CREATE TABLE tickets (
            id INTEGER PRIMARY KEY, user_id INTEGER, username TEXT, category TEXT,
            priority TEXT, subject TEXT, description TEXT, status TEXT, assigned_to INTEGER,
            channel_id INTEGER, thread_id INTEGER, created_at TEXT, updated_at TEXT
        );
        CREATE TABLE pending_actions (
            id INTEGER PRIMARY KEY AUTOINCREMENT, action_type TEXT NOT NULL, payload_json TEXT,
            status TEXT NOT NULL DEFAULT 'pending', created_at TEXT, scheduled_at TEXT,
            processing_started_at TEXT, processed_at TEXT, attempts INTEGER DEFAULT 0,
            error TEXT, result_json TEXT
        );
        INSERT INTO tickets (id, user_id, username, category, priority, subject, description,
            status, assigned_to, channel_id, created_at, updated_at)
        VALUES (7, 1, 'tester', 'support', 'Normal', 'Test', 'Test', 'open', NULL, 555, '2026-01-01', '2026-01-01');
        """
    )
    conn.commit()
    conn.close()
    return db


def _client() -> TestClient:
    app.dependency_overrides[auth.verify_session] = lambda: {"sub": "github:exzonom"}
    return TestClient(app)


def test_ticket_actions_queue_bot_pending_action():
    db = _setup_db()
    old = os.environ.get("OPS_CONTROL_DB")
    os.environ["OPS_CONTROL_DB"] = str(db)
    try:
        c = _client()
        r = c.post("/api/discord/tickets/7/assign", json={"assigned_to": 42})
        assert r.status_code == 200, r.text
        r = c.post("/api/discord/tickets/7/close")
        assert r.status_code == 200, r.text
        r = c.post("/api/discord/tickets/7/reopen")
        assert r.status_code == 200, r.text

        conn = sqlite3.connect(str(db))
        rows = conn.execute("SELECT action_type, payload_json FROM pending_actions ORDER BY id").fetchall()
        conn.close()
        assert [r[0] for r in rows] == ["ticket_assign", "ticket_close", "ticket_reopen"]
        payloads = [json.loads(r[1]) for r in rows]
        assert payloads[0]["assigned_to"] == 42
        for p in payloads:
            assert p["ticket_id"] == 7
            assert p["channel_id"] == 555
    finally:
        if old is None:
            os.environ.pop("OPS_CONTROL_DB", None)
        else:
            os.environ["OPS_CONTROL_DB"] = old


def test_ticket_actions_404_for_unknown_ticket():
    db = _setup_db()
    old = os.environ.get("OPS_CONTROL_DB")
    os.environ["OPS_CONTROL_DB"] = str(db)
    try:
        c = _client()
        assert c.post("/api/discord/tickets/999/assign", json={"assigned_to": 42}).status_code == 404
        assert c.post("/api/discord/tickets/999/close").status_code == 404
        assert c.post("/api/discord/tickets/999/reopen").status_code == 404
    finally:
        if old is None:
            os.environ.pop("OPS_CONTROL_DB", None)
        else:
            os.environ["OPS_CONTROL_DB"] = old
