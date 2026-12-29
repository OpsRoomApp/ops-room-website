#!/usr/bin/env python3
"""Round 3 live retest: verify-storm from one IP, and FO chat with a grant.

Run after the round 3 admin-api deploy:
    python opsroom-website/docs/evidence/overnight-2026-12-28/lanes/raw/storm_fo_grant/retest.py

Idempotent: mints two short QA keys, cleans up all their rows (licences,
activations, alerts, telemetry, challenges) at the end, never touches tester
keys or paid keys. LICENCE_GRANT_MODE is NOT changed (stays optional).
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[5]  # .../opsroom-website
SSH = ["ssh", "-i", os.path.expanduser("~/.ssh/oracle_oci"), "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=15", "oci"]
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) opsroom-qa/1.0"
DB = "/opt/opsroom-licences/licences.sqlite3"
PRO_FLAGS = (
    "pro.voice.cloud,pro.voice.profile,pro.first_officer,pro.cabin_simulation,"
    "pro.gsx_automation,pro.cloud_logbook,pro.career,pro.streamer_kit,"
    "pro.blackbox_export_long,pro.theme_packs,pro.seats_2,pro.early_access,"
    "pro.fleet,pro.taxi_guidance,pro.diversion"
)
LIC_BASE = "https://admin.opsroom.live"
FO_BASE = "https://opsroom.live"


def ssh(cmd: str, stdin_bytes: bytes | None = None) -> str:
    proc = subprocess.run(SSH + [cmd], input=stdin_bytes, capture_output=True, timeout=120)
    out = proc.stdout.decode("utf-8", "replace")
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr.decode("utf-8", "replace")[-500:])
    return out


def admin_cli(*args: str) -> str:
    script = (REPO / "tools" / "licence_admin.py").read_bytes()
    quoted = " ".join("'" + a.replace("'", "'\\''") + "'" for a in args)
    return ssh(f"docker exec -i opsroom-admin-api python3 - --db {DB} {quoted}", script)


def mint_key(note: str) -> str:
    out = admin_cli("issue", "--plan", "pro", "--flags", PRO_FLAGS, "--seats", "2", "--days", "1", "--note", note)
    m = re.search(r"licence_key:\s+(OR-[0-9A-Z-]+)", out)
    if not m:
        raise SystemExit("mint failed: " + out[-300:])
    return m.group(1)


def db_script(code: str) -> str:
    return ssh("docker exec -i opsroom-admin-api python3 -", code.encode("utf-8"))


def db_purge(key: str) -> dict:
    code = (
        "import sqlite3, json\n"
        f"k={key!r}\n"
        f"c=sqlite3.connect({DB!r})\n"
        "out={}\n"
        "for t in ('activations','licence_alerts','licence_telemetry','licence_challenges','licences'):\n"
        "    col='licence_key'\n"
        "    cur=c.execute('delete from '+t+' where '+col+'=?',(k,))\n"
        "    out[t]=cur.rowcount\n"
        "c.commit()\n"
        "print(json.dumps(out))\n"
    )
    out = db_script(code).strip().splitlines()[-1]
    return json.loads(out)


def db_state(key: str) -> dict:
    code = (
        "import sqlite3\n"
        f"k={key!r}\n"
        f"c=sqlite3.connect({DB!r}); c.row_factory=sqlite3.Row\n"
        "row=c.execute('select status, revoke_reason, revoked_at from licences where licence_key=?',(k,)).fetchone()\n"
        "alerts=[r['kind'] for r in c.execute('select kind from licence_alerts where licence_key=?',(k,))]\n"
        "seats=c.execute('select count(*) from activations where licence_key=? and revoked_at is null',(k,)).fetchone()[0]\n"
        "print(repr((dict(row) if row else None, alerts, seats)))\n"
    )
    line = db_script(code).strip().splitlines()[-1]
    return dict(zip(("row", "alerts", "active_seats"), eval(line, {"__builtins__": {}})))  # noqa: S307


def db_counts() -> str:
    code = (
        "import sqlite3\n"
        f"c=sqlite3.connect({DB!r})\n"
        "print('lic',c.execute('select count(*) from licences').fetchone()[0],"
        "'act',c.execute('select count(*) from activations').fetchone()[0],"
        "'alerts',c.execute('select count(*) from licence_alerts').fetchone()[0],"
        "'tel',c.execute('select count(*) from licence_telemetry').fetchone()[0],"
        "'chal',c.execute('select count(*) from licence_challenges').fetchone()[0])\n"
        "print('testers',[tuple(r) for r in c.execute(\"select substr(licence_key,-4),status,seats from licences where substr(licence_key,-4) in ('T7HE','YEFX','2VJZ','P30N','21NR') order by 1\")])\n"
    )
    return db_script(code).strip()


def req(url: str, method: str = "GET", data=None, headers: dict | None = None, timeout: int = 40):
    body = json.dumps(data).encode() if data is not None else None
    r = urllib.request.Request(url, data=body, method=method, headers={"User-Agent": UA, **(headers or {})})
    if body is not None:
        r.add_header("Content-Type", "application/json")
    t = time.time()
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace"), time.time() - t
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace"), time.time() - t
    except Exception as e:  # noqa: BLE001
        return -1, f"{type(e).__name__}: {e}", time.time() - t


def b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-storm", action="store_true")
    ap.add_argument("--skip-fo", action="store_true")
    ap.add_argument("--storm-wait", type=int, default=62, help="seconds to wait for the per-minute limiter to clear")
    args = ap.parse_args()

    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    result: dict = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    baseline = db_counts()
    print("BEFORE\n" + baseline)
    result["db_before"] = baseline

    # ---- Part A: verify storm from one IP -----------------------------------
    if not args.skip_storm:
        if True:
            key = mint_key("QA R3 STORM - REVOKE AFTER")
            print("STORM KEY", key[:12] + "..." + key[-4:])
            result["storm_key_last4"] = key[-4:]
            try:
                priv = ec.generate_private_key(ec.SECP256R1())
                der = priv.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
                pub = b64u(der)
                s, b, _ = req(f"{LIC_BASE}/api/licence/activate", "POST", {"key": key, "device_public_key": pub, "app_version": "0.96.0"})
                print("activate", s)
                if s != 200:
                    print("activate body:", b[:200])
                statuses = []
                for _ in range(44):
                    s, b, _ = req(f"{LIC_BASE}/api/licence/verify", "POST",
                                  {"key": key, "device_public_key": pub, "nonce": "wrong", "signature": "bad"})
                    statuses.append(s)
                from collections import Counter
                counts = dict(Counter(statuses))
                state = db_state(key)
                print("storm statuses", counts)
                print("storm DB", state)
                result["storm"] = {"statuses": {str(k): v for k, v in counts.items()}, "db": {"status": (state["row"] or {}).get("status"),
                                  "revoke_reason": (state["row"] or {}).get("revoke_reason"), "alerts": state["alerts"],
                                  "active_seats": state["active_seats"]}}
                if args.storm_wait > 0:
                    print(f"waiting {args.storm_wait}s for the per-minute limiter to clear...")
                    time.sleep(args.storm_wait)
                s, b, _ = req(f"{LIC_BASE}/api/licence/verify", "POST",
                              {"key": key, "device_public_key": pub, "nonce": "wrong", "signature": "bad"})
                try:
                    err = json.loads(b).get("error")
                except Exception:  # noqa: BLE001
                    err = b[:60]
                print("after window verify:", s, err)
                result["storm"]["after_window"] = {"status": s, "error": err}
            finally:
                purged = db_purge(key)
                print("storm cleanup", purged)
                result["storm_cleanup"] = purged

    # ---- Part B: FO chat with a grant ----------------------------------------
    if not args.skip_fo:
        key = mint_key("QA R3 FO GRANT - REVOKE AFTER")
        print("FO KEY", key[:12] + "..." + key[-4:])
        result["fo_key_last4"] = key[-4:]
        try:
            priv = ec.generate_private_key(ec.SECP256R1())
            der = priv.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
            pub = b64u(der)
            s, b, _ = req(f"{LIC_BASE}/api/licence/activate", "POST", {"key": key, "device_public_key": pub, "app_version": "0.96.0"})
            d = json.loads(b) if b.startswith("{") else {}
            token = d.get("token", "")
            print("activate", s, "token", bool(token))
            now = str(int(time.time()))
            nonce = b64u(os.urandom(24))
            msg = ("OR-Grant\n" + key + "\n" + pub + "\n" + now + "\n" + nonce).encode("ascii")
            sig = b64u(priv.sign(msg, ec.ECDSA(hashes.SHA256())))
            s, b, dt = req(f"{LIC_BASE}/api/licence/grant", "POST",
                           {"key": key, "device_public_key": pub, "timestamp": now, "nonce": nonce, "signature": sig})
            g = json.loads(b) if b.startswith("{") else {}
            grant = g.get("grant", "")
            print("grant", s, f"{dt * 1000:.0f}ms", "ttl", g.get("ttl"), "token", bool(grant))
            result["grant"] = {"status": s, "ttl": g.get("ttl"), "token": bool(grant)}

            h = {"Authorization": "Bearer " + token}
            s1, b1, dt1 = req(f"{FO_BASE}/api/fo/chat", "POST", {"text": "Say hello in one short sentence.", "history": []}, headers={**h, "X-Opsroom-Grant": grant})
            print("FO chat with grant:", s1, f"{dt1:.2f}s", b1[:120].replace("\n", " "))
            result["fo_with_grant"] = {"status": s1, "ms": round(dt1 * 1000), "error": (json.loads(b1).get("error") if b1.startswith("{") else None)}
            time.sleep(1.5)
            s2, b2, dt2 = req(f"{FO_BASE}/api/fo/chat", "POST", {"text": "Say hello in one short sentence.", "history": []}, headers=h)
            e2 = None
            try:
                e2 = json.loads(b2).get("error")
            except Exception:  # noqa: BLE001
                pass
            print("FO chat legacy (no grant):", s2, f"{dt2:.2f}s", "err", e2)
            result["fo_legacy"] = {"status": s2, "ms": round(dt2 * 1000), "error": e2}
            time.sleep(1.5)
            bad_grant = grant[:-4] + ("AAAA" if not grant.endswith("AAAA") else "BBBB")
            s3, b3, _ = req(f"{FO_BASE}/api/fo/chat", "POST", {"text": "hello", "history": []}, headers={**h, "X-Opsroom-Grant": bad_grant})
            e3 = None
            try:
                e3 = json.loads(b3).get("error")
            except Exception:  # noqa: BLE001
                pass
            print("FO chat tampered grant:", s3, "err", e3)
            result["fo_bad_grant"] = {"status": s3, "error": e3}
            s4, b4, _ = req(f"{FO_BASE}/api/fo/chat", "POST", {"text": "hello", "history": []},
                            headers={**h, "X-Opsroom-Grant": grant, "X-Device-Public-Key": "other-device"})
            e4 = None
            try:
                e4 = json.loads(b4).get("error")
            except Exception:  # noqa: BLE001
                pass
            print("FO chat wrong device header:", s4, "err", e4)
            result["fo_wrong_device"] = {"status": s4, "error": e4}
        finally:
            purged = db_purge(key)
            print("FO cleanup", purged)
            result["fo_cleanup"] = purged

    after = db_counts()
    print("AFTER\n" + after)
    result["db_after"] = after
    (HERE / "retest_result.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
