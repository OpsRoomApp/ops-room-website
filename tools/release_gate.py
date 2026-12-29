#!/usr/bin/env python3
"""OPS ROOM DRM release gate (server side) for the grant-required switch.

Run from the repo root (or pass paths by working dir; the script only needs
tools/licence_admin.py next to it and ssh access to OCI for DB/cleanup):

    python opsroom-website/tools/release_gate.py                 # optional mode + mint/cleanup
    python opsroom-website/tools/release_gate.py --mint --show-testers
    python opsroom-website/tools/release_gate.py --expect-required   # AFTER owner sets required
    python opsroom-website/tools/release_gate.py --admin-config      # skip DB/admin checks

What it does
  A. Pre-flight: update manifest, FO health, licence ping, public key kid, current
     LICENCE_GRANT_MODE (read from the OCI .env, report only), DB counts, tester
     keys snapshot (read only), admin session.
  B. With fresh QA keys (minted on OCI when --mint is given, note
     'QA R3 GATE - REVOKE AFTER'; or --key / --key2):
       - old flow: activate, verify
       - grant issue (ORP1, ttl, no raw key, no-store) and Pro calls with the grant
         (voice, cloud sync, Pro roadmap, FO chat, packs if a Pro pack exists)
       - attestation challenge/attest, replay and counter rollback
       - misuse attacks that MUST fail: tampered grant, no device header, another
         device's header, another licence's key, deactivated seat, revoked key,
         key shared across devices (7th device refused), expired grant (unit-covered)
       - tamper telemetry accepted and visible to admin (flagged + masked)
  C. Required-mode gate (--expect-required, after LICENCE_GRANT_MODE=required):
       - every Pro call without a grant header returns 403 grant_required
       - the same calls with a fresh grant succeed
       - legacy /activate and /verify still 200, free/public routes still 200
  Cleanup (always): revoke minted keys and delete their rows from licences,
  activations, licence_alerts, licence_telemetry, licence_challenges; confirm the
  tester keys are unchanged.

Exit code 0 only when every selected check passes.
Never prints a full QA key, a grant token, the admin cookie or any secret.
The script NEVER changes LICENCE_GRANT_MODE and never touches tester or paid keys.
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

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
SSH = ["ssh", "-i", os.path.expanduser("~/.ssh/oracle_oci"), "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=15", "oci"]
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) opsroom-release-gate/1.0"
DB = "/opt/opsroom-licences/licences.sqlite3"
ENV_PATH = "/opt/opsroom-website/.env"
PUB = "https://opsroom.live"
ADMIN = "https://admin.opsroom.live"
NOTE = "QA R3 GATE - REVOKE AFTER"
PRO_FLAGS = (
    "pro.voice.cloud,pro.voice.profile,pro.first_officer,pro.cabin_simulation,"
    "pro.gsx_automation,pro.cloud_logbook,pro.career,pro.streamer_kit,"
    "pro.blackbox_export_long,pro.theme_packs,pro.seats_2,pro.early_access,"
    "pro.fleet,pro.taxi_guidance,pro.diversion"
)
TESTERS = ("T7HE", "YEFX", "2VJZ", "P30N", "21NR")
EXPIRED_SKIP = (
    "A grant TTL is 60..300 s and cannot be shortened from outside. Expiry is covered "
    "by admin-api/tests/test_drm_round2.py (verify_grant expired -> grant_expired, "
    "guard -> 403 grant_expired). Re-run with --expired-token <ORP1...> to test a saved "
    "expired token live."
)

CHECKS: list[dict] = []
MODE = "unknown"


# --------------------------------------------------------------------------- tiny checks
def check(section: str, name: str, ok: bool, **detail) -> bool:
    CHECKS.append({"section": section, "name": name, "ok": bool(ok), "skipped": False, **detail})
    print(("PASS " if ok else "FAIL ") + f"[{section}] {name}" + ((" " + json.dumps(detail, default=str))[:200] if detail else ""))
    return bool(ok)


def skip(section: str, name: str, reason: str) -> None:
    CHECKS.append({"section": section, "name": name, "ok": True, "skipped": True, "reason": reason})
    print(f"SKIP [{section}] {name}: {reason}")


# --------------------------------------------------------------------------- stdlib + ssh helpers
def b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64u_dec(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def ssh(cmd: str, stdin_bytes: bytes | None = None) -> str:
    proc = subprocess.run(SSH + [cmd], input=stdin_bytes, capture_output=True, timeout=120)
    out = proc.stdout.decode("utf-8", "replace")
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr.decode("utf-8", "replace")[-300:])
    return out


def admin_cli(*args: str) -> str:
    script = (HERE / "licence_admin.py").read_bytes()
    quoted = " ".join("'" + a.replace("'", "'\\''") + "'" for a in args)
    return ssh(f"docker exec -i opsroom-admin-api python3 - --db {DB} {quoted}", script)


def db_py(code: str) -> dict:
    proc = subprocess.run(SSH + ["docker exec -i opsroom-admin-api python3 -"], input=code.encode(), capture_output=True, timeout=120)
    lines = proc.stdout.decode("utf-8", "replace").strip().splitlines()
    if not lines:
        return {"error": proc.stderr.decode("utf-8", "replace")[-300:]}
    try:
        return json.loads(lines[-1])
    except Exception:  # noqa: BLE001
        return {"error": lines[-1][:300]}


def read_grant_modes() -> tuple[str, str]:
    """Return (value in the host .env, value seen by the running admin-api container).

    fo_relay reads the mounted .env at call time; licence_guard reads the container
    environment (docker-compose.yml must pass LICENCE_GRANT_MODE through). The gate
    therefore checks both and reports them.
    """
    out = ssh(f"grep -E '^LICENCE_GRANT_MODE=' {ENV_PATH} 2>/dev/null | tail -n 1")
    m = re.search(r"LICENCE_GRANT_MODE\s*=\s*([A-Za-z]+)", out or "")
    file_mode = (m.group(1).lower() if m else "optional")
    file_mode = file_mode if file_mode in ("optional", "required", "off") else "optional"
    env_mode = ssh("docker exec opsroom-admin-api printenv LICENCE_GRANT_MODE 2>/dev/null").strip().lower() or "optional"
    env_mode = env_mode if env_mode in ("optional", "required", "off") else "optional"
    return file_mode, env_mode


def snapshot(show_testers: bool) -> dict:
    code = (
        "import sqlite3, json\n"
        "c = sqlite3.connect('/opt/opsroom-licences/licences.sqlite3')\n"
        "out = {'counts': {}, 'testers': {}}\n"
        "for t in ('licences','activations','licence_alerts','licence_telemetry','licence_challenges'):\n"
        "    try: out['counts'][t] = c.execute('SELECT COUNT(*) FROM ' + t).fetchone()[0]\n"
        "    except Exception as e: out['counts'][t] = str(e)\n"
        f"for suf in {json.dumps(list(TESTERS))}:\n"
        "    r = c.execute('SELECT licence_key, status, seats FROM licences WHERE licence_key LIKE ?', ('%-' + suf,)).fetchone()\n"
        "    if r:\n"
        "        n = c.execute('SELECT COUNT(*) FROM activations WHERE licence_key=? AND revoked_at IS NULL', (r[0],)).fetchone()[0]\n"
        "        out['testers'][suf] = {'status': r[1], 'seats': r[2], 'active_seats': n}\n"
        "print(json.dumps(out))\n"
    )
    snap = db_py(code)
    if show_testers:
        print("tester keys:", json.dumps(snap.get("testers", {})))
    else:
        t = snap.get("testers", {})
        print("tester keys present:", len(t), "all active with 6 seats:", all(v.get("status") == "active" and v.get("seats") == 6 for v in t.values()))
    return snap


def mint(seats: int) -> str:
    out = admin_cli("issue", "--plan", "pro", "--flags", PRO_FLAGS, "--seats", str(seats), "--days", "1", "--note", NOTE)
    m = re.search(r"licence_key:\s+(OR-[0-9A-Z-]+)", out)
    if not m:
        raise SystemExit("mint failed: " + out[-300:])
    return m.group(1)


def cleanup_keys(keys: list[str], cookie: str) -> dict:
    """Revoke and delete QA rows for the given keys only."""
    for k in keys:
        if cookie:
            try:
                rows = admin_get("/api/licenses", cookie)[1].get("licenses", [])
                row = next((r for r in rows if str(r.get("key_masked", "")).endswith(k[-4:])), None)
                if row and row.get("ref"):
                    admin_post("/api/licenses/revoke", cookie, {"ref": row["ref"], "reason": "qa-r3-gate"})
            except Exception:  # noqa: BLE001
                pass
    code = (
        "import sqlite3, json\n"
        f"keys = {json.dumps(keys)}\n"
        "c = sqlite3.connect('/opt/opsroom-licences/licences.sqlite3')\n"
        "removed = {}\n"
        "for k in keys:\n"
        "    for t in ('activations','licence_alerts','licence_telemetry','licence_challenges','licences'):\n"
        "        try:\n"
        "            n = c.execute('DELETE FROM ' + t + ' WHERE licence_key=?', (k,)).rowcount\n"
        "            removed[t] = removed.get(t, 0) + n\n"
        "        except Exception as e:\n"
        "            removed[t + '_err'] = str(e)[:80]\n"
        "c.commit()\n"
        "left = c.execute('SELECT COUNT(*) FROM licences WHERE note LIKE ?', ('QA R3 GATE%',)).fetchone()[0]\n"
        "print(json.dumps({'removed': removed, 'qa_left': left}))\n"
    )
    return db_py(code)


def admin_cookie() -> str:
    for cand in (
        Path(os.environ.get("TEMP", "")) / "opsqa" / "admin_jwt.txt",
        Path("C:/Users/badgu/AppData/Local/Temp/opsqa/admin_jwt.txt"),
    ):
        if cand.is_file():
            return "opsroom_admin_session=" + cand.read_text(encoding="utf-8").strip()
    return ""


def req(method: str, url: str, data=None, headers: dict | None = None, timeout: int = 30, raw_body: bytes | None = None):
    body = raw_body if raw_body is not None else (json.dumps(data).encode() if data is not None else None)
    r = urllib.request.Request(url, data=body, method=method, headers={"User-Agent": UA, **(headers or {})})
    if body is not None:
        r.add_header("Content-Type", "application/json")
    t = time.time()
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace"), dict(resp.headers), time.time() - t
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace"), dict(e.headers), time.time() - t
    except Exception as e:  # noqa: BLE001
        return -1, f"{type(e).__name__}: {e}", {}, time.time() - t


def admin_get(path: str, cookie: str):
    s, b, _h, _dt = req("GET", ADMIN + path, headers={"Cookie": cookie})
    try:
        return s, json.loads(b)
    except Exception:  # noqa: BLE001
        return s, {"raw": b[:200]}


def admin_post(path: str, cookie: str, data: dict):
    s, b, _h, _dt = req("POST", ADMIN + path, data=data, headers={"Cookie": cookie})
    try:
        return s, json.loads(b)
    except Exception:  # noqa: BLE001
        return s, {"raw": b[:200]}


def err_of(body: str) -> str:
    try:
        j = json.loads(body)
        return str(j.get("error") or j.get("detail") or "")[:60]
    except Exception:  # noqa: BLE001
        return body[:60].replace("\n", " ")


# --------------------------------------------------------------------------- device crypto
def make_dev() -> dict:
    priv = ec.generate_private_key(ec.SECP256R1())
    der = priv.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return {"priv": priv, "pub": b64u(der)}


def sign(priv, message: bytes) -> str:
    return b64u(priv.sign(message, ec.ECDSA(hashes.SHA256())))


def activate(key: str, dev: dict):
    return req("POST", ADMIN + "/api/licence/activate", {"key": key, "device_public_key": dev["pub"], "app_version": "QA-gate"})


def verify(key: str, dev: dict, nonce: str):
    return req("POST", ADMIN + "/api/licence/verify", {"key": key, "device_public_key": dev["pub"], "nonce": nonce, "signature": sign(dev["priv"], b64u_dec(nonce))})


def deactivate(key: str, dev: dict):
    return req("POST", ADMIN + "/api/licence/deactivate", {"key": key, "device_public_key": dev["pub"]})


def get_grant(key: str, dev: dict):
    ts = str(int(time.time()))
    nonce = b64u(os.urandom(24))
    msg = ("OR-Grant\n" + key.upper() + "\n" + dev["pub"] + "\n" + ts + "\n" + nonce).encode("ascii")
    body = {"key": key, "device_public_key": dev["pub"], "timestamp": ts, "nonce": nonce, "signature": sign(dev["priv"], msg)}
    return req("POST", ADMIN + "/api/licence/grant", body)


def proof_headers(key: str, dev: dict) -> dict:
    ts = str(int(time.time()))
    nonce = b64u(os.urandom(24))
    msg = ("OR-Pro\n" + key.upper() + "\n" + dev["pub"] + "\n" + ts + "\n" + nonce).encode("ascii")
    return {
        "X-Licence-Key": key,
        "X-Device-Public-Key": dev["pub"],
        "X-Licence-Timestamp": ts,
        "X-Licence-Nonce": nonce,
        "X-Licence-Signature": sign(dev["priv"], msg),
    }


def pro_headers(key: str, dev: dict, grant: str | None = None) -> dict:
    h = proof_headers(key, dev)
    if grant:
        h["X-Opsroom-Grant"] = grant
    return h


def pro_call(route: str, key: str, dev: dict, grant: str | None, token: str = ""):
    """One Pro API call. route: voice | sync | roadmap | fo"""
    h = pro_headers(key, dev, grant)
    if route == "voice":
        return req("GET", ADMIN + "/api/voice/voices", headers=h)
    if route == "sync":
        return req("GET", ADMIN + "/api/sync/status", headers=h)
    if route == "roadmap":
        return req("GET", ADMIN + "/api/pro/roadmap/me", headers=h)
    if route == "fo":
        h["Authorization"] = "Bearer " + token
        return req("POST", PUB + "/api/fo/chat", {"text": "Release gate check. Reply with the single word: ready.", "history": []}, headers=h, timeout=20)
    raise ValueError(route)


def pro_pack_id() -> str:
    s, b, _h, _dt = req("GET", PUB + "/api/packs/manifest")
    if s != 200:
        return ""
    try:
        packs = json.loads(b).get("packs") or []
    except Exception:  # noqa: BLE001
        return ""
    for p in packs:
        if isinstance(p, dict) and str(p.get("tier", "")).lower() == "pro" and p.get("id"):
            return str(p["id"])
    return ""


def packs_download(key: str, dev: dict, grant: str | None, pack_id: str):
    return req("POST", ADMIN + "/api/packs/download", {"id": pack_id}, headers=pro_headers(key, dev, grant))


def challenge(key: str, dev: dict):
    return req("POST", ADMIN + "/api/licence/attest/challenge", {"key": key, "device_public_key": dev["pub"]})


def attest(key: str, dev: dict, jti: str, counter: int, bad_sig: bool = False):
    msg = ("OR-Attest\n" + jti + "\n" + key.upper() + "\n" + dev["pub"] + "\n" + str(counter)).encode("ascii")
    sig = b64u(b"\x30" + os.urandom(60)) if bad_sig else sign(dev["priv"], msg)
    return req("POST", ADMIN + "/api/licence/attest", {"key": key, "device_public_key": dev["pub"], "jti": jti, "counter": counter, "signature": sig})


def telemetry(key: str, dev: dict, events: list, app_version: str = "gate-0.0"):
    nonce = b64u(os.urandom(32))
    body = {"key": key, "device_public_key": dev["pub"], "nonce": nonce, "signature": sign(dev["priv"], b64u_dec(nonce)), "app_version": app_version, "events": events}
    return req("POST", ADMIN + "/api/licence/telemetry", body)


# --------------------------------------------------------------------------- checks
def preflight(args, cookie: str):
    global MODE
    file_mode, env_mode = read_grant_modes()
    MODE = env_mode
    print(f"grant mode: {ENV_PATH}={file_mode}, admin-api container env={env_mode}")
    check("A", "grant_mode_readable", file_mode in ("optional", "required", "off") and env_mode in ("optional", "required", "off"), env_file=file_mode, container_env=env_mode)
    check("A", "grant_mode_file_matches_container", file_mode == env_mode, env_file=file_mode, container_env=env_mode,
          hint="admin-api needs LICENCE_GRANT_MODE in docker-compose.yml and a container recreate; otherwise only fo_relay sees the file")
    if args.expect_required:
        check("A", "grant_mode_is_required", file_mode == "required" and env_mode == "required", env_file=file_mode, container_env=env_mode,
              hint="owner must set LICENCE_GRANT_MODE=required on OCI, pass it in docker-compose.yml and recreate admin-api first")
    s, b, _h, _dt = req("GET", PUB + "/api/update.json")
    try:
        ver = json.loads(b).get("version", "")
    except Exception:  # noqa: BLE001
        ver = ""
    check("A", "update_manifest", s == 200 and bool(ver), status=s, version=ver)
    s, b, _h, _dt = req("GET", PUB + "/api/fo/health")
    try:
        hj = json.loads(b)
    except Exception:  # noqa: BLE001
        hj = {}
    check("A", "fo_health", s == 200 and hj.get("ok") is True and bool(hj.get("model")), status=s, model=hj.get("model"), timeout=hj.get("timeout_seconds"))
    s, b, _h, _dt = req("GET", ADMIN + "/api/licence/ping")
    check("A", "licence_ping", s == 200 and '"ok":true' in b.replace(" ", ""), status=s)
    s, b, _h, _dt = req("GET", ADMIN + "/api/licence/public-keys")
    try:
        pj = json.loads(b)
        kid = pj.get("kid") or (pj.get("active") or {}).get("kid", "")
    except Exception:  # noqa: BLE001
        kid = ""
    check("A", "public_keys", s == 200 and bool(kid), status=s, kid=kid)
    if cookie:
        s, j = admin_get("/api/licenses", cookie)
        check("A", "admin_session", s == 200 and isinstance(j.get("licenses"), list), status=s, rows=len(j.get("licenses") or []))
    else:
        skip("A", "admin_session", "admin cookie not found (set %TEMP%/opsqa/admin_jwt.txt); admin checks skipped")
    check("A", "free_home", req("GET", PUB + "/")[0] == 200)
    s, b, _h, _dt = req("GET", PUB + "/api/packs/manifest")
    check("A", "public_packs_manifest", s == 200 and '"ok":true' in b.replace(" ", ""), status=s)


def run_checks(args, cookie: str, keys: dict) -> None:
    K, K2 = keys["K"], keys["K2"]
    required = args.expect_required or MODE == "required"
    D1, D2, D4, D5, D6, D7, D8 = (make_dev() for _ in range(7))
    D3 = make_dev()  # device for K2
    token = ""

    # ---------------- B: old flow
    s, b, _h, _dt = activate(K, D1)
    j = json.loads(b) if s == 200 else {}
    token, nonce = j.get("token", ""), j.get("next_nonce", "")
    check("B", "activate", s == 200 and token.startswith("ORL1.") and bool(nonce), status=s, seat=j.get("seat"), ms=round(_dt * 1000))
    s, b, _h, _dt = verify(K, D1, nonce)
    check("B", "verify", s == 200 and json.loads(b).get("token", "").startswith("ORL1.") if s == 200 else False, status=s, err=err_of(b), ms=round(_dt * 1000))

    # ---------------- B: grants
    s, b, hdr, dt = get_grant(K, D1)
    jg = json.loads(b) if s == 200 else {}
    grant1 = jg.get("grant", "")
    payload = {}
    if grant1.startswith("ORP1."):
        try:
            payload = json.loads(b64u_dec(grant1.split(".")[1]))
        except Exception:  # noqa: BLE001
            payload = {}
    cc = next((v for k, v in hdr.items() if k.lower() == "cache-control"), "")
    check("B", "grant_issue", s == 200 and grant1.startswith("ORP1.") and jg.get("ttl") == 300, status=s, ttl=jg.get("ttl"), seat=jg.get("seat"), ms=round(dt * 1000))
    check("B", "grant_no_store", "no-store" in cc, cache_control=cc)
    check("B", "grant_no_raw_key_and_bound", (K not in json.dumps(payload)) and bool(payload.get("kref")) and bool(payload.get("dph")) and payload.get("typ") == "grant",
          fields=sorted(payload.keys()))
    s, b, _h, dt = pro_call("voice", K, D1, grant1, token)
    check("B", "pro_voice_with_grant", s == 200, status=s, err=err_of(b), ms=round(dt * 1000))
    s, b, _h, _dt = pro_call("sync", K, D1, grant1, token)
    check("B", "pro_sync_with_grant", s == 200, status=s, err=err_of(b))
    s, b, _h, _dt = pro_call("roadmap", K, D1, grant1, token)
    check("B", "pro_roadmap_with_grant", s == 200, status=s, err=err_of(b))
    s, b, _h, dt = pro_call("fo", K, D1, grant1, token)
    check("B", "pro_fo_chat_with_grant", s == 200, status=s, err=err_of(b), ms=round(dt * 1000))
    pack_id = pro_pack_id()
    if pack_id:
        s, b, _h, _dt = packs_download(K, D1, grant1, pack_id)
        check("B", "pro_packs_download_with_grant", s == 200, status=s, err=err_of(b))
    else:
        skip("B", "pro_packs_download_with_grant", "no Pro pack in /api/packs/manifest (count 0); Pro pack route is covered by unit tests")

    # ---------------- B: attestation
    s, b, _h, _dt = challenge(K, D1)
    jc = json.loads(b) if s == 200 else {}
    jti1 = jc.get("jti", "")
    check("B", "attest_challenge", s == 200 and bool(jc.get("challenge")) and str(jc.get("server_sig", "")).startswith("ORC1."), status=s, kid=jc.get("kid"))
    s, b, _h, _dt = attest(K, D1, jti1, 1)
    ja = json.loads(b) if s == 200 else {}
    check("B", "attest_counter_1", s == 200 and ja.get("counter") == 1 and str(ja.get("attestation", "")).startswith("ORC1."), status=s, err=err_of(b))
    s, b, _h, _dt = attest(K, D1, jti1, 1)
    check("B", "attest_jti_replay_refused", s == 409 and err_of(b) == "bad_challenge", status=s, err=err_of(b))
    jti2 = json.loads(challenge(K, D1)[1]).get("jti", "")
    s, b, _h, _dt = attest(K, D1, jti2, 1)
    check("B", "attest_counter_rollback_refused", s == 409 and err_of(b) == "counter_rollback", status=s, err=err_of(b))
    jti3 = json.loads(challenge(K, D1)[1]).get("jti", "")
    s, b, _h, _dt = attest(K, D1, jti3, 2)
    check("B", "attest_counter_2", s == 200 and (json.loads(b) if s == 200 else {}).get("counter") == 2, status=s, err=err_of(b))
    jti4 = json.loads(challenge(K, D1)[1]).get("jti", "")
    s, b, _h, _dt = attest(K, D1, jti4, 3, bad_sig=True)
    check("B", "attest_bad_signature_refused", s == 401 and err_of(b) == "bad_signature", status=s, err=err_of(b))

    # ---------------- B: grant misuse (must be refused)
    parts = grant1.split(".")
    tampered = json.loads(b64u_dec(parts[1]))
    tampered["seat"] = 99
    bad_grant = "ORP1." + b64u(json.dumps(tampered, separators=(",", ":")).encode()) + "." + parts[2]
    s, b, _h, _dt = pro_call("voice", K, D1, bad_grant)
    check("B", "tampered_grant_refused", s == 403 and err_of(b) == "bad_grant", status=s, err=err_of(b))
    s, b, _h, _dt = req("GET", ADMIN + "/api/voice/voices", headers={"X-Licence-Key": K, "X-Opsroom-Grant": grant1})
    check("B", "grant_without_device_header_refused", s == 403 and err_of(b) == "bad_grant", status=s, err=err_of(b))
    s, b, _h, _dt = activate(K, D2)
    check("B", "activate_second_seat", s == 200, status=s, err=err_of(b))
    s, b, _h, _dt = pro_call("voice", K, D2, grant1)
    check("B", "grant_other_device_refused", s == 403 and err_of(b) == "bad_grant", status=s, err=err_of(b))

    # another licence key with K's grant
    s, b, _h, _dt = activate(K2, D3)
    check("B", "activate_K2", s == 200, status=s, err=err_of(b))
    s, b, _h, _dt = pro_call("voice", K2, D3, grant1)
    check("B", "grant_from_other_licence_refused", s == 403 and err_of(b) == "bad_grant", status=s, err=err_of(b))
    grant2 = json.loads(get_grant(K2, D3)[1]).get("grant", "")
    s, b, _h, _dt = deactivate(K2, D3)
    check("B", "deactivate_K2_seat", s == 200, status=s)
    s, b, _h, _dt = pro_call("voice", K2, D3, grant2)
    check("B", "grant_after_deactivate_refused", s == 403 and err_of(b) == "not_activated", status=s, err=err_of(b))
    s, b, _h, _dt = get_grant(K2, D3)
    check("B", "new_grant_after_deactivate_refused", s == 403 and err_of(b) == "not_activated", status=s, err=err_of(b))
    # revoked key stops an existing grant
    activate(K2, D3)
    grant2b = json.loads(get_grant(K2, D3)[1]).get("grant", "")
    ref2 = ""
    if cookie:
        rows = admin_get("/api/licenses", cookie)[1].get("licenses", [])
        ref2 = next((r.get("ref") for r in rows if str(r.get("key_masked", "")).endswith(K2[-4:])), "")
    if ref2:
        s, b = admin_post("/api/licenses/revoke", cookie, {"ref": ref2, "reason": "qa-r3-gate"})
        check("B", "admin_revoke_K2_with_reason", s == 200 and (b.get("license") or b.get("licence") or {}).get("revoke_reason") == "qa-r3-gate", status=s)
    else:
        skip("B", "admin_revoke_K2_with_reason", "no admin session/ref; revoked via cleanup CLI (still checks the route below after CLI revoke)")
        admin_cli("revoke", K2)
    s, b, _h, _dt = pro_call("voice", K2, D3, grant2b)
    check("B", "grant_stops_after_revoke", s == 403 and err_of(b) == "revoked", status=s, err=err_of(b))
    s, b, _h, _dt = get_grant(K2, D3)
    check("B", "new_grant_after_revoke_refused", s == 403 and err_of(b) == "revoked", status=s, err=err_of(b))

    # expired grant (cannot wait 300 s)
    if args.expired_token:
        s, b, _h, _dt = pro_call("voice", K, D1, args.expired_token)
        check("B", "expired_grant_refused", s == 403 and err_of(b) == "grant_expired", status=s, err=err_of(b))
    else:
        skip("B", "expired_grant_refused", EXPIRED_SKIP)

    # key shared across devices: 6 seats filled, 7th device refused
    seq = []
    for d in (D4, D5, D6, D7):
        seq.append(activate(K, d)[0])
    s, b, _h, _dt = activate(K, D8)
    check("B", "key_shared_7th_device_refused", all(x == 200 for x in seq) and s == 409 and err_of(b) == "seats_exhausted",
          seats_filled=seq, seventh_status=s, seventh_err=err_of(b))

    # telemetry tamper + admin visibility
    s, b, _h, _dt = telemetry(K, D1, [{"type": "tamper", "code": "gate.selftest"}, {"type": "crash", "code": "gate.selftest"}])
    check("B", "telemetry_tamper_accepted", s == 200 and (json.loads(b) if s == 200 else {}).get("accepted") == 2, status=s, err=err_of(b))
    if cookie:
        rows = admin_get("/api/licenses", cookie)[1].get("licenses", [])
        row = next((r for r in rows if str(r.get("key_masked", "")).endswith(K[-4:])), {})
        check("B", "admin_flags_tamper", bool(row.get("flagged")) and (row.get("alerts_breakdown") or {}).get("tamper", 0) >= 1,
              flagged=row.get("flagged"), alerts_breakdown=row.get("alerts_breakdown"))
        ts, tj = admin_get("/api/licenses/telemetry?limit=50", cookie)
        rows_k = [r for r in tj.get("rows", []) if str(r.get("key_masked", "")).endswith(K[-4:])]
        full = (K in json.dumps(tj)) or (K2 in json.dumps(tj))
        check("B", "admin_telemetry_masked_rows", ts == 200 and len(rows_k) >= 1 and not full, rows=len(rows_k), full_key_in_json=full)
    else:
        skip("B", "admin_flags_tamper", "no admin cookie")
        skip("B", "admin_telemetry_masked_rows", "no admin cookie")

    # ---------------- C: required mode
    if not required:
        skip("C", "required_mode_gate", f"LICENCE_GRANT_MODE={MODE}; run again with --expect-required after the owner sets required")
        return
    for route in ("voice", "sync", "roadmap", "fo"):
        s, b, _h, _dt = pro_call(route, K, D1, None, token)
        check("C", f"no_grant_{route}_refused", s == 403 and err_of(b) == "grant_required", status=s, err=err_of(b))
    if pack_id:
        s, b, _h, _dt = packs_download(K, D1, None, pack_id)
        check("C", "no_grant_packs_refused", s == 403 and err_of(b) == "grant_required", status=s, err=err_of(b))
    else:
        skip("C", "no_grant_packs_refused", "no Pro pack in manifest")
    grant_fresh = json.loads(get_grant(K, D1)[1]).get("grant", "")
    for route in ("voice", "sync", "roadmap", "fo"):
        s, b, _h, _dt = pro_call(route, K, D1, grant_fresh, token)
        check("C", f"with_grant_{route}_ok", s == 200, status=s, err=err_of(b))
    if pack_id:
        s, b, _h, _dt = packs_download(K, D1, grant_fresh, pack_id)
        check("C", "with_grant_packs_ok", s == 200, status=s, err=err_of(b))
    s, b, _h, _dt = activate(K, D1)
    nonce2 = (json.loads(b) if s == 200 else {}).get("next_nonce", "")
    s2, b2, _h, _dt = verify(K, D1, nonce2) if nonce2 else (-1, "", {}, 0)
    check("C", "legacy_activate_verify_still_ok", s == 200 and s2 == 200, activate=s, verify=s2)
    s, b, _h, _dt = telemetry(K, D1, [{"type": "crash", "code": "gate.required"}])
    check("C", "telemetry_without_grant_ok", s == 200, status=s, err=err_of(b))


def main() -> int:
    global PUB, ADMIN, ENV_PATH
    ap = argparse.ArgumentParser(description="OPS ROOM DRM release gate (server side)")
    ap.add_argument("--base", default=PUB)
    ap.add_argument("--admin", default=ADMIN)
    ap.add_argument("--key", default="", help="reuse an existing QA key (not revoked/removed by the script unless --cleanup-given)")
    ap.add_argument("--key2", default="", help="existing second QA key (optional)")
    ap.add_argument("--mint", action="store_true", help="mint fresh QA keys on OCI (default when no --key is given)")
    ap.add_argument("--expect-required", action="store_true", help="run the gate with LICENCE_GRANT_MODE=required (owner has set it)")
    ap.add_argument("--show-testers", action="store_true", help="print tester key last-4 status (default: counts only)")
    ap.add_argument("--expired-token", default="", help="saved expired ORP1 token to test 403 grant_expired live")
    ap.add_argument("--no-cleanup", action="store_true", help="keep minted QA keys for inspection (never left by default)")
    args = ap.parse_args()
    PUB, ADMIN = args.base.rstrip("/"), args.admin.rstrip("/")
    cookie = admin_cookie()

    before = snapshot(args.show_testers)
    preflight(args, cookie)

    minted: list[str] = []
    keys = {"K": args.key, "K2": args.key2}
    try:
        if not keys["K"]:
            keys["K"] = mint(6)
            minted.append(keys["K"])
        if not keys["K2"]:
            keys["K2"] = mint(1)
            minted.append(keys["K2"])
        print(f"QA keys: K=****-{keys['K'][-4:]} K2=****-{keys['K2'][-4:]} minted={len(minted)}")
        run_checks(args, cookie, keys)
    except Exception as exc:  # noqa: BLE001
        check("X", "script_completed", False, error=f"{type(exc).__name__}: {exc}")
    finally:
        if not args.no_cleanup and minted:
            removed = cleanup_keys(minted, cookie)
            print("cleanup:", json.dumps(removed))
            after = snapshot(args.show_testers)
            check("D", "cleanup_qa_rows_removed", removed.get("qa_left") == 0 and removed.get("removed", {}).get("licences", 0) == len(minted), removed=removed)
            check("D", "tester_keys_unchanged", before.get("testers") == after.get("testers"), before_items=len(before.get("testers", {})), after_items=len(after.get("testers", {})))
            print("DB counts before:", json.dumps(before.get("counts")), "after:", json.dumps(after.get("counts")))
        elif not minted:
            print("no minted QA keys to clean (external --key left untouched)")

    passed = sum(1 for c in CHECKS if c["ok"] and not c["skipped"])
    skipped = [c for c in CHECKS if c["skipped"]]
    failed = [c for c in CHECKS if not c["ok"]]
    print("\n=== RELEASE GATE SUMMARY ===")
    print(f"mode={MODE} expect_required={args.expect_required} passed={passed} skipped={len(skipped)} failed={len(failed)}")
    for c in skipped:
        print(f"SKIP [{c['section']}] {c['name']}: {c['reason']}")
    for c in failed:
        print(f"FAIL [{c['section']}] {c['name']}: {json.dumps({k: v for k, v in c.items() if k not in ('section', 'name', 'ok', 'skipped')}, default=str)[:300]}")
    print("RESULT:", "PASS" if not failed else "FAIL")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
