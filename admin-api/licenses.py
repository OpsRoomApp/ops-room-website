"""OPS ROOM Admin API -- License key management endpoints.

All endpoints require a valid admin session. Licenses are stored in
a simple JSON file alongside the releases catalog.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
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
            rows = conn.execute(
                "SELECT licence_key, licence_id, plan, seats, status, created_at, expires_at, note "
                "FROM licences ORDER BY created_at DESC"
            ).fetchall()
            alerts: dict[str, int] = {}
            try:
                for a in conn.execute(
                    "SELECT licence_key, COUNT(*) AS n FROM licence_alerts "
                    "WHERE created_at > ? GROUP BY licence_key", (now - 7 * 86400,)
                ).fetchall():
                    alerts[str(a["licence_key"])] = int(a["n"])
            except sqlite3.Error:
                alerts = {}
            for r in rows:
                status = str(r["status"] or "active")
                if status == "active" and int(r["expires_at"] or 0) <= now:
                    status = "expired"
                used = conn.execute(
                    "SELECT COUNT(*) AS n FROM activations WHERE licence_key=? AND revoked_at IS NULL",
                    (r["licence_key"],),
                ).fetchone()["n"]
                note = r["note"] or ""
                out.append({
                    "key": r["licence_key"],
                    "key_masked": _mask_key(r["licence_key"]),
                    "tier": r["plan"],
                    "status": status,
                    "email": "",
                    "notes": note,
                    "tag": "tester" if "tester" in note.lower() else "",
                    "flagged": bool(alerts.get(str(r["licence_key"]), 0)),
                    "alerts": alerts.get(str(r["licence_key"]), 0),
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


def _revoke_app_licence(key: str) -> bool:
    """Revoke a live OR- licence and all its seats (admin action)."""
    try:
        conn = sqlite3.connect(str(APP_LICENCES_DB), timeout=10)
        try:
            conn.execute("PRAGMA busy_timeout=10000")
            conn.execute("BEGIN IMMEDIATE")
            cur = conn.execute("UPDATE licences SET status='revoked' WHERE licence_key=?", (key,))
            if cur.rowcount == 0:
                conn.rollback()
                return False
            conn.execute(
                "UPDATE activations SET revoked_at=?, nonce=NULL, nonce_issued_at=NULL "
                "WHERE licence_key=? AND revoked_at IS NULL",
                (int(time.time()), key),
            )
            conn.commit()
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
            return {"key": key, "expires_at": datetime.fromtimestamp(new_exp, timezone.utc).isoformat()}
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


@router.post("/revoke")
async def revoke_license(body: dict[str, Any], _session: dict = Depends(verify_session)):
    """Revoke a licence by opaque ref. The key stays out of the URL and logs."""
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="JSON object expected")
    key = _resolve_ref(body.get("ref"))
    if not key:
        raise HTTPException(status_code=404, detail="License not found")
    norm = key.strip().upper()
    if norm.startswith("OR-"):
        if not _app_licence_exists(norm):
            raise HTTPException(status_code=404, detail="License not found")
        if not _revoke_app_licence(norm):
            raise HTTPException(status_code=503, detail="Licence store unavailable")
        return {"ok": True, "license": {"ref": _key_ref(norm), "key_masked": _mask_key(norm), "status": "revoked"}}
    licenses = _read()
    for l in licenses:
        if str(l.get("key") or "").strip().upper() == norm:
            l["status"] = "revoked"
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
        return {"ok": True, "license": {"ref": _key_ref(norm), "key_masked": _mask_key(norm), "expires_at": result["expires_at"]}}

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
