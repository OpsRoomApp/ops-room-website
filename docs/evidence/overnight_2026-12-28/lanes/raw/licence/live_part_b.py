"""Lane LICENCE-REDTEAM: live external checks Part B (flags/FO/revoked/seatless)."""
import json, os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from live_common import *

K1 = "OR-CKAG-A7KA-ZQZQ-CZMX-1R77-BA93-9NV8"
K3 = "OR-QACP-J8QA-ARPA-DSCT-XPWV-R4AR-RQST"
K4 = "OR-4ZB0-MGJ7-2X0C-FBYG-JYRQ-TWT8-7RBN"
TOOL = r"E:/Ops Room Project/OPS_ROOM_v0_24_106_PUBLIC_BETA_BLACK_BOX_RC4_SOURCE_READY/OPS_ROOM_v0_24_106_SOURCE/opsroom-website/tools/licence_admin.py"
results = []

def rec(name, status, body, ms, expect=None):
    ok = (expect is None) or (status == expect)
    results.append({"test": name, "status": status, "ms": round(ms, 1), "expect": expect, "ok": ok, "body": body})
    print(f"{'PASS' if ok else 'FAIL'} {name}: {status} {body} {ms:.0f}ms", flush=True)
    return ok

def admin_cli(args):
    script = open(TOOL, "rb").read()
    cmd = ("docker exec -i opsroom-admin-api python3 - --db /opt/opsroom-licences/licences.sqlite3 " + args)
    p = subprocess.run(["ssh", "-i", os.path.expanduser("~/.ssh/oracle_oci"), "-o", "StrictHostKeyChecking=no", "oci", cmd],
                       input=script, capture_output=True, timeout=60)
    return p.stdout.decode("utf-8", "replace")

def act(key):
    d = new_device()
    return d, req("POST", "/api/licence/activate", {"key": key, "device_public_key": d[1]})

if __name__ == "__main__":
    # 1. K1 token without pro.first_officer -> FO refused with flag error
    d, (s, b, ms, _) = act(K1)
    rec("K1 activate (FO flag test)", s, b, ms, 200)
    if s == 200:
        s2, b2, ms2, _ = req("POST", "/api/fo/chat", {"text": "hi", "stream": False}, headers={"X-Opsroom-Licence": b["token"]})
        ok = s2 == 403 and b2.get("error") in ("pro_required", "flag_off")
        results.append({"test": "FO token without pro.first_officer refused", "status": s2, "ok": ok, "body": b2})
        print(("PASS" if ok else "FAIL"), "FO missing flag:", s2, b2, flush=True)
        s3, b3, ms3, _ = req("POST", "/api/licence/deactivate", {"key": K1, "device_public_key": d[1]})
        rec("K1 deactivate (FO flag test)", s3, b3, ms3, 200)

    # 2. K4 seatless token -> FO refused; verify -> 403
    d2, (s, b, ms, _) = act(K4)
    rec("K4 activate D2", s, b, ms, 200)
    tok2 = b.get("token", ""); n2 = b.get("next_nonce")
    sig2 = sign_nonce(d2[0], n2)
    s, b2, ms, _ = req("POST", "/api/licence/verify", {"key": K4, "device_public_key": d2[1], "nonce": n2, "signature": sig2})
    rec("K4 verify D2", s, b2, ms, 200)
    s, b3, ms, _ = req("POST", "/api/licence/deactivate", {"key": K4, "device_public_key": d2[1]})
    rec("K4 deactivate D2", s, b3, ms, 200)
    s, b4, ms, _ = req("POST", "/api/fo/chat", {"text": "hi", "stream": False}, headers={"X-Opsroom-Licence": tok2})
    ok = s == 403 and b4.get("error") in ("revoked", "not_activated")
    results.append({"test": "FO seatless token refused", "status": s, "ok": ok, "body": b4})
    print(("PASS" if ok else "FAIL"), "FO seatless token:", s, b4, flush=True)

    # 3. K4 active token, then revoke K4 -> FO refused, verify refused, activate refused, flags refused, deactivate refused
    d3, (s, b, ms, _) = act(K4)
    rec("K4 activate D3", s, b, ms, 200)
    tok3 = b.get("token", ""); n3 = b.get("next_nonce"); sig3 = sign_nonce(d3[0], n3)
    out = admin_cli("revoke " + K4)
    print("CLI revoke K4:", out.strip().splitlines()[-1] if out.strip() else "(no output)", flush=True)
    s, b4, ms, _ = req("POST", "/api/fo/chat", {"text": "hi", "stream": False}, headers={"X-Opsroom-Licence": tok3})
    ok = s == 403 and b4.get("error") == "revoked"
    results.append({"test": "FO token after licence revoke refused", "status": s, "ok": ok, "body": b4})
    print(("PASS" if ok else "FAIL"), "FO after revoke:", s, b4, flush=True)
    s, b5, ms, _ = req("POST", "/api/licence/verify", {"key": K4, "device_public_key": d3[1], "nonce": n3, "signature": sig3})
    rec("K4 verify after revoke", s, b5, ms, 403)
    d4 = new_device()
    s, b6, ms, _ = req("POST", "/api/licence/activate", {"key": K4, "device_public_key": d4[1]})
    rec("K4 activate after revoke", s, b6, ms, 403)
    s, b7, ms, _ = req("GET", "/api/licence/flags", headers={"X-Licence-Key": K4, "X-Device-Public-Key": d3[1]})
    rec("K4 flags after revoke", s, b7, ms, 403)
    s, b8, ms, _ = req("POST", "/api/licence/deactivate", {"key": K4, "device_public_key": d3[1]})
    rec("K4 deactivate after revoke", s, b8, ms, 403)

    # 4. K3 revoke while active: activate, verify after revoke
    d5, (s, b, ms, _) = act(K3)
    # K3 already has D1 active from Part A; this is D2
    rec("K3 activate D2", s, b, ms, 200)
    out = admin_cli("revoke " + K3)
    print("CLI revoke K3:", out.strip().splitlines()[-1] if out.strip() else "(no output)", flush=True)
    if s == 200:
        n5 = b["next_nonce"]; sig5 = sign_nonce(d5[0], n5)
        s, b9, ms, _ = req("POST", "/api/licence/verify", {"key": K3, "device_public_key": d5[1], "nonce": n5, "signature": sig5})
        rec("K3 verify after revoke", s, b9, ms, 403)
    s, b10, ms, _ = req("POST", "/api/licence/activate", {"key": K3, "device_public_key": new_device()[1]})
    rec("K3 activate after revoke", s, b10, ms, 403)

    json.dump({"results": results}, open(os.path.join(os.path.dirname(__file__), "part_b_results.json"), "w"), indent=1)
    fails = [r for r in results if not r["ok"]]
    print(f"\nPART B: {len(results)-len(fails)}/{len(results)} passed")
    for f in fails:
        print("FAILED:", f)
