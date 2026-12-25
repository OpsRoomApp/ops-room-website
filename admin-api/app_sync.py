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

SYNC_FLAG = "pro.cloud_logbook"
KINDS = ("flight", "career", "scratchpad")
MAX_RECORDS_PER_PUSH = 200
MAX_RECORDS_PER_PULL = 2000
MAX_PAYLOAD_BYTES = 64 * 1024
MAX_BODY = 2 * 1024 * 1024

router = APIRouter(prefix="/api/sync", tags=["sync"])

_db_lock = threading.Lock()
_ready: set[str] = set()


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


def _licence_for(request: Request) -> tuple[Optional[sqlite3.Row], Optional[JSONResponse]]:
    """Return the licence row for X-Licence-Key, or the 403 to send back."""
    key = (request.headers.get("x-licence-key") or "").strip().upper()
    if not key:
        return None, _fail(403, "invalid_key")
    path = _ensure_db()
    conn = _connect(path)
    try:
        row = conn.execute(
            "SELECT licence_id, plan, flags, status, expires_at FROM licences WHERE UPPER(licence_key)=?",
            (key,),
        ).fetchone()
    except sqlite3.Error:
        return None, _fail(503, "unavailable")
    finally:
        conn.close()
    if row is None:
        return None, _fail(403, "invalid_key")
    if str(row["status"] or "").lower() != "active":
        return None, _fail(403, "revoked")
    if int(row["expires_at"] or 0) <= _now():
        return None, _fail(403, "expired")
    if SYNC_FLAG not in _flags_of(row["flags"]):
        return None, _fail(403, "flag_off")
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


# --------------------------------------------------------------------------- endpoints

@router.get("/status")
async def sync_status(request: Request):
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
    results: list[dict] = []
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
                results.append({"kind": rec["kind"], "id": rec["id"], "status": status, "record": _row_view(row)})
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    return JSONResponse(
        content={"ok": True, "results": results, "server_time": _server_time()},
        headers={"Cache-Control": "no-store"},
    )
