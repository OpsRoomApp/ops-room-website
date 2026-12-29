#!/usr/bin/env python3
"""Live FO routing retest (round 4): Cerebras first, ordered fallback, forced failure.

From repo root:
    python opsroom-website/docs/evidence/overnight_2026-12-28/lanes/raw/fo_routing/retest.py

What it does:
  1. Mints a 1-day Pro QA key on OCI (full 15 Pro flags), activates one EC P-256 device,
     fetches a short-lived ORP1 grant (device proof "OR-Grant\\n...").
  2. Sends 10 real aviation questions to /api/fo/chat with Authorization Bearer ORL1
     token + X-Opsroom-Grant + X-Device-Public-Key. For each answer it reads the
     FreeLLMAPI requests / request_attempts rows created by that call and prints the
     model that answered, the platform, the latency and any fallback attempt.
  3. Forced failure: disables the cerebras platform through the FreeLLMAPI admin API
     (opsroom admin-api container -> freellmapi_admin._api_call), sends 2 questions,
     records which model took over, then enables cerebras again and confirms the first
     model answers again.
  4. Revokes the QA key and deletes all its rows (licences, activations, alerts,
     telemetry, challenges) unless --keep.
Never touches tester keys or paid keys. Grant mode is not changed.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import secrets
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
ADMIN = "https://admin.opsroom.live"
PUBLIC = "https://opsroom.live"
DB = "/opt/opsroom-licences/licences.sqlite3"
PRO_FLAGS = (
    "pro.voice.cloud,pro.voice.profile,pro.first_officer,pro.cabin_simulation,"
    "pro.gsx_automation,pro.cloud_logbook,pro.career,pro.streamer_kit,"
    "pro.blackbox_export_long,pro.theme_packs,pro.seats_2,pro.early_access,"
    "pro.fleet,pro.taxi_guidance,pro.diversion"
)
QUESTIONS = [
    "What should I check before starting engines on a cold morning?",
    "Give me one short radio call for ready to taxi at a busy airport.",
    "How do I read a METAR wind of 24012G18KT?",
    "What is the standard missed approach action if I lose engine power after takeoff?",
    "How much fuel reserve should I plan for a short VFR flight in Europe?",
    "What does a squawk of 7500 mean and what should I do?",
    "Explain the difference between QNH and standard pressure for cruise.",
    "What should I do if ATC gives me a descent below my minimum safe altitude?",
    "How do I brief a cabin crew for approach in turbulence?",
    "Give me a short passenger announcement for a short delay on the apron.",
]


def ssh(cmd: str, stdin_bytes: bytes | None = None, timeout: int = 120) -> str:
    proc = subprocess.run(SSH + [cmd], input=stdin_bytes, capture_output=True, timeout=timeout)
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


def cleanup(key: str) -> None:
    script = (
        "import sqlite3,sys\n"
        "c=sqlite3.connect('/opt/opsroom-licences/licences.sqlite3')\n"
        "k=sys.argv[1]\n"
        "out={}\n"
        "for t in ('activations','licence_alerts','licence_telemetry','licence_challenges','licences'):\n"
        "    try:\n"
        "        cur=c.execute('delete from '+t+' where licence_key=?',(k,))\n"
        "        out[t]=cur.rowcount\n"
        "    except Exception as e:\n"
        "        out[t]='err:'+str(e)[:40]\n"
        "c.commit()\n"
        "print('CLEANUP',out)\n"
        "print('DB',[c.execute('select count(*) from '+t).fetchone()[0] for t in ('licences','activations','licence_alerts','licence_telemetry','licence_challenges')])\n"
    )
    out = ssh("docker exec -i opsroom-admin-api python3 - " + key, script.encode())
    print(out.strip())


def req(url: str, method: str = "GET", data=None, token: str | None = None, headers: dict | None = None, timeout: int = 30):
    body = json.dumps(data).encode() if data is not None else None
    r = urllib.request.Request(url, data=body, method=method, headers={"User-Agent": UA})
    if body is not None:
        r.add_header("Content-Type", "application/json")
    if token:
        r.add_header("Authorization", "Bearer " + token)
    for k, v in (headers or {}).items():
        r.add_header(k, v)
    t = time.time()
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace"), time.time() - t
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace"), time.time() - t
    except Exception as e:  # noqa: BLE001
        return -1, f"{type(e).__name__}: {e}", time.time() - t


NODE_REQ_JS = r"""
const Database=require("better-sqlite3");
const db=new Database("/app/server/data/freeapi.db",{readonly:true});
const after=Number(process.argv[2]||0);
const reqs=db.prepare("select id,platform,model_id,served_model,status,latency_ms,requested_model,created_at from requests where id>? order by id").all(after);
const atts=db.prepare("select request_id,ordinal,platform,model_id,outcome,start_offset_ms,duration_ms,substr(coalesce(error_summary,''),1,100) err from request_attempts where request_id in (select id from requests where id>?) order by request_id, ordinal").all(after);
const mx=db.prepare("select coalesce(max(id),0) m from requests").get().m;
console.log(JSON.stringify({max:mx,reqs,atts}));
"""


def flm_rows(after_id: int = 0) -> dict:
    out = ssh("docker exec -i opsroom-freellmapi node - " + str(after_id), NODE_REQ_JS.encode())
    for line in reversed(out.strip().splitlines()):
        if line.startswith("{"):
            return json.loads(line)
    return {"max": after_id, "reqs": [], "atts": []}


def flm_max() -> int:
    return int(flm_rows(0).get("max", 0))


def flm_admin(method: str, path: str, body=None) -> dict:
    script = (
        "import asyncio,json\nimport freellmapi_admin as fa\n"
        f"async def m():\n"
        f"    r=await fa._api_call({method!r},{path!r},json_body={body!r})\n"
        "    print('FLM_RESULT',r.status_code,r.text[:300])\n"
        "asyncio.run(m())\n"
    )
    out = ssh("docker exec -i opsroom-admin-api python3 -", script.encode())
    for line in out.splitlines():
        if line.startswith("FLM_RESULT"):
            return {"raw": line[11:]}
    return {"raw": out[-200:]}


def flm_effective() -> dict:
    lines = [
        "import asyncio, json",
        "import freellmapi_admin as fa",
        "async def m():",
        "    r = await fa._api_call('GET', '/api/fallback')",
        "    rows = sorted(r.json(), key=lambda x: x['effectivePriority'])[:3]",
        "    out = [{'id': x['modelDbId'], 'p': x['platform'] + '/' + x['modelId'], 'prio': x['priority'], 'eff': x['effectivePriority'], 'pen': x.get('penalty')} for x in rows]",
        "    print('FLM_EFF', json.dumps(out))",
        "asyncio.run(m())",
    ]
    out = ssh("docker exec -i opsroom-admin-api python3 -", (chr(10).join(lines) + chr(10)).encode())
    for line in out.splitlines():
        if line.startswith("FLM_EFF"):
            rows = json.loads(line[8:])
            return {"primary": rows[0]["p"] if rows else "", "top": rows}
    return {"primary": "", "top": []}


def b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def ask(client, question: str, token: str, grant: str, device_pub: str) -> dict:
    before = flm_max()
    headers = {"X-Opsroom-Grant": grant, "X-Device-Public-Key": device_pub}
    s, b, dt = req(PUBLIC + "/api/fo/chat", "POST", {"text": question, "history": []}, token=token, headers=headers)
    try:
        j = json.loads(b)
    except Exception:  # noqa: BLE001
        j = {}
    rows = flm_rows(before)
    served = rows["reqs"][-1] if rows["reqs"] else {}
    atts = rows["atts"]
    client.reports.append({"status": s, "ms": round(dt * 1000), "reply": (j.get("reply") or j.get("error") or b)[:90],
                           "served": {k: served.get(k) for k in ("platform", "model_id", "status", "latency_ms")},
                           "attempts": atts})
    return {"status": s, "seconds": round(dt, 2), "reply": (j.get("reply") or j.get("error") or "")[:110],
            "platform": served.get("platform"), "model_id": served.get("model_id") or served.get("served_model"),
            "upstream_ms": served.get("latency_ms"), "upstream_status": served.get("status"),
            "attempts": [f"{a.get('ordinal')}:{a.get('platform')}/{a.get('model_id')}:{a.get('outcome')}" for a in atts]}


class Client:
    reports: list = []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--note", default="QA R4 FO ROUTING - REVOKE AFTER")
    args = ap.parse_args()

    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    c = Client()
    c.reports = []
    key = mint_key(args.note)
    print("QA key last4", key[-4:])
    result: dict = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "key_last4": key[-4:], "chats": [], "forced": []}
    try:
        priv = ec.generate_private_key(ec.SECP256R1())
        der = priv.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        pub = b64u(der)
        s, b, dt = req(ADMIN + "/api/licence/activate", "POST", {"key": key, "device_public_key": pub, "app_version": "0.96.0"})
        token = json.loads(b).get("token", "") if s == 200 else ""
        print("activate", s, "token", bool(token))
        ts = str(int(time.time()))
        nonce = b64u(secrets.token_bytes(24))
        msg = ("OR-Grant\n" + key + "\n" + pub + "\n" + ts + "\n" + nonce).encode()
        sig = b64u(priv.sign(msg, ec.ECDSA(hashes.SHA256())))
        s, b, dt = req(ADMIN + "/api/licence/grant", "POST", {"key": key, "device_public_key": pub, "timestamp": ts, "nonce": nonce, "signature": sig})
        grant = json.loads(b).get("grant", "") if s == 200 else ""
        print("grant", s, "ttl", json.loads(b).get("ttl") if s == 200 else b[:120], "token", bool(grant))
        result["grant"] = {"status": s, "ttl": json.loads(b).get("ttl") if s == 200 else None}
        if not (token and grant):
            raise SystemExit("cannot continue without token and grant")

        s, b, dt = req(PUBLIC + "/api/fo/health")
        h = json.loads(b)
        print("health model", h.get("model"), "timeout", h.get("timeout_seconds"), "ready", h.get("upstream_ready"))
        result["health"] = {"model": h.get("model"), "timeout": h.get("timeout_seconds")}

        print("== 10 real questions with valid grant ==")
        ok = 0
        for i, q in enumerate(QUESTIONS, 1):
            r = ask(c, q, token, grant, pub)
            ok += 1 if r["status"] == 200 else 0
            r_public = {"i": i, "question": q, **{k: r[k] for k in ("status", "seconds", "platform", "model_id", "upstream_ms", "upstream_status", "attempts")}}
            result["chats"].append(r_public)
            print(f"{i:2d} {r['status']} {r['seconds']:.2f}s {r['platform']}/{r['model_id']} upstream={r['upstream_ms']}ms att={r['attempts']} | {r['reply'][:60]}")
            time.sleep(4.0)
        result["ok"] = ok
        result["total"] = len(QUESTIONS)

        print("== forced failure: disable cerebras platform ==")
        print("off:", flm_admin("PATCH", "/api/keys/platform/cerebras", {"enabled": False}))
        time.sleep(1.0)
        for i in range(2):
            q = "Forced fallback test: what is the first thing to check after an engine fire warning?"
            r = ask(c, q, token, grant, pub)
            result["forced"].append({"phase": "cerebras_off", "i": i + 1, **{k: r[k] for k in ("status", "seconds", "platform", "model_id", "upstream_ms", "upstream_status", "attempts")}})
            print(f"off {i + 1} {r['status']} {r['seconds']:.2f}s {r['platform']}/{r['model_id']} att={r['attempts']} | {r['reply'][:60]}")
            time.sleep(1.5)
        print("on:", flm_admin("PATCH", "/api/keys/platform/cerebras", {"enabled": True}))
        # Wait for FreeLLMAPI's rate-limit penalty on the Cerebras model to decay so
        # the primary model is first again, then confirm it answers.
        waited = 0
        while waited <= 100:
            eff = flm_effective()
            if eff.get("primary") == "cerebras/gpt-oss-120b":
                break
            time.sleep(5)
            waited += 5
        print("waited", waited, "s for primary; top:", eff)
        time.sleep(1.0)
        q = "Back online: give me one short line for a smooth climb out."
        r = ask(c, q, token, grant, pub)
        result["forced"].append({"phase": "cerebras_on", "i": 1, **{k: r[k] for k in ("status", "seconds", "platform", "model_id", "upstream_ms", "upstream_status", "attempts")}})
        print(f"on 1 {r['status']} {r['seconds']:.2f}s {r['platform']}/{r['model_id']} att={r['attempts']} | {r['reply'][:60]}")
        result["reports"] = c.reports
    finally:
        if not args.keep:
            cleanup(key)
    (HERE / "routing_result.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    lat = sorted(x["upstream_ms"] for x in result["chats"] if x.get("upstream_ms"))
    main_models = {}
    for x in result["chats"]:
        m = f"{x.get('platform')}/{x.get('model_id')}"
        main_models[m] = main_models.get(m, 0) + (1 if x["status"] == 200 else 0)
    print(f"FO_ROUTING ok={result.get('ok')}/{result.get('total')} models={main_models} upstream_ms_min={lat[0] if lat else None} upstream_ms_max={lat[-1] if lat else None}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
