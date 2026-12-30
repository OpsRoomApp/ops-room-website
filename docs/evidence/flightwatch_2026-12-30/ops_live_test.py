"""Live request proof for /flightwatch and the Ops Room opt-in API.

Run from this folder:  python ops_live_test.py

Makes real HTTPS requests to https://opsroom.live, saves the returned PNGs,
headers and JSON evidence in this folder, and appends a timestamped log to
live_requests.log.  The token and code are masked and never written to disk.
The second callsign (OR456) is left live for the 2-minute quiet-drop check
(see ops_quiet_drop_check.py), which runs separately after 121 s.
"""

from __future__ import annotations

import json
import secrets
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

EV = Path(__file__).resolve().parent
BASE = "https://opsroom.live"
LOG = EV / "live_requests.log"
client = httpx.Client(timeout=40.0, follow_redirects=True)


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def log(msg: str) -> None:
    line = f"[{now()}] {msg}"
    print(line)
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def save_png(name: str, r: httpx.Response) -> None:
    (EV / name).write_bytes(r.content)
    hdrs = "\n".join(f"{k}: {v}" for k, v in r.headers.items()) + "\n"
    (EV / name.replace(".png", "_headers.txt")).write_text(hdrs, encoding="utf-8")
    log(
        f"GET /flightwatch -> HTTP {r.status_code}, {r.headers.get('content-type')}, "
        f"{len(r.content)} bytes, state={r.headers.get('x-flightwatch-state')}, "
        f"source={r.headers.get('x-flightwatch-source')}, "
        f"cache={r.headers.get('x-flightwatch-cache')}, "
        f"tiles_rendered={r.headers.get('x-flightwatch-tiles-rendered')}, "
        f"tiles_cached={r.headers.get('x-flightwatch-tiles-cached')}, "
        f"cc={r.headers.get('cache-control')}"
    )


rejections: list[dict] = []


def record_rejection(
    name: str, r: httpx.Response, expect_status: int, expect_error: str
) -> None:
    try:
        body = r.json()
    except Exception:
        body = {"raw": r.text[:120]}
    err = body.get("error") if isinstance(body, dict) else None
    field = body.get("field") if isinstance(body, dict) else None
    ok = r.status_code == expect_status and err == expect_error
    rejections.append(
        {
            "case": name,
            "status": r.status_code,
            "error": err,
            "field": field,
            "pass": ok,
        }
    )
    log(
        f"REJECT {name}: HTTP {r.status_code} error={err} field={field} -> "
        f"{'OK' if ok else 'MISMATCH'}"
    )


# 0. Refresh the live VATSIM map (also checks the airport-name fix).
r = client.get(
    f"{BASE}/flightwatch", params={"callsign": "BAW5", "v": int(time.time())}
)
save_png("live_BAW5_refreshed.png", r)
log(f"BAW5 refreshed state={r.headers.get('x-flightwatch-state')}")

device1 = secrets.token_hex(16)
device2 = secrets.token_hex(16)
other_device = secrets.token_hex(16)

# 1. Issue a pairing code for OR123.
r = client.post(
    f"{BASE}/api/flightwatch/optin/code",
    json={"device_id": device1, "callsign": "OR123"},
)
code = r.json().get("code", "")
log(
    f"POST /api/flightwatch/optin/code (OR123) -> HTTP {r.status_code}, "
    f"ok={r.json().get('ok')}, expires_in={r.json().get('expires_in')}, "
    f"code issued (masked)={code[:2]}**-**{code[-2:]}"
)
(EV / "optin_code_response.json").write_text(
    json.dumps(
        {k: ("<masked>" if k == "code" else v) for k, v in r.json().items()},
        indent=2,
    ),
    encoding="utf-8",
)

# 2. Rejection cases.
r = client.post(
    f"{BASE}/api/flightwatch/optin/claim",
    json={"code": "AAAA-BBBB", "device_id": device1},
)
record_rejection("claim unknown code", r, 403, "unknown_code")

r = client.post(
    f"{BASE}/api/flightwatch/optin/claim",
    json={"code": code, "device_id": other_device},
)
record_rejection("claim code from wrong machine", r, 403, "device_mismatch")

r = client.post(
    f"{BASE}/api/flightwatch/optin/claim",
    json={"code": code, "device_id": "not-a-device"},
)
record_rejection("claim with malformed device_id", r, 400, "invalid_field")

# 3. Claim with the correct machine.
r = client.post(
    f"{BASE}/api/flightwatch/optin/claim",
    json={"code": code, "device_id": device1},
)
token = r.json().get("token", "")
log(
    f"POST /api/flightwatch/optin/claim (OR123) -> HTTP {r.status_code}, "
    f"ok={r.json().get('ok')}, callsign={r.json().get('callsign')}, "
    f"token_prefix={token[:6]}..., expires_in={r.json().get('expires_in')}"
)
r = client.post(
    f"{BASE}/api/flightwatch/optin/claim",
    json={"code": code, "device_id": device1},
)
record_rejection("claim same code twice", r, 403, "code_used")

# 4. Position validation rejections.
valid = {
    "type": "A20N",
    "latitude": 51.4707,
    "longitude": -0.4543,
    "altitude_ft": 12000,
    "groundspeed_kt": 320,
    "heading_deg": 90,
    "departure": "EGLL",
    "arrival": "EHAM",
    "on_ground": False,
}
r = client.post(f"{BASE}/api/flightwatch/position", json=valid)
record_rejection("position without token", r, 403, "bad_token")

r = client.post(
    f"{BASE}/api/flightwatch/position",
    json=valid,
    headers={"X-Flightwatch-Token": "fwt_invalid_test_token"},
)
record_rejection("position with unknown token", r, 403, "bad_token")

hdr = {"X-Flightwatch-Token": token}
missing = dict(valid)
missing.pop("latitude")
r = client.post(f"{BASE}/api/flightwatch/position", json=missing, headers=hdr)
record_rejection("position missing latitude", r, 400, "missing_field")

bad = dict(valid)
bad["latitude"] = 95
r = client.post(f"{BASE}/api/flightwatch/position", json=bad, headers=hdr)
record_rejection("position latitude out of range", r, 400, "invalid_field")

bad = dict(valid)
bad["altitude_ft"] = "high"
r = client.post(f"{BASE}/api/flightwatch/position", json=bad, headers=hdr)
record_rejection("position wrong altitude type", r, 400, "invalid_field")

bad = dict(valid)
bad["callsign"] = "OR456"
r = client.post(f"{BASE}/api/flightwatch/position", json=bad, headers=hdr)
record_rejection("position callsign mismatch", r, 400, "callsign_mismatch")

bad = dict(valid)
bad["extra_field"] = 1
r = client.post(f"{BASE}/api/flightwatch/position", json=bad, headers=hdr)
record_rejection("position unknown extra field", r, 400, "unknown_field")

r = client.post(
    f"{BASE}/api/flightwatch/position",
    content=b"{not json",
    headers={**hdr, "Content-Type": "application/json"},
)
record_rejection("position malformed JSON", r, 400, "invalid_json")

# 5. Post three live positions for OR123 (builds a short trail).
points = [
    {"latitude": 51.4707, "longitude": -0.4543, "altitude_ft": 12000, "groundspeed_kt": 320, "heading_deg": 90},
    {"latitude": 51.60, "longitude": 1.50, "altitude_ft": 16000, "groundspeed_kt": 360, "heading_deg": 90},
    {"latitude": 51.78, "longitude": 3.30, "altitude_ft": 22000, "groundspeed_kt": 400, "heading_deg": 82},
]
for i, point in enumerate(points, 1):
    body = {
        "type": "A20N",
        **point,
        "departure": "EGLL",
        "arrival": "EHAM",
        "on_ground": False,
    }
    r = client.post(f"{BASE}/api/flightwatch/position", json=body, headers=hdr)
    log(
        f"POST /api/flightwatch/position OR123 #{i} -> HTTP {r.status_code}, "
        f"ok={r.json().get('ok')}, updated_at={r.json().get('updated_at')}, "
        f"next_update_seconds={r.json().get('next_update_seconds')}"
    )
    if i < len(points):
        time.sleep(4)

r = client.get(f"{BASE}/api/flightwatch/ops/OR123")
(EV / "ops_lookup_OR123.json").write_text(r.text, encoding="utf-8")
data = r.json()
log(
    f"GET /api/flightwatch/ops/OR123 -> HTTP {r.status_code}, "
    f"source={data.get('source')}, type={data.get('type')}, "
    f"departure={data.get('departure')}, arrival={data.get('arrival')}, "
    f"age_seconds={data.get('age_seconds')}, has_device_id={'device_id' in data}, "
    f"has_token={'token' in data}, has_trail={'trail' in data}"
)

r = client.get(
    f"{BASE}/flightwatch", params={"callsign": "OR123", "v": int(time.time())}
)
save_png("opsroom_OR123.png", r)
r2 = client.get(
    f"{BASE}/flightwatch", params={"callsign": "OR123", "v": int(time.time())}
)
log(
    f"GET /flightwatch OR123 second call -> "
    f"cache={r2.headers.get('x-flightwatch-cache')}, "
    f"state={r2.headers.get('x-flightwatch-state')}, "
    f"cc={r2.headers.get('cache-control')}"
)

# Privacy: no public list endpoints.
for path in ("/api/flightwatch/ops", "/api/flightwatch/positions"):
    rl = client.get(f"{BASE}{path}")
    log(f"GET {path} -> HTTP {rl.status_code} (no public list expected)")

# 6. Stop OR123.
r = client.post(f"{BASE}/api/flightwatch/optin/stop", headers=hdr)
log(
    f"POST /api/flightwatch/optin/stop (OR123) -> HTTP {r.status_code}, "
    f"stopped={r.json().get('stopped')}, callsign={r.json().get('callsign')}"
)
r = client.get(f"{BASE}/api/flightwatch/ops/OR123")
log(
    f"GET /api/flightwatch/ops/OR123 after stop -> HTTP {r.status_code}, "
    f"error={r.json().get('error')}"
)
r = client.get(
    f"{BASE}/flightwatch", params={"callsign": "OR123", "v": int(time.time())}
)
save_png("opsroom_OR123_stopped.png", r)
r = client.post(f"{BASE}/api/flightwatch/position", json=valid, headers=hdr)
record_rejection("position after stop reuses token", r, 403, "bad_token")

# 7. OR456 is left active for the 2-minute quiet-drop check.
r = client.post(
    f"{BASE}/api/flightwatch/optin/code",
    json={"device_id": device2, "callsign": "OR456"},
)
code2 = r.json().get("code", "")
r = client.post(
    f"{BASE}/api/flightwatch/optin/claim",
    json={"code": code2, "device_id": device2},
)
token2 = r.json().get("token", "")
hdr2 = {"X-Flightwatch-Token": token2}
body2 = {
    "type": "A320",
    "latitude": 51.55,
    "longitude": -0.30,
    "altitude_ft": 8000,
    "groundspeed_kt": 250,
    "heading_deg": 95,
    "departure": "EGLL",
    "arrival": "EHAM",
    "on_ground": False,
}
r = client.post(f"{BASE}/api/flightwatch/position", json=body2, headers=hdr2)
posted_epoch = time.time()
(EV / "ops_OR456_timer.txt").write_text(
    f"posted_utc={now()}\nposted_epoch={posted_epoch}\n"
    f"callsign=OR456\ntoken_expires_in=43200\n",
    encoding="utf-8",
)
log(
    f"POST /api/flightwatch/position OR456 -> HTTP {r.status_code}, "
    f"updated_at={r.json().get('updated_at')} (quiet-drop timer started)"
)
r = client.get(f"{BASE}/api/flightwatch/ops/OR456")
log(
    f"GET /api/flightwatch/ops/OR456 -> HTTP {r.status_code}, "
    f"age_seconds={r.json().get('age_seconds')}"
)

(EV / "optin_rejections.json").write_text(
    json.dumps(rejections, indent=2), encoding="utf-8"
)
passed = sum(1 for x in rejections if x["pass"])
log(
    f"REJECTION SUMMARY: {passed}/{len(rejections)} live rejection cases "
    f"matched expected status+error"
)
print("QUIET_DROP_EPOCH", posted_epoch)
