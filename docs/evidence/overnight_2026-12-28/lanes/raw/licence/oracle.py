import base64, json, time, http.client
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
def b64u(b): return base64.urlsafe_b64encode(b).rstrip(b"=").decode()
def dev():
    p = ec.generate_private_key(ec.SECP256R1())
    return b64u(p.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo))
def req(path, body, ip):
    c = http.client.HTTPConnection("127.0.0.1", 8000, timeout=15)
    c.request("POST", path, body=json.dumps(body).encode(), headers={"X-Real-IP": ip, "Content-Type": "application/json", "X-Forwarded-Proto": "https"})
    r = c.getresponse(); b = r.read(); c.close()
    try: return r.status, json.loads(b)
    except Exception: return r.status, b[:120]
UNK = "OR-0000-0000-0000-0000-0000-0000-0000"
ACTIVE_OLD_TEST = "OR-" + "7JBN"  # placeholder; use masked lookup below
import sqlite3
con = sqlite3.connect("file:/opt/opsroom-licences/licences.sqlite3?mode=ro", uri=True)
row = con.execute("SELECT licence_key FROM licences WHERE licence_key LIKE '%-7JBN'").fetchone()
con.close()
active = row[0]
for label, key, ip in [("unknown key", UNK, "203.0.113.211"), ("active key (old test key 7JBN), random device", active, "203.0.113.212"), ("revoked test key, random device", "OR-QACP-J8QA-ARPA-DSCT-XPWV-R4AR-RQST", "203.0.113.213")]:
    s, b = req("/api/licence/verify", {"key": key, "device_public_key": dev(), "nonce": "A" * 43, "signature": "AAAA"}, ip)
    print(label, "->", s, {k: b.get(k) for k in ("ok", "error")} if isinstance(b, dict) else b)
