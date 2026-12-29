"""Lane LICENCE-REDTEAM: Part C - revoked vs unknown indistinguishability, token replay after revoke."""
import json, os, re, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from live_common import *

K3 = "OR-QACP-J8QA-ARPA-DSCT-XPWV-R4AR-RQST"   # revoked
K4 = "OR-4ZB0-MGJ7-2X0C-FBYG-JYRQ-TWT8-7RBN"   # revoked
UNK = "OR-0000-0000-0000-0000-0000-0000-0000"   # absent, valid format
UNK_LEGACY = "OR-ZZZZ-ZZZZ-ZZZZ-ZZZZ"           # absent, legacy format
results = []

def rec(name, status, body, ms, expect=None):
    ok = (expect is None) or (status == expect)
    short = {k: b for k, b in (body.items() if isinstance(body, dict) else []) if k in ("ok", "error", "released_seat")}
    results.append({"test": name, "status": status, "ms": round(ms, 1), "expect": expect, "ok": ok, "body": short})
    print(f"{'PASS' if ok else 'FAIL'} {name}: {status} {short} {ms:.0f}ms", flush=True)
    return ok

# token for K4 captured in part_b.log (before revoke)
tok = ""
for line in open(os.path.join(os.path.dirname(__file__), "part_b.log"), encoding="utf-8", errors="replace"):
    if "K4 activate D3" in line:
        m = re.search(r"ORL1\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", line)
        if m:
            tok = m.group(0)
print("token captured for K4 D3:", bool(tok), flush=True)
if tok:
    s, b, ms, _ = req("POST", "/api/fo/chat", {"text": "hi", "stream": False}, headers={"X-Opsroom-Licence": tok})
    ok = s == 403 and b.get("error") == "revoked"
    results.append({"test": "FO chat token after revoke refused", "status": s, "ok": ok, "body": b})
    print(("PASS" if ok else "FAIL"), "FO token after revoke:", s, b, flush=True)
    s, b, ms, _ = req("POST", "/api/fo/chat", {"text": "hi", "stream": False}, headers={"Authorization": "Bearer " + tok})
    ok = s == 403 and b.get("error") == "revoked"
    results.append({"test": "FO chat Bearer token after revoke refused", "status": s, "ok": ok, "body": b})
    print(("PASS" if ok else "FAIL"), "FO Bearer after revoke:", s, b, flush=True)

# K4 revoked: verify/activate/flags/deactivate all 403 revoked
d = new_device()
s, b, ms, _ = req("POST", "/api/licence/verify", {"key": K4, "device_public_key": d[1], "nonce": "A" * 43, "signature": "AAAA"})
rec("K4 verify after revoke", s, b, ms, 403)
s, b, ms, _ = req("POST", "/api/licence/activate", {"key": K4, "device_public_key": new_device()[1]})
rec("K4 activate after revoke", s, b, ms, 403)
s, b, ms, _ = req("GET", "/api/licence/flags", headers={"X-Licence-Key": K4, "X-Device-Public-Key": d[1]})
rec("K4 flags after revoke", s, b, ms, 403)
s, b, ms, _ = req("POST", "/api/licence/deactivate", {"key": K4, "device_public_key": d[1]})
rec("K4 deactivate after revoke", s, b, ms, 403)

# K3 revoked
d3 = new_device()
s, b, ms, _ = req("POST", "/api/licence/verify", {"key": K3, "device_public_key": d3[1], "nonce": "A" * 43, "signature": "AAAA"})
rec("K3 verify after revoke", s, b, ms, 403)
s, b, ms, _ = req("POST", "/api/licence/activate", {"key": K3, "device_public_key": new_device()[1]})
rec("K3 activate after revoke", s, b, ms, 403)

# unknown key: same 403 revoked everywhere (no existence leak)
bodies = {}
for ep, method, body, hdr in [
    ("activate", "POST", {"key": UNK, "device_public_key": d[1]}, None),
    ("verify", "POST", {"key": UNK, "device_public_key": d[1], "nonce": "A" * 43, "signature": "AAAA"}, None),
    ("deactivate", "POST", {"key": UNK, "device_public_key": d[1]}, None),
    ("flags", "GET", None, {"X-Licence-Key": UNK, "X-Device-Public-Key": d[1]}),
]:
    s, b, ms, _ = req(method, "/api/licence/" + ep, body, headers=hdr)
    bodies[ep] = (s, b)
    rec(f"unknown key {ep}", s, b, ms, 403)
s, b, ms, _ = req("POST", "/api/licence/activate", {"key": UNK_LEGACY, "device_public_key": new_device()[1]})
rec("unknown legacy-format key activate", s, b, ms, 403)

# timing: unknown vs revoked vs active-but-bad vs malformed
def timeit(label, n, fn):
    xs = []
    for _ in range(n):
        s, b, ms, _ = fn()
        xs.append((s, round(ms, 1)))
        time.sleep(0.3)
    xs_sorted = sorted(x[1] for x in xs)
    print(f"TIMING {label}: n={n} statuses={sorted(set(x[0] for x in xs))} min={xs_sorted[0]} med={xs_sorted[len(xs_sorted)//2]} max={xs_sorted[-1]}", flush=True)
    return {"label": label, "n": n, "statuses": sorted(set(x[0] for x in xs)), "min_ms": xs_sorted[0], "median_ms": xs_sorted[len(xs_sorted) // 2], "max_ms": xs_sorted[-1]}

timings = []
timings.append(timeit("unknown key activate", 6, lambda: req("POST", "/api/licence/activate", {"key": UNK, "device_public_key": new_device()[1]})))
timings.append(timeit("revoked key activate", 6, lambda: req("POST", "/api/licence/activate", {"key": K4, "device_public_key": new_device()[1]})))
timings.append(timeit("missing field (no key)", 6, lambda: req("POST", "/api/licence/activate", {"device_public_key": new_device()[1]})))

json.dump({"results": results, "timings": timings}, open(os.path.join(os.path.dirname(__file__), "part_c_results.json"), "w"), indent=1)
fails = [r for r in results if not r["ok"]]
print(f"\nPART C: {len(results)-len(fails)}/{len(results)} passed")
for f in fails:
    print("FAILED:", f)
