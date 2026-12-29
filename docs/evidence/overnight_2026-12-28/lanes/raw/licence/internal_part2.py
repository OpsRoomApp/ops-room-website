"""Lane LICENCE-REDTEAM: internal retest - failure lockout, concurrent verify replay, clean timing."""
import base64, concurrent.futures, json, secrets, sys, time, http.client
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

K_MAIN = "OR-CKAG-A7KA-ZQZQ-CZMX-1R77-BA93-9NV8"
K3_REV = "OR-QACP-J8QA-ARPA-DSCT-XPWV-R4AR-RQST"
K_RL2 = sys.argv[1]
OUT = {"tests": [], "timings": {}}

def b64u(b): return base64.urlsafe_b64encode(b).rstrip(b"=").decode()
def b64u_dec(s): return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
def new_dev():
    p = ec.generate_private_key(ec.SECP256R1())
    return p, b64u(p.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo))
def sign(p, nonce): return b64u(p.sign(b64u_dec(nonce), ec.ECDSA(hashes.SHA256())))
def unk():
    return "OR-" + "-".join("".join(secrets.choice("0123456789ABCDEFGHJKMNPQRSTVWXYZ") for _ in range(4)) for _ in range(6))

def req(method, path, body=None, headers=None, ip="198.51.100.1", timeout=20):
    h = {"X-Real-IP": ip, "User-Agent": "OpsRoomQA-internal/1.0", "X-Forwarded-Proto": "https"}
    if headers: h.update(headers)
    data = json.dumps(body).encode() if body is not None else None
    if data: h["Content-Type"] = "application/json"
    c = http.client.HTTPConnection("127.0.0.1", 8000, timeout=timeout)
    t0 = time.time()
    try:
        c.request(method, path, body=data, headers=h)
        r = c.getresponse(); b = r.read(); ms = (time.time() - t0) * 1000
        try: p = json.loads(b.decode("utf-8"))
        except Exception: p = {"_text": b[:200].decode("utf-8", "replace")}
        return r.status, p, ms
    except Exception as e:
        return -1, {"_error": repr(e)}, (time.time() - t0) * 1000
    finally:
        c.close()

def add(name, ok, **extra):
    e = {"test": name, "ok": ok}; e.update(extra); OUT["tests"].append(e)
    print(("PASS" if ok else "FAIL"), name, extra, flush=True)

# Test A: failure lockout with 20 DISTINCT unknown keys from one IP
ipB = "203.0.113.166"
sts = []
for i in range(20):
    s, b, ms = req("POST", "/api/licence/activate", {"key": unk(), "device_public_key": new_dev()[1]}, ip=ipB)
    sts.append(s)
add("20 distinct unknown-key failures", sts.count(403) == 20, codes={str(c): sts.count(c) for c in set(sts)})
priv, pk = new_dev()
s, b, ms = req("POST", "/api/licence/activate", {"key": K_RL2, "device_public_key": pk}, ip=ipB)
add("valid request from locked IP -> 429", s == 429 and b.get("error") == "rate_limited", status=s, body={k: b.get(k) for k in ("ok", "error")})
s, b, ms = req("POST", "/api/licence/activate", {"key": K_RL2, "device_public_key": pk}, ip="203.0.113.167")
add("valid request from another IP -> 200", s == 200, status=s, body={k: b.get(k) for k in ("ok", "error")})
# wait not needed; fresh IP for concurrency: key K_RL2 has 1 activate used. Do 8 concurrent verify from new IP.
nxt = b.get("next_nonce") if s == 200 else ""
if not nxt:
    s, b, ms = req("POST", "/api/licence/activate", {"key": K_RL2, "device_public_key": pk}, ip="203.0.113.168")
    nxt = b.get("next_nonce")
sig = sign(priv, nxt)
ipC = "203.0.113.168"
def v(_):
    return req("POST", "/api/licence/verify", {"key": K_RL2, "device_public_key": pk, "nonce": nxt, "signature": sig}, ip=ipC)[0]
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
    vc = list(ex.map(v, range(8)))
add("concurrent verify same nonce x8 (fresh key/IP)", vc.count(200) == 1 and vc.count(409) == 7, codes={str(c): vc.count(c) for c in set(vc)})

# Test B: clean timing, distinct unknown key per sample, fresh IP per group
def timeit(label, n, ip, fn):
    xs = []; sts = []
    for _ in range(n):
        s, b, ms = fn(ip); xs.append(round(ms, 1)); sts.append(s); time.sleep(0.1)
    xs.sort()
    t = {"label": label, "n": n, "statuses": sorted(set(sts)), "min_ms": xs[0], "median_ms": xs[len(xs) // 2], "max_ms": xs[-1]}
    OUT["timings"][label] = t
    print("TIMING", t, flush=True)
    return t

tu = timeit("unknown key activate (distinct keys)", 12, "203.0.113.201", lambda ip: req("POST", "/api/licence/activate", {"key": unk(), "device_public_key": new_dev()[1]}, ip=ip))
tr = timeit("revoked key activate", 12, "203.0.113.202", lambda ip: req("POST", "/api/licence/activate", {"key": K3_REV, "device_public_key": new_dev()[1]}, ip=ip))
tm = timeit("missing key field", 12, "203.0.113.203", lambda ip: req("POST", "/api/licence/activate", {"device_public_key": new_dev()[1]}, ip=ip))
print("timing medians: unknown", tu["median_ms"], "revoked", tr["median_ms"], "malformed", tm["median_ms"], flush=True)

# also total request count for the container's request log? nothing.
json.dump(OUT, open("/tmp/licence_internal2_out.json", "w"), indent=1)
fails = [t for t in OUT["tests"] if not t["ok"]]
print(f"\nINTERNAL2: {len(OUT['tests'])-len(fails)}/{len(OUT['tests'])} passed")
for f in fails: print("FAILED:", f)
