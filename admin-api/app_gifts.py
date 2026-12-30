"""Gift OPS ROOM Pro licences to current Discord server members (prepared only).

The bot sends the filtered member list (bots removed, staff optional). This
module only touches the licence database:

  POST /api/pro/gift/dry-run  -> count + list of members who would get a key
  POST /api/pro/gift/apply    -> mint one real Pro licence per Discord ID

Rules:
  * Same licence row shape as a paid Pro key: plan 'pro', full PRO_FLAGS,
    6 seats, active, no practical expiry (2100-01-01), note = source tag.
  * Discord ID is linked in ``pro_gifts`` (not in ``stripe_orders``).
  * Idempotent: a member with an active paid Pro licence or any existing gift
    gets no second licence. Repeating apply returns them as skipped.
  * Dry run writes nothing and opens the database read-only.
  * No email is sent here. The bot sends the DM after apply.
"""

from __future__ import annotations

import json
import secrets
import sqlite3
import time
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

import app_stripe as st

router = APIRouter(prefix="/api/pro/gift", tags=["pro-gift"])

GIFT_SOURCE = "gift_members_2026_12"
NO_EXPIRY_TS = 4102444800  # 2100-01-01 UTC: no practical expiry for a gift key
MAX_MEMBERS = 1000


def _json(content: dict[str, Any], status_code: int = 200, headers: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse(status_code=status_code, content=content, headers=headers)


def _err(status_code: int, detail: str) -> JSONResponse:
    return _json({"ok": False, "detail": detail}, status_code)


def _clean_members(body: Any) -> tuple[list[dict[str, Any]], str | None]:
    if not isinstance(body, dict):
        return [], "bad_request"
    raw = body.get("members")
    if not isinstance(raw, list):
        return [], "bad_request"
    if len(raw) > MAX_MEMBERS:
        return [], "too_many_members"
    seen: set[int] = set()
    members: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            return [], "bad_request"
        raw_id = item.get("discord_id")
        if isinstance(raw_id, bool):
            return [], "bad_request"
        try:
            discord_id = int(raw_id)
        except (TypeError, ValueError):
            return [], "bad_request"
        if discord_id <= 0 or discord_id in seen:
            continue
        seen.add(discord_id)
        name = str(item.get("name") or "").strip()[:100]
        members.append({"discord_id": discord_id, "name": name})
    return members, None


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone()
    return row is not None


def _existing_ids(conn: sqlite3.Connection, members: list[dict[str, Any]]) -> set[int]:
    """Discord IDs that already hold an active paid Pro licence or any gift."""
    found: set[int] = set()
    now = int(time.time())
    has_gifts = _has_table(conn, "pro_gifts")
    for m in members:
        uid = m["discord_id"]
        if has_gifts:
            gift = conn.execute(
                "SELECT 1 FROM pro_gifts WHERE discord_id=? LIMIT 1", (uid,)
            ).fetchone()
            if gift is not None:
                found.add(uid)
                continue
        paid = conn.execute(
            "SELECT 1 FROM stripe_orders o "
            "JOIN licences l ON l.licence_key = o.licence_key "
            "WHERE o.discord_id=? AND o.status='fulfilled' "
            "AND o.licence_key IS NOT NULL AND o.licence_key <> '' "
            "AND o.revoked_at IS NULL AND l.status='active' AND l.expires_at > ? "
            "LIMIT 1",
            (uid, now),
        ).fetchone()
        if paid is not None:
            found.add(uid)
    return found


def _ro_connect() -> sqlite3.Connection:
    path = st._db_path()
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=15000")
    return conn


@router.post("/dry-run")
async def gift_dry_run(request: Request):
    """Read-only preview: who would get a gift key and who already has Pro."""
    if not st._bot_authorized(request):
        return _json({"ok": False, "error": "unauthorized"}, 401)
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        body = None
    members, error = _clean_members(body)
    if error:
        return _err(400, error)
    try:
        conn = _ro_connect()
        try:
            existing = _existing_ids(conn, members)
        finally:
            conn.close()
    except sqlite3.Error:
        return _err(503, "unavailable")
    would_gift = [m for m in members if m["discord_id"] not in existing]
    already = [m for m in members if m["discord_id"] in existing]
    return _json({
        "ok": True,
        "source": GIFT_SOURCE,
        "total_members": len(members),
        "would_gift_count": len(would_gift),
        "already_count": len(already),
        "would_gift": would_gift,
        "already_has": already,
    }, headers={"Cache-Control": "no-store"})


@router.post("/apply")
async def gift_apply(request: Request):
    """Mint and link one real Pro licence per member. Idempotent."""
    if not st._bot_authorized(request):
        return _json({"ok": False, "error": "unauthorized"}, 401)
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        body = None
    members, error = _clean_members(body)
    if error:
        return _err(400, error)
    if isinstance(body, dict) and body.get("source") not in (None, "", GIFT_SOURCE):
        return _err(400, "bad_source")

    granted: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    now = int(time.time())
    try:
        with st._db_lock:
            conn = st._connect()
            try:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS pro_gifts (
                        discord_id   INTEGER PRIMARY KEY,
                        licence_key  TEXT NOT NULL UNIQUE,
                        licence_id   TEXT NOT NULL UNIQUE,
                        source       TEXT NOT NULL,
                        created_at   INTEGER NOT NULL
                    )
                    """
                )
                conn.execute("BEGIN IMMEDIATE")
                existing = _existing_ids(conn, members)
                for m in members:
                    uid = m["discord_id"]
                    if uid in existing:
                        skipped.append({"discord_id": uid, "name": m["name"], "reason": "already_has_licence"})
                        continue
                    licence_key = ""
                    for _ in range(20):
                        candidate = st.new_key()
                        if conn.execute(
                            "SELECT 1 FROM licences WHERE licence_key=?", (candidate,)
                        ).fetchone() is None:
                            licence_key = candidate
                            break
                    if not licence_key:
                        conn.rollback()
                        return _err(503, "could_not_allocate_key")
                    licence_id = "lic_" + secrets.token_hex(8)
                    conn.execute(
                        "INSERT INTO licences(licence_key, licence_id, plan, flags, seats, status, created_at, expires_at, note) "
                        "VALUES (?,?,?,?,?,?,?,?,?)",
                        (
                            licence_key,
                            licence_id,
                            "pro",
                            json.dumps(list(st.PRO_FLAGS)),
                            st.DEFAULT_SEATS,
                            "active",
                            now,
                            NO_EXPIRY_TS,
                            GIFT_SOURCE,
                        ),
                    )
                    conn.execute(
                        "INSERT INTO pro_gifts(discord_id, licence_key, licence_id, source, created_at) "
                        "VALUES (?,?,?,?,?)",
                        (uid, licence_key, licence_id, GIFT_SOURCE, now),
                    )
                    granted.append({
                        "discord_id": uid,
                        "name": m["name"],
                        "licence_key": licence_key,
                        "licence_id": licence_id,
                    })
                conn.commit()
            except Exception:
                try:
                    conn.rollback()
                except sqlite3.Error:
                    pass
                raise
            finally:
                conn.close()
        try:
            import stt_relay_link
            for item in granted:
                stt_relay_link.sync_licence(item.get("licence_key"))
        except Exception:  # noqa: BLE001
            pass
    except sqlite3.Error:
        return _err(503, "unavailable")
    return _json({
        "ok": True,
        "source": GIFT_SOURCE,
        "granted_count": len(granted),
        "skipped_count": len(skipped),
        "granted": granted,
        "skipped": skipped,
    }, headers={"Cache-Control": "no-store"})
