"""Round 0.55.0: Pro roadmap vote (admin-api module, `/api/pro/roadmap/*`).

One short roadmap of Pro items still to build. A Pro licence votes once per item
and can take the vote back. The routes are:

    GET  /api/pro/roadmap          public list with vote counts (no licence needed)
    GET  /api/pro/roadmap/me       item ids this licence already voted for
    POST /api/pro/roadmap/vote     {item_id} -> 409 already_voted on a second vote
    POST /api/pro/roadmap/unvote   {item_id} -> take the vote back (revocable)

Storage lives in the existing licence SQLite file (`LICENCE_DB_PATH`), in two
new tables only; the existing licence tables are read, never changed:

    pro_roadmap_items(id, title, summary, state, sort_order)
    pro_roadmap_votes(licence_hash, item_id, created_at, PRIMARY KEY (licence_hash, item_id))

GDPR-minimal: a vote row holds the SHA-256 hash of the licence id, the item id
and the UTC timestamp. The licence key, the device key and the client IP are
never stored. Rate limiting is in memory (per IP and per licence key), like
app_licences. HTTPS is required (X-Forwarded-Proto from nginx).
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

import app_licences as lic

DB_PATH = Path(os.environ.get("LICENCE_DB_PATH", "/opt/opsroom-licences/licences.sqlite3"))
router = APIRouter(prefix="/api/pro/roadmap", tags=["pro-roadmap"])

_db_lock = threading.Lock()
_IP_LIMIT = 60      # all roadmap endpoints, per IP, per minute
_KEY_LIMIT = 30     # votes / unvotes per licence key, per minute
_ip_limiter = lic._Limiter(_IP_LIMIT)
_key_limiter = lic._Limiter(_KEY_LIMIT)

# The short roadmap: Pro items still to build. Seeded once; the table can be
# edited in place later without a code change (INSERT OR IGNORE keeps edits).
SEED_ITEMS = (
    ("cabin-sim-deep", "Deeper cabin simulation",
     "Passenger comfort and PA quality across every flight phase, tied into the career cabin report.", "planned", 10),
    ("cloud-airline-packs", "Airline cloud voice packs",
     "More airline cabin crew packs and first officer voices through the cloud voice service.", "planned", 20),
    ("streamer-scene-packs", "Streamer scene packs",
     "Extra OBS overlay layouts and scene presets for the streamer kit.", "planned", 30),
    ("blackbox-share-links", "Black Box share links",
     "Opt-in share links for Black Box clips and long recordings.", "planned", 40),
)

MAX_ITEM_ID = 64


# --------------------------------------------------------------------------- helpers

def _now() -> int:
    return int(time.time())


def _iso_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _connect(db_path: Optional[Path] = None) -> sqlite3.Connection:
    path = db_path or DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=15000")
    try:
        conn.execute("PRAGMA journal_mode=WAL")
    except sqlite3.Error:
        pass
    return conn


def init_db(db_path: Optional[Path] = None) -> None:
    """Create the two roadmap tables when missing and seed the roadmap items once."""
    path = db_path or DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=15)
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS pro_roadmap_items (
                id         TEXT PRIMARY KEY,
                title      TEXT NOT NULL,
                summary    TEXT NOT NULL DEFAULT '',
                state      TEXT NOT NULL DEFAULT 'planned',
                sort_order INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS pro_roadmap_votes (
                licence_hash TEXT NOT NULL,
                item_id      TEXT NOT NULL,
                created_at   TEXT NOT NULL,
                PRIMARY KEY (licence_hash, item_id)
            );
            CREATE INDEX IF NOT EXISTS idx_pro_roadmap_votes_item ON pro_roadmap_votes(item_id);
            """
        )
        with conn:
            for item_id, title, summary, state, order in SEED_ITEMS:
                conn.execute(
                    "INSERT OR IGNORE INTO pro_roadmap_items(id, title, summary, state, sort_order) VALUES (?,?,?,?,?)",
                    (item_id, title, summary, state, order),
                )
    finally:
        conn.close()


def _err(status: int, code: str, **extra: Any) -> JSONResponse:
    body: dict[str, Any] = {"ok": False, "error": code}
    body.update(extra)
    return JSONResponse(status_code=status, content=body)


def _limit(request: Request, key: str = "") -> Optional[JSONResponse]:
    ip_ok = _ip_limiter.allow("ip:" + lic._client_ip(request))
    key_ok = _key_limiter.allow("key:" + key) if key else True
    if not ip_ok or not key_ok:
        return JSONResponse(
            status_code=429, content={"ok": False, "error": "rate_limited"}, headers={"Retry-After": "60"}
        )
    return None


def licence_hash(licence_id: str) -> str:
    """The only licence-derived value a vote row holds: SHA-256 of the licence id."""
    return hashlib.sha256(licence_id.encode("utf-8")).hexdigest()


def _licence_for(request: Request) -> tuple[Optional[sqlite3.Row], Optional[JSONResponse], str]:
    """Check the licence headers of a vote request.

    Returns (licence_row, error_reply, licence_id_hash). A valid active licence
    that is activated on the presented device is required; revoked and expired
    licences are refused with the same codes as /api/licence/flags.
    """
    https = lic._require_https(request)
    if https:
        return None, https, ""
    key = lic.normalize_key(request.headers.get("x-licence-key"))
    der = lic._device_pubkey(request.headers.get("x-device-public-key"))
    limited = _limit(request, key)
    if limited:
        return None, limited, ""
    if not key or der is None:
        return None, _err(400, "bad_request"), ""
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM licences WHERE licence_key=?", (key,)).fetchone()
        if row is None:
            return None, _err(404, "invalid_key"), ""
        state = lic._licence_state_error(row)
        if state:
            return None, state, ""
        activation = lic._find_activation(conn, key, der)
        if activation is None:
            return None, _err(403, "not_activated"), ""
        return row, None, licence_hash(str(row["licence_id"]))
    finally:
        conn.close()


def _item_id(body: Optional[dict]) -> str:
    if not isinstance(body, dict):
        return ""
    raw = body.get("item_id")
    if not isinstance(raw, str):
        return ""
    return raw.strip()[:MAX_ITEM_ID]


def _items(conn: sqlite3.Connection, voted: Optional[set[str]] = None) -> tuple[list[dict], int, Optional[str]]:
    rows = conn.execute(
        """
        SELECT i.id, i.title, i.summary, i.state, i.sort_order,
               (SELECT COUNT(*) FROM pro_roadmap_votes v WHERE v.item_id = i.id) AS votes
        FROM pro_roadmap_items i
        ORDER BY i.sort_order ASC, i.id ASC
        """
    ).fetchall()
    items = []
    total = 0
    for row in rows:
        count = int(row["votes"])
        total += count
        entry: dict[str, Any] = {
            "id": row["id"], "title": row["title"], "summary": row["summary"],
            "state": row["state"], "votes": count,
        }
        if voted is not None:
            entry["voted"] = row["id"] in voted
        items.append(entry)
    latest = conn.execute("SELECT MAX(created_at) AS t FROM pro_roadmap_votes").fetchone()
    updated = latest["t"] if latest and latest["t"] else None
    return items, total, updated


def _voted_ids(conn: sqlite3.Connection, lhash: str) -> list[str]:
    rows = conn.execute(
        "SELECT item_id FROM pro_roadmap_votes WHERE licence_hash=? ORDER BY item_id", (lhash,)
    ).fetchall()
    return [str(r["item_id"]) for r in rows]


def _item_votes(conn: sqlite3.Connection, item_id: str) -> int:
    row = conn.execute("SELECT COUNT(*) AS n FROM pro_roadmap_votes WHERE item_id=?", (item_id,)).fetchone()
    return int(row["n"]) if row else 0


# --------------------------------------------------------------------------- endpoints

@router.get("")
async def roadmap(request: Request):
    https = lic._require_https(request)
    if https:
        return https
    limited = _limit(request)
    if limited:
        return limited
    conn = _connect()
    try:
        items, total, updated = _items(conn)
        return {
            "ok": True, "items": items, "total_votes": total, "updated_at": updated,
            "roadmap": "pro", "licence_required_to_vote": True,
        }
    finally:
        conn.close()


@router.get("/me")
async def roadmap_me(request: Request):
    row, error, lhash = _licence_for(request)
    if error:
        return error
    conn = _connect()
    try:
        voted = _voted_ids(conn, lhash)
        return {"ok": True, "voted": voted, "count": len(voted)}
    finally:
        conn.close()


@router.post("/vote")
async def roadmap_vote(request: Request):
    row, error, lhash = _licence_for(request)
    if error:
        return error
    body = await lic._json_body(request)
    item_id = _item_id(body)
    if not item_id:
        return _err(400, "bad_request")
    conn = _connect()
    try:
        exists = conn.execute("SELECT id FROM pro_roadmap_items WHERE id=?", (item_id,)).fetchone()
        if exists is None:
            return _err(404, "unknown_item")
        with _db_lock:
            already = conn.execute(
                "SELECT 1 FROM pro_roadmap_votes WHERE licence_hash=? AND item_id=?", (lhash, item_id)
            ).fetchone()
            if already is not None:
                return _err(409, "already_voted", item_id=item_id)
            try:
                with conn:
                    conn.execute(
                        "INSERT INTO pro_roadmap_votes(licence_hash, item_id, created_at) VALUES (?,?,?)",
                        (lhash, item_id, _iso_now()),
                    )
            except sqlite3.IntegrityError:
                return _err(409, "already_voted", item_id=item_id)
        return {
            "ok": True, "item_id": item_id, "voted": True,
            "votes": _item_votes(conn, item_id), "voted_items": _voted_ids(conn, lhash),
        }
    finally:
        conn.close()


@router.post("/unvote")
async def roadmap_unvote(request: Request):
    row, error, lhash = _licence_for(request)
    if error:
        return error
    body = await lic._json_body(request)
    item_id = _item_id(body)
    if not item_id:
        return _err(400, "bad_request")
    conn = _connect()
    try:
        exists = conn.execute("SELECT id FROM pro_roadmap_items WHERE id=?", (item_id,)).fetchone()
        if exists is None:
            return _err(404, "unknown_item")
        with _db_lock:
            with conn:
                cur = conn.execute(
                    "DELETE FROM pro_roadmap_votes WHERE licence_hash=? AND item_id=?", (lhash, item_id)
                )
            removed = cur.rowcount > 0
        return {
            "ok": True, "item_id": item_id, "voted": False, "removed": removed,
            "votes": _item_votes(conn, item_id), "voted_items": _voted_ids(conn, lhash),
        }
    finally:
        conn.close()


@router.get("/ping")
async def ping():
    return {"ok": True, "service": "opsroom-pro-roadmap", "schema": 1}


try:
    init_db()
except Exception as exc:  # noqa: BLE001
    print(f"pro_roadmap: init_db failed ({exc})", flush=True)
