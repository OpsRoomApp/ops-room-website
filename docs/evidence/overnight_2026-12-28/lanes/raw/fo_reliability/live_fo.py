import base64, json, os, sys, time, urllib.request, urllib.error
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import serialization
KEY = [l.split(":",1)[1].strip() for l in open('mint.txt') if l.startswith('licence_key')][0]
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) opsroom-qa/1.0'
STATE = 'state.json'
def req(url, method='GET', data=None, token=None, timeout=30):
    body = json.dumps(data).encode() if data is not None else None
    r = urllib.request.Request(url, data=body, method=method, headers={'User-Agent': UA})
    if body is not None: r.add_header('Content-Type', 'application/json')
    if token: r.add_header('Authorization', 'Bearer ' + token)
    t = time.time()
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, resp.read().decode('utf-8', 'replace'), time.time() - t
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode('utf-8', 'replace'), time.time() - t
    except Exception as e:
        return -1, f"{type(e).__name__}: {e}", time.time() - t
st = json.load(open(STATE)) if os.path.exists(STATE) else {}
if not st.get('token'):
    priv = ec.generate_private_key(ec.SECP256R1())
    der = priv.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    pub = base64.urlsafe_b64encode(der).rstrip(b'=').decode()
    s, b, dt = req('https://admin.opsroom.live/api/licence/activate', 'POST', {'key': KEY, 'device_public_key': pub, 'app_version': '0.95.1'})
    d = json.loads(b); tok = d.get('token', '')
    print('activate', s, 'token', bool(tok), f'{dt:.2f}s')
    st = {'key': KEY, 'pub': pub, 'token': tok}
    json.dump(st, open(STATE, 'w'))
tok = st['token']
for i in range(2):
    s, b, dt = req('https://opsroom.live/api/fo/health')
    h = json.loads(b)
    print(f'health {i+1}: {s} {dt*1000:.0f}ms reachable={h.get("upstream_reachable")} ready={h.get("upstream_ready")} timeout={h.get("timeout_seconds")} model={h.get("model")}')
    time.sleep(0.3)
prompts = [
    "Say hello in one short sentence.",
    "What is the weather like today?",
    "Give me a short ops tip for departure.",
    "Are you ready for pushback?",
    "Tell me a short aviation joke.",
    "Say goodbye in one sentence.",
    "What should I check before takeoff?",
    "How is the ride at cruise?",
    "Remind me of the cabin secure phrase.",
    "One short line about staying ahead of the aircraft.",
]
ok = 0; rows = []
for i, p in enumerate(prompts):
    s, b, dt = req('https://opsroom.live/api/fo/chat', 'POST', {'text': p, 'history': []}, token=tok)
    ok += 1 if s == 200 else 0
    try:
        j = json.loads(b); rep = (j.get('reply') or '')[:70]; err = j.get('error', '')
    except Exception:
        rep = b[:70].replace('\n', ' '); err = ''
    rows.append({'i': i+1, 'status': s, 'ms': round(dt*1000), 'reply': rep, 'error': err})
    print(i+1, s, f'{dt:.2f}s', (rep or err or b[:60]).replace('\n', ' '))
    time.sleep(1.5)
print(f'FO_CHAT_OK {ok} of {len(prompts)}')
json.dump({'key': KEY, 'rows': rows, 'ok': ok, 'total': len(prompts), 'at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}, open('result_%s.json' % sys.argv[1] if len(sys.argv) > 1 else 'result.json', 'w'), indent=1)
