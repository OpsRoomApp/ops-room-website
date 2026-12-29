#!/usr/bin/env python3
"""Live FO relay retest (idempotent, cleans up its own QA licence).

Run from anywhere:
    python opsroom-website/docs/evidence/overnight_2026-12-28/lanes/raw/fo_reliability/retest.py

What it does:
  1. Mints a 1-day Pro QA key on OCI with the full 15 Pro flags (or uses --key).
  2. Activates one EC P-256 test device.
  3. Calls /api/fo/health twice (0.3 s apart) and prints latency + model + timeout.
  4. Sends 10 short prompts to /api/fo/chat (1.5 s apart) and counts HTTP 200.
  5. Revokes the key and deletes all its activation rows (unless --keep).
Prints a final FO_RETEST line and writes fo_retest_result.json next to this file.
Never touches tester keys or paid keys.
"""
from __future__ import annotations

import argparse
import base64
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
PROMPTS = [
    "Say hello in one short sentence.",
    "What is the weather like today?",
    "Give me a short ops tip for departure.",
    "Are you ready for pushback?",
    "Tell me a short aviation joke.",
    "Say goodbye in one sentence.",
    "What should I check before takeoff?",
    "How is the ride at cruise?",
    "Remind me of the cabin secure phrase.",
    "One short line about staying ahead of the aircraft.",
]


def ssh(cmd: str, stdin_bytes: bytes | None = None) -> str:
    proc = subprocess.run(SSH + [cmd], input=stdin_bytes, capture_output=True, timeout=90)
    out = proc.stdout.decode("utf-8", "replace")
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr.decode("utf-8", "replace")[-500:])
    return out


def admin_cli(*args: str) -> str:
    script = (REPO / "tools" / "licence_admin.py").read_bytes()
    quoted = " ".join("'" + a.replace("'", "'\\''") + "'" for a in args)
    cmd = f"docker exec -i opsroom-admin-api python3 - --db {DB} {quoted}"
    return ssh(cmd, script)


def mint_key(note: str) -> str:
    out = admin_cli("issue", "--plan", "pro", "--flags", PRO_FLAGS, "--seats", "2", "--days", "1", "--note", note)
    m = re.search(r"licence_key:\s+(OR-[0-9A-Z-]+)", out)
    if not m:
        raise SystemExit("mint failed: " + out[-300:])
    return m.group(1)


def cleanup(key: str) -> None:
    out = admin_cli("activations", "--key", key)
    seats = sorted({int(m.group(1)) for m in re.finditer(r"seat\s+(\d+)", out)})
    for seat in seats:
        admin_cli("delete-activation", "--key", key, "--seat", str(seat))
    admin_cli("revoke", "--key", key)
    left = admin_cli("activations", "--key", key)
    print(f"CLEANUP {key[-4:]}: removed seats {seats}, activations now: {len(re.findall(r'seat\\s+\\d+', left))}")


def req(url: str, method: str = "GET", data=None, token: str | None = None, timeout: int = 30):
    body = json.dumps(data).encode() if data is not None else None
    r = urllib.request.Request(url, data=body, method=method, headers={"User-Agent": UA})
    if body is not None:
        r.add_header("Content-Type", "application/json")
    if token:
        r.add_header("Authorization", "Bearer " + token)
    t = time.time()
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace"), time.time() - t
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace"), time.time() - t
    except Exception as e:  # noqa: BLE001
        return -1, f"{type(e).__name__}: {e}", time.time() - t


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", default="", help="reuse an existing QA key instead of minting")
    ap.add_argument("--keep", action="store_true", help="do not revoke/clean the key at the end")
    ap.add_argument("--note", default="QA FO R2 - REVOKE AFTER")
    args = ap.parse_args()

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = args.key.strip().upper() or mint_key(args.note)
    print("KEY", key[:12] + "..." + key[-4:])
    result: dict = {"key_last4": key[-4:], "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    try:
        priv = ec.generate_private_key(ec.SECP256R1())
        der = priv.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        pub = base64.urlsafe_b64encode(der).rstrip(b"=").decode()
        s, b, dt = req("https://admin.opsroom.live/api/licence/activate", "POST",
                       {"key": key, "device_public_key": pub, "app_version": "0.95.1"})
        d = json.loads(b)
        token = d.get("token", "")
        print(f"activate {s} token={bool(token)} {dt:.2f}s")
        result["activate"] = {"status": s, "token": bool(token)}

        health = []
        for i in range(2):
            s, b, dt = req("https://opsroom.live/api/fo/health")
            try:
                h = json.loads(b)
            except Exception:  # noqa: BLE001
                h = {}
            health.append({"status": s, "ms": round(dt * 1000), "upstream_ready": h.get("upstream_ready"),
                           "timeout": h.get("timeout_seconds"), "model": h.get("model")})
            print(f"health {i + 1}: {s} {dt * 1000:.0f}ms ready={h.get('upstream_ready')} timeout={h.get('timeout_seconds')} model={h.get('model')}")
            time.sleep(0.3)
        result["health"] = health

        rows = []
        ok = 0
        for i, p in enumerate(PROMPTS):
            s, b, dt = req("https://opsroom.live/api/fo/chat", "POST", {"text": p, "history": []}, token=token)
            ok += 1 if s == 200 else 0
            try:
                j = json.loads(b)
                text = (j.get("reply") or j.get("error") or "")[:70]
            except Exception:  # noqa: BLE001
                text = b[:70].replace("\n", " ")
            rows.append({"i": i + 1, "status": s, "ms": round(dt * 1000), "text": text})
            print(i + 1, s, f"{dt:.2f}s", text)
            time.sleep(1.5)
        result["chats"] = rows
        result["ok"] = ok
        result["total"] = len(PROMPTS)
        lat = sorted(r["ms"] for r in rows if r["status"] == 200)
        result["ok_ms"] = lat
        print(f"FO_RETEST ok={ok}/{len(PROMPTS)} ok_ms_min={lat[0] if lat else None} ok_ms_max={lat[-1] if lat else None} model={health[0]['model']} timeout={health[0]['timeout']}")
    finally:
        if not args.keep:
            cleanup(key)
    (HERE / "fo_retest_result.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
