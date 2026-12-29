import base64, json, os, time, urllib.request, urllib.error, ssl
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519

BASE = os.environ.get("LIC_BASE", "https://admin.opsroom.live")
UA = "OpsRoomQA/1.0"

def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()

def b64u_dec(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))

def new_device():
    priv = ec.generate_private_key(ec.SECP256R1())
    der = priv.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return priv, b64u(der)

def sign_nonce(priv, nonce_b64u):
    return b64u(priv.sign(b64u_dec(nonce_b64u), ec.ECDSA(hashes.SHA256())))

def req(method, path, body=None, headers=None, raw=None, timeout=20, base=None):
    url = (base or BASE) + path
    h = {"User-Agent": UA}
    if headers:
        h.update(headers)
    data = None
    if raw is not None:
        data = raw if isinstance(raw, bytes) else raw.encode()
    elif body is not None:
        data = json.dumps(body).encode()
        h.setdefault("Content-Type", "application/json")
    r = urllib.request.Request(url, data=data, headers=h, method=method)
    t0 = time.time()
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            b = resp.read()
            ms = (time.time() - t0) * 1000
            try:
                parsed = json.loads(b.decode("utf-8"))
            except Exception:
                parsed = {"_text": b[:300].decode("utf-8", "replace")}
            return resp.status, parsed, ms, dict(resp.headers)
    except urllib.error.HTTPError as e:
        b = e.read()
        ms = (time.time() - t0) * 1000
        try:
            parsed = json.loads(b.decode("utf-8"))
        except Exception:
            parsed = {"_text": b[:300].decode("utf-8", "replace")}
        return e.code, parsed, ms, dict(e.headers)
    except Exception as e:
        ms = (time.time() - t0) * 1000
        return -1, {"_error": repr(e)}, ms, {}

def parse_token(tok):
    parts = tok.split(".")
    assert parts[0] == "ORL1" and len(parts) == 3
    payload = json.loads(b64u_dec(parts[1]))
    return parts, payload

def verify_token_sig(tok, pub_b64u):
    parts = tok.split(".")
    pub = ed25519.Ed25519PublicKey.from_public_bytes(b64u_dec(pub_b64u))
    pub.verify(b64u_dec(parts[2]), parts[1].encode("ascii"))
    return True
