"""OPS ROOM Admin API -- server-side usage meter for the Billing page.

Providers (Cerebras, AssemblyAI) publish no usage API for our accounts, so
local metering is the source of truth.  The meter stores monthly totals per
provider and metric in a small SQLite file (private, mode 0600):

    monthly_usage(month TEXT, provider TEXT, metric TEXT, value REAL,
                  updated_at TEXT, PRIMARY KEY(month, provider, metric))

``month`` is the UTC month ``YYYY-MM``.  Metrics in use:
  cerebras      calls, prompt_tokens, completion_tokens, total_tokens
  azure_speech  calls, characters, seconds
  assemblyai    minutes, session_seconds, sessions   (written by the STT relay)

The module is dependency-free and never raises into a request path: if the
database cannot be opened or written, the numbers go to an in-memory fallback
and a single warning is logged.

Environment:
  BILLING_USAGE_DB  SQLite path (default /opt/opsroom-backups/billing-usage.sqlite3)
"""

from __future__ import annotations

import logging
import math
import os
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

_log = logging.getLogger(__name__)

DEFAULT_USAGE_DB = "/opt/opsroom-backups/billing-usage.sqlite3"

_lock = threading.Lock()
_mem: dict[tuple[str, str, str], float] = {}
_warned = False


def _db_path() -> Path:
    return Path(os.environ.get("BILLING_USAGE_DB") or DEFAULT_USAGE_DB)


def _utc_month(now: Optional[float] = None) -> str:
    return time.strftime("%Y-%m", time.gmtime(time.time() if now is None else now))


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def reset_for_tests() -> None:
    """Clear the in-memory fallback and re-arm the warning (tests only)."""
    global _warned
    with _lock:
        _mem.clear()
        _warned = False


def _clean(values: dict[str, Any]) -> dict[str, float]:
    """Keep only finite, non-negative, non-bool numbers."""
    out: dict[str, float] = {}
    if not isinstance(values, dict):
        return out
    for metric, raw in values.items():
        if not isinstance(metric, str) or not metric.strip():
            continue
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            continue
        number = float(raw)
        if not math.isfinite(number) or number < 0:
            continue
        out[metric.strip()[:64]] = number
    return out


def _ensure_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS monthly_usage (
            month      TEXT NOT NULL,
            provider   TEXT NOT NULL,
            metric     TEXT NOT NULL,
            value      REAL NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (month, provider, metric)
        )
        """
    )


def _write_db(month: str, provider: str, values: dict[str, float]) -> None:
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    stamp = _utc_now_iso()
    conn = sqlite3.connect(str(path), timeout=5.0)
    try:
        conn.execute("PRAGMA busy_timeout=5000")
        _ensure_table(conn)
        for metric, amount in values.items():
            conn.execute(
                "INSERT INTO monthly_usage(month, provider, metric, value, updated_at) "
                "VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(month, provider, metric) DO UPDATE SET "
                "value = value + excluded.value, updated_at = excluded.updated_at",
                (month, provider, metric, float(amount), stamp),
            )
        conn.commit()
    finally:
        conn.close()
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def record_many(provider: str, values: dict[str, Any], month: Optional[str] = None) -> None:
    """Add one or more metric amounts for a provider in a UTC month (default: this month)."""
    global _warned
    try:
        if not isinstance(provider, str) or not provider.strip():
            return
        clean = _clean(values)
        if not clean:
            return
        provider = provider.strip()[:64]
        month = str(month or _utc_month())[:7]
        with _lock:
            try:
                _write_db(month, provider, clean)
                # Anything this process previously stored in memory for the same
                # keys is now in the DB; drop it so get_month never counts it twice.
                for metric in clean:
                    _mem.pop((month, provider, metric), None)
            except Exception as exc:  # noqa: BLE001
                if not _warned:
                    _warned = True
                    _log.warning("usage_meter: database unavailable (%s); using memory fallback", type(exc).__name__)
                for metric, amount in clean.items():
                    key = (month, provider, metric)
                    _mem[key] = _mem.get(key, 0.0) + amount
    except Exception:  # noqa: BLE001
        return


def record(provider: str, metric: str, amount: Any, month: Optional[str] = None) -> None:
    """Add one metric amount for a provider (see record_many)."""
    record_many(provider, {metric: amount}, month=month)


def get_month(month: Optional[str] = None) -> dict[str, dict[str, float]]:
    """Return {provider: {metric: value}} totals for a UTC month (default: this month)."""
    out: dict[str, dict[str, float]] = {}
    try:
        month = str(month or _utc_month())[:7]
        with _lock:
            rows: list[tuple[str, str, float]] = []
            try:
                path = _db_path()
                if path.is_file():
                    conn = sqlite3.connect(str(path), timeout=5.0)
                    try:
                        conn.execute("PRAGMA busy_timeout=5000")
                        _ensure_table(conn)
                        rows = [
                            (str(r[0]), str(r[1]), float(r[2] or 0.0))
                            for r in conn.execute(
                                "SELECT provider, metric, value FROM monthly_usage WHERE month = ?",
                                (month,),
                            ).fetchall()
                        ]
                    finally:
                        conn.close()
            except Exception as exc:  # noqa: BLE001
                _log.warning("usage_meter: could not read database (%s)", type(exc).__name__)
                rows = []
            for (mem_month, provider, metric), value in _mem.items():
                if mem_month == month:
                    rows.append((provider, metric, value))
            for provider, metric, value in rows:
                if not provider or not metric:
                    continue
                bucket = out.setdefault(provider, {})
                bucket[metric] = round(bucket.get(metric, 0.0) + float(value), 6)
    except Exception:  # noqa: BLE001
        return out
    return out
