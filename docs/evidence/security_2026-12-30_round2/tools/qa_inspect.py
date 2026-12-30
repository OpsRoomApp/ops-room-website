"""Read-only inspection of the QA licence backup against the live licence stores.

Never prints a full licence key: every OR-... string is masked to its last 4.
Run inside opsroom-admin-api, or on any host with the files mounted.
"""

from __future__ import annotations

import json
import re
import sqlite3
import time

QA_PATH = "/opt/opsroom-releases/licenses.json.qa_bak"
LEGACY_PATH = "/opt/opsroom-releases/licenses.json"
DB_PATH = "/opt/opsroom-licences/licences.sqlite3"

KEY_RE = re.compile(r"\b(?:OR-|OPS-)[A-Z0-9][A-Z0-9-]{6,}\b", re.I)


def mask(value: str) -> str:
    text = str(value or "").strip().upper()
    if len(text) < 4:
        return "****"
    prefix = text[:3] if text.startswith(("OR-", "OPS")) else ""
    return prefix + "****-****-****-" + text[-4:]


def scrub(text: str) -> str:
    return KEY_RE.sub(lambda m: mask(m.group(0)), text)


def collect(value, out, path=""):
    if isinstance(value, str):
        if KEY_RE.fullmatch(value.strip()):
            out.append((value.strip().upper(), path))
    elif isinstance(value, dict):
        for k, v in value.items():
            if isinstance(k, str) and KEY_RE.fullmatch(k.strip()):
                out.append((k.strip().upper(), path + " (key)"))
            collect(v, out, path + "." + (k if not isinstance(k, str) or not KEY_RE.fullmatch(k.strip()) else "<key>"))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            collect(v, out, f"{path}[{i}]")


def describe(name, data):
    print(f"--- {name}: type={type(data).__name__} len={len(data)}")
    if isinstance(data, dict):
        top = [k if not KEY_RE.fullmatch(str(k).strip()) else mask(str(k)) for k in list(data.keys())[:12]]
        print("  top keys:", scrub(json.dumps(top)))
        for k, v in list(data.items())[:6]:
            safe = {kk: (scrub(vv) if isinstance(vv, str) else vv) for kk, vv in v.items()} if isinstance(v, dict) else v
            print("  ", mask(str(k)) if KEY_RE.fullmatch(str(k).strip()) else scrub(str(k)), "->", scrub(json.dumps(safe))[:260])
    elif isinstance(data, list):
        for i, item in enumerate(data[:8]):
            if isinstance(item, dict):
                safe = {kk: (scrub(vv) if isinstance(vv, str) else vv) for kk, vv in item.items()}
                print(f"  [{i}]", scrub(json.dumps(safe))[:300])
            else:
                print(f"  [{i}]", scrub(str(item))[:200])


def load(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def main():
    qa = load(QA_PATH)
    legacy = load(LEGACY_PATH)
    describe("qa_bak", qa)
    describe("legacy licenses.json", legacy)

    qa_keys, legacy_keys = [], []
    collect(qa, qa_keys)
    collect(legacy, legacy_keys)
    qa_set = {k for k, _ in qa_keys}
    legacy_set = {k for k, _ in legacy_keys}
    print(f"qa keys={len(qa_set)} legacy keys={len(legacy_set)} overlap={len(qa_set & legacy_set)}")
    print("qa paths:", scrub(json.dumps(sorted({p for _, p in qa_keys}))))

    now = int(time.time())
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(licences)").fetchall()}
        print("db licences columns:", sorted(cols))
        total = conn.execute("SELECT COUNT(*) FROM licences").fetchone()[0]
        print("db total licences:", total)
        for key in sorted(qa_set | legacy_set):
            src = []
            if key in qa_set:
                src.append("qa")
            if key in legacy_set:
                src.append("legacy")
            row = conn.execute(
                "SELECT licence_id, plan, status, seats, created_at, expires_at, note FROM licences WHERE UPPER(licence_key)=?",
                (key,),
            ).fetchone()
            if row is None:
                print(f"  {mask(key)} [{'/'.join(src)}] db=absent")
            else:
                acts = conn.execute(
                    "SELECT COUNT(*) FROM activations WHERE UPPER(licence_key)=? AND revoked_at IS NULL", (key,)
                ).fetchone()[0]
                active = row["expires_at"] > now and row["status"] not in ("revoked",)
                print(
                    f"  {mask(key)} [{'/'.join(src)}] db=present plan={row['plan']} status={row['status']} "
                    f"expires={'future' if row['expires_at'] > now else 'past'} usable={active} seats_used={acts} note={scrub(str(row['note'] or ''))[:40]!r}"
                )
        # Any other licences that look like QA/test keys in the DB or legacy store.
        for row in conn.execute("SELECT licence_key, plan, status, note FROM licences ORDER BY created_at DESC LIMIT 200").fetchall():
            text = f"{row['note'] or ''}".lower()
            if "qa" in text or "test" in text:
                print(f"  db qa/test note: {mask(row['licence_key'])} plan={row['plan']} status={row['status']} note={scrub(str(row['note'] or ''))[:40]!r}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
