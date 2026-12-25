"""OPS ROOM hidden live flight pages (round 0.48.0).

One hidden, read-only page per flight, opened by a random token:
  https://opsroom.live/live/<token>          (HTML, noindex, no external assets)
  https://opsroom.live/api/live/<token>      (JSON polled by the page every 5 s)

Privacy: the server stores the SHA-256 of the token (never the token itself),
the licence id, two timestamps and the whitelisted flight snapshot.  No IP
address, no IP-based identifier and no personal data is written to disk or to
the logs; the rate limiter keeps a hashed client key in memory only.

The page is valid only while its ``expires_at`` is in the future AND the
licence row is still active with the ``pro.streamer_kit`` flag.  Stopping the
share sets ``expires_at`` to now and clears the snapshot.  Everything else is
answered with a plain 404.

App-facing endpoints (header X-Licence-Key, flag pro.streamer_kit):
  POST /api/live/pages          {ttl_minutes?, payload}  -> {token, url, expires_at, ...}
  POST /api/live/pages/update   {token, payload}
  POST /api/live/pages/stop     {token}
Public endpoints (rate limited, no-store, noindex):
  GET  /api/live/{token}
  GET  /live/{token}
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse

LIVE_FLAG = "pro.streamer_kit"
PUBLIC_BASE = "https://opsroom.live"
TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{20,64}$")
ACCENT_RE = re.compile(r"^#[0-9a-fA-F]{3,8}$")
TTL_DEFAULT_MIN = 360
TTL_MIN_MIN = 5
TTL_MAX_MIN = 1440
MAX_PAYLOAD_BYTES = 2048
MAX_BODY = 8192

_STR_FIELDS = {
    "airline": 80,
    "callsign": 40,
    "flight_number": 20,
    "from": 8,
    "to": 8,
    "phase": 40,
    "origin_name": 80,
    "dest_name": 80,
    "eta_utc": 40,
    "updated_utc": 40,
}
_NUM_FIELDS = ("altitude_ft", "speed_kt", "ground_speed_kt", "progress", "elapsed_min", "remaining_min")
_BOOL_FIELDS = ("on_ground", "live")

router = APIRouter(tags=["live"])

_db_lock = threading.Lock()
_ready: set[str] = set()


# --------------------------------------------------------------------------- helpers

def _db_path() -> Path:
    return Path(os.environ.get("LICENCE_DB_PATH", "/opt/opsroom-licences/licences.sqlite3"))


def _now() -> int:
    return int(time.time())


def _connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=15000")
    try:
        conn.execute("PRAGMA journal_mode=WAL")
    except sqlite3.Error:
        pass
    return conn


def _ensure_db() -> Path:
    path = _db_path()
    key = str(path) + "|" + str(int(path.stat().st_mtime)) if path.exists() else str(path)
    if key in _ready:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=15)
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS live_pages (
                token_hash   TEXT PRIMARY KEY,
                licence_id   TEXT NOT NULL,
                created_at   INTEGER NOT NULL,
                expires_at   INTEGER NOT NULL,
                updated_at   INTEGER NOT NULL,
                payload_json TEXT
            )
            """
        )
        conn.commit()
    finally:
        conn.close()
    _ready.add(key)
    return path


class _Limiter:
    """In-memory sliding-window limiter. Keys are opaque; nothing is persisted."""

    def __init__(self, limit: int, window: float = 60.0) -> None:
        self.limit = limit
        self.window = window
        self._hits: dict[str, deque] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        if not key:
            return True
        now = time.monotonic()
        with self._lock:
            q = self._hits.setdefault(key, deque())
            while q and now - q[0] > self.window:
                q.popleft()
            if len(q) >= self.limit:
                return False
            q.append(now)
            if len(self._hits) > 50000:
                for old in [k for k, v in list(self._hits.items()) if not v]:
                    self._hits.pop(old, None)
            return True


_token_limiter = _Limiter(1800)    # public reads per token per minute (a shared link: 150 viewers polling every 5 s = 12/min each)
_public_ip_limiter = _Limiter(240)  # public reads per hashed client key per minute
_write_limiter = _Limiter(60)     # create/update/stop per licence per minute


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _client_key(request: Request) -> str:
    """Short-lived limiter key derived from the client address; never stored or logged."""
    real = request.headers.get("x-real-ip")
    ip = (real or (request.client.host if request.client else "") or "").strip()[:64]
    if not ip:
        return ""
    return "ip:" + hashlib.sha256(ip.encode("utf-8")).hexdigest()[:24]


def _no_store(content: dict, status: int = 200, extra: Optional[dict[str, str]] = None) -> JSONResponse:
    headers = {
        "Cache-Control": "no-store",
        "X-Robots-Tag": "noindex, nofollow",
        "Referrer-Policy": "no-referrer",
    }
    if extra:
        headers.update(extra)
    return JSONResponse(status_code=status, content=content, headers=headers)


def _deny(status: int, detail: str, extra: Optional[dict[str, str]] = None) -> JSONResponse:
    return _no_store({"ok": False, "detail": detail}, status=status, extra=extra)


def _flags_of(raw: Any) -> list[str]:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:  # noqa: BLE001
            raw = [part.strip() for part in raw.split(",")]
    if not isinstance(raw, list):
        return []
    return [str(item) for item in raw]


def _licence_for(request: Request) -> tuple[Optional[sqlite3.Row], Optional[JSONResponse]]:
    key = (request.headers.get("x-licence-key") or "").strip().upper()
    if not key:
        return None, _deny(403, "invalid_key")
    path = _ensure_db()
    conn = _connect(path)
    try:
        row = conn.execute(
            "SELECT licence_id, plan, flags, status, expires_at FROM licences WHERE UPPER(licence_key)=?",
            (key,),
        ).fetchone()
    except sqlite3.Error:
        return None, _deny(503, "unavailable")
    finally:
        conn.close()
    if row is None:
        return None, _deny(403, "invalid_key")
    if str(row["status"] or "").lower() != "active":
        return None, _deny(403, "revoked")
    if int(row["expires_at"] or 0) <= _now():
        return None, _deny(403, "expired")
    if LIVE_FLAG not in _flags_of(row["flags"]):
        return None, _deny(403, "flag_off")
    return row, None


async def _json_body(request: Request) -> Optional[dict]:
    try:
        raw = await request.body()
        if len(raw) > MAX_BODY:
            return None
        data = json.loads(raw.decode("utf-8") or "{}")
        return data if isinstance(data, dict) else None
    except Exception:  # noqa: BLE001
        return None


def _clean_payload(raw: Any) -> Optional[dict]:
    """Whitelist the flight snapshot: no free-form text, no personal fields."""
    if not isinstance(raw, dict):
        return None
    out: dict[str, Any] = {}
    v = raw.get("v")
    if isinstance(v, int) and not isinstance(v, bool):
        out["v"] = v
    for key, limit in _STR_FIELDS.items():
        val = raw.get(key)
        if isinstance(val, str):
            val = " ".join(val.split())[:limit]
            if val:
                out[key] = val
    accent = raw.get("accent")
    if isinstance(accent, str) and ACCENT_RE.match(accent.strip()):
        out["accent"] = accent.strip()
    for key in _NUM_FIELDS:
        val = raw.get(key)
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            fval = float(val)
            if fval == fval and abs(fval) < 1e9:
                out[key] = round(fval, 3)
    for key in _BOOL_FIELDS:
        val = raw.get(key)
        if isinstance(val, bool):
            out[key] = val
    return out


def _payload_json(clean: dict) -> Optional[str]:
    try:
        text = json.dumps(clean, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError):
        return None
    if len(text.encode("utf-8")) > MAX_PAYLOAD_BYTES:
        return None
    return text


def _purge(conn: sqlite3.Connection) -> None:
    conn.execute("DELETE FROM live_pages WHERE expires_at < ?", (_now() - 86400,))


def _public_valid(conn: sqlite3.Connection, token_hash: str) -> Optional[sqlite3.Row]:
    """A public lookup is valid only while unexpired and the licence still holds the flag."""
    row = conn.execute(
        """
        SELECT p.token_hash, p.expires_at, p.updated_at, p.payload_json, l.flags AS licence_flags
        FROM live_pages p
        JOIN licences l ON l.licence_id = p.licence_id
        WHERE p.token_hash = ?
          AND p.expires_at > ?
          AND p.payload_json IS NOT NULL
          AND LOWER(l.status) = 'active'
          AND l.expires_at > ?
        """,
        (token_hash, _now(), _now()),
    ).fetchone()
    if row is None or LIVE_FLAG not in _flags_of(row["licence_flags"]):
        return None
    return row


def _public_gate(request: Request, token_hash: str) -> Optional[JSONResponse]:
    if not _token_limiter.allow("tok:" + token_hash) or not _public_ip_limiter.allow(_client_key(request)):
        return _deny(429, "rate_limited", {"Retry-After": "60"})
    return None


# --------------------------------------------------------------------------- app endpoints

@router.post("/api/live/pages")
async def create_live_page(request: Request):
    lic, err = _licence_for(request)
    if err is not None:
        return err
    assert lic is not None
    if not _write_limiter.allow("lic:" + str(lic["licence_id"])):
        return _deny(429, "rate_limited", {"Retry-After": "60"})
    body = await _json_body(request)
    if body is None:
        return _deny(400, "bad_request")
    ttl_raw = body.get("ttl_minutes", TTL_DEFAULT_MIN)
    try:
        ttl = int(ttl_raw)
    except (TypeError, ValueError):
        ttl = TTL_DEFAULT_MIN
    ttl = max(TTL_MIN_MIN, min(TTL_MAX_MIN, ttl))
    clean = _clean_payload(body.get("payload"))
    if clean is None or not clean:
        return _deny(400, "bad_payload")
    text = _payload_json(clean)
    if text is None:
        return _deny(413, "payload_too_large")

    token = secrets.token_urlsafe(24)
    token_hash = _hash_token(token)
    now = _now()
    expires_at = now + ttl * 60
    path = _ensure_db()
    with _db_lock:
        conn = _connect(path)
        try:
            _purge(conn)
            conn.execute(
                "INSERT INTO live_pages(token_hash, licence_id, created_at, expires_at, updated_at, payload_json) "
                "VALUES (?,?,?,?,?,?)",
                (token_hash, str(lic["licence_id"]), now, expires_at, now, text),
            )
            conn.commit()
        finally:
            conn.close()
    return _no_store(
        {
            "ok": True,
            "token": token,
            "url": PUBLIC_BASE + "/live/" + token,
            "expires_at": expires_at,
            "expires_in_s": ttl * 60,
            "server_time": now,
        }
    )


@router.post("/api/live/pages/update")
async def update_live_page(request: Request):
    lic, err = _licence_for(request)
    if err is not None:
        return err
    assert lic is not None
    if not _write_limiter.allow("lic:" + str(lic["licence_id"])):
        return _deny(429, "rate_limited", {"Retry-After": "60"})
    body = await _json_body(request)
    if body is None:
        return _deny(400, "bad_request")
    token = body.get("token")
    if not isinstance(token, str) or not TOKEN_RE.match(token):
        return _deny(404, "not_found")
    clean = _clean_payload(body.get("payload"))
    if clean is None or not clean:
        return _deny(400, "bad_payload")
    text = _payload_json(clean)
    if text is None:
        return _deny(413, "payload_too_large")
    token_hash = _hash_token(token)
    now = _now()
    path = _ensure_db()
    with _db_lock:
        conn = _connect(path)
        try:
            row = conn.execute(
                "SELECT licence_id, expires_at FROM live_pages WHERE token_hash=?", (token_hash,)
            ).fetchone()
            if row is None or str(row["licence_id"]) != str(lic["licence_id"]) or int(row["expires_at"]) <= now:
                return _deny(404, "not_found")
            conn.execute(
                "UPDATE live_pages SET payload_json=?, updated_at=? WHERE token_hash=?",
                (text, now, token_hash),
            )
            conn.commit()
            expires_at = int(row["expires_at"])
        finally:
            conn.close()
    return _no_store({"ok": True, "expires_at": expires_at, "expires_in_s": max(0, expires_at - now)})


@router.post("/api/live/pages/stop")
async def stop_live_page(request: Request):
    lic, err = _licence_for(request)
    if err is not None:
        return err
    assert lic is not None
    if not _write_limiter.allow("lic:" + str(lic["licence_id"])):
        return _deny(429, "rate_limited", {"Retry-After": "60"})
    body = await _json_body(request)
    if body is None:
        return _deny(400, "bad_request")
    token = body.get("token")
    if not isinstance(token, str) or not TOKEN_RE.match(token):
        return _deny(404, "not_found")
    token_hash = _hash_token(token)
    path = _ensure_db()
    with _db_lock:
        conn = _connect(path)
        try:
            row = conn.execute(
                "SELECT licence_id FROM live_pages WHERE token_hash=?", (token_hash,)
            ).fetchone()
            if row is None or str(row["licence_id"]) != str(lic["licence_id"]):
                return _deny(404, "not_found")
            conn.execute(
                "UPDATE live_pages SET expires_at=?, payload_json=NULL, updated_at=? WHERE token_hash=?",
                (_now(), _now(), token_hash),
            )
            conn.commit()
        finally:
            conn.close()
    return _no_store({"ok": True})


# --------------------------------------------------------------------------- public endpoints

@router.get("/api/live/{token}")
async def public_live_data(token: str, request: Request):
    if not TOKEN_RE.match(token):
        return _deny(404, "not_found")
    token_hash = _hash_token(token)
    limited = _public_gate(request, token_hash)
    if limited is not None:
        return limited
    path = _ensure_db()
    conn = _connect(path)
    try:
        row = _public_valid(conn, token_hash)
    finally:
        conn.close()
    if row is None:
        return _deny(404, "not_found")
    try:
        live = json.loads(row["payload_json"])
    except Exception:  # noqa: BLE001
        return _deny(404, "not_found")
    return _no_store(
        {
            "ok": True,
            "live": live,
            "updated_at": int(row["updated_at"]),
            "expires_at": int(row["expires_at"]),
        }
    )


@router.get("/live/{token}")
async def public_live_page(token: str, request: Request):
    if not TOKEN_RE.match(token):
        return _live_gone()
    token_hash = _hash_token(token)
    if not _token_limiter.allow("tok:" + token_hash) or not _public_ip_limiter.allow(_client_key(request)):
        return _live_gone(rate_limited=True)
    path = _ensure_db()
    conn = _connect(path)
    try:
        row = _public_valid(conn, token_hash)
    finally:
        conn.close()
    if row is None:
        return _live_gone()
    return HTMLResponse(content=_LIVE_PAGE_HTML.replace("__TOKEN__", json.dumps(token)), headers=_PAGE_HEADERS)


_PAGE_HEADERS = {
    "Cache-Control": "no-store",
    "X-Robots-Tag": "noindex, nofollow",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": (
        "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
        "connect-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    ),
}


def _live_gone(rate_limited: bool = False) -> HTMLResponse:
    if rate_limited:
        body = (
            "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            "<meta name=\"robots\" content=\"noindex, nofollow\"><title>Live flight — OPS ROOM</title></head>"
            "<body style=\"margin:0;min-height:100vh;display:grid;place-items:center;background:#07090d;color:#e8ecf4;"
            "font:15px/1.5 -apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif\">"
            "<p style=\"padding:24px;text-align:center\">Too many requests. Try again in a minute.</p></body></html>"
        )
    else:
        body = (
            "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            "<meta name=\"robots\" content=\"noindex, nofollow\"><title>Live flight — OPS ROOM</title></head>"
            "<body style=\"margin:0;min-height:100vh;display:grid;place-items:center;background:#07090d;color:#e8ecf4;"
            "font:15px/1.5 -apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif\">"
            "<p style=\"padding:24px;text-align:center\">This live page is not available.</p></body></html>"
        )
    if rate_limited:
        return HTMLResponse(content=body, status_code=429, headers={**_PAGE_HEADERS, "Retry-After": "60"})
    return HTMLResponse(content=body, status_code=404, headers=_PAGE_HEADERS)


# --------------------------------------------------------------------------- page

_LIVE_PAGE_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<meta name="referrer" content="no-referrer">
<meta name="color-scheme" content="dark">
<title>Live flight — OPS ROOM</title>
<style>
  :root {
    --accent: #6ea8ff;
    --bg: #07090d;
    --ink: #eef2f9;
    --muted: #8d97a8;
    --faint: rgba(255, 255, 255, 0.08);
  }
  * { box-sizing: border-box; }
  html, body { height: 100%; }
  body {
    margin: 0;
    background:
      radial-gradient(900px 520px at 12% -10%, rgba(110, 168, 255, 0.16), transparent 62%),
      radial-gradient(760px 520px at 104% 108%, rgba(255, 255, 255, 0.06), transparent 60%),
      var(--bg);
    color: var(--ink);
    font: 15px/1.45 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    -webkit-font-smoothing: antialiased;
    display: flex;
    padding: 22px;
  }
  .stage { width: min(760px, 100%); position: relative; margin: auto; }
  .glow {
    position: absolute; inset: -40px -30px auto -30px; height: 180px;
    background: radial-gradient(closest-side, var(--accent), transparent 75%);
    opacity: 0.22; filter: blur(42px); pointer-events: none; z-index: 0;
  }
  .card {
    position: relative; z-index: 1;
    background: linear-gradient(165deg, rgba(30, 36, 48, 0.78), rgba(15, 18, 25, 0.82));
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 28px;
    box-shadow: 0 34px 90px rgba(0, 0, 0, 0.58), inset 0 1px 0 rgba(255, 255, 255, 0.07);
    -webkit-backdrop-filter: blur(26px) saturate(140%);
    backdrop-filter: blur(26px) saturate(140%);
    padding: 26px 28px 20px;
    overflow: hidden;
    transition: opacity 0.4s ease;
  }
  .card::before {
    content: ""; position: absolute; inset: 0 0 auto 0; height: 3px;
    background: var(--accent);
    background: linear-gradient(90deg, var(--accent), color-mix(in srgb, var(--accent) 35%, transparent) 70%, transparent);
  }
  .ended .card { opacity: 0.55; }
  .head { display: flex; align-items: baseline; justify-content: space-between; gap: 14px; flex-wrap: wrap; }
  .ident { display: flex; align-items: center; gap: 12px; min-width: 0; }
  .dot {
    width: 9px; height: 9px; border-radius: 50%; flex: none;
    background: #3ddc84; box-shadow: 0 0 0 4px rgba(61, 220, 132, 0.16);
    animation: pulse 2.4s ease-in-out infinite;
  }
  .dot.idle { background: #6b7385; box-shadow: none; animation: none; }
  @keyframes pulse { 50% { box-shadow: 0 0 0 7px rgba(61, 220, 132, 0.04); } }
  .cs {
    font-size: clamp(30px, 6.4vw, 46px); font-weight: 680; letter-spacing: 0.02em;
    font-variant-numeric: tabular-nums; line-height: 1;
  }
  .fn { color: var(--muted); font-size: 14px; font-weight: 550; letter-spacing: 0.04em; text-transform: uppercase; }
  .airline { color: var(--muted); font-size: 14px; font-weight: 550; display: flex; align-items: center; gap: 8px; }
  .airline i {
    width: 9px; height: 9px; border-radius: 3px; background: var(--accent); display: inline-block;
  }
  .route { display: grid; grid-template-columns: minmax(0, 1fr) minmax(64px, 1.1fr) minmax(0, 1fr); gap: 10px; align-items: center; margin-top: 22px; }
  .port { min-width: 0; }
  .port.right { text-align: right; }
  .icao { display: block; font-size: clamp(26px, 5vw, 36px); font-weight: 660; letter-spacing: 0.06em; font-variant-numeric: tabular-nums; }
  .name { display: block; color: var(--muted); font-size: 12.5px; margin-top: 2px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .path { position: relative; height: 26px; }
  .path .line { position: absolute; left: 4px; right: 4px; top: 12px; height: 2px; border-radius: 2px; background: var(--faint); }
  .path .plane {
    position: absolute; top: 50%; left: 0%; transform: translate(-50%, -50%) rotate(90deg);
    color: var(--accent); font-size: 17px; line-height: 1; transition: left 0.9s ease;
  }
  .progressRow { display: flex; align-items: center; gap: 12px; margin-top: 20px; }
  .bar { flex: 1; height: 7px; border-radius: 999px; background: var(--faint); overflow: hidden; }
  .fill { height: 100%; width: 0%; border-radius: 999px; background: var(--accent); background: linear-gradient(90deg, color-mix(in srgb, var(--accent) 62%, #ffffff 12%), var(--accent)); transition: width 0.9s ease; }
  .pct { min-width: 46px; text-align: right; font-weight: 640; font-variant-numeric: tabular-nums; color: var(--ink); }
  .stats { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; margin: 20px 0 0; }
  .stats > div {
    background: rgba(255, 255, 255, 0.035); border: 1px solid rgba(255, 255, 255, 0.055);
    border-radius: 16px; padding: 11px 12px 10px; min-width: 0;
  }
  .stats dt { color: var(--muted); font-size: 10.5px; letter-spacing: 0.09em; text-transform: uppercase; font-weight: 600; }
  .stats dd { margin: 4px 0 0; font-size: 18px; font-weight: 640; font-variant-numeric: tabular-nums; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .foot { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-top: 16px; color: var(--muted); font-size: 12px; flex-wrap: wrap; }
  .brand { letter-spacing: 0.22em; font-weight: 660; font-size: 10.5px; color: rgba(238, 242, 249, 0.55); }
  @media (max-width: 560px) {
    body { padding: 14px; }
    .card { padding: 22px 18px 16px; border-radius: 24px; }
    .stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .path .plane { font-size: 15px; }
  }
  @media (prefers-reduced-motion: reduce) {
    .dot { animation: none; }
    .fill, .path .plane { transition: none; }
  }
</style>
</head>
<body>
<main class="stage">
  <div class="glow" aria-hidden="true"></div>
  <section class="card" aria-live="polite">
    <header class="head">
      <div class="ident">
        <span class="dot" id="dot" aria-hidden="true"></span>
        <span class="cs" id="callsign">—</span>
        <span class="fn" id="flightNumber"></span>
      </div>
      <div class="airline" id="airline"></div>
    </header>
    <div class="route">
      <div class="port"><span class="icao" id="from">----</span><span class="name" id="originName"></span></div>
      <div class="path" aria-hidden="true"><span class="line"></span><span class="plane" id="plane">✈</span></div>
      <div class="port right"><span class="icao" id="to">----</span><span class="name" id="destName"></span></div>
    </div>
    <div class="progressRow">
      <div class="bar" role="progressbar" aria-label="Flight progress" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0" id="bar"><div class="fill" id="fill"></div></div>
      <div class="pct" id="pct">0%</div>
    </div>
    <dl class="stats">
      <div><dt>Altitude</dt><dd id="alt">—</dd></div>
      <div><dt>Speed</dt><dd id="spd">—</dd></div>
      <div><dt>Phase</dt><dd id="phase">—</dd></div>
      <div><dt>ETA</dt><dd id="eta">—</dd></div>
    </dl>
    <footer class="foot">
      <span id="meta">Connecting…</span>
      <span class="brand">OPS ROOM · LIVE</span>
    </footer>
  </section>
</main>
<script>
(function () {
  var TOKEN = __TOKEN__;
  var API = "/api/live/" + encodeURIComponent(TOKEN);
  var ACCENT_RE = /^#[0-9a-fA-F]{3,8}$/;
  var done = false;

  function el(id) { return document.getElementById(id); }
  function set(id, text) {
    var node = el(id);
    if (node && node.textContent !== text) node.textContent = text;
  }
  function fmtInt(n) {
    return Math.round(Number(n)).toLocaleString("en-US");
  }
  function isNum(v) { return typeof v === "number" && isFinite(v); }
  function clamp01(v) { return Math.max(0, Math.min(1, v)); }
  function mins(v) {
    if (!isNum(v)) return "—";
    var m = Math.max(0, Math.round(v));
    if (m >= 60) return Math.floor(m / 60) + " h " + (m % 60) + " min";
    return m + " min";
  }
  function hhmmss(ms) {
    try { return new Date(ms).toISOString().substr(11, 8) + " UTC"; } catch (e) { return ""; }
  }
  function etaText(v) {
    if (typeof v !== "string" || !v) return "—";
    var m = /^\d{4}-\d{2}-\d{2}T(\d{2}:\d{2})/.exec(v);
    if (m) return m[1] + "Z";
    return v.length <= 14 ? v : v.substr(0, 14);
  }

  function render(live, updatedAt) {
    live = live || {};
    var accent = typeof live.accent === "string" && ACCENT_RE.test(live.accent) ? live.accent : "#6ea8ff";
    document.documentElement.style.setProperty("--accent", accent);

    var callsign = typeof live.callsign === "string" && live.callsign ? live.callsign : "—";
    set("callsign", callsign);
    var airline = typeof live.airline === "string" ? live.airline : "";
    var fn = [airline, typeof live.flight_number === "string" ? live.flight_number : ""].filter(Boolean).join(" · ");
    set("flightNumber", fn.toUpperCase());

    var airlineNode = el("airline");
    if (airlineNode) {
      airlineNode.textContent = "";
      var chip = document.createElement("i");
      chip.setAttribute("aria-hidden", "true");
      airlineNode.appendChild(chip);
      airlineNode.appendChild(document.createTextNode(airline || ""));
      airlineNode.style.display = airline ? "flex" : "none";
    }

    var from = typeof live.from === "string" && live.from ? live.from : "----";
    var to = typeof live.to === "string" && live.to ? live.to : "----";
    set("from", from);
    set("to", to);
    set("originName", typeof live.origin_name === "string" ? live.origin_name : "");
    set("destName", typeof live.dest_name === "string" ? live.dest_name : "");

    var p = isNum(live.progress) ? clamp01(live.progress) : 0;
    var pct = Math.round(p * 100);
    el("fill").style.width = pct + "%";
    set("pct", pct + "%");
    el("bar").setAttribute("aria-valuenow", String(pct));
    el("plane").style.left = (4 + p * 92) + "%";

    set("alt", isNum(live.altitude_ft) ? fmtInt(live.altitude_ft) + " ft" : "—");
    var spd = isNum(live.speed_kt) ? live.speed_kt : (isNum(live.ground_speed_kt) ? live.ground_speed_kt : null);
    set("spd", spd !== null ? fmtInt(spd) + " kt" : "—");
    set("phase", typeof live.phase === "string" && live.phase ? live.phase : "—");
    set("eta", etaText(live.eta_utc));

    var dot = el("dot");
    if (dot) { if (live.live === false) dot.className = "dot idle"; else dot.className = "dot"; }

    var parts = [];
    if (typeof live.updated_utc === "string" && live.updated_utc) {
      var um = /T(\d{2}:\d{2}:\d{2})/.exec(live.updated_utc);
      parts.push("Updated " + (um ? um[1] + " UTC" : live.updated_utc));
    } else if (isNum(updatedAt)) {
      parts.push("Updated " + hhmmss(updatedAt * 1000));
    }
    if (isNum(live.remaining_min)) parts.push(mins(live.remaining_min) + " left");
    set("meta", parts.join(" · ") || "Live");

    var title = callsign + (live.from && live.to ? " · " + live.from + " → " + live.to : "") + " — OPS ROOM";
    if (document.title !== title) document.title = title;
  }

  function ended(message) {
    done = true;
    document.body.classList.add("ended");
    var dot = el("dot");
    if (dot) dot.className = "dot idle";
    set("meta", message);
  }

  function poll() {
    if (done) return;
    fetch(API, { cache: "no-store", headers: { "Accept": "application/json" }, credentials: "omit", referrerPolicy: "no-referrer" })
      .then(function (r) {
        if (r.status === 404) { ended("This live page has ended."); return null; }
        if (r.status === 429) { set("meta", "Too many requests — retrying…"); return "retry"; }
        if (!r.ok) throw new Error("http " + r.status);
        return r.json();
      })
      .then(function (d) {
        if (d === null) return;
        if (d === "retry") { setTimeout(poll, 15000); return; }
        if (!d || d.ok !== true) { ended("This live page has ended."); return; }
        render(d.live, d.updated_at);
        setTimeout(poll, 5000);
      })
      .catch(function () {
        set("meta", "Connection lost — retrying…");
        setTimeout(poll, 8000);
      });
  }

  poll();
})();
</script>
</body>
</html>
"""


def render_live_page(token: str) -> str:
    """Return the HTML for a live page (exposed for tests)."""
    return _LIVE_PAGE_HTML.replace("__TOKEN__", json.dumps(token))
