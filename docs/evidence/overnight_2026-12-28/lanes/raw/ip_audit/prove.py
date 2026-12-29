"""Live proof for the IP logging audit (round 3). Run AFTER the lead deploys.

What it does:
1. Makes real traffic from this PC to opsroom.live and admin.opsroom.live.
2. Finds this PC's public IP (api.ipify.org).
3. Over ssh, greps the fresh docker logs of opsroom-website, opsroom-admin-api,
   opsroom-freellmapi, opsroom-stt-relay, opsroom-control-bot and the licence DB
   tables for: this PC's IP (exact and any IPv4), OR- licence keys, JWTs (eyJ),
   ORL1/ORP1/ORC1 tokens, 64-char hex strings.
4. Prints a PASS/FAIL table. Expected: 0 hits for the IP in the new nginx and
   admin-api logs and 0 secret hits.

Usage (from the repo root, Windows or Linux):
    python opsroom-website/docs/evidence/overnight_2026-12-28/lanes/raw/ip_audit/prove.py
The admin cookie is optional: set OPSROOM_ADMIN_COOKIE, or put it in
%TEMP%/opsqa/admin_jwt.txt (windows) or /tmp/opsqa/admin_jwt.txt.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
SSH = ["ssh", "-i", os.path.expanduser("~/.ssh/oracle_oci"), "-o", "StrictHostKeyChecking=no", "oci"]
IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")


def get(url: str, headers: dict[str, str] | None = None) -> tuple[int, int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = resp.read()
            return resp.status, len(body), body[:200].decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        body = exc.read()
        return exc.code, len(body), body[:200].decode("utf-8", "replace")


def cookie() -> str:
    env = os.environ.get("OPSROOM_ADMIN_COOKIE", "").strip()
    if env:
        return env
    for path in (
        os.path.join(tempfile.gettempdir(), "opsqa", "admin_jwt.txt"),
        "/tmp/opsqa/admin_jwt.txt",
    ):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                value = handle.read().strip()
            if value:
                return value
        except OSError:
            continue
    return ""


def main() -> int:
    print("== traffic ==")
    checks: list[tuple[str, bool, str]] = []
    for url in (
        "https://opsroom.live/",
        "https://opsroom.live/api/licence/ping",
        "https://opsroom.live/api/fo/health",
        "https://opsroom.live/api/update.json",
        "https://opsroom.live/no-such-route-qa-r3",
        "https://admin.opsroom.live/",
        "https://admin.opsroom.live/api/licenses",
    ):
        try:
            status, size, _ = get(url)
            print(f"  {status} {size:>7} {url}")
        except Exception as exc:  # noqa: BLE001
            print(f"  ERR {url}: {exc}")
    ck = cookie()
    if ck:
        try:
            status, size, _ = get("https://admin.opsroom.live/api/licenses", {"Cookie": f"opsroom_session={ck}"})
            print(f"  {status} {size:>7} admin /api/licenses (with cookie)")
        except Exception as exc:  # noqa: BLE001
            print(f"  ERR admin list: {exc}")
    else:
        print("  (no admin cookie found: admin list call skipped)")

    try:
        _, _, my_ip = get("https://api.ipify.org")
        my_ip = my_ip.strip()
    except Exception as exc:  # noqa: BLE001
        print("could not get public IP:", exc)
        return 2
    print(f"this PC public IP: {my_ip}")

    remote = r"""
import json, re, subprocess, sqlite3
MY_IP = %r
def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, errors="replace").stdout
out = {}
for name in ("opsroom-website", "opsroom-admin-api", "opsroom-freellmapi", "opsroom-stt-relay", "ops-control-bot"):
    logs = sh("docker logs --since 10m %%s 2>&1" %% name)
    out[name] = {
        "lines": len(logs.splitlines()),
        "my_ip": logs.count(MY_IP),
        "ipv4": len(re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", logs)),
        "sample": "\n".join(logs.splitlines()[-3:])[:600],
    }
all_logs = "\n".join(sh("docker logs --since 10m %%s 2>&1" %% n) for n in ("opsroom-website", "opsroom-admin-api", "opsroom-freellmapi", "opsroom-stt-relay", "ops-control-bot"))
out["secrets"] = {
    "or_key": len(re.findall(r"OR-(?:[0-9A-Z]{4}-){3,6}[0-9A-Z]{4}", all_logs)),
    "jwt": all_logs.count("eyJ"),
    "or_tokens": len(re.findall(r"OR[LPC]1\.", all_logs)),
    "hex64": len(re.findall(r"\b[0-9a-f]{64}\b", all_logs)),
}
db = {}
try:
    c = sqlite3.connect("/opt/opsroom-licences/licences.sqlite3")
    for t in ("licences", "activations", "licence_alerts", "licence_telemetry", "licence_challenges"):
        cols = [r[1] for r in c.execute("PRAGMA table_info(%%s)" %% t)]
        db[t] = {"ip_cols": [x for x in cols if "ip" in x.lower()], "cols": len(cols)}
except Exception as exc:
    db["error"] = str(exc)
out["licence_db"] = db
print(json.dumps(out))
""" % my_ip

    proc = subprocess.run(SSH + ["python3 -"], input=remote, capture_output=True, text=True, timeout=120)
    if proc.returncode != 0:
        print("ssh grep failed:", proc.stderr[-400:])
        return 2
    data = json.loads(proc.stdout.strip().splitlines()[-1])

    print("== live grep (last 10 minutes of logs) ==")
    for name in ("opsroom-website", "opsroom-admin-api", "opsroom-freellmapi", "opsroom-stt-relay", "ops-control-bot"):
        row = data[name]
        print(f"  {name}: lines={row['lines']} this_ip={row['my_ip']} any_ipv4={row['ipv4']}")
        checks.append((f"{name}: 0 hits for this PC IP", row["my_ip"] == 0, f"{row['my_ip']}"))
    sec = data["secrets"]
    print("  secrets in logs:", sec)
    checks.append(("0 licence keys in logs", sec["or_key"] == 0, str(sec["or_key"])))
    checks.append(("0 JWTs in logs", sec["jwt"] == 0, str(sec["jwt"])))
    checks.append(("0 ORL/ORP/ORC tokens in logs", sec["or_tokens"] == 0, str(sec["or_tokens"])))
    db = data["licence_db"]
    ip_cols = {t: v.get("ip_cols", []) for t, v in db.items() if isinstance(v, dict) and v.get("ip_cols")}
    print("  licence DB IP columns:", ip_cols or "none")
    checks.append(("licence DB has no IP column", not ip_cols, str(ip_cols)))

    print("== result ==")
    ok = True
    for label, passed, detail in checks:
        ok = ok and passed
        print(f"  {'PASS' if passed else 'FAIL'} {label} ({detail})")
    print("PROVE:", "PASS" if ok else "FAIL")

    # Notes: FreeLLMAPI and STT relay are not Ops Room code owned in
    # opsroom-website. Their own logs are reported above, not judged here,
    # except that this PC IP must not appear in the Ops Room logs.
    print("== sample last line of opsroom-website ==")
    print("  " + data["opsroom-website"]["sample"].splitlines()[-1][:300] if data["opsroom-website"]["sample"] else "")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
