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

# Career rank ladder from the app (CareerService.Ranks, round 0.84.0): seven
# rank ids. A rank-up post names the airline where the highest rank was earned.
CAREER_RANKS = (
    "cadet", "second_officer", "first_officer", "senior_first_officer",
    "captain", "training_captain", "check_captain",
)
CAREER_RANK_NAMES = {
    "cadet": "Cadet", "second_officer": "Second Officer", "first_officer": "First Officer",
    "senior_first_officer": "Senior First Officer", "captain": "Captain",
    "training_captain": "Training Captain", "check_captain": "Check Captain",
}
# Old ids the app maps to the 7-rank ladder (CareerService.LegacyRankIds), the
# short names, and the pre-0.84 contract ranks used by old career files.
CAREER_RANK_ALIASES = {
    "senior_captain": "captain", "fleet_captain": "check_captain",
    "cadet_first_officer": "cadet", "sfo": "senior_first_officer",
    "so": "second_officer", "fo": "first_officer",
}
# Airline name and code per app contract (CareerService.Contracts).
CAREER_CONTRACTS = {
    "regional_turboprop": ("Regional Connect", "RC"),
    "short_haul": ("Continental Short-Haul", "CS"),
    "leisure_long_haul": ("Leisure Long-Haul", "LL"),
    "flag_wide_body": ("Flag Carrier", "FC"),
    "global_premium": ("Global Premium", "GP"),
}
DEFAULT_CONTRACT_ID = "regional_turboprop"
# Rank gates mirrored from CareerService.Ranks: (reference hours, sectors,
# landings, landing quality, seniority). Hours are scaled by the pace factor.
CAREER_RANK_GATES = {
    "cadet": (0.0, 0, 0, 0.0, 0.0),
    "second_officer": (150.0, 75, 60, 55.0, 10.0),
    "first_officer": (400.0, 200, 160, 65.0, 20.0),
    "senior_first_officer": (1200.0, 600, 500, 72.0, 30.0),
    "captain": (1500.0, 800, 650, 78.0, 45.0),
    "training_captain": (3500.0, 1800, 1400, 82.0, 70.0),
    "check_captain": (6000.0, 3000, 2300, 86.0, 90.0),
}
CAREER_PACE_FACTORS = {"relaxed": 0.25, "standard": 0.5, "realistic": 1.0}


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
        # Highest public career rank already posted/seen for the licence; it only
        # goes up, so a new Cadet profile can never lower or repeat the post.
        conn.execute(
            "CREATE TABLE IF NOT EXISTS sync_career_public ("
            "licence_id TEXT PRIMARY KEY, rank_id TEXT NOT NULL, "
            "airline TEXT, updated_at TEXT NOT NULL)"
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


# --------------------------------------------------------------------------- career rank payload

def _norm_rank(raw: Any) -> str:
    text = str(raw or "").strip().lower().replace(" ", "_").replace("-", "_")
    text = CAREER_RANK_ALIASES.get(text, text)
    return text if text in CAREER_RANKS else ""


def _rank_index(rank: str) -> int:
    return CAREER_RANKS.index(rank) if rank in CAREER_RANKS else -1


def _num(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return number


def _progress_block(value: Any) -> Optional[float]:
    """Read a 0..1 progress value from {progress}|{percent} or a plain 0..1 number."""
    if isinstance(value, dict):
        number = _num(value.get("progress"))
        if number is not None:
            return max(0.0, min(1.0, number))
        number = _num(value.get("percent"))
        if number is not None:
            return max(0.0, min(1.0, number / 100.0))
        return None
    number = _num(value)
    if number is not None and 0.0 <= number <= 1.0:
        return number
    return None


def _compute_progress(rank_id: str, hours: Any, sectors: Any, landings: Any, quality: Any,
                      seniority: Any, pace: Any) -> Optional[float]:
    """Mirror CareerService.BuildRankProgress: the smallest ratio to the next rank gates.

    Gates and pace factors come from CareerService.Ranks / PaceFactor. Hours are
    scaled by the pace factor (relaxed x0.25, standard x0.5, realistic x1.0);
    sectors, landings, quality and seniority are not scaled. Top rank = 1.0.
    Returns None when the totals needed to compute a real value are missing.
    """
    index = _rank_index(rank_id)
    h, s, l, q, sen = (_num(hours), _num(sectors), _num(landings), _num(quality), _num(seniority))
    if index < 0 or None in (h, s, l, q, sen):
        return None
    l = max(0.0, l)
    q = max(0.0, min(100.0, q))
    sen = max(0.0, sen)
    if index + 1 >= len(CAREER_RANKS):
        return 1.0
    nxt = CAREER_RANK_GATES[CAREER_RANKS[index + 1]]
    factor = CAREER_PACE_FACTORS.get(str(pace or "standard").strip().lower(), 0.5)
    next_hours = round(nxt[0] * factor, 1)

    def ratio(current: float, required: float) -> float:
        return 1.0 if required <= 1e-9 else max(0.0, min(1.0, current / required))

    return round(min(ratio(h, next_hours), ratio(s, nxt[1]), ratio(l, nxt[2]), ratio(q, nxt[3]), ratio(sen, nxt[4])), 4)


def _airline_for(profile: dict) -> tuple[str, str]:
    """Airline name and code: profile fields first, else the app contract table."""
    airline = str(profile.get("airline") or "").strip()[:80]
    code = str(profile.get("airline_code") or "").strip().upper()[:8]
    contract_id = str(profile.get("contract_id") or DEFAULT_CONTRACT_ID).strip() or DEFAULT_CONTRACT_ID
    c_airline, c_code = CAREER_CONTRACTS.get(contract_id, ("", ""))
    if not airline:
        airline = c_airline
        if not code:
            code = c_code
    return airline, code


def _rank_entry(rank_id: str, airline: Any, code: Any, progress: Optional[float], source_id: Any) -> Optional[dict]:
    if rank_id not in CAREER_RANKS:
        return None
    entry: dict[str, Any] = {
        "rank_id": rank_id,
        "rank_name": CAREER_RANK_NAMES[rank_id],
        "airline": str(airline or "").strip()[:80],
        "airline_code": str(code or "").strip().upper()[:8],
        "source_id": str(source_id or ""),
    }
    if progress is not None:
        entry["progress"] = round(max(0.0, min(1.0, float(progress))), 4)
    return entry


def extract_career_profiles(payload: Any, source_id: str = "") -> list[dict]:
    """Profile entries found in one stored career payload.

    Reads the career file (``profile`` + ``totals``, with an optional
    ``rank_progress``/``progress`` block) and any ProfileSummaries list
    (``profiles`` or ``profile_list.profiles``). The rank id comes from
    ``rank_id`` (7-rank ladder) or legacy ``contract_rank``. Progress is the
    payload value when present, else computed from the totals with the app
    rank gates. Nothing is invented: a payload without a known rank adds none.
    """
    if not isinstance(payload, dict):
        return []
    entries: list[dict] = []
    pace = payload.get("progression_pace")
    lists: list[Any] = []
    if isinstance(payload.get("profiles"), list):
        lists.append(payload["profiles"])
    profile_list = payload.get("profile_list")
    if isinstance(profile_list, dict) and isinstance(profile_list.get("profiles"), list):
        lists.append(profile_list["profiles"])
    for rows in lists:
        for row in rows:
            if not isinstance(row, dict):
                continue
            rank_id = _norm_rank(row.get("rank_id") or row.get("contract_rank"))
            if not rank_id:
                continue
            airline, code = _airline_for(row)
            progress = _progress_block(row.get("progress"))
            if progress is None:
                progress = _progress_block(row.get("rank_progress"))
            if progress is None:
                progress = _compute_progress(rank_id, row.get("hours"), row.get("sectors"), row.get("landings"),
                                             row.get("landing_quality"), row.get("seniority"), pace)
            entry = _rank_entry(rank_id, airline, code, progress, row.get("id") or source_id)
            if entry:
                entries.append(entry)
    profile = payload.get("profile")
    if isinstance(profile, dict):
        rank_id = _norm_rank(profile.get("rank_id") or profile.get("contract_rank"))
        if rank_id:
            airline, code = _airline_for(profile)
            progress = None
            for block in (payload.get("rank_progress"), payload.get("progress"),
                          profile.get("rank_progress"), profile.get("progress")):
                progress = _progress_block(block)
                if progress is not None:
                    break
            if progress is None:
                totals = payload.get("totals") if isinstance(payload.get("totals"), dict) else {}
                achieved = _rank_index(rank_id)
                try:
                    achieved = max(achieved, int(profile.get("achieved_rank_index") or 0))
                except (TypeError, ValueError):
                    pass
                achieved = max(0, min(len(CAREER_RANKS) - 1, achieved))
                progress = _compute_progress(CAREER_RANKS[achieved], totals.get("block_hours"), totals.get("sectors"),
                                             totals.get("landings"), totals.get("landing_quality"),
                                             profile.get("seniority"), pace)
            source = profile.get("profile_id") or profile.get("id") or source_id or "profile"
            entry = _rank_entry(rank_id, airline, code, progress, source)
            if entry:
                entries.append(entry)
    return entries


def _profiles_from_records(career_records: Any) -> list[dict]:
    """All known profiles from stored career records, deduplicated, lowest rank first."""
    entries: list[dict] = []
    for item in career_records or []:
        if isinstance(item, tuple) and len(item) == 2:
            record_id, payload = item
        else:
            record_id, payload = "", item
        try:
            entries.extend(extract_career_profiles(payload, str(record_id or "")))
        except Exception:  # noqa: BLE001 - one bad stored payload never blocks sync
            continue
    best: dict[tuple, dict] = {}
    for entry in entries:
        key = (entry["rank_id"], entry["airline"].lower(), entry["airline_code"])
        current = best.get(key)
        if current is None or _profile_order(entry) > _profile_order(current):
            best[key] = entry
    return sorted(best.values(), key=lambda e: (_rank_index(e["rank_id"]), e.get("airline") or ""))


def _profile_order(entry: dict) -> tuple:
    progress = entry.get("progress")
    return (_rank_index(entry["rank_id"]), -1.0 if progress is None else float(progress),
            1 if entry.get("airline") else 0)


def highest_career_profile(career_records: Any) -> Optional[dict]:
    """Highest rank across every career profile, with the airline where it was earned.

    Ties on rank go to the higher progress. Returns None when there is no known
    rank with an airline (a post is never sent without the airline name).
    """
    profiles = _profiles_from_records(career_records)
    if not profiles:
        return None
    top = max(_rank_index(p["rank_id"]) for p in profiles)
    at_top = [p for p in profiles if _rank_index(p["rank_id"]) == top and p.get("airline")]
    if not at_top:
        return None
    return max(at_top, key=lambda p: -1.0 if p.get("progress") is None else float(p["progress"]))


def build_career_rank_payload(discord_id: int, career_records: Any, public_rank: str = "") -> Optional[dict]:
    """Build the 'career_rank' bot payload for the highest career profile.

    ``career_records`` is every stored career profile record of the licence as
    (record_id, payload) pairs or payload dicts. Returns None when nothing must
    be posted: no known rank, no airline, the highest rank is not above the
    stored public rank (never lower, never equal), or a brand-new career is
    only at the entry rank Cadet (not a promotion).
    """
    profiles = _profiles_from_records(career_records)
    best = highest_career_profile(career_records)
    if best is None:
        return None
    previous = _norm_rank(public_rank)
    if previous:
        if _rank_index(best["rank_id"]) <= _rank_index(previous):
            return None
    elif _rank_index(best["rank_id"]) == 0:
        return None
    out_profiles: list[dict] = []
    for profile in profiles:
        if not profile.get("airline"):
            continue
        row: dict[str, Any] = {
            "rank_id": profile["rank_id"],
            "airline": profile["airline"],
            "airline_code": profile["airline_code"],
        }
        if profile.get("progress") is not None:
            row["progress"] = profile["progress"]
        out_profiles.append(row)
    payload: dict[str, Any] = {
        "discord_id": int(discord_id),
        "from_rank": previous,
        "to_rank": best["rank_id"],
        "airline": best["airline"],
        "airline_code": best["airline_code"],
        "profiles": out_profiles,
    }
    if best.get("progress") is not None:
        payload["progress"] = best["progress"]
    return payload


def _career_payloads(path: Path, licence_id: str) -> list[tuple[str, Any]]:
    """All stored, non-deleted career profile records of one licence."""
    conn = None
    try:
        conn = _connect(path)
        rows = conn.execute(
            "SELECT record_id, payload_json FROM sync_records "
            "WHERE licence_id=? AND kind='career' AND deleted=0", (licence_id,)
        ).fetchall()
    except sqlite3.Error:
        return []
    finally:
        if conn is not None:
            conn.close()
    out: list[tuple[str, Any]] = []
    for row in rows:
        rid = str(row["record_id"] or "")
        if not (rid == "profile" or rid.startswith("profile")):
            continue
        try:
            payload = json.loads(row["payload_json"] or "null")
        except Exception:  # noqa: BLE001
            continue
        if isinstance(payload, dict):
            out.append((rid, payload))
    return out


def _public_career_rank(path: Path, licence_id: str) -> str:
    """Highest public rank already recorded for this licence, else ''."""
    conn = None
    try:
        conn = _connect(path)
        row = conn.execute(
            "SELECT rank_id FROM sync_career_public WHERE licence_id=?", (licence_id,)
        ).fetchone()
        return _norm_rank(row["rank_id"]) if row else ""
    except sqlite3.Error:
        return ""
    finally:
        if conn is not None:
            conn.close()


def _save_public_career_rank(path: Path, licence_id: str, rank_id: str, airline: str) -> None:
    """Raise the stored public rank; it never goes down (never demote)."""
    conn = None
    try:
        conn = _connect(path)
        conn.execute(
            "INSERT INTO sync_career_public(licence_id, rank_id, airline, updated_at) VALUES (?,?,?,?) "
            "ON CONFLICT(licence_id) DO UPDATE SET rank_id=excluded.rank_id, "
            "airline=excluded.airline, updated_at=excluded.updated_at",
            (licence_id, rank_id, airline or "", _now_iso()),
        )
        conn.commit()
    except sqlite3.Error:
        pass
    finally:
        if conn is not None:
            conn.close()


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


def _enqueue_career_rank(payload: dict) -> bool:
    """Queue one 'career_rank' action for the bot. Never raises."""
    if not int(payload.get("discord_id") or 0):
        return False
    path = _bot_db_path()
    if not path or not os.path.isfile(path):
        return False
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

    # Queue one rank-up post only after the sync batch is safely committed.
    # The highest rank across ALL career profile records wins, with the airline
    # where it was earned. A rank equal to or lower than the stored public rank
    # is skipped (never demote on a new Cadet profile). No Discord binding or no
    # bot DB means no event; sync itself still succeeds.
    career_rows = _career_payloads(path, licence_id)
    if career_rows:
        discord_id = _discord_id_for_licence(path, licence_key)
        if discord_id:
            previous = _public_career_rank(path, licence_id)
            payload = build_career_rank_payload(discord_id, career_rows, previous)
            if payload:
                # Store the posted rank only after the action is queued, so a
                # temporarily missing bot DB never swallows the next push.
                if _enqueue_career_rank(payload):
                    _save_public_career_rank(path, licence_id, payload["to_rank"], payload["airline"])
            else:
                # Remember an entry rank (or a rank without a post) so a later
                # lower rank can never post. Never lower the stored rank.
                highest = highest_career_profile(career_rows)
                if highest and (not previous or _rank_index(highest["rank_id"]) > _rank_index(previous)):
                    _save_public_career_rank(path, licence_id, highest["rank_id"], highest["airline"])

    return JSONResponse(
        content={"ok": True, "results": results, "server_time": _server_time()},
        headers={"Cache-Control": "no-store"},
    )
