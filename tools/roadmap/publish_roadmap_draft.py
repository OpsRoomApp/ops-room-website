#!/usr/bin/env python3
"""Publish the unpublished roadmap draft (v1.0.0) to the OPS ROOM admin stores.

DRAFT ONLY BY DEFAULT: without ``--apply`` the script only reads and prints what
would change. Nothing is published automatically.

What it changes when run with ``--apply``:
  1. Public roadmap database  /opt/opsroom-roadmap/roadmap.sqlite3
     (tables roadmap_items + roadmap_meta, served by https://opsroom.live/api/public/roadmap)
     - sets roadmap_meta.current_sprint to the draft sprint label (v1.0.0)
     - updates existing items by id (or exact title) and inserts new items
     - bumps roadmap_meta.revision once
  2. Pro roadmap table pro_roadmap_items in /opt/opsroom-licences/licences.sqlite3
     (served by https://admin.opsroom.live/api/pro/roadmap)
     - updates state / title / summary / sort_order per item id

Safety:
  - Before any write it backs up the roadmap SQLite database to
    /opt/opsroom-roadmap/backups/roadmap_pre_<label>_<utc>.sqlite3 and dumps the
    pro_roadmap_items rows to /opt/opsroom-roadmap/backups/pro_roadmap_items_pre_<label>_<utc>.json.
  - Existing items not listed in the draft are left untouched and reported.
  - Backups from the live state before this draft also live in ../backups/.

Usage:
  # dry run against OCI (read-only, default; uses ssh oci + docker exec opsroom-admin-api)
  python publish_roadmap_draft.py

  # real publish on OCI (owner action; makes backups first)
  python publish_roadmap_draft.py --apply

  # only one side
  python publish_roadmap_draft.py --apply --skip-pro
  python publish_roadmap_draft.py --apply --skip-roadmap

  # local test on copies of the databases (no ssh)
  python publish_roadmap_draft.py --local --roadmap-db /tmp/rm.sqlite3 \
      --pro-db /tmp/pro.sqlite3 --backup-dir /tmp/rm-backups --apply
"""

from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_DRAFT = HERE / "drafts" / "roadmap_v1.0.0_draft.json"
DEFAULT_BACKUP_DIR = HERE / "backups"

# Paths inside the opsroom-admin-api container (see opsroom-website/docker-compose.yml).
CONTAINER_ROADMAP_DB = "/opt/opsroom-roadmap/roadmap.sqlite3"
CONTAINER_PRO_DB = "/opt/opsroom-licences/licences.sqlite3"
CONTAINER_BACKUP_DIR = "/opt/opsroom-roadmap/backups"
CONTAINER_DRAFT_TMP = "/tmp/roadmap_draft.json"

VALID_STATUSES = ("planned", "in_progress", "completed")


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def iso_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=15)
    conn.row_factory = sqlite3.Row
    return conn


def roadmap_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS roadmap_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'planned',
            sprint TEXT NOT NULL DEFAULT '',
            sort_order INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS roadmap_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        """
    )


def roadmap_counts(items: list[dict]) -> dict:
    c = Counter(i["status"] for i in items)
    return {"completed": c.get("completed", 0), "in_progress": c.get("in_progress", 0), "planned": c.get("planned", 0)}


def apply_roadmap(db_path: str, draft: dict, apply: bool, backup_dir: str, stamp: str) -> dict:
    conn = connect(db_path)
    try:
        roadmap_schema(conn)
        meta = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM roadmap_meta")}
        rows = [dict(r) for r in conn.execute("SELECT id, title, status, sprint, sort_order FROM roadmap_items ORDER BY sort_order, id")]
        by_id = {r["id"]: r for r in rows}
        by_title = {r["title"]: r for r in rows}
        sprint = str(draft.get("roadmap", {}).get("current_sprint") or draft.get("label") or "").strip()
        now = iso_now()
        changes = []
        inserts = []
        kept_ids = set()
        for item in draft["roadmap"]["items"]:
            title = str(item["title"]).strip()
            status = str(item["status"]).strip().lower()
            if status not in VALID_STATUSES:
                raise SystemExit(f"Invalid draft status for {title!r}: {status}")
            sprint_value = str(item.get("sprint") or "").strip()[:80]
            sort_order = int(item.get("sort_order", 0))
            item_id = item.get("id")
            existing = by_id.get(item_id) if item_id is not None else None
            if existing is None:
                existing = by_title.get(title)
            if existing is not None:
                kept_ids.add(existing["id"])
                diff = {}
                if existing["title"] != title:
                    diff["title"] = title
                if existing["status"] != status:
                    diff["status"] = status
                if existing["sprint"] != sprint_value:
                    diff["sprint"] = sprint_value
                if int(existing["sort_order"]) != sort_order and item.get("id") is not None:
                    diff["sort_order"] = sort_order
                if diff:
                    changes.append({"id": existing["id"], "title": title, "changes": diff})
            else:
                inserts.append({"title": title, "status": status, "sprint": sprint_value, "sort_order": sort_order})
        meta_changes = []
        if sprint and meta.get("current_sprint") != sprint:
            meta_changes.append({"current_sprint": [meta.get("current_sprint", ""), sprint]})
        orphan = [r for r in rows if r["id"] not in kept_ids]
        before_counts = roadmap_counts(rows)
        after_rows = []
        for r in rows:
            if r["id"] in kept_ids:
                item = next(i for i in draft["roadmap"]["items"]
                            if (i.get("id") == r["id"]) or (i.get("id") is None and i["title"].strip() == r["title"]))
                r = dict(r, title=str(item["title"]).strip(), status=str(item["status"]).strip().lower(),
                         sprint=str(item.get("sprint") or "")[:80])
            after_rows.append(r)
        for ins in inserts:
            after_rows.append(dict(ins, id=-1))
        after_counts = roadmap_counts(after_rows)
        would_change = bool(changes or inserts or meta_changes)
        backup_path = None
        new_revision = int(meta.get("revision", "0"))
        if apply and would_change:
            Path(backup_dir).mkdir(parents=True, exist_ok=True)
            label = str(draft.get("label") or "draft").replace("/", "_")
            backup_path = str(Path(backup_dir) / f"roadmap_pre_{label}_{stamp}.sqlite3")
            dst = sqlite3.connect(backup_path)
            conn.backup(dst)
            dst.close()
            with conn:
                for ch in changes:
                    sets = ", ".join(f"{k} = ?" for k in ch["changes"])
                    conn.execute(f"UPDATE roadmap_items SET {sets}, updated_at = ? WHERE id = ?",
                                 (*ch["changes"].values(), now, ch["id"]))
                for ins in inserts:
                    conn.execute(
                        "INSERT INTO roadmap_items (title, status, sprint, sort_order, created_at, updated_at) VALUES (?,?,?,?,?,?)",
                        (ins["title"], ins["status"], ins["sprint"], ins["sort_order"], now, now),
                    )
                if meta_changes:
                    conn.execute("INSERT INTO roadmap_meta(key, value) VALUES('current_sprint', ?) "
                                 "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (sprint,))
                new_revision = int(meta.get("revision", "0")) + 1
                conn.execute("INSERT INTO roadmap_meta(key, value) VALUES('revision', ?) "
                             "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (str(new_revision),))
        if apply and would_change:
            final_rows = [dict(r) for r in conn.execute("SELECT id, title, status, sprint, sort_order FROM roadmap_items")]
        else:
            final_rows = after_rows  # dry run: show the projected counts
        return {
            "ok": True,
            "applied": bool(apply and would_change),
            "dry_run": not apply,
            "db": db_path,
            "backup": backup_path,
            "sprint_before": meta.get("current_sprint", ""),
            "sprint_after": sprint if apply and would_change else meta.get("current_sprint", ""),
            "revision_before": int(meta.get("revision", "0")),
            "revision_after": new_revision if apply and would_change else int(meta.get("revision", "0")),
            "counts_before": before_counts,
            "counts_after": roadmap_counts(final_rows),
            "items_before": len(rows),
            "items_after": len(final_rows),
            "updates": changes,
            "inserts": inserts,
            "meta_changes": meta_changes,
            "orphans_left_untouched": [{"id": r["id"], "title": r["title"], "status": r["status"]} for r in orphan],
            "sprint": sprint,
        }
    finally:
        conn.close()


def apply_pro(db_path: str, draft: dict, apply: bool, backup_dir: str, stamp: str) -> dict:
    conn = connect(db_path)
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "pro_roadmap_items" not in tables:
            raise SystemExit(f"pro_roadmap_items table not found in {db_path}")
        rows = [dict(r) for r in conn.execute("SELECT id, title, summary, state, sort_order FROM pro_roadmap_items ORDER BY sort_order, id")]
        by_id = {r["id"]: r for r in rows}
        changes = []
        inserts = []
        for item in draft.get("pro_roadmap", {}).get("items", []):
            item_id = str(item["id"]).strip()
            state = str(item["state"]).strip().lower()
            if state not in VALID_STATUSES:
                raise SystemExit(f"Invalid pro state for {item_id!r}: {state}")
            row = by_id.get(item_id)
            title = str(item.get("title", "")).strip()
            summary = str(item.get("summary", "")).strip()
            sort_order = int(item.get("sort_order", 0))
            if row is None:
                inserts.append({"id": item_id, "title": title, "summary": summary, "state": state, "sort_order": sort_order})
                continue
            diff = {}
            if row["title"] != title:
                diff["title"] = title
            if row["summary"] != summary:
                diff["summary"] = summary
            if row["state"] != state:
                diff["state"] = state
            if int(row["sort_order"]) != sort_order:
                diff["sort_order"] = sort_order
            if diff:
                changes.append({"id": item_id, "changes": diff})
        would_change = bool(changes or inserts)
        backup_path = None
        # The licences DB holds live licence data and can be large; back up only the pro roadmap rows.
        if apply and would_change:
            Path(backup_dir).mkdir(parents=True, exist_ok=True)
            label = str(draft.get("label") or "draft").replace("/", "_")
            backup_path = str(Path(backup_dir) / f"pro_roadmap_items_pre_{label}_{stamp}.json")
            Path(backup_path).write_text(json.dumps({"taken_utc": iso_now(), "db": db_path, "items": rows}, indent=2) + "\n",
                                         encoding="utf-8")
            with conn:
                for ch in changes:
                    sets = ", ".join(f"{k} = ?" for k in ch["changes"])
                    conn.execute(f"UPDATE pro_roadmap_items SET {sets} WHERE id = ?", (*ch["changes"].values(), ch["id"]))
                for ins in inserts:
                    conn.execute("INSERT INTO pro_roadmap_items(id, title, summary, state, sort_order) VALUES (?,?,?,?,?)",
                                 (ins["id"], ins["title"], ins["summary"], ins["state"], ins["sort_order"]))
        final_rows = [dict(r) for r in conn.execute("SELECT id, title, summary, state, sort_order FROM pro_roadmap_items ORDER BY sort_order, id")]
        return {
            "ok": True,
            "applied": bool(apply and would_change),
            "dry_run": not apply,
            "db": db_path,
            "backup": backup_path,
            "counts_before": dict(Counter(r["state"] for r in rows)),
            "counts_after": dict(Counter(r["state"] for r in final_rows)),
            "updates": changes,
            "inserts": inserts,
            "items": final_rows,
        }
    finally:
        conn.close()


def run_local(args: argparse.Namespace, draft: dict) -> dict:
    stamp = utc_now()
    out = {"ok": True, "label": draft.get("label"), "applied": bool(args.apply), "dry_run": not args.apply}
    if not args.skip_roadmap:
        out["roadmap"] = apply_roadmap(args.roadmap_db, draft, args.apply, args.backup_dir, stamp)
    if not args.skip_pro:
        out["pro_roadmap"] = apply_pro(args.pro_db, draft, args.apply, args.backup_dir, stamp)
    return out


def run_oci(args: argparse.Namespace, draft: dict) -> int:
    """Run this same script inside the opsroom-admin-api container over ssh.

    The draft JSON is copied to a temp file in the container, the script itself is fed
    on stdin, and the temp file is removed afterwards. Without --apply the container
    only reads the two SQLite databases.
    """
    ssh = ["ssh", "-o", "BatchMode=yes", args.ssh_host]
    with open(args.draft, "rb") as fh:
        subprocess.run(ssh + ["docker exec -i %s sh -c 'cat > %s'" % (args.container, CONTAINER_DRAFT_TMP)],
                       stdin=fh, check=True)
    try:
        inner = ["docker", "exec", "-i", args.container, "python3", "-", "--in-container",
                 "--draft", CONTAINER_DRAFT_TMP]
        if args.apply:
            inner.append("--apply")
        if args.skip_roadmap:
            inner.append("--skip-roadmap")
        if args.skip_pro:
            inner.append("--skip-pro")
        with open(Path(__file__).resolve(), "rb") as fh:
            proc = subprocess.run(ssh + inner, stdin=fh)
        return proc.returncode
    finally:
        try:
            subprocess.run(ssh + ["docker exec %s rm -f %s" % (args.container, CONTAINER_DRAFT_TMP)], check=False)
        except Exception:
            pass


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--draft", default=str(DEFAULT_DRAFT))
    ap.add_argument("--apply", action="store_true", help="write the changes (default: dry-run only)")
    ap.add_argument("--skip-roadmap", action="store_true")
    ap.add_argument("--skip-pro", action="store_true")
    ap.add_argument("--local", action="store_true", help="use local SQLite copies instead of OCI")
    ap.add_argument("--roadmap-db", default=CONTAINER_ROADMAP_DB)
    ap.add_argument("--pro-db", default=CONTAINER_PRO_DB)
    ap.add_argument("--backup-dir", default=CONTAINER_BACKUP_DIR)
    ap.add_argument("--ssh-host", default="oci")
    ap.add_argument("--container", default="opsroom-admin-api")
    ap.add_argument("--in-container", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args()

    draft_path = args.draft
    if args.in_container:
        # Inside the container the script arrives on stdin; read the draft from the path argument.
        draft_path = args.draft
    draft = json.loads(Path(draft_path).read_text(encoding="utf-8"))
    if draft.get("kind") != "opsroom.roadmap.draft":
        raise SystemExit(f"{draft_path} is not an opsroom.roadmap.draft file")

    if args.in_container or args.local:
        if args.in_container:
            args.roadmap_db = CONTAINER_ROADMAP_DB
            args.pro_db = CONTAINER_PRO_DB
            args.backup_dir = CONTAINER_BACKUP_DIR
        result = run_local(args, draft)
        print(json.dumps(result, indent=2))
        return 0
    return run_oci(args, draft)


if __name__ == "__main__":
    sys.exit(main())
