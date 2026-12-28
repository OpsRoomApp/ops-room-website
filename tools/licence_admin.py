#!/usr/bin/env python3
"""OPS ROOM licence admin (round 0.45.0).

Sync of the OCI host copy at /home/opc/opsroom-licences/admin/licence_admin.py,
tracked here so the tool never drifts. Run it on OCI against the live DB:

    python3 /home/opc/opsroom-licences/admin/licence_admin.py <command>

Issue, revoke, list and map store serials for OPS ROOM app licences.

    python3 /opt/opsroom-licences/admin/licence_admin.py issue --plan pro \
        --flags pro.career,pro.cabin_simulation --seats 6 --days 365 --note "beta tester"
    python3 /opt/opsroom-licences/admin/licence_admin.py revoke --key OR-XXXX-XXXX-XXXX-XXXX
    python3 /opt/opsroom-licences/admin/licence_admin.py reinstate --key OR-...
    python3 /opt/opsroom-licences/admin/licence_admin.py list
    python3 /opt/opsroom-licences/admin/licence_admin.py show --key OR-...
    python3 /opt/opsroom-licences/admin/licence_admin.py activations --key OR-...
    python3 /opt/opsroom-licences/admin/licence_admin.py delete-activation --key OR-... --seat 2
    python3 /opt/opsroom-licences/admin/licence_admin.py map-serial --store simmarket --serial 123456 --key OR-...
    python3 /opt/opsroom-licences/admin/licence_admin.py unmap-serial --store simmarket --serial 123456
    python3 /opt/opsroom-licences/admin/licence_admin.py lookup-serial --store simmarket --serial 123456

The database path is $LICENCE_DB_PATH, else licences.sqlite3 beside the admin/ folder
(host: /home/opc/opsroom-licences/licences.sqlite3; the container sees it at
/opt/opsroom-licences/licences.sqlite3 through LICENCE_DB_PATH).
Only licence data is stored (key, plan, flags, seats, status, dates, salted
device hash, nonce).  No e-mail, IP, telemetry.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sqlite3
import sys
import time
from pathlib import Path

DB_PATH = Path(os.environ.get("LICENCE_DB_PATH") or (Path(__file__).resolve().parents[1] / "licences.sqlite3"))
# Crockford base32 (no I, L, O, U) so keys can be read aloud and typed safely.
ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
# Round DRM hardening: 28 characters = 140 bits of OS CSPRNG entropy
# (OR-XXXX-XXXX-XXXX-XXXX-XXXX-XXXX).  Legacy 4-group keys still validate.
KEY_CHARS = 28
KEY_ENTROPY_BITS = 140
KEY_RE = re.compile(r"^OR-(?:[0-9A-Z]{4}-){3,6}[0-9A-Z]{4}$")
SCHEMA = """
CREATE TABLE IF NOT EXISTS licences (
    licence_key TEXT PRIMARY KEY,
    licence_id  TEXT NOT NULL UNIQUE,
    plan        TEXT NOT NULL DEFAULT 'pro',
    flags       TEXT NOT NULL DEFAULT '[]',
    seats       INTEGER NOT NULL DEFAULT 6,
    status      TEXT NOT NULL DEFAULT 'active',
    created_at  INTEGER NOT NULL,
    expires_at  INTEGER NOT NULL,
    note        TEXT
);
CREATE TABLE IF NOT EXISTS activations (
    licence_key    TEXT NOT NULL,
    seat_index     INTEGER NOT NULL,
    device_salt    TEXT NOT NULL,
    device_hash    TEXT NOT NULL,
    activated_at   INTEGER NOT NULL,
    last_check_at  INTEGER,
    nonce          TEXT,
    nonce_issued_at INTEGER,
    revoked_at     INTEGER,
    PRIMARY KEY (licence_key, seat_index)
);
CREATE TABLE IF NOT EXISTS store_serials (
    store       TEXT NOT NULL,
    serial      TEXT NOT NULL,
    licence_key TEXT NOT NULL,
    created_at  INTEGER NOT NULL,
    PRIMARY KEY (store, serial)
);
CREATE TABLE IF NOT EXISTS schema_meta (key TEXT PRIMARY KEY, value TEXT);
"""


def iso(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(int(ts)))


def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.execute("INSERT OR IGNORE INTO schema_meta(key, value) VALUES ('schema_version', '1')")
    conn.commit()
    return conn


def norm_key(raw):
    key = (raw or "").strip().upper().replace(" ", "")
    if re.fullmatch(r"OR[0-9A-Z]{16}", key):
        body = key[2:]
        key = "OR-" + "-".join(body[i:i + 4] for i in range(0, 16, 4))
    elif re.fullmatch(r"OR[0-9A-Z]{28}", key):
        body = key[2:]
        key = "OR-" + "-".join(body[i:i + 4] for i in range(0, 28, 4))
    return key


def new_key():
    """140-bit key from the OS CSPRNG only; no pattern, no client input, no counter."""
    raw = "".join(ALPHABET[b % 32] for b in secrets.token_bytes(KEY_CHARS))
    return "OR-" + "-".join(raw[i:i + 4] for i in range(0, KEY_CHARS, 4))


def cmd_issue(args):
    plan = args.plan
    flags = [f.strip() for f in (args.flags or "").split(",") if f.strip()]
    if plan == "pro" and not flags and not args.allow_empty_flags:
        print("refusing: a pro licence with no flags (pass --flags or --allow-empty-flags)", file=sys.stderr)
        return 2
    seats = int(args.seats)
    if seats < 1 or seats > 6:
        print("refusing: seats must be 1 to 6 (one licence key has up to 6 seats)", file=sys.stderr)
        return 2
    now = int(time.time())
    if args.days is not None:
        expires = now + int(args.days) * 86400
    elif args.expires:
        expires = int(time.mktime(time.strptime(args.expires, "%Y-%m-%d")))
    else:
        print("refusing: pass --days N or --expires YYYY-MM-DD", file=sys.stderr)
        return 2
    conn = connect()
    try:
        for _ in range(20):
            key = new_key()
            if conn.execute("SELECT 1 FROM licences WHERE licence_key=?", (key,)).fetchone() is None:
                break
        else:
            print("could not generate a unique key", file=sys.stderr)
            return 1
        licence_id = "lic_" + secrets.token_hex(8)
        conn.execute(
            "INSERT INTO licences(licence_key, licence_id, plan, flags, seats, status, created_at, expires_at, note) VALUES (?,?,?,?,?,?,?,?,?)",
            (key, licence_id, plan, json.dumps(flags), seats, "active", now, expires, args.note),
        )
        conn.commit()
    finally:
        conn.close()
    print("licence_key: " + key)
    print("licence_id:  " + licence_id)
    print("plan:        " + plan)
    print("flags:       " + (", ".join(flags) if flags else "(none)"))
    print("seats:       %d" % seats)
    print("expires_at:  %s (%d days)" % (iso(expires), (expires - now) // 86400))
    if args.note:
        print("note:        " + args.note)
    return 0


def _key_arg(args):
    key = norm_key(args.key)
    if not KEY_RE.match(key):
        print("bad licence key format (want OR-XXXX-XXXX-XXXX-XXXX or the 28-character key)", file=sys.stderr)
        return ""
    return key


def cmd_revoke(args):
    key = _key_arg(args)
    if not key:
        return 2
    conn = connect()
    try:
        cur = conn.execute("UPDATE licences SET status='revoked' WHERE licence_key=?", (key,))
        conn.execute("UPDATE activations SET revoked_at=? WHERE licence_key=? AND revoked_at IS NULL", (int(time.time()), key))
        conn.commit()
    finally:
        conn.close()
    if cur.rowcount == 0:
        print("no such licence: " + key, file=sys.stderr)
        return 1
    print("revoked " + key + " (next verify/flags call returns 403 revoked)")
    return 0


def cmd_reinstate(args):
    key = _key_arg(args)
    if not key:
        return 2
    conn = connect()
    try:
        cur = conn.execute("UPDATE licences SET status='active' WHERE licence_key=?", (key,))
        conn.execute("UPDATE activations SET revoked_at=NULL WHERE licence_key=?", (key,))
        conn.commit()
    finally:
        conn.close()
    if cur.rowcount == 0:
        print("no such licence: " + key, file=sys.stderr)
        return 1
    print("reinstated " + key)
    return 0


def cmd_list(args):
    conn = connect()
    try:
        rows = conn.execute("SELECT * FROM licences ORDER BY created_at DESC").fetchall()
        if not rows:
            print("no licences")
            return 0
        for r in rows:
            used = conn.execute(
                "SELECT COUNT(*) AS n FROM activations WHERE licence_key=? AND revoked_at IS NULL", (r["licence_key"],)
            ).fetchone()["n"]
            flags = ",".join(json.loads(r["flags"])) or "-"
            print("%s  %s  seats %d/%d  %-8s  exp %s  %s" % (r["licence_key"], r["licence_id"], used, r["seats"], r["status"], iso(r["expires_at"]), flags))
    finally:
        conn.close()
    return 0


def cmd_show(args):
    key = _key_arg(args)
    if not key:
        return 2
    conn = connect()
    try:
        r = conn.execute("SELECT * FROM licences WHERE licence_key=?", (key,)).fetchone()
        if r is None:
            print("no such licence: " + key, file=sys.stderr)
            return 1
        print("licence_key: " + r["licence_key"])
        print("licence_id:  " + r["licence_id"])
        print("plan:        " + r["plan"])
        print("flags:       " + ", ".join(json.loads(r["flags"])))
        print("seats:       %d" % r["seats"])
        print("status:      " + r["status"])
        print("created_at:  " + iso(r["created_at"]))
        print("expires_at:  " + iso(r["expires_at"]))
        if r["note"]:
            print("note:        " + r["note"])
        serials = conn.execute("SELECT store, serial FROM store_serials WHERE licence_key=?", (key,)).fetchall()
        for s in serials:
            print("store:       %s / %s" % (s["store"], s["serial"]))
    finally:
        conn.close()
    return 0


def cmd_activations(args):
    key = _key_arg(args)
    if not key:
        return 2
    conn = connect()
    try:
        rows = conn.execute("SELECT * FROM activations WHERE licence_key=? ORDER BY seat_index", (key,)).fetchall()
        if not rows:
            print("no activations")
            return 0
        for a in rows:
            state = "revoked" if a["revoked_at"] else "active"
            print("seat %d  %-7s  device_hash %s...  activated %s  last_check %s" % (
                a["seat_index"], state, a["device_hash"][:12], iso(a["activated_at"]), iso(a["last_check_at"])))
    finally:
        conn.close()
    return 0


def cmd_delete_activation(args):
    key = _key_arg(args)
    if not key:
        return 2
    conn = connect()
    try:
        cur = conn.execute("DELETE FROM activations WHERE licence_key=? AND seat_index=?", (key, int(args.seat)))
        conn.commit()
    finally:
        conn.close()
    if cur.rowcount == 0:
        print("no activation on seat %s" % args.seat, file=sys.stderr)
        return 1
    print("seat %s freed on %s" % (args.seat, key))
    return 0


def cmd_map_serial(args):
    key = _key_arg(args)
    if not key:
        return 2
    store = (args.store or "").strip().lower()
    serial = (args.serial or "").strip()
    if not store or not serial:
        print("store and serial are required", file=sys.stderr)
        return 2
    conn = connect()
    try:
        if conn.execute("SELECT 1 FROM licences WHERE licence_key=?", (key,)).fetchone() is None:
            print("no such licence: " + key, file=sys.stderr)
            return 1
        conn.execute(
            "INSERT INTO store_serials(store, serial, licence_key, created_at) VALUES (?,?,?,?) "
            "ON CONFLICT(store, serial) DO UPDATE SET licence_key=excluded.licence_key",
            (store, serial, key, int(time.time())),
        )
        conn.commit()
    finally:
        conn.close()
    print("mapped %s serial %s -> %s" % (store, serial, key))
    return 0


def cmd_unmap_serial(args):
    store = (args.store or "").strip().lower()
    serial = (args.serial or "").strip()
    conn = connect()
    try:
        cur = conn.execute("DELETE FROM store_serials WHERE store=? AND serial=?", (store, serial))
        conn.commit()
    finally:
        conn.close()
    print("removed %d mapping(s)" % cur.rowcount)
    return 0 if cur.rowcount else 1


def cmd_lookup_serial(args):
    store = (args.store or "").strip().lower()
    serial = (args.serial or "").strip()
    conn = connect()
    try:
        r = conn.execute("SELECT * FROM store_serials WHERE store=? AND serial=?", (store, serial)).fetchone()
    finally:
        conn.close()
    if r is None:
        print("no licence mapped to %s serial %s" % (store, serial), file=sys.stderr)
        return 1
    print("licence_key: " + r["licence_key"])
    return 0


def main():
    ap = argparse.ArgumentParser(description="OPS ROOM licence admin")
    ap.add_argument("--db", default=None, help="database path (default $LICENCE_DB_PATH or /opt/opsroom-licences/licences.sqlite3)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("issue")
    p.add_argument("--plan", default="pro", choices=["pro", "free"])
    p.add_argument("--flags", default="")
    p.add_argument("--seats", type=int, default=6)
    p.add_argument("--days", type=int, default=None)
    p.add_argument("--expires", default=None, help="YYYY-MM-DD")
    p.add_argument("--note", default=None)
    p.add_argument("--allow-empty-flags", action="store_true")
    p.set_defaults(fn=cmd_issue)

    for name, fn in (("revoke", cmd_revoke), ("reinstate", cmd_reinstate), ("show", cmd_show), ("activations", cmd_activations)):
        p = sub.add_parser(name)
        p.add_argument("--key", required=True)
        p.set_defaults(fn=fn)

    p = sub.add_parser("list")
    p.set_defaults(fn=cmd_list)

    p = sub.add_parser("delete-activation")
    p.add_argument("--key", required=True)
    p.add_argument("--seat", required=True, type=int)
    p.set_defaults(fn=cmd_delete_activation)

    p = sub.add_parser("map-serial")
    p.add_argument("--store", required=True)
    p.add_argument("--serial", required=True)
    p.add_argument("--key", required=True)
    p.set_defaults(fn=cmd_map_serial)

    p = sub.add_parser("unmap-serial")
    p.add_argument("--store", required=True)
    p.add_argument("--serial", required=True)
    p.set_defaults(fn=cmd_unmap_serial)

    p = sub.add_parser("lookup-serial")
    p.add_argument("--store", required=True)
    p.add_argument("--serial", required=True)
    p.set_defaults(fn=cmd_lookup_serial)

    args = ap.parse_args()
    global DB_PATH
    if args.db:
        DB_PATH = Path(args.db)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
