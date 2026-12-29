"""Lane LICENCE-REDTEAM: internal matrix against live admin-api (127.0.0.1:8000) with synthetic X-Real-IP per case.
Runs inside opsroom-admin-api container via stdin. Never touches real customer keys."""
import base64, concurrent.futures, json, sys, time, urllib.request, urllib.error, http.client
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, rsa

HOST, PORT = "127.0.0.1", 8000
K_MAIN = "OR-CKAG-A7KA-ZQZQ-CZMX-1R77-BA93-9NV8"   # active test key (18+ h left)
K_RACE = "OR-SX97-7HPR-M4TE-2TV1-TQJG-C70K-38XS"   # active, 6 seats full
K_REV = "OR-4ZB0-MGJ7-2X0C-FBYG-JYRQ-TWT8-7RBN"    # revoked
K3_REV = "OR-QACP-J8QA-ARPA-DSCT-XPWV-R4AR-RQST"   # revoked
K_RL = sys.argv[1] if len(sys.argv) > 1 else ""     # fresh rate-limit key
UNK = "OR-0000-0000-0000-0000-0000-0000-0000"
UNK_LEGACY = "OR-ZZZZ-ZZZZ-ZZZZ-ZZZZ"
OUT = {"tests": [], "timings": {}}

def b64u(b): return base64.urlsafe_b64encode(b).rstrip(b"=").decode()
def b64u_dec(s): return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
def new_dev():
    p = ec.generate_private_key(ec.SECP256R1())
    return p, b64u(p.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo))
def sign(p, nonce): return b64u(p.sign(b64u_dec(nonce), ec.ECDSA(hashes.SHA256())))

def req(method, path, body=None, headers=None, raw=None, timeout=20, ip="198.51.100.1", ctype="application/json"):
    h = {"X-Real-IP": ip, "User-Agent": "OpsRoomQA-internal/1.0", "X-Forwarded-Proto": "https"}
    if headers: h.update(headers)
    data = None
    if raw is not None:
        data = raw if isinstance(raw, bytes) else raw.encode()
        h.setdefault("Content-Type", ctype)
    elif body is not None:
        data = json.dumps(body).encode(); h.setdefault("Content-Type", ctype)
    c = http.client.HTTPConnection(HOST, PORT, timeout=timeout)
    t0 = time.time()
    try:
        c.request(method, path, body=data, headers=h)
        r = c.getresponse(); b = r.read(); ms = (time.time() - t0) * 1000
        try: p = json.loads(b.decode("utf-8"))
        except Exception: p = {"_text": b[:200].decode("utf-8", "replace"), "_len": len(b)}
        return r.status, p, ms, dict(r.getheaders())
    except Exception as e:
        return -1, {"_error": repr(e)}, (time.time() - t0) * 1000, {}
    finally:
        c.close()

def rec(name, status, body, ms, expect=None, extra=None):
    ok = (expect is None) or (status == expect)
    short = {k: v for k, v in (body.items() if isinstance(body, dict) else []) if k in ("ok", "error", "detail")}
    e = {"test": name, "status": status, "ms": round(ms, 1), "expect": expect, "ok": ok, "body": short}
    if extra: e.update(extra)
    OUT["tests"].append(e)
    print(("PASS" if ok else "FAIL"), name, "->", status, short, f"{ms:.0f}ms", extra or "", flush=True)
    return ok

# ---------------- 1. input / malformed matrix (unique synthetic IP per case) ----------------
d = new_dev()
ipn = 10
def nip():
    global ipn
    ipn += 1
    return f"198.51.{100 + ipn // 250}.{ipn % 250 + 1}"

cases = []
cases.append(("activate invalid json", "POST", "/api/licence/activate", None, None, b"{not json", "application/json", 400))
cases.append(("activate empty body", "POST", "/api/licence/activate", None, None, b"", "application/json", 400))
cases.append(("activate html content-type", "POST", "/api/licence/activate", None, None, b"<html>hi</html>", "text/html", 400))
cases.append(("activate json array", "POST", "/api/licence/activate", None, None, b'[{"key":"x"}]', "application/json", 400))
cases.append(("activate json string", "POST", "/api/licence/activate", None, None, b'"hello"', "application/json", 400))
cases.append(("activate null json", "POST", "/api/licence/activate", None, None, b"null", "application/json", 400))
cases.append(("activate 1MB body", "POST", "/api/licence/activate", None, None, b'{"key":"' + b"A" * (1024 * 1024) + b'"}', "application/json", None))
cases.append(("activate 5MB body", "POST", "/api/licence/activate", None, None, b'{"key":"' + b"A" * (5 * 1024 * 1024) + b'"}', "application/json", None))
cases.append(("activate deeply nested json", "POST", "/api/licence/activate", None, None, (b"[" * 2000 + b"]" * 2000), "application/json", None))
cases.append(("activate invalid utf8", "POST", "/api/licence/activate", None, None, b'{"key":"\xff\xfe"}', "application/json", None))
cases.append(("activate key number", "POST", "/api/licence/activate", {"key": 123, "device_public_key": d[1]}, None, None, None, None))
cases.append(("activate key null", "POST", "/api/licence/activate", {"key": None, "device_public_key": d[1]}, None, None, None, None))
cases.append(("activate key list", "POST", "/api/licence/activate", {"key": [K_MAIN], "device_public_key": d[1]}, None, None, None, None))
cases.append(("activate key 10k chars", "POST", "/api/licence/activate", {"key": "OR-" + "A" * 10000, "device_public_key": d[1]}, None, None, None, None))
cases.append(("activate key unicode", "POST", "/api/licence/activate", {"key": "OR-ТЕСТ-ТЕСТ-ТЕСТ-ТЕСТ", "device_public_key": d[1]}, None, None, None, None))
cases.append(("activate key sqli", "POST", "/api/licence/activate", {"key": "' OR 1=1 --", "device_public_key": d[1]}, None, None, None, None))
cases.append(("activate key valid format unknown", "POST", "/api/licence/activate", {"key": UNK, "device_public_key": d[1]}, None, None, None, 403))
cases.append(("activate legacy unknown", "POST", "/api/licence/activate", {"key": UNK_LEGACY, "device_public_key": d[1]}, None, None, None, 403))
cases.append(("activate device key missing", "POST", "/api/licence/activate", {"key": K_MAIN}, None, None, None, None))
cases.append(("activate device key garbage", "POST", "/api/licence/activate", {"key": K_MAIN, "device_public_key": "not-a-key"}, None, None, None, None))
cases.append(("activate device key RSA", "POST", "/api/licence/activate", {"key": K_MAIN, "device_public_key": b64u(rsa.generate_private_key(public_exponent=65537, key_size=2048).public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo))}, None, None, None, None))
cases.append(("activate device key Ed25519", "POST", "/api/licence/activate", {"key": K_MAIN, "device_public_key": b64u(ed25519.Ed25519PrivateKey.generate().public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))}, None, None, None, None))
cases.append(("activate device key wrong type", "POST", "/api/licence/activate", {"key": K_MAIN, "device_public_key": 55}, None, None, None, None))
cases.append(("activate device key 5k chars", "POST", "/api/licence/activate", {"key": K_MAIN, "device_public_key": "A" * 5000}, None, None, None, None))
cases.append(("verify missing nonce", "POST", "/api/licence/verify", {"key": K_MAIN, "device_public_key": d[1]}, None, None, None, 400))
cases.append(("verify missing signature", "POST", "/api/licence/verify", {"key": K_MAIN, "device_public_key": d[1], "nonce": "A" * 43}, None, None, None, 400))
cases.append(("verify nonce number", "POST", "/api/licence/verify", {"key": K_MAIN, "device_public_key": d[1], "nonce": 1, "signature": "AAAA"}, None, None, None, 400))
cases.append(("verify signature list", "POST", "/api/licence/verify", {"key": K_MAIN, "device_public_key": d[1], "nonce": "A" * 43, "signature": ["x"]}, None, None, None, 400))
cases.append(("verify huge nonce", "POST", "/api/licence/verify", {"key": K_MAIN, "device_public_key": d[1], "nonce": "A" * 5000, "signature": "AAAA"}, None, None, None, None))
cases.append(("verify unknown key", "POST", "/api/licence/verify", {"key": UNK, "device_public_key": d[1], "nonce": "A" * 43, "signature": "AAAA"}, None, None, None, 403))
cases.append(("deactivate unknown key", "POST", "/api/licence/deactivate", {"key": UNK, "device_public_key": d[1]}, None, None, None, 403))
cases.append(("deactivate missing device", "POST", "/api/licence/deactivate", {"key": K_MAIN}, None, None, None, 400))
cases.append(("flags no headers", "GET", "/api/licence/flags", None, None, None, None, 400))
cases.append(("flags unknown key", "GET", "/api/licence/flags", None, {"X-Licence-Key": UNK, "X-Device-Public-Key": d[1]}, None, None, 403))
cases.append(("flags bad header types", "GET", "/api/licence/flags", None, {"X-Licence-Key": K_MAIN, "X-Device-Public-Key": "zz"}, None, None, None))
cases.append(("GET on activate", "GET", "/api/licence/activate", None, None, None, None, 405))
cases.append(("POST on flags", "POST", "/api/licence/flags", {"x": 1}, None, None, None, 405))
cases.append(("PUT on activate", "PUT", "/api/licence/activate", {"x": 1}, None, None, None, 405))
cases.append(("activate http proto header", "POST", "/api/licence/activate", {"key": K_MAIN, "device_public_key": d[1]}, {"X-Forwarded-Proto": "http"}, None, None, 403))

for name, method, path, body, hdrs, raw, ctype, expect in cases:
    ip = nip()
    h = dict(hdrs or {})
    s, b, ms, rh = req(method, path, body, h, raw, ip=ip, ctype=ctype or "application/json")
    ok = True if expect is None else (s == expect)
    if expect is None:
        ok = s in (400, 403, 405, 413, 422) and "_error" not in b
    e = {"test": name, "status": s, "ms": round(ms, 1), "expect": expect if expect is not None else "4xx", "ok": ok, "body": {k: v for k, v in b.items() if k in ("ok", "error", "detail")} if isinstance(b, dict) else b}
    OUT["tests"].append(e)
    print(("PASS" if ok else "FAIL"), name, "->", s, str(e["body"])[:120], f"{ms:.0f}ms", flush=True)

# ---------------- 2. timing: unknown vs revoked vs missing (different synthetic IPs per group) ----
def timeit(label, n, ip, fn):
    xs = []; sts = []
    for _ in range(n):
        s, b, ms, _ = fn(ip)
        xs.append(round(ms, 1)); sts.append(s)
        time.sleep(0.15)
    xs.sort()
    t = {"label": label, "n": n, "statuses": sorted(set(sts)), "min_ms": xs[0], "median_ms": xs[len(xs) // 2], "max_ms": xs[-1], "all_ms": xs}
    OUT["timings"][label] = t
    print("TIMING", label, "statuses", t["statuses"], "min", t["min_ms"], "med", t["median_ms"], "max", t["max_ms"], flush=True)

timeit("unknown key activate", 15, "203.0.113.10", lambda ip: req("POST", "/api/licence/activate", {"key": UNK, "device_public_key": new_dev()[1]}, ip=ip))
timeit("revoked key activate", 15, "203.0.113.11", lambda ip: req("POST", "/api/licence/activate", {"key": K_REV, "device_public_key": new_dev()[1]}, ip=ip))
timeit("missing key field", 15, "203.0.113.12", lambda ip: req("POST", "/api/licence/activate", {"device_public_key": new_dev()[1]}, ip=ip))
timeit("expired-format unknown verify", 15, "203.0.113.13", lambda ip: req("POST", "/api/licence/verify", {"key": UNK, "device_public_key": new_dev()[1], "nonce": "A" * 43, "signature": "AAAA"}, ip=ip))

# ---------------- 3. per-key / per-IP limit + failure lockout on K_RL ----------------
if K_RL:
    ipA = "203.0.113.50"
    priv, pk = new_dev()
    s, b, ms, _ = req("POST", "/api/licence/activate", {"key": K_RL, "device_public_key": pk}, ip=ipA)
    print("K_RL first activate:", s, {k: b.get(k) for k in ("ok", "error")}, flush=True)
    codes = []
    for i in range(24):
        s, b, ms, _ = req("POST", "/api/licence/activate", {"key": K_RL, "device_public_key": pk}, ip=ipA)
        codes.append(s)
    first429 = codes.index(429) + 1 if 429 in codes else None
    st = {"test": "per-key limit 24 same-device activates", "first_429_at_request": first429, "codes": {str(c): codes.count(c) for c in set(codes)}, "ok": first429 == 21 or first429 == 20}
    OUT["tests"].append(st)
    print(("PASS" if st["ok"] else "FAIL"), "per-key limit:", st, flush=True)
    # another IP can still use the key (per-IP limit is separate; key is now blocked for the key limiter window)
    s, b, ms, _ = req("POST", "/api/licence/activate", {"key": K_RL, "device_public_key": pk}, ip="203.0.113.51")
    st2 = {"test": "second IP after key limiter tripped", "status": s, "body": {k: b.get(k) for k in ("ok", "error")}, "ok": s == 429}
    OUT["tests"].append(st2)
    print(("PASS" if st2["ok"] else "FAIL"), "second IP while key limited:", s, b.get("error"), flush=True)

    # failure lockout: 20 failures on one IP, then valid request from same IP -> 429
    ipB = "203.0.113.60"
    for i in range(20):
        req("POST", "/api/licence/activate", {"key": UNK, "device_public_key": new_dev()[1]}, ip=ipB)
    s, b, ms, _ = req("POST", "/api/licence/activate", {"key": K_MAIN, "device_public_key": new_dev()[1]}, ip=ipB)
    st3 = {"test": "failure lockout: valid request after 20 failures same IP", "status": s, "body": {k: b.get(k) for k in ("ok", "error")}, "ok": s == 429 and b.get("error") == "rate_limited"}
    OUT["tests"].append(st3)
    print(("PASS" if st3["ok"] else "FAIL"), "lockout after 20 failures:", s, b.get("error"), flush=True)
    # other IP unaffected
    s, b, ms, _ = req("GET", "/api/licence/ping", ip="203.0.113.61")
    OUT["tests"].append({"test": "other IP unaffected", "ok": s == 200, "status": s})
    # per-IP limit (60/min) on one IP with distinct keys? use flags with bad key to count? Use same key valid activate? key-limited.
    # Use public-keys limiter (120/min):
    ipC = "203.0.113.70"
    codes = []
    for i in range(125):
        s, b, ms, _ = req("GET", "/api/licence/public-keys", ip=ipC)
        codes.append(s)
    first = codes.index(429) + 1 if 429 in codes else None
    st4 = {"test": "public-keys 125 burst", "first_429_at": first, "codes": {str(c): codes.count(c) for c in set(codes)}, "ok": first == 121}
    OUT["tests"].append(st4)
    print(("PASS" if st4["ok"] else "FAIL"), "public-keys limiter:", st4, flush=True)

# ---------------- 4. concurrent verify replay on K_MAIN ----------------
priv, pk = new_dev()
s, b, ms, _ = req("POST", "/api/licence/activate", {"key": K_MAIN, "device_public_key": pk}, ip="203.0.113.80")
if s == 200:
    nonce = b["next_nonce"]; sig = sign(priv, nonce)
    def v(_):
        return req("POST", "/api/licence/verify", {"key": K_MAIN, "device_public_key": pk, "nonce": nonce, "signature": sig}, ip="203.0.113.80")[0]
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        vc = list(ex.map(v, range(8)))
    st5 = {"test": "concurrent verify same nonce x8", "codes": {str(c): vc.count(c) for c in set(vc)}, "ok": vc.count(200) == 1 and vc.count(409) == 7}
    OUT["tests"].append(st5)
    print(("PASS" if st5["ok"] else "FAIL"), "concurrent verify replay:", st5, flush=True)
    # leave: deactivate this device
    s, b, ms, _ = req("POST", "/api/licence/deactivate", {"key": K_MAIN, "device_public_key": pk}, ip="203.0.113.80")
    print("cleanup K_MAIN device deactivate:", s, b.get("released_seat"), flush=True)

# ---------------- 5. token forgery against FO relay + licence_guard ----------------
s, b, ms, _ = req("GET", "/api/licence/public-keys", ip="203.0.113.90")
pub = b["active"]["public_key"]
def b64json(o): return b64u(json.dumps(o, separators=(",", ":")).encode())
now = int(time.time())
fake_payload = {"dk": "x", "exp": now + 3600, "flags": ["pro.first_officer", "pro.voice.cloud"], "iat": now, "kid": b["active"]["kid"],
                "lid": "lic_af2f58445e7376bb", "lexp": now + 7200, "plan": "pro", "seat": 1, "seats": 6, "v": 1}
p1 = b64json(fake_payload)
forge = {
    "alg_none": "ORL1." + p1 + ".",
    "hs256_pubkey": "ORL1." + p1 + "." + b64u(__import__("hmac").new(b"secret", b"ORL1." + p1.encode(), __import__("hashlib").sha256).digest()),
    "wrong_ed25519_sig": "ORL1." + p1 + "." + b64u(ed25519.Ed25519PrivateKey.generate().sign(b"ORL1." + p1.encode())),
    "garbage": "ORL1.aaa.bbb",
    "not_a_token": "hello",
}
for name, tok in forge.items():
    s, b2, ms, _ = req("POST", "/api/fo/chat", {"text": "hi", "stream": False}, {"X-Opsroom-Licence": tok}, ip="203.0.113.91")
    ok = s in (401, 403) and b2.get("ok") is False
    OUT["tests"].append({"test": "FO refuses forged token " + name, "status": s, "ok": ok, "body": {k: b2.get(k) for k in ("ok", "error")}})
    print(("PASS" if ok else "FAIL"), "FO forged", name, "->", s, b2.get("error"), flush=True)
s, b2, ms, _ = req("POST", "/api/fo/chat", {"text": "hi", "stream": False}, None, ip="203.0.113.92")
OUT["tests"].append({"test": "FO no token", "status": s, "ok": s == 401, "body": b2})
print(("PASS" if s == 401 else "FAIL"), "FO no token ->", s, b2.get("error"), flush=True)

# licence_guard on guarded routes with unknown/revoked/no-seat key (read-only endpoints)
for route in ("/api/sync/status", "/api/pro/", "/api/packs/manifest"):
    s1, b1, _, _ = req("GET", route, headers={"X-Licence-Key": UNK}, ip="203.0.113.93")
    s2, b2, _, _ = req("GET", route, headers={"X-Licence-Key": K_REV}, ip="203.0.113.94")
    OUT["tests"].append({"test": f"guard {route} unknown key", "status": s1, "body": {k: b1.get(k) for k in ("ok", "error")} if isinstance(b1, dict) else b1, "ok": s1 in (401, 403)})
    print("guard", route, "unknown ->", s1, str(b1)[:120], "| revoked ->", s2, str(b2)[:120], flush=True)

json.dump(OUT, open("/tmp/licence_internal_out.json", "w"), indent=1)
fails = [t for t in OUT["tests"] if not t.get("ok")]
print(f"\nINTERNAL: {len(OUT['tests'])-len(fails)}/{len(OUT['tests'])} passed")
for f in fails:
    print("FAILED:", f)
