"""One-time mask of raw IPs already stored in support, feedback and bug report DBs.

Run on OCI by the lead AFTER the round 3 deploy (it needs the new ip_ref helper
in opsroom-admin-api). It backs up each DB first, then replaces every raw
`source_ip` value (anything not already starting with "h:") with its salted
reference `h:<16 hex>`. Rows are not deleted; only that column is masked.

    docker exec -i opsroom-admin-api python3 - /opt/opsroom-backups < hash_existing_ips.py

The licence DB has no IP column and is not touched.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import time
from pathlib import Path

from clientip import ip_ref

BACKUP_DIR = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp")
TARGETS = [
    ("/opt/opsroom-support/support.sqlite3", "support_messages"),
    ("/opt/opsroom-feedback/feedback.sqlite3", "feedback"),
    ("/opt/opsroom-bug-reports/bug_reports.sqlite3", "bug_reports"),
]
stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
report = {}
for db_path, table in TARGETS:
    path = Path(db_path)
    if not path.is_file():
        report[db_path] = "missing"
        continue
    backup = BACKUP_DIR / f"{path.stem}.pre_ip_mask_{stamp}.sqlite3"
    backup.write_bytes(path.read_bytes())
    conn = sqlite3.connect(str(path))
    try:
        cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]
        if "source_ip" not in cols:
            report[db_path] = "no source_ip column"
            continue
        rows = conn.execute(
            f"SELECT rowid, source_ip FROM {table} WHERE source_ip IS NOT NULL AND source_ip <> '' AND source_ip NOT LIKE 'h:%'"
        ).fetchall()
        for rowid, raw in rows:
            conn.execute(f"UPDATE {table} SET source_ip=? WHERE rowid=?", (ip_ref(str(raw)), rowid))
        conn.commit()
        report[db_path] = {"masked": len(rows), "backup": str(backup)}
    finally:
        conn.close()
print(json.dumps(report, indent=1))
