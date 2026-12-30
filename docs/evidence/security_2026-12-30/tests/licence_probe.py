"""Controlled live probes of the OPS ROOM licence endpoints. No real keys."""
import base64, json, os, sys, time, datetime
import urllib.request, urllib.error
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import serialization

BASE = os.environ.get("SEC_BASE", "https://admin.opsroom.live")
OUT = os.path.join(os.path.dirname(__file__), "..", "requests", "20_licence_live.txt")

def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()

key = ec.generate_private_key(ec.SECP256R1())
der = key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
pub = b64u(der)
FAKE_KEY = "OR-AAAA-BBBB-CCCC-DDDD"

lines = []
def call(label, method, path, body=None, headers=None, raw=None):
    ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    url = BASE + path
    h = {"Accept": "application/json"}
    h.update(headers or {})
    data = None
    if raw is not None:
        data = raw
    elif body is not None:
        data = json.dumps(body).encode()
        h.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            status = r.status
            text = r.read(4000).decode("utf-8", "replace")
            rh = dict(r.headers)
    except urllib.error.HTTPError as e:
        status = e.code
        text = e.read(4000).decode("utf-8", "replace")
        rh = dict(e.headers)
    except Exception as e:
        status = "ERR"
        text = repr(e)
        rh = {}
    # never print full licence keys
    safe = text.replace(FAKE_KEY, "OR-AAAA-****-****-DDDD")
    lines.append(f"== {ts} {label}: {method} {path}\nstatus={status} retry_after={rh.get('Retry-After','')} ctype={rh.get('Content-Type','')}\nbody={safe[:900]}\n")

call("ping", "GET", "/api/licence/ping")
call("public-keys", "GET", "/api/licence/public-keys")
call("activate no key", "POST", "/api/licence/activate", {})
call("activate made-up key", "POST", "/api/licence/activate", {"key": FAKE_KEY, "device_public_key": pub})
call("activate bad json", "POST", "/api/licence/activate", raw=b"{not json", headers={"Content-Type": "application/json"})
call("activate wrong method", "GET", "/api/licence/activate")
call("activate oversized 70k", "POST", "/api/licence/activate", raw=b'{"x":"' + b"A" * 70000 + b'"}', headers={"Content-Type": "application/json"})
call("verify made-up key", "POST", "/api/licence/verify", {"key": FAKE_KEY, "device_public_key": pub, "nonce": b64u(b"x" * 16), "signature": b64u(b"y" * 64)})
call("deactivate made-up key", "POST", "/api/licence/deactivate", {"key": FAKE_KEY, "device_public_key": pub})
call("flags no headers", "GET", "/api/licence/flags")
call("flags made-up key", "GET", "/api/licence/flags", headers={"X-Licence-Key": FAKE_KEY, "X-Device-Public-Key": pub})
call("grant made-up key", "POST", "/api/licence/grant", {"key": FAKE_KEY, "device_public_key": pub, "timestamp": int(time.time()), "nonce": b64u(os.urandom(16)), "signature": b64u(b"z" * 64)})
call("integrity made-up key", "POST", "/api/licence/integrity", {"key": FAKE_KEY, "device_public_key": pub, "timestamp": int(time.time()), "nonce": b64u(os.urandom(16)), "signature": b64u(b"z" * 64), "report": {}})
call("data made-up key", "POST", "/api/licence/data", {"key": FAKE_KEY, "device_public_key": pub, "timestamp": int(time.time()), "nonce": b64u(os.urandom(16)), "signature": b64u(b"z" * 64), "dataset": "packs"})
call("attest challenge made-up key", "POST", "/api/licence/attest/challenge", {"key": FAKE_KEY, "device_public_key": pub})
call("telemetry made-up key", "POST", "/api/licence/telemetry", {"key": FAKE_KEY, "device_public_key": pub, "nonce": b64u(os.urandom(16)), "signature": b64u(b"z" * 64), "events": [{"type": "tamper"}]})
call("traversal public-keys", "GET", "/api/licence/public-keys/../../downloads/licenses.json")

text = "\n".join(lines)
open(OUT, "w", encoding="utf-8").write(text)
print(text)
