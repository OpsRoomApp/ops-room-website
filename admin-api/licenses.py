"""OPS ROOM Admin API -- License key management endpoints.

All endpoints require a valid admin session. Licenses are stored in
a simple JSON file alongside the releases catalog.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from audit import write_audit
from auth import verify_session
from config import RELEASES_DIR

LICENSES_PATH = RELEASES_DIR / "licenses.json"
APP_LICENCES_DB = Path(os.getenv("LICENCE_DB_PATH", "/opt/opsroom-licences/licences.sqlite3"))

router = APIRouter(prefix="/api/licenses", tags=["licenses"])


def _mask_key(key: str) -> str:
    """Show only the last 4 characters of a licence key in the admin panel."""
    text = str(key or "").strip().upper()
    if len(text) < 4:
        return "****"
    prefix = text[:3] if text.startswith(("OR-", "OPS")) else ""
    return prefix + "****-****-****-" + text[-4:]


def _key_ref(key: str) -> str:
    """Opaque, stable reference for a licence key. Safe to show in the admin UI
    and to use in URLs: the full key never leaves the API unless revealed."""
    norm = str(key or "").strip().upper()
    return hashlib.sha256(("opsroom-licence:" + norm).encode("utf-8")).hexdigest()[:16]


def _public_row(row: dict[str, Any]) -> dict[str, Any]:
    """Admin list view of a licence: never contains the full key."""
    out = dict(row)
    key = str(out.pop("key", "") or "")
    if not out.get("key_masked"):
        out["key_masked"] = _mask_key(key)
    out["ref"] = _key_ref(key)
    return out


def _clean_reason(raw: Any) -> str:
    """Short, safe revoke reason. Defaults to 'admin'."""
    text = re.sub(r"[^A-Za-z0-9_.:-]", "", str(raw or "").strip())[:40]
    return text or "admin"


def _iso_from_epoch(value: Any) -> str | None:
    if value is None or value == "":
        return None
    try:
        return datetime.fromtimestamp(int(value), timezone.utc).isoformat()
    except (TypeError, ValueError, OSError):
        return str(value)


def _table_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    try:
        return {str(r[1]) for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    except sqlite3.Error:
        return set()


def _read_app_licences() -> list[dict[str, Any]]:
    """Read-only list of live app licences (OR- keys) from the licence store."""
    if not APP_LICENCES_DB.is_file():
        return []
    now = int(time.time())
    out: list[dict[str, Any]] = []
    try:
        conn = sqlite3.connect(f"file:{APP_LICENCES_DB}?mode=ro", uri=True, timeout=5)
        conn.row_factory = sqlite3.Row
        try:
            lic_cols = _table_columns(conn, "licences")
            has_reason = "revoke_reason" in lic_cols
            has_revoked_at = "revoked_at" in lic_cols
            select_cols = (
                "licence_key, licence_id, plan, seats, status, created_at, expires_at, note"
                + (", revoke_reason" if has_reason else "")
                + (", revoked_at" if has_revoked_at else "")
            )
            rows = conn.execute(
                f"SELECT {select_cols} FROM licences ORDER BY created_at DESC"
            ).fetchall()
            alerts: dict[str, dict[str, int]] = {}
            try:
                for a in conn.execute(
                    "SELECT licence_key, kind, COUNT(*) AS n FROM licence_alerts "
                    "WHERE created_at > ? GROUP BY licence_key, kind", (now - 7 * 86400,)
                ).fetchall():
                    key = str(a["licence_key"])
                    kind = str(a["kind"] or "alert")
                    alerts.setdefault(key, {})[kind] = int(a["n"] or 0)
            except sqlite3.Error:
                alerts = {}
            used_by_key: dict[str, int] = {}
            try:
                for u in conn.execute(
                    "SELECT licence_key, COUNT(*) AS n FROM activations "
                    "WHERE revoked_at IS NULL GROUP BY licence_key"
                ).fetchall():
                    used_by_key[str(u["licence_key"])] = int(u["n"] or 0)
            except sqlite3.Error:
                pass
            for r in rows:
                key = str(r["licence_key"])
                status = str(r["status"] or "active")
                if status == "active" and int(r["expires_at"] or 0) <= now:
                    status = "expired"
                used = used_by_key.get(key, 0)
                note = r["note"] or ""
                breakdown = dict(alerts.get(key, {}))
                total_alerts = sum(breakdown.values())
                keys = set(r.keys())
                out.append({
                    "key": r["licence_key"],
                    "licence_id": r["licence_id"],
                    "key_masked": _mask_key(r["licence_key"]),
                    "tier": r["plan"],
                    "status": status,
                    "email": "",
                    "notes": note,
                    "tag": "tester" if "tester" in note.lower() else "",
                    "flagged": bool(total_alerts),
                    "alerts": total_alerts,
                    "alerts_breakdown": breakdown,
                    "revoke_reason": str(r["revoke_reason"] or "") if "revoke_reason" in keys else "",
                    "revoked_at": _iso_from_epoch(r["revoked_at"]) if "revoked_at" in keys else None,
                    "issued_at": datetime.fromtimestamp(int(r["created_at"]), timezone.utc).isoformat(),
                    "expires_at": datetime.fromtimestamp(int(r["expires_at"]), timezone.utc).isoformat() if r["expires_at"] else None,
                    "activated_at": None,
                    "activations": int(used),
                    "max_activations": int(r["seats"] or 0),
                    "source": "app_licence_service",
                })
        finally:
            conn.close()
    except Exception:
        return []
    return out


def _app_licence_exists(key: str) -> bool:
    if not APP_LICENCES_DB.is_file():
        return False
    try:
        conn = sqlite3.connect(f"file:{APP_LICENCES_DB}?mode=ro", uri=True, timeout=5)
        try:
            row = conn.execute("SELECT 1 FROM licences WHERE licence_key=?", (key,)).fetchone()
            return row is not None
        finally:
            conn.close()
    except sqlite3.Error:
        return False


def _revoke_app_licence(key: str, reason: str = "admin") -> bool:
    """Revoke a live OR- licence and all its seats (admin action)."""
    clean_reason = _clean_reason(reason)
    try:
        conn = sqlite3.connect(str(APP_LICENCES_DB), timeout=10)
        try:
            conn.execute("PRAGMA busy_timeout=10000")
            conn.execute("BEGIN IMMEDIATE")
            cols = _table_columns(conn, "licences")
            now = int(time.time())
            sets = ["status='revoked'"]
            params: list[Any] = []
            if "revoke_reason" in cols:
                sets.append("revoke_reason=?")
                params.append(clean_reason)
            if "revoked_at" in cols:
                sets.append("revoked_at=?")
                params.append(now)
            params.append(key)
            cur = conn.execute(f"UPDATE licences SET {', '.join(sets)} WHERE licence_key=?", params)
            if cur.rowcount == 0:
                conn.rollback()
                return False
            conn.execute(
                "UPDATE activations SET revoked_at=?, nonce=NULL, nonce_issued_at=NULL "
                "WHERE licence_key=? AND revoked_at IS NULL",
                (now, key),
            )
            conn.commit()
            try:
                import stt_relay_link
                stt_relay_link.revoke_for_licence_key(key)
            except Exception:  # noqa: BLE001
                pass
            return True
        finally:
            conn.close()
    except sqlite3.Error:
        return False


def _extend_app_licence(key: str, months: int) -> Optional[dict[str, Any]]:
    """Extend a live OR- licence. Never reinstates a revoked licence."""
    try:
        conn = sqlite3.connect(str(APP_LICENCES_DB), timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA busy_timeout=10000")
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM licences WHERE licence_key=?", (key,)).fetchone()
            if row is None:
                conn.rollback()
                return None
            now = int(time.time())
            base = max(int(row["expires_at"] or 0), now)
            new_exp = base + months * 30 * 86400
            conn.execute("UPDATE licences SET expires_at=? WHERE licence_key=?", (new_exp, key))
            conn.commit()
            keys = set(row.keys())
            return {
                "key": key,
                "expires_at": datetime.fromtimestamp(new_exp, timezone.utc).isoformat(),
                "revoke_reason": str(row["revoke_reason"] or "") if "revoke_reason" in keys else "",
            }
        finally:
            conn.close()
    except sqlite3.Error:
        return None


def _read() -> list[dict[str, Any]]:
    try:
        if LICENSES_PATH.is_file():
            return json.loads(LICENSES_PATH.read_text(encoding="utf-8"))
    except Exception:
        pass
    return []


def _write(entries: list[dict[str, Any]]) -> None:
    LICENSES_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = LICENSES_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, LICENSES_PATH)


def _generate_key() -> str:
    """Generate a 128-bit license key from the OS CSPRNG: OPS-<8 hex> x4."""
    return "OPS-" + "-".join(secrets.token_bytes(4).hex().upper() for _ in range(4))


@router.get("")
async def list_licenses(_session: dict = Depends(verify_session)):
    store = _read()
    app_rows = _read_app_licences()
    app_keys = {str(r.get("key") or "").strip().upper() for r in app_rows}
    out = [_public_row(r) for r in app_rows]
    for entry in store:
        key = str(entry.get("key") or "").strip().upper()
        if key and key in app_keys:
            continue
        out.append(_public_row(entry))
    return {"licenses": out}


def _resolve_ref(ref: Any) -> str | None:
    """Return the full key for an opaque ref, or None when it is unknown."""
    ref = str(ref or "").strip().lower()
    if not ref:
        return None
    for row in _read_app_licences():
        key = str(row.get("key") or "")
        if _key_ref(key) == ref:
            return key
    for entry in _read():
        key = str(entry.get("key") or "")
        if key and _key_ref(key) == ref:
            return key
    return None


@router.post("/reveal")
async def reveal_license(body: dict[str, Any], _session: dict = Depends(verify_session)):
    """Return one full licence key on explicit admin request (Show / Copy)."""
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="JSON object expected")
    key = _resolve_ref(body.get("ref"))
    if not key:
        raise HTTPException(status_code=404, detail="License not found")
    write_audit(
        "license_reveal",
        str(_session.get("sub") or ""),
        ref=_key_ref(key),
        key_masked=_mask_key(key),
    )
    return {"ref": _key_ref(key), "key": key, "key_masked": _mask_key(key)}


@router.post("/generate")
async def generate_licenses(body: dict[str, Any], _session: dict = Depends(verify_session)):
    count = max(1, min(int(body.get("count", 1)), 100))
    tier = str(body.get("tier", "")).strip() or "standard"
    email = str(body.get("email", "")).strip()
    notes = str(body.get("notes", "")).strip()

    licenses = _read()
    now = datetime.now(timezone.utc).isoformat()

    generated = []
    for _ in range(count):
        key = _generate_key()
        entry = {
            "key": key,
            "tier": tier,
            "status": "active",
            "email": email,
            "notes": notes,
            "issued_at": now,
            "expires_at": None,
            "activated_at": None,
            "activations": 0,
            "max_activations": 3,
        }
        generated.append(entry)

    licenses.extend(generated)
    _write(licenses)
    return {"ok": True, "generated": len(generated), "licenses": generated}


@router.get("/telemetry")
async def licence_telemetry(limit: int = 50, _session: dict = Depends(verify_session)):
    """Tamper and crash reports from app clients. Masked keys only, no personal data."""
    try:
        limit_n = max(1, min(int(limit), 200))
    except (TypeError, ValueError):
        limit_n = 50
    rows: list[dict[str, Any]] = []
    try:
        import app_licences  # local import: the core module may not expose telemetry yet
        summary = getattr(app_licences, "telemetry_summary", None)
        if callable(summary):
            raw_rows = summary(limit=limit_n)
        else:
            raw_rows = []
    except Exception:  # noqa: BLE001
        raw_rows = []
    licence_ids: dict[str, str] = {}
    by_mask: dict[str, tuple[str, str]] = {}
    for lic in _read_app_licences():
        raw = str(lic.get("key") or "").strip().upper()
        licence_ids[raw] = str(lic.get("licence_id") or "")
        by_mask.setdefault(_mask_key(raw), (raw, licence_ids[raw]))
    for r in raw_rows or []:
        if not isinstance(r, dict):
            continue
        key = str(r.get("licence_key") or "").strip().upper()
        masked_in = str(r.get("licence_key_masked") or "")
        if not key and masked_in:
            # The core helper returns masked keys only; resolve to ref when the
            # masked form matches a known licence.
            hit = by_mask.get(masked_in)
            if hit:
                key = hit[0]
        if not key and not masked_in:
            continue
        rows.append({
            "key_masked": _mask_key(key) if key else masked_in,
            "ref": _key_ref(key) if key else "",
            "licence_id": licence_ids.get(key, "") if key else "",
            "kind": str(r.get("kind") or ""),
            "code": str(r.get("code") or ""),
            "app_version": str(r.get("app_version") or ""),
            "count": int(r.get("count") or 0),
            "last_at": _iso_from_epoch(r.get("last_at")),
        })
    return {"ok": True, "rows": rows[:limit_n]}


@router.post("/revoke")
async def revoke_license(body: dict[str, Any], _session: dict = Depends(verify_session)):
    """Revoke a licence by opaque ref. The key stays out of the URL and logs."""
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="JSON object expected")
    key = _resolve_ref(body.get("ref"))
    if not key:
        raise HTTPException(status_code=404, detail="License not found")
    reason = _clean_reason(body.get("reason"))
    norm = key.strip().upper()
    if norm.startswith("OR-"):
        if not _app_licence_exists(norm):
            raise HTTPException(status_code=404, detail="License not found")
        if not _revoke_app_licence(norm, reason):
            raise HTTPException(status_code=503, detail="Licence store unavailable")
        return {"ok": True, "license": {"ref": _key_ref(norm), "key_masked": _mask_key(norm), "status": "revoked", "revoke_reason": reason}}
    licenses = _read()
    for l in licenses:
        if str(l.get("key") or "").strip().upper() == norm:
            l["status"] = "revoked"
            l["revoke_reason"] = reason
            l["revoked_at"] = datetime.now(timezone.utc).isoformat()
            _write(licenses)
            return {"ok": True, "license": _public_row(l)}
    raise HTTPException(status_code=404, detail="License not found")


@router.post("/extend")
async def extend_license(body: dict[str, Any], _session: dict = Depends(verify_session)):
    """Extend a licence by opaque ref. The key stays out of the URL and logs."""
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="JSON object expected")
    try:
        months = int(body.get("months", 12))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Months must be between 1 and 120")
    if months < 1 or months > 120:
        raise HTTPException(status_code=400, detail="Months must be between 1 and 120")
    key = _resolve_ref(body.get("ref"))
    if not key:
        raise HTTPException(status_code=404, detail="License not found")
    norm = key.strip().upper()
    if norm.startswith("OR-"):
        result = _extend_app_licence(norm, months)
        if result is None:
            raise HTTPException(status_code=404, detail="License not found")
        return {"ok": True, "license": {"ref": _key_ref(norm), "key_masked": _mask_key(norm), "expires_at": result["expires_at"], "revoke_reason": result.get("revoke_reason", "")}}

    licenses = _read()
    for l in licenses:
        if str(l.get("key") or "").strip().upper() == norm:
            # Extend or set expiry
            from datetime import timedelta
            try:
                current = datetime.fromisoformat(l.get("expires_at", "").replace("Z", "+00:00"))
            except (ValueError, TypeError):
                current = datetime.now(timezone.utc)
            l["expires_at"] = (current + timedelta(days=months * 30)).isoformat()
            if l.get("status") == "expired":
                l["status"] = "active"
            l["extended_at"] = datetime.now(timezone.utc).isoformat()
            _write(licenses)
            return {"ok": True, "license": _public_row(l)}
    raise HTTPException(status_code=404, detail="License not found")
