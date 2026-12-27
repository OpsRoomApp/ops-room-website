"""OPS ROOM cloud pilot logbook sync API (round 0.48.0).

Syncs the pilot logbook, the career ledger and the scratchpad between the PCs
that share one OPS ROOM licence key.  The licence key is the only identity:
there is no account, no e-mail and no device binding here.

Auth: header ``X-Licence-Key``.  A key is accepted only while its row in the
``licences`` table is active, not expired, and its flags include
``pro.cloud_logbook``.  A revoked key gets HTTP 403 and no data.

Conflict model: every record carries a version and an ``updated_at`` stamp.
A push names the version it was based on (``base_version``).  When the stored
version has moved on, the newer ``updated_at`` wins (last write wins) and the
server records ``replaced_at`` on the record so the other PC learns that its
copy was replaced.  The loser gets the stored record back as
``replaced_by_remote``.

Tables live in the licence SQLite file (env LICENCE_DB_PATH):
  sync_records(licence_id, kind, record_id, version, updated_at, deleted,
               payload_json, replaced_at)

Endpoints (mounted under /api/sync):
  GET  /status
  POST /pull   {kinds?: [..]}
  POST /push   {records: [{kind, id, base_version, updated_at, deleted, payload}]}
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

import licence_guard

SYNC_FLAG = "pro.cloud_logbook"
KINDS = ("flight", "career", "scratchpad")
MAX_RECORDS_PER_PUSH = 200
MAX_RECORDS_PER_PULL = 2000
MAX_PAYLOAD_BYTES = 64 * 1024
MAX_BODY = 2 * 1024 * 1024

router = APIRouter(prefix="/api/sync", tags=["sync"])

_db_lock = threading.Lock()
_ready: set[str] = set()

# Career rank ladder from the app (CareerService.ContractRanks). Only the two
# promotion steps post a Discord message; nothing else is inferred.
CAREER_RANKS = ("cadet", "first_officer", "captain")
CAREER_RANK_UP = {
    ("cadet", "first_officer"): "First Officer",
    ("first_officer", "captain"): "Captain",
}


# --------------------------------------------------------------------------- helpers

def _db_path() -> Path:
    return Path(os.environ.get("LICENCE_DB_PATH", "/opt/opsroom-licences/licences.sqlite3"))


def _now() -> int:
    return int(time.time())


def _now_iso() -> str:
    return _utc_text(datetime.now(timezone.utc))


def _utc_text(dt: datetime) -> str:
    """Canonical UTC stamp: YYYY-MM-DDTHH:MM:SS[.mmm]Z (millisecond precision)."""
    dt = dt.astimezone(timezone.utc)
    base = dt.strftime("%Y-%m-%dT%H:%M:%S")
    ms = dt.microsecond // 1000
    return base + (".%03d" % ms if ms else "") + "Z"


def _parse_ts(text: Any) -> Optional[datetime]:
    if not isinstance(text, str):
        return None
    raw = text.strip()
    if not raw or len(raw) > 40:
        return None
    try:
        if raw.endswith("Z") or raw.endswith("z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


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
            CREATE TABLE IF NOT EXISTS sync_records (
                licence_id   TEXT NOT NULL,
                kind         TEXT NOT NULL,
                record_id    TEXT NOT NULL,
                version      INTEGER NOT NULL,
                updated_at   TEXT NOT NULL,
                deleted      INTEGER NOT NULL DEFAULT 0,
                payload_json TEXT,
                replaced_at  TEXT,
                PRIMARY KEY (licence_id, kind, record_id)
            )
            """
        )
        conn.commit()
    finally:
        conn.close()
    _ready.add(key)
    return path


class _Limiter:
    """In-memory sliding-window limiter (nothing is written to disk)."""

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
            if len(self._hits) > 20000:
                for old in [k for k, v in list(self._hits.items()) if not v]:
                    self._hits.pop(old, None)
            return True


_licence_limiter = _Limiter(180)   # sync requests per licence per minute


def _fail(status: int, detail: str, headers: Optional[dict[str, str]] = None) -> JSONResponse:
    return JSONResponse(status_code=status, content={"ok": False, "detail": detail}, headers=headers)


def _flags_of(raw: Any) -> list[str]:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:  # noqa: BLE001
            raw = [part.strip() for part in raw.split(",")]
    if not isinstance(raw, list):
        return []
    return [str(item) for item in raw]


def _require_https(request: Request) -> Optional[JSONResponse]:
    """Reject a plain-HTTP request when nginx forwards the client scheme."""
    proto = request.headers.get("x-forwarded-proto")
    if proto and proto.lower() != "https":
        return _fail(403, "https_required")
    return None


def _licence_for(request: Request):
    """Check X-Licence-Key through the shared guard, or return the 403/401/429 to send back."""
    row, failure = licence_guard.verify(request, flags=(SYNC_FLAG,))
    if failure is not None:
        status, code, headers = failure
        return None, _fail(status, code, headers)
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


def _row_view(row: sqlite3.Row) -> dict:
    payload: Any = None
    if row["payload_json"]:
        try:
            payload = json.loads(row["payload_json"])
        except Exception:  # noqa: BLE001
            payload = None
    return {
        "kind": row["kind"],
        "id": row["record_id"],
        "version": int(row["version"]),
        "updated_at": row["updated_at"],
        "deleted": bool(row["deleted"]),
        "payload": payload,
        "replaced_at": row["replaced_at"],
    }


def _server_time() -> str:
    return _utc_text(datetime.now(timezone.utc))


def _rank_from_payload(raw: Any) -> Optional[str]:
    """Return profile.contract_rank from a stored career payload, else None."""
    if not isinstance(raw, str) or not raw:
        return None
    try:
        payload = json.loads(raw)
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(payload, dict):
        return None
    profile = payload.get("profile")
    if not isinstance(profile, dict):
        return None
    rank = str(profile.get("contract_rank") or "").strip().lower()
    return rank if rank in CAREER_RANKS else None


def _bot_db_path() -> str:
    for key in ("OPS_CONTROL_DB", "OPS_CONTROL_DB_PATH"):
        value = os.environ.get(key)
        if value:
            return value
    return ""


def _discord_id_for_licence(path: Path, licence_key: str) -> int:
    """Look up the Discord account bound to a Pro licence key, else 0."""
    if not licence_key:
        return 0
    conn = None
    try:
        conn = _connect(path)
        row = conn.execute(
            "SELECT discord_id FROM stripe_orders "
            "WHERE licence_key=? AND discord_id IS NOT NULL AND status='fulfilled' "
            "ORDER BY COALESCE(paid_at, 0) DESC LIMIT 1",
            (licence_key,),
        ).fetchone()
        return int(row["discord_id"]) if row and row["discord_id"] else 0
    except Exception:  # noqa: BLE001
        return 0
    finally:
        if conn is not None:
            conn.close()


def _enqueue_career_rank(discord_id: int, from_rank: str, to_rank: str) -> bool:
    """Queue a 'career_rank' action for the bot. Never raises."""
    if not discord_id:
        return False
    path = _bot_db_path()
    if not path or not os.path.isfile(path):
        return False
    payload = {
        "discord_id": int(discord_id),
        "from_rank": from_rank,
        "to_rank": to_rank,
    }
    try:
        conn = sqlite3.connect(path, timeout=10)
        try:
            conn.execute("PRAGMA busy_timeout=5000")
            cols = {r[1] for r in conn.execute("PRAGMA table_info(pending_actions)").fetchall()}
            if not cols:
                return False
            conn.execute(
                "INSERT INTO pending_actions (action_type, payload_json, status, created_at) "
                "VALUES (?, ?, 'pending', ?)",
                ("career_rank", json.dumps(payload), _now_iso()),
            )
            conn.commit()
            return True
        finally:
            conn.close()
    except sqlite3.Error:
        return False


# --------------------------------------------------------------------------- endpoints

@router.get("/status")
async def sync_status(request: Request):
    https = _require_https(request)
    if https is not None:
        return https
    lic, err = _licence_for(request)
    if err is not None:
        return err
    assert lic is not None
    if not _licence_limiter.allow("lic:" + str(lic["licence_id"])):
        return _fail(429, "rate_limited", {"Retry-After": "60"})
    path = _ensure_db()
    conn = _connect(path)
    try:
        count = conn.execute(
            "SELECT COUNT(*) AS n FROM sync_records WHERE licence_id=?", (lic["licence_id"],)
        ).fetchone()["n"]
    finally:
        conn.close()
    return JSONResponse(
        content={
            "ok": True,
            "licence_id": lic["licence_id"],
            "flag": SYNC_FLAG,
            "records": int(count),
            "server_time": _server_time(),
        },
        headers={"Cache-Control": "no-store"},
    )


@router.post("/pull")
async def sync_pull(request: Request):
    https = _require_https(request)
    if https is not None:
        return https
    lic, err = _licence_for(request)
    if err is not None:
        return err
    assert lic is not None
    if not _licence_limiter.allow("lic:" + str(lic["licence_id"])):
        return _fail(429, "rate_limited", {"Retry-After": "60"})
    body = await _json_body(request)
    if body is None:
        return _fail(400, "bad_request")
    kinds = body.get("kinds")
    if kinds is not None:
        if not isinstance(kinds, list) or any(k not in KINDS for k in kinds):
            return _fail(400, "bad_request")
        kinds = [k for k in KINDS if k in kinds]
    path = _ensure_db()
    conn = _connect(path)
    try:
        if kinds:
            marks = ",".join("?" for _ in kinds)
            rows = conn.execute(
                f"SELECT * FROM sync_records WHERE licence_id=? AND kind IN ({marks}) "
                "ORDER BY kind, record_id LIMIT ?",
                (lic["licence_id"], *kinds, MAX_RECORDS_PER_PULL),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM sync_records WHERE licence_id=? ORDER BY kind, record_id LIMIT ?",
                (lic["licence_id"], MAX_RECORDS_PER_PULL),
            ).fetchall()
    finally:
        conn.close()
    return JSONResponse(
        content={"ok": True, "records": [_row_view(r) for r in rows], "server_time": _server_time()},
        headers={"Cache-Control": "no-store"},
    )


@router.post("/push")
async def sync_push(request: Request):
    https = _require_https(request)
    if https is not None:
        return https
    lic, err = _licence_for(request)
    if err is not None:
        return err
    assert lic is not None
    if not _licence_limiter.allow("lic:" + str(lic["licence_id"])):
        return _fail(429, "rate_limited", {"Retry-After": "60"})
    body = await _json_body(request)
    if body is None:
        return _fail(400, "bad_request")
    records = body.get("records")
    if not isinstance(records, list):
        return _fail(400, "bad_request")
    if len(records) > MAX_RECORDS_PER_PUSH:
        return _fail(413, "too_many_records")

    # Validate every record before touching the table: one bad record rejects the batch.
    clean: list[dict] = []
    for index, rec in enumerate(records):
        if not isinstance(rec, dict):
            return JSONResponse(status_code=400, content={"ok": False, "detail": "bad_record", "index": index})
        kind = rec.get("kind")
        rid = rec.get("id")
        base_version = rec.get("base_version", 0)
        deleted = rec.get("deleted", False)
        updated = _parse_ts(rec.get("updated_at"))
        payload = rec.get("payload")
        if (
            kind not in KINDS
            or not isinstance(rid, str)
            or not rid
            or len(rid) > 128
            or not isinstance(base_version, int)
            or isinstance(base_version, bool)
            or base_version < 0
            or not isinstance(deleted, bool)
            or updated is None
        ):
            return JSONResponse(status_code=400, content={"ok": False, "detail": "bad_record", "index": index})
        payload_json: Optional[str] = None
        if not deleted:
            if not isinstance(payload, (dict, list)):
                return JSONResponse(status_code=400, content={"ok": False, "detail": "bad_record", "index": index})
            try:
                payload_json = json.dumps(payload, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
            except (TypeError, ValueError):
                return JSONResponse(status_code=400, content={"ok": False, "detail": "bad_record", "index": index})
            if len(payload_json.encode("utf-8")) > MAX_PAYLOAD_BYTES:
                return JSONResponse(status_code=413, content={"ok": False, "detail": "payload_too_large", "index": index})
        clean.append(
            {
                "kind": kind,
                "id": rid,
                "base_version": base_version,
                "deleted": deleted,
                "updated_at": _utc_text(updated),
                "updated_dt": updated,
                "payload_json": payload_json,
            }
        )

    licence_id = str(lic["licence_id"])
    licence_key = str(lic.get("licence_key") or "")
    results: list[dict] = []
    rank_events: list[tuple[str, str]] = []
    path = _ensure_db()
    with _db_lock:
        conn = _connect(path)
        try:
            conn.execute("BEGIN IMMEDIATE")
            for rec in clean:
                existing = conn.execute(
                    "SELECT * FROM sync_records WHERE licence_id=? AND kind=? AND record_id=?",
                    (licence_id, rec["kind"], rec["id"]),
                ).fetchone()
                old_rank = None
                if existing is not None and not existing["deleted"]:
                    old_rank = _rank_from_payload(existing["payload_json"])
                status = "accepted"
                if existing is None:
                    conn.execute(
                        "INSERT INTO sync_records(licence_id, kind, record_id, version, updated_at, deleted, payload_json, replaced_at) "
                        "VALUES (?,?,?,?,?,?,?,NULL)",
                        (
                            licence_id,
                            rec["kind"],
                            rec["id"],
                            1,
                            rec["updated_at"],
                            1 if rec["deleted"] else 0,
                            rec["payload_json"],
                        ),
                    )
                elif int(rec["base_version"]) == int(existing["version"]):
                    conn.execute(
                        "UPDATE sync_records SET version=?, updated_at=?, deleted=?, payload_json=? "
                        "WHERE licence_id=? AND kind=? AND record_id=?",
                        (
                            int(existing["version"]) + 1,
                            rec["updated_at"],
                            1 if rec["deleted"] else 0,
                            rec["payload_json"],
                            licence_id,
                            rec["kind"],
                            rec["id"],
                        ),
                    )
                else:
                    # Conflict: last write wins by updated_at (strictly newer replaces the stored row).
                    stored_dt = _parse_ts(existing["updated_at"]) or datetime.min.replace(tzinfo=timezone.utc)
                    if rec["updated_dt"] > stored_dt:
                        conn.execute(
                            "UPDATE sync_records SET version=?, updated_at=?, deleted=?, payload_json=?, replaced_at=? "
                            "WHERE licence_id=? AND kind=? AND record_id=?",
                            (
                                int(existing["version"]) + 1,
                                rec["updated_at"],
                                1 if rec["deleted"] else 0,
                                rec["payload_json"],
                                _now_iso(),
                                licence_id,
                                rec["kind"],
                                rec["id"],
                            ),
                        )
                        status = "replaced_remote"
                    else:
                        status = "replaced_by_remote"
                row = conn.execute(
                    "SELECT * FROM sync_records WHERE licence_id=? AND kind=? AND record_id=?",
                    (licence_id, rec["kind"], rec["id"]),
                ).fetchone()
                if (
                    status in ("accepted", "replaced_remote")
                    and rec["kind"] == "career"
                    and rec["id"] == "profile"
                    and not rec["deleted"]
                ):
                    new_rank = _rank_from_payload(rec["payload_json"])
                    if old_rank and new_rank and (old_rank, new_rank) in CAREER_RANK_UP:
                        rank_events.append((old_rank, new_rank))
                results.append({"kind": rec["kind"], "id": rec["id"], "status": status, "record": _row_view(row)})
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # Queue rank-up messages only after the sync batch is safely committed.
    # No Discord binding or no bot DB means no event; sync itself still succeeds.
    for from_rank, to_rank in rank_events:
        discord_id = _discord_id_for_licence(path, licence_key)
        if discord_id:
            _enqueue_career_rank(discord_id, from_rank, to_rank)

    return JSONResponse(
        content={"ok": True, "results": results, "server_time": _server_time()},
        headers={"Cache-Control": "no-store"},
    )
