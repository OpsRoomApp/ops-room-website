"""OPS ROOM shared speech-to-text relay.

Holds one ASSEMBLY_AI_API_KEY for every OPS ROOM client. Clients authenticate
with their own per-user token; the relay checks caps, proxies audio to
AssemblyAI and streams partial/final transcripts (with word timings) back.
Usage is stored per token in SQLite so the operator can see who burns what.

Run: python relay.py   (configuration comes from environment variables)
"""
from __future__ import annotations

import asyncio
import calendar
import hashlib
import json
import os
import secrets
import sqlite3
import threading
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlencode

import httpx
import uvicorn
import websockets
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse

SERVICE = "opsroom-stt-relay"
VERSION = "1.1.0"
TOKEN_PREFIX = "opsr_"
# Round 2: monthly per-licence cap (default 120 minutes, UTC calendar month) plus a
# 60 s rolling minute burst. Over the cap the relay refuses cloud STT with a clear
# code so the app can continue with local STT instead of showing a hard error.
CLOUD_LIMIT_TEXT = "Cloud STT limit reached for this licence. Continue with local STT."
MONTHLY_CAP_MAX_MINUTES = 100000

# WebSocket close codes (4000-4999 are application defined).
CLOSE_UNAUTHORIZED = 4401
CLOSE_REVOKED = 4403
CLOSE_CAP = 4429
CLOSE_UPSTREAM = 4502
CLOSE_NOT_CONFIGURED = 4503


def hash_token(token: str) -> str:
    return hashlib.sha256((token or "").encode("utf-8")).hexdigest()


def month_bounds(now: Optional[float] = None) -> tuple[float, float]:
    """Epoch bounds of the UTC calendar month that contains ``now``: (start, next start)."""
    stamp = time.time() if now is None else float(now)
    tm = time.gmtime(stamp)
    start = calendar.timegm((tm.tm_year, tm.tm_mon, 1, 0, 0, 0, 0, 0, 0))
    if tm.tm_mon == 12:
        next_year, next_month = tm.tm_year + 1, 1
    else:
        next_year, next_month = tm.tm_year, tm.tm_mon + 1
    nxt = calendar.timegm((next_year, next_month, 1, 0, 0, 0, 0, 0, 0))
    return float(start), float(nxt)


def new_token() -> str:
    return TOKEN_PREFIX + secrets.token_hex(24)


async def open_upstream(url: str, headers: dict[str, str], open_timeout: float):
    """websockets.connect across library versions (extra_headers -> additional_headers)."""
    try:
        return await websockets.connect(
            url, additional_headers=headers, open_timeout=open_timeout, close_timeout=2,
            max_size=4 * 1024 * 1024)
    except TypeError:
        return await websockets.connect(
            url, extra_headers=headers, open_timeout=open_timeout, close_timeout=2,
            max_size=4 * 1024 * 1024)


def bearer(value: Optional[str]) -> str:
    text = (value or "").strip()
    if text.lower().startswith("bearer "):
        return text[7:].strip()
    return text


def wav_duration(data: bytes) -> Optional[float]:
    """Duration in seconds of a RIFF/WAVE buffer, or None when it is not WAV."""
    if len(data) < 44 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        return None
    pos = 12
    byte_rate = 0
    while pos + 8 <= len(data):
        chunk_id = data[pos:pos + 4]
        size = int.from_bytes(data[pos + 4:pos + 8], "little")
        body = data[pos + 8:pos + 8 + size]
        if chunk_id == b"fmt " and len(body) >= 12:
            byte_rate = int.from_bytes(body[8:12], "little")
        elif chunk_id == b"data" and byte_rate > 0:
            return min(size, len(body)) / float(byte_rate)
        pos += 8 + size + (size & 1)
    return None


@dataclass
class Config:
    assembly_key: str = ""
    admin_key: str = ""
    db_path: str = "/data/relay.db"
    host: str = "0.0.0.0"
    port: int = 8787
    aai_ws_url: str = "wss://streaming.assemblyai.com/v3/ws"
    aai_http_url: str = "https://api.assemblyai.com"
    stream_model: str = "assemblyai-stt-3-7-realtime"
    file_model: str = "assemblyai-stt-3-7"
    default_monthly_minutes: int = 120
    default_minute_seconds: int = 60
    voice_config_path: str = "/opt/opsroom-releases/voice-relay-config.json"
    max_file_mb: int = 25
    max_stream_seconds: float = 900.0
    file_timeout_s: float = 120.0
    poll_interval_s: float = 0.5
    upstream_timeout_s: float = 8.0

    @classmethod
    def from_env(cls) -> "Config":
        def text(name: str, fallback: str = "") -> str:
            return (os.environ.get(name) or fallback).strip()

        def number(name: str, fallback, cast=float):
            raw = text(name)
            if not raw:
                return fallback
            try:
                return cast(raw)
            except ValueError:
                return fallback

        return cls(
            assembly_key=text("ASSEMBLY_AI_API_KEY"),
            admin_key=text("RELAY_ADMIN_KEY"),
            db_path=text("RELAY_DB_PATH", "/data/relay.db"),
            host=text("RELAY_HOST", "0.0.0.0"),
            port=number("RELAY_PORT", 8787, int),
            aai_ws_url=text("AAI_WS_URL", "wss://streaming.assemblyai.com/v3/ws"),
            aai_http_url=text("AAI_HTTP_URL", "https://api.assemblyai.com").rstrip("/"),
            stream_model=text("AAI_STREAM_MODEL", "assemblyai-stt-3-7-realtime"),
            file_model=text("AAI_FILE_MODEL", "assemblyai-stt-3-7"),
            # DEFAULT_MONTHLY_MINUTES wins; DEFAULT_DAILY_MINUTES is the legacy fallback name.
            default_monthly_minutes=max(1, number(
                "DEFAULT_MONTHLY_MINUTES",
                number("DEFAULT_DAILY_MINUTES", 120, int),
                int,
            )),
            default_minute_seconds=max(1, number("DEFAULT_MINUTE_SECONDS", 60, int)),
            voice_config_path=text("VOICE_CONFIG_FILE") or "/opt/opsroom-releases/voice-relay-config.json",
            max_file_mb=number("MAX_FILE_MB", 25, int),
            max_stream_seconds=number("MAX_STREAM_SECONDS", 900.0, float),
            file_timeout_s=number("AAI_FILE_TIMEOUT_SECONDS", 120.0, float),
            poll_interval_s=number("AAI_POLL_INTERVAL_SECONDS", 0.5, float),
            upstream_timeout_s=number("AAI_CONNECT_TIMEOUT_SECONDS", 8.0, float),
        )


class Store:
    """SQLite store for tokens and usage. Only token hashes are stored."""

    def __init__(self, path: str):
        self.path = path
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._active: dict[int, float] = {}  # token_id -> seconds used by the live session
        self._db = sqlite3.connect(path, check_same_thread=False, timeout=10.0)
        self._db.row_factory = sqlite3.Row
        with self._lock:
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.executescript(
                """
                CREATE TABLE IF NOT EXISTS tokens(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    token_hash TEXT NOT NULL UNIQUE,
                    created_at REAL NOT NULL,
                    revoked_at REAL,
                    daily_minutes INTEGER NOT NULL,
                    minute_seconds INTEGER NOT NULL,
                    licence_id TEXT NOT NULL DEFAULT '',
                    monthly_minutes INTEGER NOT NULL DEFAULT 120
                );
                CREATE TABLE IF NOT EXISTS usage_log(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    token_id INTEGER NOT NULL,
                    mode TEXT NOT NULL,
                    started_at REAL NOT NULL,
                    ended_at REAL NOT NULL,
                    seconds REAL NOT NULL,
                    ok INTEGER NOT NULL,
                    error TEXT NOT NULL DEFAULT '',
                    customer_id TEXT NOT NULL DEFAULT '',
                    session_duration_seconds REAL NOT NULL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS idx_usage_token_time ON usage_log(token_id, started_at);
                """
            )
            # Round 7 billing meter: older relay DBs get the AssemblyAI billing fields.
            cols = {row[1] for row in self._db.execute("PRAGMA table_info(usage_log)")}
            if "customer_id" not in cols:
                self._db.execute("ALTER TABLE usage_log ADD COLUMN customer_id TEXT NOT NULL DEFAULT ''")
            if "session_duration_seconds" not in cols:
                self._db.execute(
                    "ALTER TABLE usage_log ADD COLUMN session_duration_seconds REAL NOT NULL DEFAULT 0"
                )
            # Round 2: older relay DBs get the per-licence monthly cap fields.
            token_cols = {row[1] for row in self._db.execute("PRAGMA table_info(tokens)")}
            if "licence_id" not in token_cols:
                self._db.execute("ALTER TABLE tokens ADD COLUMN licence_id TEXT NOT NULL DEFAULT ''")
            if "monthly_minutes" not in token_cols:
                self._db.execute(
                    "ALTER TABLE tokens ADD COLUMN monthly_minutes INTEGER NOT NULL DEFAULT 120"
                )
            self._db.commit()

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def create_token(self, name: str, monthly_minutes: int, minute_seconds: int,
                     licence_id: str = "") -> tuple[int, str]:
        """Create a token: monthly minutes cap (UTC calendar month) + rolling minute burst.

        daily_minutes is kept only as a legacy column and is filled with the monthly cap;
        it is no longer enforced.
        """
        name = (name or "").strip()
        if not name:
            raise ValueError("token name is required")
        monthly_minutes = int(monthly_minutes)
        minute_seconds = int(minute_seconds)
        if monthly_minutes < 1 or monthly_minutes > MONTHLY_CAP_MAX_MINUTES or minute_seconds < 1:
            raise ValueError("caps must be positive")
        token = new_token()
        now = time.time()
        with self._lock:
            cur = self._db.execute(
                "INSERT INTO tokens(name, token_hash, created_at, daily_minutes, minute_seconds, licence_id, "
                "monthly_minutes) VALUES(?,?,?,?,?,?,?)",
                (name, hash_token(token), now, monthly_minutes, minute_seconds,
                 (licence_id or "").strip()[:80], monthly_minutes),
            )
            self._db.commit()
            return int(cur.lastrowid), token

    def set_monthly_cap(self, ident: str, monthly_minutes: int) -> bool:
        """Change the monthly minutes cap of a token (by name or id). False when unknown."""
        row = self.get_token(ident)
        if row is None:
            return False
        with self._lock:
            self._db.execute(
                "UPDATE tokens SET monthly_minutes=?, daily_minutes=? WHERE id=?",
                (int(monthly_minutes), int(monthly_minutes), row["id"]),
            )
            self._db.commit()
        return True

    # One active session (stream or file) per token, so parallel requests cannot
    # spend the same remaining cap twice. In-flight stream seconds are visible
    # in the usage reports while the stream is still running.

    def begin_session(self, token_id: int) -> bool:
        with self._lock:
            if token_id in self._active:
                return False
            self._active[token_id] = 0.0
            return True

    def note_session_seconds(self, token_id: int, seconds: float) -> None:
        with self._lock:
            if token_id in self._active:
                self._active[token_id] = max(0.0, float(seconds))

    def end_session(self, token_id: int) -> None:
        with self._lock:
            self._active.pop(token_id, None)

    def active_seconds(self, token_id: int) -> float:
        with self._lock:
            return float(self._active.get(token_id, 0.0))

    def resolve(self, token: str) -> Optional[sqlite3.Row]:
        if not token:
            return None
        with self._lock:
            return self._db.execute(
                "SELECT * FROM tokens WHERE token_hash=?", (hash_token(token),)
            ).fetchone()

    def get_token(self, ident: str) -> Optional[sqlite3.Row]:
        with self._lock:
            row = self._db.execute("SELECT * FROM tokens WHERE name=?", (ident,)).fetchone()
            if row is not None:
                return row
            try:
                return self._db.execute("SELECT * FROM tokens WHERE id=?", (int(ident),)).fetchone()
            except (TypeError, ValueError):
                return None

    def list_tokens(self) -> list[sqlite3.Row]:
        with self._lock:
            return self._db.execute("SELECT * FROM tokens ORDER BY id").fetchall()

    def revoke_token(self, ident: str) -> bool:
        row = self.get_token(ident)
        if row is None or row["revoked_at"] is not None:
            return False
        with self._lock:
            self._db.execute("UPDATE tokens SET revoked_at=? WHERE id=?", (time.time(), row["id"]))
            self._db.commit()
        return True

    def usage_since(self, token_id: int, since: float) -> float:
        with self._lock:
            row = self._db.execute(
                "SELECT COALESCE(SUM(seconds), 0) AS total FROM usage_log WHERE token_id=? AND started_at>=?",
                (token_id, since),
            ).fetchone()
            return float(row["total"] or 0.0)

    def daily_seconds(self, token_id: int, now: Optional[float] = None) -> float:
        now = time.time() if now is None else now
        day_start = now - (now % 86400)
        return self.usage_since(token_id, day_start)

    def monthly_seconds(self, token_id: int, now: Optional[float] = None) -> float:
        """Billed audio seconds of the UTC calendar month that contains ``now``."""
        start, _next = month_bounds(now)
        return self.usage_since(token_id, start)

    def minute_seconds(self, token_id: int, now: Optional[float] = None) -> float:
        now = time.time() if now is None else now
        return self.usage_since(token_id, now - 60.0)

    def record_usage(self, token_id: int, mode: str, started_at: float, ended_at: float,
                     seconds: float, ok: bool, error: str = "", customer_id: str = "",
                     session_duration_seconds: Optional[float] = None) -> None:
        """Record one provider session.

        seconds is the billed audio length (audio_duration for files, audio sent
        for streams). session_duration_seconds is the wall time the session ran
        (AssemblyAI bills streaming per session duration), and customer_id is
        the relay customer (token name) that used the key.
        """
        duration = max(0.0, float(ended_at) - float(started_at)) if session_duration_seconds is None \
            else max(0.0, float(session_duration_seconds))
        with self._lock:
            self._db.execute(
                "INSERT INTO usage_log(token_id, mode, started_at, ended_at, seconds, ok, error, "
                "customer_id, session_duration_seconds) VALUES(?,?,?,?,?,?,?,?,?)",
                (token_id, mode, started_at, ended_at, round(max(0.0, seconds), 3), 1 if ok else 0,
                 (error or "")[:200], (customer_id or "")[:80], round(duration, 3)),
            )
            self._db.commit()

    def recent_usage(self, token_id: Optional[int] = None, limit: int = 50) -> list[sqlite3.Row]:
        with self._lock:
            if token_id is None:
                return self._db.execute(
                    "SELECT * FROM usage_log ORDER BY id DESC LIMIT ?", (int(limit),)
                ).fetchall()
            return self._db.execute(
                "SELECT * FROM usage_log WHERE token_id=? ORDER BY id DESC LIMIT ?", (int(token_id), int(limit))
            ).fetchall()


def token_report(store: Store, row: sqlite3.Row, now: Optional[float] = None) -> dict[str, Any]:
    now = time.time() if now is None else now
    keys = set(row.keys())
    monthly_minutes = int(row["monthly_minutes"]) if "monthly_minutes" in keys else 120
    licence_id = str(row["licence_id"] or "") if "licence_id" in keys else ""
    active = store.active_seconds(row["id"])
    daily = store.daily_seconds(row["id"], now) + active
    month_start, next_month = month_bounds(now)
    month_used = store.monthly_seconds(row["id"], now) + active
    minute = store.minute_seconds(row["id"], now) + active
    monthly_cap = float(monthly_minutes) * 60.0
    remaining = max(0.0, monthly_cap - month_used)
    return {
        "id": row["id"],
        "name": row["name"],
        "licence_id": licence_id,
        "created_at": round(row["created_at"], 3),
        "revoked": row["revoked_at"] is not None,
        "revoked_at": round(row["revoked_at"], 3) if row["revoked_at"] else None,
        "monthly_minutes": monthly_minutes,
        "minute_seconds": row["minute_seconds"],
        "usage": {
            "today_seconds": round(daily, 2),
            "today_minutes": round(daily / 60.0, 2),
            "month": time.strftime("%Y-%m", time.gmtime(now)),
            "month_seconds": round(month_used, 2),
            "month_minutes": round(month_used / 60.0, 2),
            "monthly_cap_seconds": int(monthly_cap),
            "month_remaining_seconds": round(remaining, 2),
            "month_remaining_minutes": round(remaining / 60.0, 2),
            "resets_at": round(next_month, 3),
            "last_minute_seconds": round(minute, 2),
            "minute_cap_seconds": row["minute_seconds"],
            "active_seconds": round(active, 2),
            # Legacy alias kept for older clients that read daily_cap_seconds.
            "daily_cap_seconds": int(monthly_cap),
        },
    }


def usage_row(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "token_id": row["token_id"],
        "mode": row["mode"],
        "started_at": round(row["started_at"], 3),
        "ended_at": round(row["ended_at"], 3),
        "seconds": row["seconds"],
        "minutes": round(row["seconds"] / 60.0, 3),
        "session_duration_seconds": row["session_duration_seconds"] if "session_duration_seconds" in row.keys() else 0.0,
        "customer_id": row["customer_id"] if "customer_id" in row.keys() else "",
        "ok": bool(row["ok"]),
        "error": row["error"],
    }


def check_caps(store: Store, row: sqlite3.Row, now: float, need: float = 1.0) -> tuple[float, str]:
    """Return (allowed_seconds, reason). allowed_seconds is negative when capped.

    Two limits: the monthly minutes cap of the licence (UTC calendar month) and the
    rolling minute burst (minute_seconds of audio in any 60 s). In-flight stream
    seconds count against both. Reasons: monthly_cap_reached, minute_cap_reached.
    """
    keys = set(row.keys())
    monthly_minutes = int(row["monthly_minutes"]) if "monthly_minutes" in keys else 120
    active = store.active_seconds(row["id"])
    monthly_cap = float(monthly_minutes) * 60.0
    minute_cap = float(row["minute_seconds"])
    monthly_left = monthly_cap - (store.monthly_seconds(row["id"], now) + active)
    minute_left = minute_cap - (store.minute_seconds(row["id"], now) + active)
    if monthly_left < need:
        return -1.0, "monthly_cap_reached"
    if minute_left < need:
        return -1.0, "minute_cap_reached"
    return min(monthly_left, minute_left), ""


def words_from_aai(raw: Any) -> list[dict[str, Any]]:
    words: list[dict[str, Any]] = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        try:
            start = int(item.get("start") or 0)
            end = int(item.get("end") or 0)
            conf = float(item.get("confidence") or 0.0)
        except (TypeError, ValueError):
            start, end, conf = 0, 0, 0.0
        words.append({
            "text": str(item.get("text") or ""),
            "start_ms": start,
            "end_ms": end,
            "confidence": round(conf, 4),
            "final": bool(item.get("word_is_final", True)),
        })
    return words


def create_app(cfg: Optional[Config] = None, store: Optional[Store] = None) -> FastAPI:
    cfg = cfg or Config.from_env()
    # Voice admin published config (optional sidecar written by the admin API):
    # applies the STT monthly and per-minute caps as the default for new tokens.
    try:
        _vp = Path(os.environ.get("VOICE_CONFIG_FILE") or getattr(cfg, "voice_config_path", "") or "/opt/opsroom-releases/voice-relay-config.json")
        if _vp.is_file():
            _vc = json.loads(_vp.read_text(encoding="utf-8"))
            if isinstance(_vc.get("monthly_cap_minutes"), int) and _vc["monthly_cap_minutes"] >= 1:
                cfg = replace(cfg, default_monthly_minutes=min(MONTHLY_CAP_MAX_MINUTES, _vc["monthly_cap_minutes"]))
            if isinstance(_vc.get("per_minute_cap_seconds"), int) and _vc["per_minute_cap_seconds"] >= 1:
                cfg = replace(cfg, default_minute_seconds=_vc["per_minute_cap_seconds"])
    except Exception:
        pass
    store = store or Store(cfg.db_path)
    app = FastAPI(title=SERVICE, version=VERSION, docs_url=None, redoc_url=None)
    app.state.cfg = cfg
    app.state.store = store

    def admin_ok(request: Request) -> bool:
        supplied = request.headers.get("x-admin-key") or ""
        return bool(cfg.admin_key) and secrets.compare_digest(supplied, cfg.admin_key)

    def usage_json(row: sqlite3.Row, now: float) -> dict[str, Any]:
        report = token_report(store, row, now)["usage"]
        return report

    # -- public / health -------------------------------------------------------

    @app.get("/")
    async def root():
        return {"ok": True, "service": SERVICE, "version": VERSION}

    @app.get("/healthz")
    async def healthz():
        return {
            "ok": True,
            "service": SERVICE,
            "version": VERSION,
            "assembly_configured": bool(cfg.assembly_key),
            "stream_model": cfg.stream_model,
            "file_model": cfg.file_model,
            "admin_configured": bool(cfg.admin_key),
            "monthly_minutes_default": cfg.default_monthly_minutes,
            "minute_seconds_default": cfg.default_minute_seconds,
        }

    # -- admin routes ----------------------------------------------------------

    @app.post("/admin/tokens")
    async def admin_create_token(request: Request):
        if not admin_ok(request):
            return JSONResponse({"ok": False, "detail": "Admin key required."}, status_code=401)
        try:
            body = await request.json()
        except Exception:
            body = {}
        if not isinstance(body, dict):
            body = {}
        name = str(body.get("name") or "").strip()
        licence_id = str(body.get("licence_id") or "").strip()[:80]
        try:
            # daily_minutes is the legacy request field; monthly_minutes wins.
            raw_monthly = body.get("monthly_minutes", body.get("daily_minutes", cfg.default_monthly_minutes))
            monthly = int(raw_monthly)
            minute = int(body.get("minute_seconds", cfg.default_minute_seconds))
            token_id, token = store.create_token(name, monthly, minute, licence_id=licence_id)
        except (TypeError, ValueError) as exc:
            message = "A token with that name already exists." if "UNIQUE" in str(exc) else str(exc)
            status = 409 if "UNIQUE" in str(exc) else 400
            if status == 400 and "caps must be positive" not in message:
                message = "monthly_minutes and minute_seconds must be positive integers."
            return JSONResponse({"ok": False, "detail": message}, status_code=status)
        return JSONResponse({
            "ok": True, "id": token_id, "name": name, "token": token,
            "monthly_minutes": monthly, "minute_seconds": minute, "licence_id": licence_id,
            "note": "Keep this token: it is shown once and stored only as a hash.",
        }, status_code=201)

    @app.get("/admin/tokens")
    async def admin_list_tokens(request: Request):
        if not admin_ok(request):
            return JSONResponse({"ok": False, "detail": "Admin key required."}, status_code=401)
        now = time.time()
        return {"ok": True, "tokens": [token_report(store, row, now) for row in store.list_tokens()]}

    @app.patch("/admin/tokens/{ident}/cap")
    async def admin_set_cap(ident: str, request: Request):
        """Change the monthly minutes cap of one token (licence)."""
        if not admin_ok(request):
            return JSONResponse({"ok": False, "detail": "Admin key required."}, status_code=401)
        try:
            body = await request.json()
        except Exception:
            body = {}
        if not isinstance(body, dict):
            body = {}
        raw = body.get("monthly_minutes")
        if isinstance(raw, bool) or not isinstance(raw, int):
            return JSONResponse({"ok": False, "detail": "monthly_minutes must be a whole number."}, status_code=400)
        if raw < 1 or raw > MONTHLY_CAP_MAX_MINUTES:
            return JSONResponse({
                "ok": False,
                "detail": f"monthly_minutes must be between 1 and {MONTHLY_CAP_MAX_MINUTES}.",
            }, status_code=400)
        if not store.set_monthly_cap(ident, raw):
            return JSONResponse({"ok": False, "detail": "Token not found."}, status_code=404)
        row = store.get_token(ident)
        now = time.time()
        return {
            "ok": True,
            "id": row["id"],
            "name": row["name"],
            "licence_id": str(row["licence_id"] or "") if "licence_id" in row.keys() else "",
            "monthly_minutes": int(row["monthly_minutes"]),
            "usage": usage_json(row, now),
        }

    @app.post("/admin/tokens/{ident}/revoke")
    async def admin_revoke_token(ident: str, request: Request):
        if not admin_ok(request):
            return JSONResponse({"ok": False, "detail": "Admin key required."}, status_code=401)
        if not store.revoke_token(ident):
            return JSONResponse({"ok": False, "detail": "Token not found or already revoked."}, status_code=404)
        return {"ok": True, "id": ident, "revoked": True}

    @app.get("/admin/usage")
    async def admin_usage(request: Request, limit: int = 100):
        if not admin_ok(request):
            return JSONResponse({"ok": False, "detail": "Admin key required."}, status_code=401)
        now = time.time()
        limit = max(1, min(int(limit), 1000))
        return {
            "ok": True,
            "tokens": [token_report(store, row, now) for row in store.list_tokens()],
            "log": [usage_row(row) for row in store.recent_usage(None, limit)],
        }

    # -- per-user usage ----------------------------------------------------------

    @app.get("/v1/usage")
    async def user_usage(request: Request):
        token = bearer(request.headers.get("authorization")) or request.query_params.get("token") or ""
        row = store.resolve(token)
        if row is None:
            return JSONResponse({"ok": False, "code": "unauthorized", "detail": "Invalid token."}, status_code=401)
        if row["revoked_at"]:
            return JSONResponse({"ok": False, "code": "revoked", "detail": "Token revoked."}, status_code=403)
        now = time.time()
        report = token_report(store, row, now)
        return {
            "ok": True,
            "name": row["name"],
            "licence_id": report["licence_id"],
            "usage": report["usage"],
            "log": [usage_row(item) for item in store.recent_usage(row["id"], 20)],
        }

    # -- file transcription ------------------------------------------------------

    @app.post("/v1/transcribe")
    async def transcribe_file(request: Request):
        token = bearer(request.headers.get("authorization")) or request.query_params.get("token") or ""
        row = store.resolve(token)
        if row is None:
            return JSONResponse({"ok": False, "code": "unauthorized", "detail": "Invalid relay token."}, status_code=401)
        if row["revoked_at"]:
            return JSONResponse({"ok": False, "code": "revoked", "detail": "Relay token revoked."}, status_code=403)
        if not cfg.assembly_key:
            return JSONResponse(
                {"ok": False, "code": "assembly_not_configured",
                 "detail": "The relay has no ASSEMBLY_AI_API_KEY configured."}, status_code=503)

        content_type = (request.headers.get("content-type") or "").lower()
        language = ""
        try:
            if "multipart/form-data" in content_type:
                form = await request.form()
                upload = form.get("file")
                if upload is None or not hasattr(upload, "read"):
                    return JSONResponse({"ok": False, "code": "bad_request", "detail": "Attach the audio as 'file'."}, status_code=400)
                data = await upload.read()
                language = str(form.get("language") or "").strip()
            else:
                data = await request.body()
                language = (request.query_params.get("language") or "").strip()
        except Exception:
            return JSONResponse({"ok": False, "code": "bad_request", "detail": "Could not read the audio body."}, status_code=400)
        if not data:
            return JSONResponse({"ok": False, "code": "bad_request", "detail": "Empty audio."}, status_code=400)
        if len(data) > cfg.max_file_mb * 1024 * 1024:
            return JSONResponse({"ok": False, "code": "too_large", "detail": f"Audio is larger than {cfg.max_file_mb} MB."}, status_code=413)

        now = time.time()
        if not store.begin_session(row["id"]):
            return JSONResponse(
                {"ok": False, "code": "token_busy",
                 "detail": "Another transcription is already running for this token.",
                 "usage": usage_json(row, now)}, status_code=429)
        try:
            return await _transcribe_locked(request, row, data, language, cfg, store)
        finally:
            store.end_session(row["id"])

    async def _transcribe_locked(request: Request, row: sqlite3.Row, data: bytes, language: str,
                                 cfg: Config, store: Store):
        now = time.time()
        expected = wav_duration(data)
        need = max(1.0, expected or 1.0)
        allowed, reason = check_caps(store, row, now, need=need)
        if allowed < 0:
            return JSONResponse(
                {"ok": False, "code": reason, "detail": CLOUD_LIMIT_TEXT,
                 "usage": usage_json(row, now)}, status_code=429)

        started = now
        headers = {"authorization": cfg.assembly_key}
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(cfg.file_timeout_s, connect=cfg.upstream_timeout_s)) as client:
                upload_resp = await client.post(
                    cfg.aai_http_url + "/v2/upload", content=data,
                    headers={**headers, "content-type": "application/octet-stream"})
                if upload_resp.status_code in (401, 403):
                    return _file_error(store, row, started, "assembly_auth_failed",
                                       "AssemblyAI rejected the relay key.", 502)
                if upload_resp.status_code >= 400:
                    return _file_error(store, row, started, "assembly_upload_failed",
                                       f"AssemblyAI upload failed ({upload_resp.status_code}).", 502)
                upload_url = str(upload_resp.json().get("upload_url") or "")
                payload: dict[str, Any] = {"audio_url": upload_url, "speech_models": [cfg.file_model]}
                if language:
                    payload["language_code"] = language
                create_resp = await client.post(cfg.aai_http_url + "/v2/transcript", json=payload, headers=headers)
                if create_resp.status_code in (401, 403):
                    return _file_error(store, row, started, "assembly_auth_failed",
                                       "AssemblyAI rejected the relay key.", 502)
                if create_resp.status_code >= 400:
                    return _file_error(store, row, started, "assembly_create_failed",
                                       f"AssemblyAI transcript request failed ({create_resp.status_code}).", 502)
                transcript_id = str(create_resp.json().get("id") or "")
                if not transcript_id:
                    return _file_error(store, row, started, "assembly_create_failed",
                                       "AssemblyAI returned no transcript id.", 502)
                deadline = time.monotonic() + cfg.file_timeout_s
                result: Optional[dict[str, Any]] = None
                while time.monotonic() < deadline:
                    poll = await client.get(f"{cfg.aai_http_url}/v2/transcript/{transcript_id}", headers=headers)
                    if poll.status_code in (401, 403):
                        return _file_error(store, row, started, "assembly_auth_failed",
                                           "AssemblyAI rejected the relay key.", 502)
                    if poll.status_code >= 400:
                        return _file_error(store, row, started, "assembly_poll_failed",
                                           f"AssemblyAI poll failed ({poll.status_code}).", 502)
                    body = poll.json()
                    status = str(body.get("status") or "")
                    if status == "completed":
                        result = body
                        break
                    if status == "error":
                        return _file_error(store, row, started, "assembly_transcript_error",
                                           str(body.get("error") or "AssemblyAI could not transcribe the audio."), 502)
                    await asyncio.sleep(cfg.poll_interval_s)
                if result is None:
                    return _file_error(store, row, started, "assembly_timeout",
                                       "AssemblyAI did not finish in time.", 504)
        except httpx.TimeoutException:
            return _file_error(store, row, started, "assembly_timeout", "AssemblyAI did not answer in time.", 504)
        except httpx.HTTPError:
            return _file_error(store, row, started, "assembly_unreachable", "AssemblyAI is unreachable.", 502)
        except Exception:
            return _file_error(store, row, started, "assembly_error", "Transcription failed.", 502)

        ended = time.time()
        try:
            reported = float(result.get("audio_duration") or 0.0)
        except (TypeError, ValueError):
            reported = 0.0
        seconds = reported if reported > 0 else (expected or max(1.0, len(data) / 32000.0))
        store.record_usage(row["id"], "file", started, ended, seconds, True, "",
                           customer_id=row["name"], session_duration_seconds=ended - started)
        return {
            "ok": True,
            "provider": "assemblyai",
            "model": cfg.file_model,
            "text": str(result.get("text") or ""),
            "words": words_from_aai(result.get("words")),
            "audio_seconds": round(seconds, 2),
            "usage": usage_json(row, ended),
        }

    def _file_error(store: Store, row: sqlite3.Row, started: float, code: str, detail: str, status: int):
        store.record_usage(row["id"], "file", started, time.time(), 0.0, False, code,
                           customer_id=row["name"], session_duration_seconds=0.0)
        return JSONResponse(
            {"ok": False, "code": code, "detail": detail, "usage": usage_json(row, time.time())},
            status_code=status)

    # -- streaming WebSocket -------------------------------------------------------

    @app.websocket("/v1/stream")
    async def stream(websocket: WebSocket):
        token = websocket.query_params.get("token") or bearer(websocket.headers.get("authorization"))
        await websocket.accept()

        async def reject(code_name: str, message: str, close_code: int):
            await websocket.send_json({"type": "error", "code": code_name, "message": message})
            await websocket.close(code=close_code)

        row = store.resolve(token or "")
        if row is None:
            await reject("unauthorized", "Invalid relay token.", CLOSE_UNAUTHORIZED)
            return
        if row["revoked_at"]:
            await reject("revoked", "Relay token revoked.", CLOSE_REVOKED)
            return
        if not cfg.assembly_key:
            await reject("assembly_not_configured", "The relay has no ASSEMBLY_AI_API_KEY configured.", CLOSE_NOT_CONFIGURED)
            return
        started = time.time()
        if not store.begin_session(row["id"]):
            await websocket.send_json({"type": "error", "code": "token_busy",
                                       "message": "Another transcription is already running for this token.",
                                       "usage": usage_json(row, started)})
            await websocket.close(code=CLOSE_CAP)
            return
        try:
            await _stream_session(websocket, row, started, cfg, store)
        finally:
            store.end_session(row["id"])

    async def _stream_session(websocket: WebSocket, row: sqlite3.Row, started: float, cfg: Config, store: Store):
        allowed, reason = check_caps(store, row, started, need=1.0)
        if allowed < 0:
            await websocket.send_json({"type": "error", "code": reason, "message": CLOUD_LIMIT_TEXT,
                                       "usage": usage_json(row, started)})
            await websocket.close(code=CLOSE_CAP)
            return

        # Which licence limit applies if this stream runs into the cap mid-session.
        monthly_minutes = int(row["monthly_minutes"]) if "monthly_minutes" in row.keys() else 120
        monthly_left = float(monthly_minutes) * 60.0 - store.monthly_seconds(row["id"], started)
        minute_left = float(row["minute_seconds"]) - store.minute_seconds(row["id"], started)
        mid_cap_reason = "monthly_cap_reached" if monthly_left <= minute_left else "minute_cap_reached"
        if allowed >= cfg.max_stream_seconds:
            mid_cap_reason = ""
        limit = max(0.5, min(allowed, cfg.max_stream_seconds))
        query = urlencode({"sample_rate": 16000, "speech_model": cfg.stream_model})
        try:
            upstream = await open_upstream(
                cfg.aai_ws_url + "?" + query,
                {"Authorization": cfg.assembly_key},
                cfg.upstream_timeout_s,
            )
        except Exception:
            store.record_usage(row["id"], "stream", started, time.time(), 0.0, False, "upstream_unavailable",
                               customer_id=row["name"], session_duration_seconds=0.0)
            try:
                await websocket.send_json({"type": "error", "code": "upstream_unavailable",
                                           "message": "AssemblyAI streaming is unreachable."})
                await websocket.close(code=CLOSE_UPSTREAM)
            except Exception:
                pass
            return

        state: dict[str, Any] = {
            "seconds": 0.0, "ending": False, "terminated": False, "cap_hit": False, "cap_code": "",
            "upstream_failed": False, "final_text": "",
        }

        async def send_client(payload: dict[str, Any]) -> None:
            try:
                await websocket.send_json(payload)
            except Exception:
                pass

        async def send_upstream_text(payload: dict[str, Any]) -> None:
            try:
                await upstream.send(json.dumps(payload))
            except Exception:
                pass

        async def pump_client() -> None:
            try:
                while True:
                    message = await websocket.receive()
                    if message.get("type") == "websocket.disconnect":
                        break
                    data = message.get("bytes")
                    text = message.get("text")
                    if data is not None:
                        if state["ending"]:
                            continue
                        chunk_seconds = len(data) / 32000.0
                        remaining = limit - state["seconds"]
                        if remaining <= 0:
                            state["cap_hit"] = True
                            state["cap_code"] = mid_cap_reason
                            state["ending"] = True
                            await send_upstream_text({"type": "Terminate"})
                            break
                        if chunk_seconds > remaining:
                            data = data[: int(remaining * 32000) // 2 * 2]
                            state["cap_hit"] = True
                            state["cap_code"] = mid_cap_reason
                        await upstream.send(data)
                        state["seconds"] += len(data) / 32000.0
                        store.note_session_seconds(row["id"], state["seconds"])
                        if state["cap_hit"]:
                            state["ending"] = True
                            await send_upstream_text({"type": "Terminate"})
                            break
                    elif text is not None:
                        try:
                            payload = json.loads(text)
                        except Exception:
                            continue
                        kind = str((payload or {}).get("type") or "")
                        if kind in ("Terminate", "end", "stop"):
                            if not state["ending"]:
                                state["ending"] = True
                                await send_upstream_text({"type": "Terminate"})
                            break
                        elif kind in ("ForceEndpoint", "Finalize", "finalize"):
                            await send_upstream_text({"type": "ForceEndpoint"})
            except WebSocketDisconnect:
                pass
            except Exception:
                pass
            finally:
                if not state["ending"] and not state["upstream_failed"]:
                    state["ending"] = True
                    await send_upstream_text({"type": "Terminate"})

        async def pump_upstream() -> None:
            try:
                async for raw in upstream:
                    if isinstance(raw, (bytes, bytearray)):
                        continue
                    try:
                        message = json.loads(raw)
                    except Exception:
                        continue
                    kind = str(message.get("type") or "")
                    if kind == "Begin":
                        await send_client({"type": "begin", "session_id": message.get("id") or message.get("session_id") or "",
                                           "model": (message.get("configuration") or {}).get("model", cfg.stream_model)})
                    elif kind == "Turn":
                        end_of_turn = bool(message.get("end_of_turn"))
                        words = words_from_aai(message.get("words"))
                        text_out = str(message.get("transcript") or "")
                        event = "final" if end_of_turn else "partial"
                        await send_client({
                            "type": event, "text": text_out, "words": words,
                            "turn_order": message.get("turn_order", 0),
                            "end_of_turn": end_of_turn,
                        })
                        if end_of_turn:
                            state["final_text"] = text_out
                    elif kind == "Termination":
                        state["terminated"] = True
                        break
                    elif kind == "error":
                        error = message.get("error") or message.get("message") or "AssemblyAI stream error"
                        if isinstance(error, dict):
                            error = error.get("message") or json.dumps(error)
                        await send_client({"type": "error", "code": "upstream_error", "message": str(error)})
                    elif kind == "SpeechStarted":
                        await send_client({"type": "speech_started"})
            except Exception:
                if not state["terminated"]:
                    state["upstream_failed"] = True
                    await send_client({"type": "error", "code": "upstream_lost",
                                       "message": "AssemblyAI streaming connection was lost."})

        client_task = asyncio.create_task(pump_client())
        upstream_task = asyncio.create_task(pump_upstream())
        try:
            await client_task
            try:
                await asyncio.wait_for(upstream_task, timeout=5.0)
            except asyncio.TimeoutError:
                upstream_task.cancel()
        finally:
            for task in (client_task, upstream_task):
                if not task.done():
                    task.cancel()
            try:
                await upstream.close()
            except Exception:
                pass

        ended = time.time()
        ok = not state["upstream_failed"] and not state["cap_hit"]
        cap_code = state["cap_code"] if state["cap_hit"] else ""
        error = (cap_code or "cap_reached") if state["cap_hit"] else ("upstream_lost" if state["upstream_failed"] else "")
        store.record_usage(row["id"], "stream", started, ended, state["seconds"], ok, error,
                           customer_id=row["name"], session_duration_seconds=ended - started)
        store.end_session(row["id"])

        if state["cap_hit"]:
            await send_client({
                "type": "error", "code": cap_code or "cap_reached",
                "message": CLOUD_LIMIT_TEXT if cap_code else "Stream reached the token cap and was stopped.",
            })
        try:
            await websocket.send_json({
                "type": "done", "seconds": round(state["seconds"], 3),
                "text": state["final_text"], "usage": usage_json(row, ended),
                "cap_reached": bool(state["cap_hit"]), "cap_code": cap_code,
            })
            close_code = CLOSE_CAP if state["cap_hit"] else (CLOSE_UPSTREAM if state["upstream_failed"] else 1000)
            await websocket.close(code=close_code)
        except Exception:
            pass

    return app


def main() -> None:
    cfg = Config.from_env()
    app = create_app(cfg)
    uvicorn.run(app, host=cfg.host, port=cfg.port, log_level="info", access_log=False)


if __name__ == "__main__":
    main()
