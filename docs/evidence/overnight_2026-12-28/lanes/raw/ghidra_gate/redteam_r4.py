#!/usr/bin/env python3
"""Round 4 red-team and free/Pro end-to-end checks against live required mode."""
import base64, json, os, re, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[6]  # opsroom-website
sys.path.insert(0, str(ROOT / "tools"))
import release_gate as rg

OUT = Path(__file__).resolve().parent / "redteam_result.json"
NOTE = "QA R4 REDTEAM - REVOKE AFTER"
res = []


def rec(area, name, ok, **extra):
    res.append({"area": area, "name": name, "ok": bool(ok), **extra})
    print(("PASS" if ok else "FAIL"), f"[{area}]", name, json.dumps(extra)[:170])


def b64u_dec(t):
    return base64.urlsafe_b64decode(t + "=" * (-len(t) % 4))


def err_of(body):
    try:
        j = json.loads(body)
        return str(j.get("error") or j.get("detail") or "")
    except Exception:
        return ""


cookie = rg.admin_cookie()
keys = []
K = rg.mint(6)
keys.append(K)
KF = ""
try:
    out = rg.admin_cli("issue", "--plan", "free", "--flags", "", "--seats", "1", "--days", "1", "--note", NOTE)
    m = re.search(r"licence_key:\s+(OR-[0-9A-Z-]+)", out)
    KF = m.group(1) if m else ""
except Exception as e:  # noqa: BLE001
    print("free mint error", e)
if KF:
    keys.append(KF)
print("QA keys:", [("****-" + k[-4:]) for k in keys], "free minted:", bool(KF))

D1, D2, DF = (rg.make_dev() for _ in range(3))

# ---- free user without a licence
s, b, _h, _dt = rg.req("GET", rg.PUB + "/")
rec("free_anon", "home_200", s == 200, status=s)
s, b, _h, _dt = rg.req("GET", rg.PUB + "/api/update.json")
rec("free_anon", "update_200", s == 200, status=s)
s, b, _h, _dt = rg.req("GET", rg.PUB + "/api/fo/health")
rec("free_anon", "fo_health_200", s == 200 and '"ok":true' in b.replace(" ", ""), status=s)
s, b, _h, _dt = rg.pro_call("voice", "", D1, None)
rec("free_anon", "pro_voice_no_key_refused", s == 403, status=s, err=err_of(b))

# ---- free plan user
if KF:
    s, b, _h, _dt = rg.activate(KF, DF)
    rec("free_user", "activate_free_key_200", s == 200, status=s)
    tok = json.loads(b).get("token", "") if s == 200 else ""
    nonce = json.loads(b).get("next_nonce", "") if s == 200 else ""
    s, b, _h, _dt = rg.verify(KF, DF, nonce) if nonce else (-1, "", {}, 0)
    rec("free_user", "verify_free_key_200", s == 200, status=s)
    s, b, _h, _dt = rg.get_grant(KF, DF)
    rec("free_user", "grant_free_key_refused", s == 403, status=s, err=err_of(b))
    s, b, _h, _dt = rg.pro_call("voice", KF, DF, None, tok)
    rec("free_user", "pro_voice_free_key_refused", s == 403, status=s, err=err_of(b))
    s, b, _h, _dt = rg.req("GET", rg.ADMIN + "/api/licence/flags", headers={"X-Licence-Key": KF, "X-Device-Public-Key": DF["pub"]})
    rec("free_user", "flags_free_key_200_free_plan", s == 200 and json.loads(b).get("plan") == "free", status=s,
        plan=(json.loads(b).get("plan") if s == 200 else ""))

# ---- pro user
s, b, _h, _dt = rg.activate(K, D1)
j = json.loads(b) if s == 200 else {}
tok, nonce = j.get("token", ""), j.get("next_nonce", "")
rec("pro_user", "activate_pro_key_200", s == 200 and tok.startswith("ORL1."), status=s)
s, b, _h, _dt = rg.verify(K, D1, nonce) if nonce else (-1, "", {}, 0)
rec("pro_user", "verify_pro_key_200", s == 200, status=s)
# patched client scenario: valid Pro key + proof, no grant header (required mode)
s, b, _h, _dt = rg.pro_call("voice", K, D1, None, tok)
rec("patch_client", "legacy_no_grant_voice_refused", s == 403 and err_of(b) == "grant_required", status=s, err=err_of(b))
s, b, _h, _dt = rg.pro_call("sync", K, D1, None, tok)
rec("patch_client", "legacy_no_grant_sync_refused", s == 403 and err_of(b) == "grant_required", status=s, err=err_of(b))
s, b, _h, _dt = rg.pro_call("fo", K, D1, None, tok)
rec("patch_client", "legacy_no_grant_fo_refused", s == 403 and err_of(b) == "grant_required", status=s, err=err_of(b))
# fresh grant
s, b, hdr, _dt = rg.get_grant(K, D1)
grant = json.loads(b).get("grant", "") if s == 200 else ""
rec("pro_user", "grant_issue_200", s == 200 and grant.startswith("ORP1."), status=s,
    ttl=(json.loads(b).get("ttl") if s == 200 else None))
s, b, _h, _dt = rg.pro_call("voice", K, D1, grant, tok)
rec("pro_user", "voice_with_grant_200", s == 200, status=s)
s, b, _h, _dt = rg.pro_call("sync", K, D1, grant, tok)
rec("pro_user", "sync_with_grant_200", s == 200, status=s)
s, b, _h, _dt = rg.pro_call("roadmap", K, D1, grant, tok)
rec("pro_user", "roadmap_with_grant_200", s == 200, status=s)
s, b, _h, _dt = rg.pro_call("fo", K, D1, grant, tok)
rec("pro_user", "fo_with_grant_200", s == 200, status=s, reply_ok=('"ok":true' in b.replace(" ", "")))

# ---- attack: forge grant
parts = grant.split(".")
try:
    payload = json.loads(b64u_dec(parts[1]))
    forged = dict(payload)
    forged["seat"] = 99
    bad = "ORP1." + rg.b64u(json.dumps(forged, separators=(",", ":")).encode()) + "." + parts[2]
except Exception:
    bad = grant
s, b, _h, _dt = rg.pro_call("voice", K, D1, bad, tok)
rec("forge", "grant_payload_tampered_refused", s == 403 and err_of(b) == "bad_grant", status=s, err=err_of(b))
s, b, _h, _dt = rg.pro_call("voice", K, D1, grant[:-4] + ("AAAA" if not grant.endswith("AAAA") else "BBBB"), tok)
rec("forge", "grant_signature_tampered_refused", s == 403 and err_of(b) == "bad_grant", status=s, err=err_of(b))
s, b, _h, _dt = rg.pro_call("voice", K, D1, "ORP1." + rg.b64u(b'{"typ":"grant","v":1}') + ".", tok)
rec("forge", "grant_empty_signature_refused", s == 403 and err_of(b) == "bad_grant", status=s, err=err_of(b))
s, b, _h, _dt = rg.pro_call("voice", K, D1, grant, tok)
rec("replay", "same_grant_reuse_device_bound", s == 200, status=s,
    note="expected: token is reusable up to its 300 s TTL on the bound device")
# replay of /grant proof nonce (activate D2 first)
rg.activate(K, D2)
ts = str(int(time.time()))
nonce_g = rg.b64u(os.urandom(18))
msg = ("OR-Grant\n" + K.upper() + "\n" + D2["pub"] + "\n" + ts + "\n" + nonce_g).encode()
body = {"key": K, "device_public_key": D2["pub"], "timestamp": ts, "nonce": nonce_g, "signature": rg.sign(D2["priv"], msg)}
s1, b1, _h, _dt = rg.req("POST", rg.ADMIN + "/api/licence/grant", body)
s2, b2, _h, _dt = rg.req("POST", rg.ADMIN + "/api/licence/grant", body)
rec("replay", "grant_proof_nonce_replay_refused", s1 == 200 and s2 == 409 and err_of(b2) == "replayed",
    first=s1, second=s2, err=err_of(b2))
# replay of /verify nonce
s, b, _h, _dt = rg.activate(K, D2)
nn = json.loads(b).get("next_nonce", "") if s == 200 else ""
s1, b1, _h, _dt = rg.verify(K, D2, nn)
s2, b2, _h, _dt = rg.verify(K, D2, nn)
rec("replay", "verify_nonce_replay_refused", s1 == 200 and s2 == 409 and err_of(b2) == "bad_nonce",
    first=s1, second=s2, err=err_of(b2))
# attestation replay and counter rollback
s, b, _h, _dt = rg.challenge(K, D1)
jc = json.loads(b) if s == 200 else {}
jti = jc.get("jti", "")
s1, b1, _h, _dt = rg.attest(K, D1, jti, 1)
s2, b2, _h, _dt = rg.attest(K, D1, jti, 1)
rec("replay", "attest_challenge_replay_refused", s1 == 200 and s2 == 409 and err_of(b2) == "bad_challenge",
    first=s1, second=s2, err=err_of(b2))
s, b, _h, _dt = rg.challenge(K, D1)
jti2 = json.loads(b).get("jti", "")
s, b, _h, _dt = rg.attest(K, D1, jti2, 1)
rec("replay", "attest_counter_rollback_refused", s == 409 and err_of(b) == "counter_rollback", status=s, err=err_of(b))
# wrong device
s, b, _h, _dt = rg.pro_call("voice", K, D2, grant, tok)
rec("forge", "grant_on_other_device_refused", s == 403 and err_of(b) == "bad_grant", status=s, err=err_of(b))

# ---- brute force activation (LAST: fills the IP failure limiter for 10 min)
codes = []
for i in range(24):
    raw = "".join("0123456789ABCDEFGHJKMNPQRSTVWXYZ"[b % 32] for b in os.urandom(20))
    kb = "OR-" + "-".join(raw[i:i + 4] for i in range(0, 20, 4))
    s, b, _h, _dt = rg.activate(kb, rg.make_dev())
    codes.append(s)
    if s == 429:
        break
rec("brute_force", "activation_wrong_keys_rate_limited",
    403 in codes and codes[-1] == 429 and codes.count(429) >= 1,
    attempts=len(codes), locked_after=len(codes), codes=",".join(map(str, codes)))

# ---- cleanup
removed = rg.cleanup_keys(keys, cookie) if keys else {}
rec("cleanup", "qa_keys_removed", removed.get("qa_left", 1) == 0, removed=removed)

passed = sum(1 for r in res if r["ok"])
failed = len(res) - passed
print(f"=== REDTEAM SUMMARY passed={passed} failed={failed} ===")
OUT.write_text(json.dumps({"mode": "required", "passed": passed, "failed": failed, "checks": res}, indent=1), encoding="utf-8")
sys.exit(0 if failed == 0 else 1)
