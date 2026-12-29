"""Lane LICENCE-REDTEAM: live external-facing licence matrix (Part A)."""
import concurrent.futures, json, sys, time, os
sys.path.insert(0, os.path.dirname(__file__))
from live_common import *

K1 = "OR-CKAG-A7KA-ZQZQ-CZMX-1R77-BA93-9NV8"   # main, 6 seats, 3d
K2 = "OR-SX97-7HPR-M4TE-2TV1-TQJG-C70K-38XS"   # race, 6 seats, 1d
K3 = "OR-QACP-J8QA-ARPA-DSCT-XPWV-R4AR-RQST"   # expcap, 6 seats, 1d
K4 = "OR-4ZB0-MGJ7-2X0C-FBYG-JYRQ-TWT8-7RBN"   # real PRO_FLAGS incl pro.first_officer

results = []
devices = {}

def rec(name, status, body, ms, expect=None):
    ok = (expect is None) or (status == expect)
    short = {k: body.get(k) for k in ("ok", "error", "released_seat", "next_check_hours", "grace_days") if k in body} if isinstance(body, dict) else body
    results.append({"test": name, "status": status, "ms": round(ms, 1), "expect": expect, "ok": ok, "body": short})
    print(f"{'PASS' if ok else 'FAIL'} {name}: {status} {short} {ms:.0f}ms", flush=True)
    return ok

def activate(key, label, dev=None):
    if dev is None:
        dev = new_device()
    devices[label] = dev
    priv, dk = dev
    s, b, ms, _ = req("POST", "/api/licence/activate", {"key": key, "device_public_key": dk, "app_version": "0.25.1"})
    return s, b, ms, dev

# 0. public keys
s, pk, ms, _ = req("GET", "/api/licence/public-keys")
rec("public-keys", s, pk, ms, 200)
active_pk = pk["active"]["public_key"]

# 1. happy path + token claims on K1
s, b, ms, d1 = activate(K1, "K1-D1")
ok = rec("K1 activate D1", s, b, ms, 200)
token = b.get("token", "")
parts, payload = parse_token(token)
sig_ok = verify_token_sig(token, active_pk)
lic_exp = None
claims = {
    "plan": payload.get("plan"), "flags": len(payload.get("flags", [])), "seat": payload.get("seat"),
    "seats": payload.get("seats"), "ttl_days": round((payload["exp"] - payload["iat"]) / 86400, 3),
    "exp_eq_lexp": payload["exp"] == payload["lexp"], "exp_le_lexp": payload["exp"] <= payload["lexp"],
    "exp_gt_now": payload["exp"] > time.time(), "kid_ok": payload["kid"] == pk["active"]["kid"],
    "sig_ok": sig_ok, "lid": payload.get("lid"), "v": payload.get("v"),
}
claims_ok = (claims["plan"] == "pro" and claims["flags"] == 15 and claims["seat"] == 1 and claims["seats"] == 6
             and claims["ttl_days"] <= 14.001 and claims["exp_le_lexp"] and claims["kid_ok"] and sig_ok)
results.append({"test": "token claims D1", "status": 200, "ok": claims_ok, "body": claims})
print(("PASS" if claims_ok else "FAIL") + " token claims:", claims, flush=True)
nonce = b.get("next_nonce")

# 2. verify + replay
sig = sign_nonce(d1[0], nonce)
s, b, ms, _ = req("POST", "/api/licence/verify", {"key": K1, "device_public_key": d1[1], "nonce": nonce, "signature": sig})
rec("K1 verify D1", s, b, ms, 200)
new_nonce = b.get("next_nonce")
s, b, ms, _ = req("POST", "/api/licence/verify", {"key": K1, "device_public_key": d1[1], "nonce": nonce, "signature": sig})
rec("K1 verify replay old nonce", s, b, ms, 409)
# wrong signature on the current nonce
s, b, ms, _ = req("POST", "/api/licence/verify", {"key": K1, "device_public_key": d1[1], "nonce": new_nonce, "signature": sig})
rec("K1 verify bad signature", s, b, ms, 401)

# 3. re-activate same device = idempotent, same seat, no extra seat
s, b, ms, _ = activate(K1, "K1-D1", dev=d1)
same_seat = b.get("licence", {}).get("seat") == 1
rec("K1 re-activate D1 same seat", s, b, ms, 200)
results.append({"test": "re-activate no extra seat", "ok": same_seat, "body": {"seat": b.get("licence", {}).get("seat")}})
print(("PASS" if same_seat else "FAIL"), "re-activate seat:", b.get("licence", {}).get("seat"), flush=True)

# 4. seats 2..6 then 7th
for i in range(2, 7):
    s, b, ms, _ = activate(K1, f"K1-D{i}")
    rec(f"K1 activate D{i}", s, b, ms, 200)
s, b, ms, d7 = activate(K1, "K1-D7")
rec("K1 activate D7 (7th device)", s, b, ms, 409)
# flags endpoint with active seat
s, b, ms, _ = req("GET", "/api/licence/flags", headers={"X-Licence-Key": K1, "X-Device-Public-Key": d1[1]})
rec("K1 flags D1", s, b, ms, 200)
s, b, ms, _ = req("GET", "/api/licence/flags", headers={"X-Licence-Key": K1, "X-Device-Public-Key": d7[1]})
rec("K1 flags D7 (no seat)", s, b, ms, 403)

# 5. deactivate D1, activate D7 -> seat 1 reused
s, b, ms, _ = req("POST", "/api/licence/deactivate", {"key": K1, "device_public_key": d1[1]})
rec("K1 deactivate D1", s, b, ms, 200)
s, b, ms, _ = activate(K1, "K1-D7", dev=d7)
reuse = b.get("licence", {}).get("seat") == 1
rec("K1 activate D7 after release", s, b, ms, 200)
results.append({"test": "released seat reused", "ok": reuse, "body": {"seat": b.get("licence", {}).get("seat")}})
print(("PASS" if reuse else "FAIL"), "seat reused:", b.get("licence", {}).get("seat"), flush=True)
# deactivate D2..D7 to leave K1 free of seats
for i in range(2, 8):
    lab = f"K1-D{i}"
    s, b, ms, _ = req("POST", "/api/licence/deactivate", {"key": K1, "device_public_key": devices[lab][1]})
    rec(f"K1 deactivate D{i}", s, b, ms, 200)

# 6. concurrent race on fresh K2: 12 unique devices
devs = [new_device() for _ in range(12)]
def race_act(d):
    return req("POST", "/api/licence/activate", {"key": K2, "device_public_key": d[1]})
t0 = time.time()
with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
    outs = list(ex.map(race_act, devs))
race_ms = (time.time() - t0) * 1000
codes = [o[0] for o in outs]
seats = sorted(o[1]["licence"]["seat"] for o in outs if o[0] == 200)
race_ok = codes.count(200) == 6 and codes.count(409) == 6 and seats == [1, 2, 3, 4, 5, 6]
results.append({"test": "K2 race 12 concurrent", "ok": race_ok, "status": sorted(codes), "body": {"codes": {c: codes.count(c) for c in set(codes)}, "seats": seats, "total_ms": round(race_ms)}})
print(("PASS" if race_ok else "FAIL"), "race:", {c: codes.count(c) for c in set(codes)}, seats, f"{race_ms:.0f}ms total", flush=True)
# same-device concurrent activate on K2 (seat already at cap; same device must return its own seat)
s, b, ms, _ = req("POST", "/api/licence/activate", {"key": K2, "device_public_key": devs[0][1]})
rec("K2 same-device activate at cap", s, b, ms, 200)
results.append({"test": "K2 same device seat stable", "ok": b.get("licence", {}).get("seat") == 1, "body": {"seat": b.get("licence", {}).get("seat")}})

# 7. K3 expiry cap + revoke checks
s, b, ms, dk3 = activate(K3, "K3-D1")
rec("K3 activate D1", s, b, ms, 200)
_, p3 = parse_token(b["token"])
cap = {"ttl_days": round((p3["exp"] - p3["iat"]) / 86400, 4), "exp_eq_lexp": p3["exp"] == p3["lexp"], "exp_le_14d": p3["exp"] - p3["iat"] <= 14 * 86400}
cap_ok = cap["ttl_days"] <= 1.01 and cap["exp_eq_lexp"] and cap["exp_le_14d"]
results.append({"test": "K3 exp capped by licence expiry", "ok": cap_ok, "body": cap})
print(("PASS" if cap_ok else "FAIL"), "exp cap:", cap, flush=True)
k3_nonce = b["next_nonce"]; k3_token = b["token"]; k3_sig = sign_nonce(dk3[0], k3_nonce)

# 8. FO relay with K4 (real flags): activate, chat (before deactivate), deactivate, chat seatless, then chat revoked
s, b, ms, dk4 = activate(K4, "K4-D1")
rec("K4 activate D1", s, b, ms, 200)
k4_token = b.get("token", "")
s, b, ms, _ = req("POST", "/api/fo/chat", {"text": "Say hello in two words.", "stream": False},
                  headers={"X-Opsroom-Licence": k4_token})
fo_valid_ok = s not in (401, 403)
results.append({"test": "FO chat valid seatless? (pre-deactivate) not auth-refused", "ok": fo_valid_ok, "status": s, "body": {k: b.get(k) for k in ("ok", "error", "reply", "configured")} if isinstance(b, dict) else b})
print(("PASS" if fo_valid_ok else "FAIL"), "FO valid token:", s, {k: b.get(k) for k in ("ok", "error", "configured", "reply")} if isinstance(b, dict) else b, flush=True)

# K1 token has no pro.first_officer flag -> FO refuses (pro_required)
s, b, ms, dk1b = activate(K1, "K1-FO")
rec("K1 activate D1 (for FO flag test)", s, b, ms, 200)
s1fo, b1fo, ms, _ = req("POST", "/api/fo/chat", {"text": "hi", "stream": False}, headers={"X-Opsroom-Licence": b["token"]})
fo_flag_refused = s1fo == 403 and b1fo.get("error") in ("pro_required", "flag_off")
results.append({"test": "FO chat token without pro.first_officer refused", "ok": fo_flag_refused, "status": s1fo, "body": b1fo})
print(("PASS" if fo_flag_refused else "FAIL"), "FO missing flag:", s1fo, b1fo, flush=True)
req("POST", "/api/licence/deactivate", {"key": K1, "device_public_key": dk1b[1]})

# K4 seatless -> FO refused
s, b, ms, _ = req("POST", "/api/licence/deactivate", {"key": K4, "device_public_key": dk4[1]})
rec("K4 deactivate D1", s, b, ms, 200)
s, b, ms, _ = req("POST", "/api/fo/chat", {"text": "hi", "stream": False}, headers={"X-Opsroom-Licence": k4_token})
fo_seatless = s == 403 and b.get("error") in ("revoked", "not_activated")
results.append({"test": "FO chat token with released seat refused", "ok": fo_seatless, "status": s, "body": b})
print(("PASS" if fo_seatless else "FAIL"), "FO seatless token:", s, b, flush=True)
# verify seatless device
s, b, ms, _ = req("POST", "/api/licence/verify", {"key": K4, "device_public_key": dk4[1], "nonce": "x" * 43, "signature": "x"})
rec("K4 verify after deactivate", s, b, ms, 403)

json.dump({"results": results}, open(os.path.join(os.path.dirname(__file__), "part_a_results.json"), "w"), indent=1)
fails = [r for r in results if not r["ok"]]
print(f"\nPART A: {len(results)-len(fails)}/{len(results)} passed")
for f in fails:
    print("FAILED:", f)
