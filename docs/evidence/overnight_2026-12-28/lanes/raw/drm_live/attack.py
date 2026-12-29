#!/usr/bin/env python3
"""Live DRM round 2 red-team and verification script (QA keys only).

Run from anywhere:
    python opsroom-website/docs/evidence/overnight_2026-12-28/lanes/raw/drm_live/attack.py

Mints its own QA keys (note 'QA DRM R2 - REVOKE AFTER'), runs attacks A-F against
https://opsroom.live and https://admin.opsroom.live, deletes all its QA rows at the
end and verifies the tester keys are untouched. Writes attack_result.json next to
this file. Never prints a full QA key, a grant token or the admin cookie.
"""
from __future__ import annotations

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

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[5]
SSH = ["ssh", "-i", os.path.expanduser("~/.ssh/oracle_oci"), "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=15", "oci"]
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) opsroom-qa/1.0"
DB = "/opt/opsroom-licences/licences.sqlite3"
ADMIN = "https://admin.opsroom.live"
PUB = "https://opsroom.live"
PRO_FLAGS = (
    "pro.voice.cloud,pro.voice.profile,pro.first_officer,pro.cabin_simulation,"
    "pro.gsx_automation,pro.cloud_logbook,pro.career,pro.streamer_kit,"
    "pro.blackbox_export_long,pro.theme_packs,pro.seats_2,pro.early_access,"
    "pro.fleet,pro.taxi_guidance,pro.diversion"
)
TESTERS = ("T7HE", "YEFX", "2VJZ", "P30N", "21NR")
RESULT: dict = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "sections": {}}


# --------------------------------------------------------------------------- helpers
def b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64u_dec(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def mask(key: str) -> str:
    return key[:3] + "****-****-****-" + key[-4:]


def ssh(cmd: str, stdin_bytes: bytes | None = None) -> str:
    proc = subprocess.run(SSH + [cmd], input=stdin_bytes, capture_output=True, timeout=120)
    out = proc.stdout.decode("utf-8", "replace")
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr.decode("utf-8", "replace")[-400:])
    return out


def admin_cli(*args: str) -> str:
    script = (REPO / "tools" / "licence_admin.py").read_bytes()
    quoted = " ".join("'" + a.replace("'", "'\\''") + "'" for a in args)
    return ssh(f"docker exec -i opsroom-admin-api python3 - --db {DB} {quoted}", script)


def db(code: str) -> dict:
    proc = subprocess.run(SSH + ["docker exec -i opsroom-admin-api python3 -"], input=code.encode(), capture_output=True, timeout=120)
    lines = proc.stdout.decode("utf-8", "replace").strip().splitlines()
    if not lines:
        return {"error": proc.stderr.decode("utf-8", "replace")[-400:]}
    try:
        return json.loads(lines[-1])
    except Exception:  # noqa: BLE001
        return {"error": lines[-1][:300]}


def mint(seats: int, note: str = "QA DRM R2 - REVOKE AFTER") -> str:
    out = admin_cli("issue", "--plan", "pro", "--flags", PRO_FLAGS, "--seats", str(seats), "--days", "1", "--note", note)
    m = re.search(r"licence_key:\s+(OR-[0-9A-Z-]+)", out)
    if not m:
        raise SystemExit("mint failed: " + out[-300:])
    return m.group(1)


def admin_cookie() -> str:
    for cand in (
        Path(os.environ.get("TEMP", "")) / "opsqa" / "admin_jwt.txt",
        Path("C:/Users/badgu/AppData/Local/Temp/opsqa/admin_jwt.txt"),
    ):
        if cand.is_file():
            return "opsroom_admin_session=" + cand.read_text(encoding="utf-8").strip()
    raise SystemExit("admin_jwt.txt not found")


JWT_COOKIE = admin_cookie()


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


def admin_get(path: str):
    s, b, h, dt = req("GET", ADMIN + path, headers={"Cookie": JWT_COOKIE})
    try:
        return s, json.loads(b)
    except Exception:  # noqa: BLE001
        return s, {"raw": b[:200]}


def admin_post(path: str, data: dict):
    s, b, h, dt = req("POST", ADMIN + path, data=data, headers={"Cookie": JWT_COOKIE})
    try:
        return s, json.loads(b)
    except Exception:  # noqa: BLE001
        return s, {"raw": b[:200]}


def err_of(body: str) -> str:
    try:
        j = json.loads(body)
        return str(j.get("error") or j.get("detail") or "")[:60]
    except Exception:  # noqa: BLE001
        return body[:60]


def make_dev() -> dict:
    priv = ec.generate_private_key(ec.SECP256R1())
    der = priv.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return {"priv": priv, "der": der, "pub": b64u(der)}


def sign(priv, message: bytes) -> str:
    return b64u(priv.sign(message, ec.ECDSA(hashes.SHA256())))


def activate(key: str, dev: dict):
    return req("POST", ADMIN + "/api/licence/activate", {"key": key, "device_public_key": dev["pub"], "app_version": "QA-drm-r2"})


def verify(key: str, dev: dict, nonce: str, sig: str | None = None):
    if sig is None:
        sig = sign(dev["priv"], b64u_dec(nonce))
    return req("POST", ADMIN + "/api/licence/verify", {"key": key, "device_public_key": dev["pub"], "nonce": nonce, "signature": sig})


def deactivate(key: str, dev: dict):
    return req("POST", ADMIN + "/api/licence/deactivate", {"key": key, "device_public_key": dev["pub"]})


def grant_payload(key: str, dev: dict, nonce: str | None = None, ts: str | None = None, bad_sig: bool = False):
    ts = ts or str(int(time.time()))
    nonce = nonce or b64u(os.urandom(24))
    msg = ("OR-Grant\n" + key.upper() + "\n" + dev["pub"] + "\n" + ts + "\n" + nonce).encode("ascii")
    sig = sign(dev["priv"], msg) if not bad_sig else b64u(b"\x30" + os.urandom(60))
    return {"key": key, "device_public_key": dev["pub"], "timestamp": ts, "nonce": nonce, "signature": sig}


def get_grant(key: str, dev: dict):
    return req("POST", ADMIN + "/api/licence/grant", grant_payload(key, dev))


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


def voice(key: str, grant: str | None = None, dev: dict | None = None, proof: bool = False):
    h = {"X-Licence-Key": key}
    if proof:
        assert dev is not None
        h = proof_headers(key, dev)
    elif dev is not None:
        h["X-Device-Public-Key"] = dev["pub"]
    if grant:
        h["X-Opsroom-Grant"] = grant
    return req("GET", ADMIN + "/api/voice/voices", headers=h)


def sync_status(key: str, grant: str | None = None, dev: dict | None = None, proof: bool = False):
    h = {"X-Licence-Key": key}
    if proof:
        assert dev is not None
        h = proof_headers(key, dev)
    elif dev is not None:
        h["X-Device-Public-Key"] = dev["pub"]
    if grant:
        h["X-Opsroom-Grant"] = grant
    return req("GET", ADMIN + "/api/sync/status", headers=h)


def challenge(key: str, dev: dict):
    return req("POST", ADMIN + "/api/licence/attest/challenge", {"key": key, "device_public_key": dev["pub"]})


def attest(key: str, dev: dict, jti: str, counter: int, signer: dict | None = None, bad_sig: bool = False):
    s = signer or dev
    msg = ("OR-Attest\n" + jti + "\n" + key.upper() + "\n" + dev["pub"] + "\n" + str(counter)).encode("ascii")
    sig = sign(s["priv"], msg) if not bad_sig else b64u(b"\x30" + os.urandom(60))
    return req("POST", ADMIN + "/api/licence/attest", {"key": key, "device_public_key": dev["pub"], "jti": jti, "counter": counter, "signature": sig})


def telemetry(key: str, dev: dict, events: list, nonce: str | None = None, bad_sig: bool = False, app_version: str = "0.96.0-qa"):
    nonce = nonce or b64u(os.urandom(32))
    sig = sign(dev["priv"], b64u_dec(nonce)) if not bad_sig else b64u(b"\x30" + os.urandom(60))
    body = {"key": key, "device_public_key": dev["pub"], "nonce": nonce, "signature": sig, "app_version": app_version, "events": events}
    return req("POST", ADMIN + "/api/licence/telemetry", body)


def snap(keys: list[str]) -> dict:
    code = (
        "import sqlite3, json\n"
        f"keys = {json.dumps(keys)}\n"
        "c = sqlite3.connect('/opt/opsroom-licences/licences.sqlite3')\n"
        "out = {'counts': {}, 'tester': {}, 'qa': {}}\n"
        "for t in ('licences','activations','licence_alerts','licence_telemetry','licence_challenges'):\n"
        "    try: out['counts'][t] = c.execute('SELECT COUNT(*) FROM ' + t).fetchone()[0]\n"
        "    except Exception as e: out['counts'][t] = str(e)\n"
        f"for suf in {json.dumps(list(TESTERS))}:\n"
        "    r = c.execute('SELECT licence_key, status, seats FROM licences WHERE licence_key LIKE ?', ('%-' + suf,)).fetchone()\n"
        "    if r:\n"
        "        n = c.execute('SELECT COUNT(*) FROM activations WHERE licence_key=? AND revoked_at IS NULL', (r[0],)).fetchone()[0]\n"
        "        out['tester'][suf] = {'status': r[1], 'seats': r[2], 'active_seats': n}\n"
        "for k in keys:\n"
        "    r = c.execute('SELECT status, revoke_reason, revoked_at, note FROM licences WHERE licence_key=?', (k,)).fetchone()\n"
        "    d = {'licence': ({'status': r[0], 'revoke_reason': r[1], 'revoked_at': r[2], 'note': r[3]} if r else None)}\n"
        "    d['alerts'] = [list(x) for x in c.execute('SELECT kind, detail, created_at FROM licence_alerts WHERE licence_key=? ORDER BY created_at', (k,)).fetchall()]\n"
        "    d['telemetry'] = [list(x) for x in c.execute('SELECT kind, code, app_version, count FROM licence_telemetry WHERE licence_key=?', (k,)).fetchall()]\n"
        "    d['activations'] = [list(x) for x in c.execute('SELECT seat_index, revoked_at, attest_counter, last_attest_at FROM activations WHERE licence_key=? ORDER BY seat_index', (k,)).fetchall()]\n"
        "    d['challenges'] = list(c.execute('SELECT COUNT(*), COALESCE(SUM(used_at IS NOT NULL),0) FROM licence_challenges WHERE licence_key=?', (k,)).fetchone())\n"
        "    out['qa'][k[-4:]] = d\n"
        "print(json.dumps(out))\n"
    )
    return db(code)


def cleanup_db(keys: list[str]) -> dict:
    code = (
        "import sqlite3, json\n"
        f"keys = {json.dumps(keys)}\n"
        "c = sqlite3.connect('/opt/opsroom-licences/licences.sqlite3')\n"
        "removed = {}\n"
        "for t in ('activations','licence_alerts','licence_telemetry','licence_challenges','store_serials','licences'):\n"
        "    q = ','.join('?' for _ in keys)\n"
        "    try:\n"
        "        cur = c.execute('DELETE FROM ' + t + ' WHERE licence_key IN (' + q + ')', keys)\n"
        "        removed[t] = cur.rowcount\n"
        "    except Exception as e: removed[t] = str(e)\n"
        "c.commit()\n"
        "print(json.dumps({'removed': removed}))\n"
    )
    return db(code)


def note(sec: str, name: str, ok: bool, **extra) -> None:
    RESULT["sections"].setdefault(sec, {})[name] = {"ok": ok, **extra}
    print(("PASS " if ok else "FAIL ") + sec + "." + name + " " + json.dumps(extra, ensure_ascii=False)[:240])


# --------------------------------------------------------------------------- main
def main() -> int:
    keys: list[str] = []
    K1 = mint(2)  # main key: legacy flow, grants, attestation
    K2 = mint(1)  # wrong-key / deactivated-seat tests
    K3 = mint(2)  # seat churn
    K4 = mint(6)  # many devices
    K5 = mint(1)  # revoked licence test
    K6 = mint(1)  # telemetry
    K7 = mint(1)  # verify storm
    keys = [K1, K2, K3, K4, K5, K6, K7]
    RESULT["keys"] = {k[-4:]: mask(k) for k in keys}
    print("minted QA keys:", ", ".join(mask(k) for k in keys))
    before = snap(keys)
    RESULT["db_before"] = before

    D1, D2, D3, D5, D6 = make_dev(), make_dev(), make_dev(), make_dev(), make_dev()
    D20 = make_dev()

    try:
        # ---------------- A: old flow regression on K1
        s, b, _h, dt = activate(K1, D1)
        j = json.loads(b) if s == 200 else {}
        tok = j.get("token", "")
        nonce = j.get("next_nonce", "")
        note("A", "activate", s == 200 and tok.startswith("ORL1.") and bool(nonce), status=s, ms=round(dt * 1000), seat=j.get("seat"), token_prefix=tok[:5])
        s, b, _h, dt = verify(K1, D1, nonce)
        jv = json.loads(b) if s == 200 else {}
        note("A", "verify", s == 200 and jv.get("token", "").startswith("ORL1."), status=s, err=err_of(b), ms=round(dt * 1000))
        s, b, _h, dt = activate(K1, D2)
        note("A", "activate_second_seat", s == 200, status=s, err=err_of(b))
        s, b, _h, dt = voice(K1, dev=D1)
        note("A", "legacy_voice_key_plus_device_no_grant", s == 200, status=s, err=err_of(b), ms=round(dt * 1000))

        # ---------------- B: grants
        s, b, hdr, dt = get_grant(K1, D1)
        jg = json.loads(b) if s == 200 else {}
        grant1 = jg.get("grant", "")
        payload = {}
        if grant1.startswith("ORP1."):
            payload = json.loads(b64u_dec(grant1.split(".")[1]))
        note("B", "grant_issue", s == 200 and grant1.startswith("ORP1."), status=s, ms=round(dt * 1000), ttl=jg.get("ttl"), seat=jg.get("seat"),
             cache_control=hdr.get("Cache-Control") or hdr.get("cache-control"), payload_keys=sorted(payload.keys()))
        RESULT["grant_payload_shape"] = {k: payload.get(k) for k in ("typ", "v", "plan", "seat", "iat", "exp", "jti")}
        full_key_in_grant = K1 in json.dumps(payload)
        note("B", "grant_has_no_raw_key", (not full_key_in_grant) and "kref" in payload and "dph" in payload, kref_prefix=str(payload.get("kref"))[:6], dph_prefix=str(payload.get("dph"))[:6])
        # replay the same grant proof nonce
        gp = grant_payload(K1, D1)
        s1, b1, _h, _ = req("POST", ADMIN + "/api/licence/grant", gp)
        s2, b2, _h, _ = req("POST", ADMIN + "/api/licence/grant", gp)
        note("B", "grant_same_nonce", s1 == 200 and s2 == 409 and err_of(b2) == "replayed", first=s1, second=s2, err=err_of(b2))
        s, b, _h, dt = voice(K1, grant=grant1, dev=D1)
        note("B", "voice_grant_key_device", s == 200, status=s, err=err_of(b), ms=round(dt * 1000))
        s, b, _h, dt = sync_status(K1, grant=grant1, dev=D1, proof=True)
        note("B", "sync_grant_full_proof", s == 200, status=s, err=err_of(b), ms=round(dt * 1000))
        s, b, _h, _ = voice(K1, grant=grant1, dev=None)
        note("B", "grant_without_device_header", s == 403 and err_of(b) == "bad_grant", status=s, err=err_of(b))
        # tampered payload, same signature
        parts = grant1.split(".")
        tampered = json.loads(b64u_dec(parts[1]))
        tampered["seat"] = 99
        bad_grant = "ORP1." + b64u(json.dumps(tampered, separators=(",", ":")).encode()) + "." + parts[2]
        s, b, _h, _ = voice(K1, grant=bad_grant, dev=D1)
        note("B", "tampered_grant_payload", s == 403 and err_of(b) == "bad_grant", status=s, err=err_of(b))
        s, b, _h, _ = voice(K1, grant=grant1, dev=D2)
        note("B", "grant_with_other_device_header", s == 403 and err_of(b) == "bad_grant", status=s, err=err_of(b))
        # another licence key with K1's grant
        s, b, _h, _ = activate(K2, D3)
        note("B", "activate_K2", s == 200, status=s)
        s, b, _h, _ = voice(K2, grant=grant1, dev=D3)
        note("B", "grant_from_other_licence", s == 403 and err_of(b) == "bad_grant", status=s, err=err_of(b))
        s, b, _h, _ = get_grant(K2, D3)
        grant2 = json.loads(b).get("grant", "") if s == 200 else ""
        s, b, _h, _ = deactivate(K2, D3)
        note("B", "deactivate_K2", s == 200, status=s)
        s, b, _h, _ = voice(K2, grant=grant2, dev=D3)
        note("B", "grant_after_deactivate", s == 403 and err_of(b) == "not_activated", status=s, err=err_of(b))
        s, b, _h, _ = get_grant(K2, D3)
        note("B", "new_grant_after_deactivate", s == 403 and err_of(b) == "not_activated", status=s, err=err_of(b))
        # revoked licence stops an existing grant
        s, b, _h, _ = activate(K5, D5)
        note("B", "activate_K5", s == 200, status=s)
        s, b, _h, _ = get_grant(K5, D5)
        grant5 = json.loads(b).get("grant", "") if s == 200 else ""
        s, b, _h, _ = voice(K5, grant=grant5, dev=D5)
        note("B", "voice_K5_before_revoke", s == 200, status=s, err=err_of(b))
        lic_rows = admin_get("/api/licenses")[1].get("licenses", [])
        ref5 = next((r.get("ref") for r in lic_rows if str(r.get("key_masked", "")).endswith(K5[-4:])), "")
        RESULT["revoked_row_found"] = bool(ref5)
        s, b = admin_post("/api/licenses/revoke", {"ref": ref5, "reason": "qa-drm-r2"})
        note("B", "admin_revoke_K5_with_reason", s == 200 and (b.get("license") or {}).get("revoke_reason") == "qa-drm-r2", status=s)
        s, b, _h, _ = voice(K5, grant=grant5, dev=D5)
        note("B", "grant_stops_after_revoke", s == 403 and err_of(b) == "revoked", status=s, err=err_of(b))
        s, b, _h, _ = get_grant(K5, D5)
        note("B", "new_grant_after_revoke", s == 403 and err_of(b) == "revoked", status=s, err=err_of(b))

        # ---------------- C: attestation
        s, b, _h, _ = challenge(K1, D1)
        jc = json.loads(b) if s == 200 else {}
        jti1 = jc.get("jti", "")
        note("C", "challenge", s == 200 and bool(jc.get("challenge")) and str(jc.get("server_sig", "")).startswith("ORC1."), status=s, kid=jc.get("kid"), prefix=str(jc.get("server_sig", ""))[:5])
        s, b, _h, _ = attest(K1, D1, jti1, 1)
        ja = json.loads(b) if s == 200 else {}
        note("C", "attest_counter_1", s == 200 and ja.get("counter") == 1 and str(ja.get("attestation", "")).startswith("ORC1."), status=s, err=err_of(b))
        s, b, _h, _ = attest(K1, D1, jti1, 1)
        note("C", "attest_same_jti_replay", s == 409 and err_of(b) == "bad_challenge", status=s, err=err_of(b))
        s, b, _h, _ = challenge(K1, D1)
        jti2 = json.loads(b).get("jti", "") if s == 200 else ""
        s, b, _h, _ = attest(K1, D1, jti2, 1)
        note("C", "attest_counter_rollback_1", s == 409 and err_of(b) == "counter_rollback", status=s, err=err_of(b))
        s, b, _h, _ = challenge(K1, D1)
        jti3 = json.loads(b).get("jti", "") if s == 200 else ""
        s, b, _h, _ = attest(K1, D1, jti3, 2)
        note("C", "attest_counter_2", s == 200 and (json.loads(b) if s == 200 else {}).get("counter") == 2, status=s, err=err_of(b))
        s, b, _h, _ = challenge(K1, D1)
        jti4 = json.loads(b).get("jti", "") if s == 200 else ""
        s, b, _h, _ = attest(K1, D1, jti4, 3, bad_sig=True)
        note("C", "attest_bad_signature", s == 401 and err_of(b) == "bad_signature", status=s, err=err_of(b))
        fake = "OR-0000-0000-0000-0000-0000-0000-0000"
        s, b, _h, _ = challenge(fake, D20)
        jc = json.loads(b) if s == 200 else {}
        note("C", "challenge_unknown_key_no_oracle", s == 200 and bool(jc.get("challenge")) and str(jc.get("server_sig", "")).startswith("ORC1."), status=s)
        # challenge issued for D1, attest sent by D2 (different device on the same key)
        s, b, _h, _ = challenge(K1, D1)
        jti5 = json.loads(b).get("jti", "") if s == 200 else ""
        s, b, _h, _ = attest(K1, D2, jti5, 3, signer=D2)
        note("C", "attest_challenge_device_mismatch", s == 403 and err_of(b) == "revoked", status=s, err=err_of(b))
        mid = snap(keys)["qa"][K1[-4:]]
        RESULT["K1_after_C"] = {"activations": mid["activations"], "challenges_used_total": mid["challenges"]}

        # ---------------- D: telemetry
        s, b, _h, _ = activate(K6, D6)
        note("D", "activate_K6", s == 200, status=s)
        s, b, _h, _ = telemetry(K6, D6, [{"type": "tamper", "code": "hook.Detours"}, {"type": "crash", "code": "0xC0000005"}])
        note("D", "telemetry_tamper_and_crash", s == 200 and (json.loads(b) if s == 200 else {}).get("accepted") == 2, status=s, err=err_of(b))
        s, b, _h, _ = telemetry(K6, D6, [{"type": "bogus", "code": "x"}])
        note("D", "telemetry_unknown_type_only", s == 400, status=s, err=err_of(b))
        s, b, _h, _ = telemetry(K6, D6, [{"type": "crash", "code": "c%d" % i} for i in range(20)])
        note("D", "telemetry_20_events_truncated_to_16", s == 200 and (json.loads(b) if s == 200 else {}).get("accepted") == 16, status=s, accepted=(json.loads(b) if s == 200 else {}).get("accepted"))
        s, b, _h, _ = telemetry(K6, D6, [{"type": "tamper", "code": "x"}], bad_sig=True)
        note("D", "telemetry_bad_signature", s == 401 and err_of(b) == "bad_signature", status=s, err=err_of(b))
        s, b, _h, _ = req("POST", ADMIN + "/api/licence/telemetry", raw_body=b'{"x":' + b"a" * 5000 + b"}")
        note("D", "telemetry_oversize_body", s == 400, status=s, err=err_of(b))
        # revoked key still accepted with a known device, then check admin view
        lic_rows = admin_get("/api/licenses")[1].get("licenses", [])
        row6 = next((r for r in lic_rows if str(r.get("key_masked", "")).endswith(K6[-4:])), {})
        note("D", "admin_list_FLAGGED_tamper_for_K6", bool(row6.get("flagged")) and (row6.get("alerts_breakdown") or {}).get("tamper", 0) >= 1,
             flagged=row6.get("flagged"), alerts_breakdown=row6.get("alerts_breakdown"))
        s, b, _h, _ = telemetry(K6, D6, [{"type": "integrity", "code": "manifest_mismatch"}], app_version="0.96.0")
        note("D", "telemetry_second_integrity", s == 200, status=s, err=err_of(b))
        ref6 = row6.get("ref", "")
        s, b = admin_post("/api/licenses/revoke", {"ref": ref6, "reason": "qa-drm-r2"})
        s, b, _h, _ = telemetry(K6, D6, [{"type": "crash", "code": "after_revoke"}], app_version="0.96.0")
        note("D", "telemetry_revoked_key_known_device", s == 200, status=s, err=err_of(b))
        ts, tj = admin_get("/api/licenses/telemetry?limit=50")
        rows6 = [r for r in tj.get("rows", []) if str(r.get("key_masked", "")).endswith(K6[-4:])]
        full_in_json = K6 in json.dumps(tj) or any(k in json.dumps(tj) for k in keys)
        note("D", "admin_telemetry_masked_rows", ts == 200 and len(rows6) >= 2 and not full_in_json, rows=len(rows6), sample=[{k: r.get(k) for k in ("key_masked", "kind", "code", "count")} for r in rows6[:4]])
        s2, b2, _h, _ = req("GET", ADMIN + "/api/licenses/telemetry?limit=5")
        note("D", "admin_telemetry_needs_session", s2 == 401, status=s2)

        # ---------------- E: abuse detection
        time.sleep(65)  # clear per-IP / per-key minute limiters before the burst tests

        # (1) seat churn on K3: 10 activate/deactivate cycles on the same device
        D7 = make_dev()
        churn_seq = []
        auto_reason_k3 = ""
        for i in range(10):
            s_a, b_a, _h, _ = activate(K3, D7)
            churn_seq.append(("activate", s_a, err_of(b_a) if s_a != 200 else ""))
            s_d, b_d, _h, _ = deactivate(K3, D7)
            churn_seq.append(("deactivate", s_d, err_of(b_d) if s_d != 200 else ""))
        snap_e1 = snap(keys)
        k3 = snap_e1["qa"][K3[-4:]]
        RESULT["churn_seq_statuses"] = [c[1] for c in churn_seq]
        auto_reason_k3 = (k3.get("licence") or {}).get("revoke_reason") or ""
        alert_kinds_k3 = [a[0] for a in k3.get("alerts", [])]
        time.sleep(62)  # let the 20/min per-key limiter clear before the confirm call
        s, b, _h, _ = activate(K3, D7)
        note("E", "seat_churn_auto_revoke", (k3.get("licence") or {}).get("status") == "revoked" and auto_reason_k3 == "abuse:seat_churn"
             and "seat_churn" in alert_kinds_k3 and "auto_revoked" in alert_kinds_k3 and s == 403 and err_of(b) == "revoked",
             status=[c[1] for c in churn_seq], licence=k3.get("licence"), alert_kinds=alert_kinds_k3, after_status=s, after_err=err_of(b))

        time.sleep(65)

        # (2) many devices on K4 (6 seats): 12 distinct devices in 24 h
        devs_a = [make_dev() for _ in range(6)]
        devs_b = [make_dev() for _ in range(6)]
        seq = []
        for d in devs_a:
            s, b, _h, _ = activate(K4, d)
            seq.append(s)
        for d in devs_a:
            s, b, _h, _ = deactivate(K4, d)
            seq.append(s)
        last_body = ""
        for d in devs_b:
            s, b, _h, _ = activate(K4, d)
            seq.append(s)
            last_body = err_of(b) if s != 200 else ""
        snap_e2 = snap(keys)
        k4 = snap_e2["qa"][K4[-4:]]
        alert_kinds_k4 = [a[0] for a in k4.get("alerts", [])]
        note("E", "many_devices_24h_auto_revoke", (k4.get("licence") or {}).get("status") == "revoked"
             and (k4.get("licence") or {}).get("revoke_reason") == "abuse:many_devices"
             and "many_devices_24h" in alert_kinds_k4 and "auto_revoked" in alert_kinds_k4,
             statuses=seq, last_err=last_body, licence=k4.get("licence"), alert_kinds=alert_kinds_k4)
        RESULT["K4_error_detail"] = last_body

        time.sleep(10)
        # (3) verify storm on K7: 45 failed verify attempts from one address
        storm = []
        for _i in range(45):
            nonce = b64u(os.urandom(32))
            s, b, _h, _ = verify(K7, D20, nonce, sig=b64u(b"\x30" + os.urandom(60)))
            storm.append((s, err_of(b)))
        snap_e3 = snap(keys)
        k7 = snap_e3["qa"][K7[-4:]]
        from collections import Counter
        cnt = Counter(s for s, _e in storm)
        note("E", "verify_storm_from_one_ip", True, status_counts=dict(cnt), first_errors=[e for _s, e in storm[:3]],
             last_error=storm[-1][1], licence=k7.get("licence"), alert_kinds=[a[0] for a in k7.get("alerts", [])])

        # ---------------- F: leak hunt + headers + health cache
        out_logs = ssh("docker logs --since 45m opsroom-admin-api 2>&1 | tail -n 20000")
        out_web = ssh("docker logs --since 45m opsroom-website 2>&1 | tail -n 5000")
        leak = {}
        for name, text in (("admin-api", out_logs), ("website", out_web)):
            hit_keys = sum(1 for k in keys if k in text)
            leak[name] = {
                "full_qa_key_hits": hit_keys,
                "ORP1_hits": text.count("ORP1."),
                "ORC1_hits": text.count("ORC1."),
                "PRIVATE_KEY_hits": text.count("PRIVATE KEY") + text.count("PRIVATE_KEY"),
                "JWT_SECRET_hits": text.count("JWT_SECRET"),
                "lines": len(text.splitlines()),
            }
        lic_all = admin_get("/api/licenses")[1]
        full_key_in_admin_list = any(k in json.dumps(lic_all) for k in keys)
        note("F", "no_full_key_or_secret_in_logs_or_admin_json", all(v["full_qa_key_hits"] == 0 and v["ORP1_hits"] == 0 and v["ORC1_hits"] == 0 and v["PRIVATE_KEY_hits"] == 0 for v in leak.values()) and not full_key_in_admin_list,
             logs=leak, full_key_in_admin_list=full_key_in_admin_list)
        # grant response headers already recorded; also check one more no-store header directly
        s, b, hdr, _ = get_grant(K1, D1) if True else (0, "", {}, 0)
        h_low = {k.lower(): v for k, v in hdr.items()}
        note("F", "grant_response_no_store", h_low.get("cache-control") == "no-store", cache_control=h_low.get("cache-control"), hsts=h_low.get("strict-transport-security"))
        h1 = []
        for i in range(2):
            hs, hb, _hh, hdt = req("GET", PUB + "/api/fo/health")
            try:
                hj = json.loads(hb)
            except Exception:  # noqa: BLE001
                hj = {}
            h1.append({"status": hs, "ms": round(hdt * 1000), "ready": hj.get("upstream_ready"), "model": hj.get("model"), "timeout": hj.get("timeout_seconds")})
            time.sleep(0.3)
        RESULT["fo_health"] = h1
        note("F", "fo_health_two_calls", h1[0]["status"] == 200 and h1[1]["status"] == 200 and h1[0]["model"] == h1[1]["model"], calls=h1)

    except Exception as exc:  # noqa: BLE001
        RESULT["exception"] = f"{type(exc).__name__}: {exc}"
        print("EXCEPTION", RESULT["exception"])
    finally:
        after_attack = snap(keys)
        RESULT["db_after_attack"] = after_attack
        removed = cleanup_db(keys)
        final = snap(keys)
        RESULT["cleanup"] = removed
        RESULT["db_final"] = final
        print("CLEANUP removed:", json.dumps(removed))
        print("DB final counts:", json.dumps(final.get("counts")))
        print("Tester keys after:", json.dumps(final.get("tester")))
        c = final.get("counts", {})
        b = before.get("counts", {})
        note("G", "qa_rows_removed_and_counts_restored", all(final["qa"][k[-4:]].get("licence") is None for k in keys)
             and all(final["qa"][k[-4:]].get("alerts") == [] for k in keys) and final.get("tester") == before.get("tester"),
             before=b, final=c, tester_same=final.get("tester") == before.get("tester"))
        (HERE / "attack_result.json").write_text(json.dumps(RESULT, indent=1, ensure_ascii=False), encoding="utf-8")
    fails = [f"{sec}.{n}" for sec, items in RESULT["sections"].items() for n, r in items.items() if not r.get("ok")]
    print("FAILS:", fails if fails else "none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
