"""Link between Pro licences (admin-api) and OPS ROOM STT relay tokens.

Admin-api and the STT relay share one SQLite file (``STT_RELAY_DB``, default
``/opt/opsroom-stt-relay/relay.db``).  The relay reads tokens on every request,
so a token row written here is valid (or revoked) at once.  The plaintext relay
token for a licence is kept in the licence DB (``LICENCE_DB_PATH``, the same
private 0600 file that holds the licence keys) in ``stt_relay_tokens``.

One relay token per Pro licence: name ``lic:<licence_id>``.  A token is created
when the licence becomes an active Pro licence (activation, Stripe purchase,
gift, admin grant) and revoked when the licence is revoked, refunded, charged
back, expired or auto-revoked.

No function here raises to its caller: hooks run inside licence and payment
flows and must never break them.  Every path is idempotent.

Environment (read at call time):
  STT_RELAY_DB          relay SQLite path
  STT_MONTHLY_MINUTES   default monthly cloud STT cap per licence (120)
  STT_BURST_SECONDS     burst cap in any rolling 60 s (60)
  STT_RELAY_PUBLIC_URL  relay base URL shown to the app (may be empty)
  LICENCE_DB_PATH       licence SQLite path
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import secrets
import shutil
import sqlite3
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

_log = logging.getLogger(__name__)

DEFAULT_RELAY_DB = "/opt/opsroom-stt-relay/relay.db"
DEFAULT_LICENCE_DB = "/opt/opsroom-licences/licences.sqlite3"
DEFAULT_MONTHLY_MINUTES = 120
DEFAULT_BURST_SECONDS = 60
TOKEN_PREFIX = "opsr_"

_lock = threading.RLock()


# --------------------------------------------------------------------------- env / time


def _relay_db_path() -> Path:
    return Path(os.environ.get("STT_RELAY_DB") or DEFAULT_RELAY_DB)


def _licence_db_path() -> Path:
    return Path(os.environ.get("LICENCE_DB_PATH") or DEFAULT_LICENCE_DB)


def _env_int(name: str, default: int, low: int, high: int) -> int:
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return value if low <= value <= high else default


def default_monthly_minutes() -> int:
    return _env_int("STT_MONTHLY_MINUTES", DEFAULT_MONTHLY_MINUTES, 1, 100000)


def burst_seconds_default() -> int:
    return _env_int("STT_BURST_SECONDS", DEFAULT_BURST_SECONDS, 1, 3600)


def public_relay_url() -> str:
    return (os.environ.get("STT_RELAY_PUBLIC_URL") or "").strip().rstrip("/")


def month_bounds(now: Optional[float] = None) -> tuple[int, int]:
    """Epoch bounds (start, next start) of the UTC calendar month holding ``now``."""
    stamp = time.time() if now is None else float(now)
    dt = datetime.fromtimestamp(stamp, tz=timezone.utc)
    start = datetime(dt.year, dt.month, 1, tzinfo=timezone.utc)
    if dt.month == 12:
        nxt = datetime(dt.year + 1, 1, 1, tzinfo=timezone.utc)
    else:
        nxt = datetime(dt.year, dt.month + 1, 1, tzinfo=timezone.utc)
    return int(start.timestamp()), int(nxt.timestamp())


def _month_key(stamp: float) -> str:
    return time.strftime("%Y-%m", time.gmtime(stamp))


def _parse_month(month: Optional[str]) -> tuple[str, int, int]:
    """Return (YYYY-MM, start, next_start); an empty or bad month means the current UTC month."""
    text = (month or "").strip()
    if text:
        try:
            dt = datetime.strptime(text, "%Y-%m").replace(tzinfo=timezone.utc)
            start = int(dt.timestamp())
            if dt.month == 12:
                nxt = int(datetime(dt.year + 1, 1, 1, tzinfo=timezone.utc).timestamp())
            else:
                nxt = int(datetime(dt.year, dt.month + 1, 1, tzinfo=timezone.utc).timestamp())
            return dt.strftime("%Y-%m"), start, nxt
        except ValueError:
            pass
    start, nxt = month_bounds()
    return _month_key(start), start, nxt


# --------------------------------------------------------------------------- helpers


def _hash_token(token: str) -> str:
    return hashlib.sha256((token or "").encode("utf-8")).hexdigest()


def _new_token() -> str:
    return TOKEN_PREFIX + secrets.token_hex(24)


def _mask_key(key: Any) -> str:
    text = str(key or "").strip()
    return ("..." + text[-4:]) if text else "unknown"


def _label(note: Any, key: Any) -> str:
    text = str(note or "").strip()
    if text:
        return text[:80]
    return _mask_key(key)


def _flags_of(raw: Any) -> list[str]:
    if isinstance(raw, list):
        return [str(item) for item in raw]
    try:
        value = json.loads(raw or "[]")
    except (TypeError, ValueError):
        return []
    if isinstance(value, list):
        return [str(item) for item in value]
    return []


def _is_pro_active(row: Any, now: Optional[int] = None) -> bool:
    """Active Pro licence: plan pro or a pro.* flag, status active, not expired."""
    if row is None:
        return False
    stamp = int(time.time()) if now is None else int(now)
    try:
        status = str(row["status"] or "").strip().lower()
        plan = str(row["plan"] or "").strip().lower()
        flags = _flags_of(row["flags"])
    except (KeyError, IndexError, TypeError):
        return False
    expires = 0
    try:
        expires = int(row["expires_at"] or 0)
    except (KeyError, IndexError, TypeError, ValueError):
        expires = 0
    if expires and expires <= stamp:
        return False
    if status != "active":
        return False
    return plan == "pro" or any(flag.startswith("pro.") for flag in flags)


# --------------------------------------------------------------------------- connections


def _connect_licence(create_table: bool = False) -> Optional[sqlite3.Connection]:
    path = _licence_db_path()
    if not path.is_file():
        return None
    conn = sqlite3.connect(str(path), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=15000")
    try:
        conn.execute("PRAGMA journal_mode=WAL")
    except sqlite3.Error:
        pass
    if create_table:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS stt_relay_tokens (
                licence_id      TEXT PRIMARY KEY,
                licence_key     TEXT NOT NULL DEFAULT '',
                token           TEXT NOT NULL,
                relay_token_id  INTEGER,
                name            TEXT NOT NULL,
                monthly_minutes INTEGER NOT NULL DEFAULT 120,
                created_at      INTEGER NOT NULL,
                revoked_at      INTEGER,
                updated_at      INTEGER NOT NULL
            )
            """
        )
    return conn


def _connect_relay(create_schema: bool = True) -> sqlite3.Connection:
    """Open the relay DB read-write.  The file must already exist (the relay owns it)."""
    path = _relay_db_path()
    if not path.is_file():
        raise FileNotFoundError("relay store is not available")
    conn = sqlite3.connect(str(path), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=10000")
    try:
        conn.execute("PRAGMA journal_mode=WAL")
    except sqlite3.Error:
        pass
    if create_schema:
        _ensure_relay_schema(conn)
    return conn


def _ensure_relay_schema(conn: sqlite3.Connection) -> None:
    """Same tokens/usage_log schema as the relay; idempotent, also migrates old DBs."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS tokens(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            token_hash TEXT NOT NULL UNIQUE,
            created_at REAL NOT NULL,
            revoked_at REAL,
            daily_minutes INTEGER NOT NULL DEFAULT 0,
            minute_seconds INTEGER NOT NULL DEFAULT 60,
            licence_id TEXT NOT NULL DEFAULT '',
            monthly_minutes INTEGER NOT NULL DEFAULT 120
        )
        """
    )
    cols = {row[1] for row in conn.execute("PRAGMA table_info(tokens)")}
    if "licence_id" not in cols:
        conn.execute("ALTER TABLE tokens ADD COLUMN licence_id TEXT NOT NULL DEFAULT ''")
    if "monthly_minutes" not in cols:
        conn.execute("ALTER TABLE tokens ADD COLUMN monthly_minutes INTEGER NOT NULL DEFAULT 120")
    if "daily_minutes" not in cols:
        conn.execute("ALTER TABLE tokens ADD COLUMN daily_minutes INTEGER NOT NULL DEFAULT 0")
    if "minute_seconds" not in cols:
        conn.execute("ALTER TABLE tokens ADD COLUMN minute_seconds INTEGER NOT NULL DEFAULT 60")
    conn.execute(
        """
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
        )
        """
    )
    ucols = {row[1] for row in conn.execute("PRAGMA table_info(usage_log)")}
    if "customer_id" not in ucols:
        conn.execute("ALTER TABLE usage_log ADD COLUMN customer_id TEXT NOT NULL DEFAULT ''")
    if "session_duration_seconds" not in ucols:
        conn.execute(
            "ALTER TABLE usage_log ADD COLUMN session_duration_seconds REAL NOT NULL DEFAULT 0"
        )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_usage_token_time ON usage_log(token_id, started_at)")
    conn.commit()


def relay_store_ok() -> bool:
    """True when the relay SQLite store exists and has a readable tokens table."""
    conn, tmpdir = _relay_snapshot()
    if conn is None:
        return False
    try:
        conn.execute("SELECT id FROM tokens LIMIT 1").fetchall()
        return True
    except sqlite3.Error:
        return False
    finally:
        conn.close()
        if tmpdir:
            shutil.rmtree(tmpdir, ignore_errors=True)


def _relay_snapshot() -> tuple[Optional[sqlite3.Connection], Optional[str]]:
    """Read-only view of the relay DB: copies db + wal + shm to a temp folder."""
    path = _relay_db_path()
    if not path.is_file():
        return None, None
    tmpdir = tempfile.mkdtemp(prefix="stt-relay-read-")
    try:
        for suffix in ("", "-wal", "-shm"):
            src = Path(str(path) + suffix)
            if src.is_file():
                shutil.copy2(src, os.path.join(tmpdir, "relay.db" + suffix))
        conn = sqlite3.connect(os.path.join(tmpdir, "relay.db"), timeout=5)
        conn.row_factory = sqlite3.Row
        return conn, tmpdir
    except Exception:  # noqa: BLE001
        shutil.rmtree(tmpdir, ignore_errors=True)
        return None, None


# --------------------------------------------------------------------------- licence lookup


def _licence_row_by_key(conn: sqlite3.Connection, licence_key: Any) -> Optional[sqlite3.Row]:
    key = str(licence_key or "").strip().upper()
    if not key:
        return None
    try:
        return conn.execute(
            "SELECT licence_key, licence_id, plan, flags, status, expires_at, note, created_at "
            "FROM licences WHERE UPPER(licence_key)=?",
            (key,),
        ).fetchone()
    except sqlite3.Error:
        return None


def _licence_row_by_id(conn: sqlite3.Connection, licence_id: Any) -> Optional[sqlite3.Row]:
    ident = str(licence_id or "").strip()
    if not ident:
        return None
    try:
        return conn.execute(
            "SELECT licence_key, licence_id, plan, flags, status, expires_at, note, created_at "
            "FROM licences WHERE licence_id=?",
            (ident,),
        ).fetchone()
    except sqlite3.Error:
        return None


def _mapping_row(conn: Optional[sqlite3.Connection], licence_id: str) -> Optional[sqlite3.Row]:
    if conn is None or not licence_id:
        return None
    try:
        return conn.execute(
            "SELECT * FROM stt_relay_tokens WHERE licence_id=?", (licence_id,)
        ).fetchone()
    except sqlite3.Error:
        return None


def _upsert_mapping(conn: sqlite3.Connection, licence_id: str, licence_key: str, token: str,
                    relay_token_id: Optional[int], name: str, monthly_minutes: int,
                    created_at: int, revoked_at: Optional[int]) -> None:
    now = int(time.time())
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS stt_relay_tokens (
            licence_id      TEXT PRIMARY KEY,
            licence_key     TEXT NOT NULL DEFAULT '',
            token           TEXT NOT NULL,
            relay_token_id  INTEGER,
            name            TEXT NOT NULL,
            monthly_minutes INTEGER NOT NULL DEFAULT 120,
            created_at      INTEGER NOT NULL,
            revoked_at      INTEGER,
            updated_at      INTEGER NOT NULL
        )
        """
    )
    conn.execute(
        "INSERT INTO stt_relay_tokens(licence_id, licence_key, token, relay_token_id, name, "
        "monthly_minutes, created_at, revoked_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?) "
        "ON CONFLICT(licence_id) DO UPDATE SET licence_key=excluded.licence_key, token=excluded.token, "
        "relay_token_id=excluded.relay_token_id, name=excluded.name, monthly_minutes=excluded.monthly_minutes, "
        "created_at=excluded.created_at, revoked_at=excluded.revoked_at, updated_at=excluded.updated_at",
        (licence_id, licence_key, token, relay_token_id, name, int(monthly_minutes),
         int(created_at), revoked_at, now),
    )


# --------------------------------------------------------------------------- sync


def sync_licence(licence_key: Any) -> dict[str, Any]:
    """Create, keep or revoke the relay token for the licence with this key."""
    return _sync(key=licence_key)


def sync_licence_id(licence_id: Any) -> dict[str, Any]:
    """Create, keep or revoke the relay token for this licence id."""
    return _sync(licence_id=licence_id)


def _sync(key: Any = None, licence_id: Any = None) -> dict[str, Any]:
    out: dict[str, Any] = {"ok": False, "licence_id": "", "state": "none", "reason": ""}
    try:
        with _lock:
            lconn = _connect_licence(create_table=True)
            if lconn is None:
                out.update({"state": "error", "reason": "licence_store_unavailable"})
                return out
            try:
                row = _licence_row_by_id(lconn, licence_id) if licence_id else _licence_row_by_key(lconn, key)
                if row is None:
                    out.update({"state": "none", "reason": "licence_not_found"})
                    return out
                ident = str(row["licence_id"] or "")
                licence_key = str(row["licence_key"] or "")
                out["licence_id"] = ident
                if not ident:
                    out.update({"state": "none", "reason": "licence_without_id"})
                    return out
                try:
                    rconn = _connect_relay(create_schema=True)
                except Exception as exc:  # noqa: BLE001
                    out.update({"ok": True, "state": "error", "reason": "relay_store_unavailable",
                                "detail": type(exc).__name__})
                    return out
                try:
                    if _is_pro_active(row):
                        out.update(_sync_active(lconn, rconn, row))
                    else:
                        out.update(_sync_revoked(lconn, rconn, ident))
                finally:
                    rconn.close()
            finally:
                lconn.close()
    except Exception as exc:  # noqa: BLE001
        _log.warning("stt_relay_link: sync failed (%s)", type(exc).__name__)
        out.update({"ok": False, "state": "error", "reason": type(exc).__name__})
    return out


def _relay_row_by_licence(rconn: sqlite3.Connection, ident: str) -> Optional[sqlite3.Row]:
    try:
        return rconn.execute(
            "SELECT * FROM tokens WHERE licence_id=? ORDER BY (revoked_at IS NULL) DESC, id DESC LIMIT 1",
            (ident,),
        ).fetchone()
    except sqlite3.Error:
        return None


def _sync_active(lconn: sqlite3.Connection, rconn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
    ident = str(row["licence_id"])
    licence_key = str(row["licence_key"] or "")
    name = "lic:" + ident
    default_cap = default_monthly_minutes()
    burst = burst_seconds_default()
    now = int(time.time())
    mapping = _mapping_row(lconn, ident)
    relay_row = _relay_row_by_licence(rconn, ident)

    # Case 1: mapping + relay row agree; clear a revoked flag (restore) when needed.
    if mapping is not None and relay_row is not None:
        same_token = str(relay_row["token_hash"] or "") == _hash_token(str(mapping["token"] or ""))
        if same_token:
            was_revoked = relay_row["revoked_at"] is not None or mapping["revoked_at"] is not None
            cap = int(relay_row["monthly_minutes"] or mapping["monthly_minutes"] or default_cap)
            try:
                rconn.execute(
                    "UPDATE tokens SET revoked_at=NULL, licence_id=?, monthly_minutes=?, minute_seconds=? WHERE id=?",
                    (ident, cap, burst, int(relay_row["id"])),
                )
                rconn.commit()
            except sqlite3.Error:
                rconn.rollback()
            try:
                lconn.execute(
                    "UPDATE stt_relay_tokens SET licence_key=?, relay_token_id=?, name=?, monthly_minutes=?, "
                    "revoked_at=NULL, updated_at=? WHERE licence_id=?",
                    (licence_key, int(relay_row["id"]), name, cap, now, ident),
                )
                lconn.commit()
            except sqlite3.Error:
                lconn.rollback()
            return {"ok": True, "state": "active", "reason": "restored" if was_revoked else "unchanged"}

    # Case 2: mapping has a token whose row was revoked in the relay: restore it.
    if mapping is not None and relay_row is not None and str(relay_row["token_hash"] or "") == _hash_token(
        str(mapping["token"] or "")
    ):
        cap = int(relay_row["monthly_minutes"] or mapping["monthly_minutes"] or default_cap)
        try:
            rconn.execute(
                "UPDATE tokens SET revoked_at=NULL, licence_id=?, monthly_minutes=?, minute_seconds=? WHERE id=?",
                (ident, cap, burst, int(relay_row["id"])),
            )
            rconn.commit()
            lconn.execute(
                "UPDATE stt_relay_tokens SET revoked_at=NULL, monthly_minutes=?, updated_at=? WHERE licence_id=?",
                (cap, now, ident),
            )
            lconn.commit()
            return {"ok": True, "state": "active", "reason": "restored"}
        except sqlite3.Error:
            try:
                rconn.rollback()
            except sqlite3.Error:
                pass
            try:
                lconn.rollback()
            except sqlite3.Error:
                pass
            raise

    # Case 3: no usable mapping/relay row: mint a fresh token (rotate the row named lic:<id> if present).
    token = _new_token()
    token_hash = _hash_token(token)
    cap = int(mapping["monthly_minutes"]) if mapping is not None else default_cap
    try:
        existing = rconn.execute("SELECT id FROM tokens WHERE name=?", (name,)).fetchone()
        if existing is not None:
            rconn.execute(
                "UPDATE tokens SET token_hash=?, revoked_at=NULL, daily_minutes=?, minute_seconds=?, "
                "licence_id=?, monthly_minutes=?, created_at=? WHERE id=?",
                (token_hash, cap, burst, ident, cap, time.time(), int(existing["id"])),
            )
            relay_id = int(existing["id"])
        else:
            cur = rconn.execute(
                "INSERT INTO tokens(name, token_hash, created_at, revoked_at, daily_minutes, minute_seconds, "
                "licence_id, monthly_minutes) VALUES (?,?,?,NULL,?,?,?,?)",
                (name, token_hash, time.time(), cap, burst, ident, cap),
            )
            relay_id = int(cur.lastrowid)
        rconn.commit()
        _upsert_mapping(lconn, ident, licence_key, token, relay_id, name, cap, now, None)
        lconn.commit()
        return {"ok": True, "state": "active", "reason": "minted" if mapping is None else "rotated"}
    except sqlite3.Error:
        try:
            rconn.rollback()
        except sqlite3.Error:
            pass
        try:
            lconn.rollback()
        except sqlite3.Error:
            pass
        raise


def _sync_revoked(lconn: sqlite3.Connection, rconn: sqlite3.Connection, ident: str) -> dict[str, Any]:
    now = int(time.time())
    changed = False
    try:
        cur = rconn.execute(
            "UPDATE tokens SET revoked_at=? WHERE licence_id=? AND revoked_at IS NULL", (now, ident)
        )
        changed = changed or bool(cur.rowcount)
        rconn.commit()
    except sqlite3.Error:
        try:
            rconn.rollback()
        except sqlite3.Error:
            pass
        raise
    mapping = _mapping_row(lconn, ident)
    if mapping is not None and mapping["revoked_at"] is None:
        try:
            lconn.execute(
                "UPDATE stt_relay_tokens SET revoked_at=?, updated_at=? WHERE licence_id=?",
                (now, now, ident),
            )
            lconn.commit()
            changed = True
        except sqlite3.Error:
            try:
                lconn.rollback()
            except sqlite3.Error:
                pass
            raise
    relay_row = _relay_row_by_licence(rconn, ident)
    if changed:
        return {"ok": True, "state": "revoked", "reason": "revoked"}
    if relay_row is None and mapping is None:
        return {"ok": True, "state": "none", "reason": ""}
    return {"ok": True, "state": "revoked", "reason": "unchanged"}


# --------------------------------------------------------------------------- revoke / cap / token


def _resolve_licence_id(key: Any = None, licence_id: Any = None) -> tuple[Optional[str], Optional[sqlite3.Row], Optional[sqlite3.Connection]]:
    lconn = _connect_licence(create_table=False)
    if lconn is None:
        return None, None, None
    row = _licence_row_by_id(lconn, licence_id) if licence_id else _licence_row_by_key(lconn, key)
    if row is None:
        lconn.close()
        return None, None, None
    return str(row["licence_id"] or ""), row, lconn


def revoke_for_licence_key(licence_key: Any) -> bool:
    """Revoke the relay token of this licence (never raises)."""
    try:
        ident, _row, lconn = _resolve_licence_id(key=licence_key)
        if lconn is not None:
            lconn.close()
        if not ident:
            return False
        return revoke_for_licence_id(ident)
    except Exception as exc:  # noqa: BLE001
        _log.warning("stt_relay_link: revoke failed (%s)", type(exc).__name__)
        return False


def revoke_for_licence_id(licence_id: Any) -> bool:
    """Revoke the relay token of this licence id (never raises)."""
    try:
        ident = str(licence_id or "").strip()
        if not ident:
            return False
        with _lock:
            now = int(time.time())
            changed = False
            rconn = None
            try:
                rconn = _connect_relay(create_schema=False)
            except Exception:  # noqa: BLE001
                rconn = None
            if rconn is not None:
                try:
                    cur = rconn.execute(
                        "UPDATE tokens SET revoked_at=CAST(strftime('%s','now') AS REAL) "
                        "WHERE licence_id=? AND revoked_at IS NULL",
                        (ident,),
                    )
                    changed = bool(cur.rowcount)
                    rconn.commit()
                except sqlite3.Error:
                    try:
                        rconn.rollback()
                    except sqlite3.Error:
                        pass
                finally:
                    rconn.close()
            lconn = _connect_licence(create_table=True)
            if lconn is not None:
                try:
                    try:
                        cur = lconn.execute(
                            "UPDATE stt_relay_tokens SET revoked_at=?, updated_at=? "
                            "WHERE licence_id=? AND revoked_at IS NULL",
                            (now, now, ident),
                        )
                        changed = changed or bool(cur.rowcount)
                        lconn.commit()
                    except sqlite3.Error:
                        try:
                            lconn.rollback()
                        except sqlite3.Error:
                            pass
                finally:
                    lconn.close()
            return changed
    except Exception as exc:  # noqa: BLE001
        _log.warning("stt_relay_link: revoke failed (%s)", type(exc).__name__)
        return False


def set_monthly_cap(licence_id: Any, minutes: Any) -> dict[str, Any]:
    """Change the monthly cap (minutes) of one licence token in relay DB + mapping."""
    out: dict[str, Any] = {"ok": False, "licence_id": str(licence_id or ""), "reason": ""}
    try:
        ident = str(licence_id or "").strip()
        if isinstance(minutes, bool):
            out["reason"] = "bad_minutes"
            return out
        value = int(minutes)
    except (TypeError, ValueError):
        out["reason"] = "bad_minutes"
        return out
    if not ident or value < 1 or value > 100000:
        out["reason"] = "bad_minutes"
        return out
    out["monthly_minutes"] = value
    try:
        with _lock:
            rconn = _connect_relay(create_schema=False)
            try:
                cur = rconn.execute(
                    "UPDATE tokens SET monthly_minutes=?, daily_minutes=? WHERE licence_id=?",
                    (value, value, ident),
                )
                if cur.rowcount == 0:
                    out["reason"] = "token_not_found"
                    return out
                rconn.commit()
            finally:
                rconn.close()
            lconn = _connect_licence(create_table=True)
            if lconn is not None:
                try:
                    try:
                        lconn.execute(
                            "UPDATE stt_relay_tokens SET monthly_minutes=?, updated_at=? WHERE licence_id=?",
                            (value, int(time.time()), ident),
                        )
                        lconn.commit()
                    except sqlite3.Error:
                        try:
                            lconn.rollback()
                        except sqlite3.Error:
                            pass
                finally:
                    lconn.close()
            out["ok"] = True
            out["reason"] = ""
    except Exception as exc:  # noqa: BLE001
        out["reason"] = type(exc).__name__
    return out


def token_for_licence(licence_id: Any) -> Optional[dict[str, Any]]:
    """Mapping row for a licence (contains the plaintext token).  Internal use only."""
    try:
        ident = str(licence_id or "").strip()
        if not ident:
            return None
        lconn = _connect_licence(create_table=False)
        if lconn is None:
            return None
        try:
            row = _mapping_row(lconn, ident)
            return dict(row) if row is not None else None
        finally:
            lconn.close()
    except Exception:  # noqa: BLE001
        return None


# --------------------------------------------------------------------------- usage / report


def usage_for_month(month: Optional[str] = None) -> dict[str, dict[str, float]]:
    """{licence_id: {"used_seconds", "used_minutes"}} from relay usage_log for a UTC month."""
    out: dict[str, dict[str, float]] = {}
    try:
        _key, start, end = _parse_month(month)
        conn, tmpdir = _relay_snapshot()
        if conn is None:
            return out
        try:
            rows = conn.execute(
                "SELECT t.licence_id AS licence_id, COALESCE(SUM(u.seconds), 0) AS secs "
                "FROM usage_log u JOIN tokens t ON t.id = u.token_id "
                "WHERE u.ok = 1 AND t.licence_id <> '' AND u.started_at >= ? AND u.started_at < ? "
                "GROUP BY t.licence_id",
                (int(start), int(end)),
            ).fetchall()
            for row in rows:
                ident = str(row["licence_id"] or "")
                if not ident:
                    continue
                secs = max(0.0, float(row["secs"] or 0.0))
                out[ident] = {"used_seconds": round(secs, 3), "used_minutes": round(secs / 60.0, 3)}
        finally:
            conn.close()
            if tmpdir:
                shutil.rmtree(tmpdir, ignore_errors=True)
    except Exception as exc:  # noqa: BLE001
        _log.warning("stt_relay_link: usage read failed (%s)", type(exc).__name__)
    return out


def licence_usage_report(month: Optional[str] = None) -> dict[str, Any]:
    """Per-licence cloud STT usage, cap and remaining minutes for the admin view."""
    key, start, end = _parse_month(month)
    now = int(time.time())
    report: dict[str, Any] = {
        "ok": True,
        "month": key,
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "relay_store": False,
        "licence_store": False,
        "totals": {"licences": 0, "pro_active": 0, "with_token": 0, "used_minutes": 0.0, "cap_minutes": 0},
        "licences": [],
    }
    usage = usage_for_month(key)
    tokens: dict[str, dict[str, Any]] = {}
    rconn, tmpdir = _relay_snapshot()
    if rconn is not None:
        try:
            cols = {row[1] for row in rconn.execute("PRAGMA table_info(tokens)")}
            if cols:
                report["relay_store"] = True
                lic_col = "licence_id" if "licence_id" in cols else "'' AS licence_id"
                cap_col = "monthly_minutes" if "monthly_minutes" in cols else "120 AS monthly_minutes"
                rows = rconn.execute(
                    "SELECT id, name, revoked_at, " + cap_col + ", " + lic_col + " FROM tokens ORDER BY id"
                ).fetchall()
                for row in rows:
                    ident = str(row["licence_id"] or "")
                    if not ident:
                        continue
                    rev = row["revoked_at"]
                    current = tokens.get(ident)
                    entry = {"revoked": rev is not None, "monthly_minutes": int(row["monthly_minutes"] or 0)}
                    if current is None or (current["revoked"] and not entry["revoked"]):
                        tokens[ident] = entry
        except sqlite3.Error:
            report["relay_store"] = False
        finally:
            rconn.close()
            if tmpdir:
                shutil.rmtree(tmpdir, ignore_errors=True)

    licences: list[dict[str, Any]] = []
    lconn = _connect_licence(create_table=False)
    if lconn is not None:
        try:
            rows = lconn.execute(
                "SELECT licence_key, licence_id, plan, flags, status, expires_at, note FROM licences"
            ).fetchall()
            report["licence_store"] = True
        except sqlite3.Error:
            rows = []
            report["licence_store"] = False
        finally:
            lconn.close()
        default_cap = default_monthly_minutes()
        totals = {"licences": 0, "pro_active": 0, "with_token": 0, "used_minutes": 0.0, "cap_minutes": 0}
        for row in rows:
            ident = str(row["licence_id"] or "")
            if not ident:
                continue
            pro = _is_pro_active(row, now)
            used = usage.get(ident, {})
            used_seconds = float(used.get("used_seconds") or 0.0)
            token = tokens.get(ident)
            if token is None:
                state = "none"
            else:
                state = "revoked" if token["revoked"] else "active"
            cap = int(token["monthly_minutes"]) if token and token.get("monthly_minutes") else default_cap
            cap_seconds = cap * 60
            remaining = max(0.0, cap_seconds - used_seconds)
            licences.append({
                "licence_id": ident,
                "key_masked": _mask_key(row["licence_key"]),
                "label": _label(row["note"], row["licence_key"]),
                "plan": str(row["plan"] or ""),
                "status": str(row["status"] or ""),
                "expires_at": int(row["expires_at"] or 0),
                "pro_active": pro,
                "monthly_minutes": cap,
                "used_seconds": round(used_seconds, 2),
                "used_minutes": round(used_seconds / 60.0, 2),
                "remaining_minutes": round(remaining / 60.0, 2),
                "resets_at": end,
                "relay_token": state,
            })
            totals["licences"] += 1
            totals["used_minutes"] = round(totals["used_minutes"] + used_seconds / 60.0, 3)
            if pro:
                totals["pro_active"] += 1
                totals["cap_minutes"] += cap
            if state == "active":
                totals["with_token"] += 1
        totals["used_minutes"] = round(totals["used_minutes"], 2)
        licences.sort(key=lambda item: (-item["used_minutes"], item["label"]))
        report["totals"] = totals
        report["licences"] = licences
    return report


def reconcile() -> dict[str, Any]:
    """Make relay tokens match the licence DB: every Pro licence active/minted, others revoked."""
    out: dict[str, Any] = {"ok": True, "checked": 0, "active": 0, "revoked": 0, "none": 0, "errors": 0}
    try:
        lconn = _connect_licence(create_table=False)
        if lconn is None:
            out.update({"ok": False, "reason": "licence_store_unavailable"})
            return out
        try:
            rows = lconn.execute("SELECT licence_key, licence_id FROM licences").fetchall()
            known = {str(row["licence_id"] or "") for row in rows}
            orphans = []
            try:
                for item in lconn.execute("SELECT licence_id, licence_key FROM stt_relay_tokens").fetchall():
                    if str(item["licence_id"] or "") not in known:
                        orphans.append((str(item["licence_id"]), str(item["licence_key"] or "")))
            except sqlite3.Error:
                orphans = []
        except sqlite3.Error:
            out.update({"ok": False, "reason": "licence_store_read_failed"})
            return out
        finally:
            lconn.close()
        for row in rows:
            result = sync_licence_id(str(row["licence_id"] or ""))
            out["checked"] += 1
            state = result.get("state")
            if state == "active":
                out["active"] += 1
            elif state == "revoked":
                out["revoked"] += 1
            elif state == "none":
                out["none"] += 1
            else:
                out["errors"] += 1
        for ident, key in orphans:
            if revoke_for_licence_id(ident):
                out["checked"] += 1
                out["revoked"] += 1
    except Exception as exc:  # noqa: BLE001
        _log.warning("stt_relay_link: reconcile failed (%s)", type(exc).__name__)
        out.update({"ok": False, "reason": type(exc).__name__})
    return out


def licence_id_for_ref(ref: Any) -> Optional[str]:
    """Resolve the admin opaque licence ref (licenses._key_ref) to a licence id."""
    text = str(ref or "").strip().lower()
    if not text:
        return None
    lconn = _connect_licence(create_table=False)
    if lconn is None:
        return None
    try:
        for row in lconn.execute("SELECT licence_key, licence_id FROM licences").fetchall():
            key = str(row["licence_key"] or "").strip().upper()
            digest = hashlib.sha256(("opsroom-licence:" + key).encode("utf-8")).hexdigest()[:16]
            if digest == text:
                return str(row["licence_id"] or "")
    except sqlite3.Error:
        return None
    finally:
        lconn.close()
    return None
