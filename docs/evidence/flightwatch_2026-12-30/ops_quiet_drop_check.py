"""Live proof that an Ops Room flight drops after ~120 s without an update.

Run after ops_live_test.py:  python ops_quiet_drop_check.py

It first requests the map for OR456 while the position is still fresh, then
waits until 135 s after the last position post, and checks the lookup
endpoint and the map again.  Output goes to quiet_drop_result.json and
live_requests.log.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

EV = Path(__file__).resolve().parent
BASE = "https://opsroom.live"
LOG = EV / "live_requests.log"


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


timer = {}
for line in (EV / "ops_OR456_timer.txt").read_text(encoding="utf-8").splitlines():
    if "=" in line:
        key, value = line.split("=", 1)
        timer[key] = value
posted_epoch = float(timer["posted_epoch"])
client = httpx.Client(timeout=40.0, follow_redirects=True)

# Before the 2-minute cutoff: the live map should show OR456.
r = client.get(
    f"{BASE}/flightwatch", params={"callsign": "OR456", "v": int(time.time())}
)
save_png("opsroom_OR456_before_expiry.png", r)
before = {
    "elapsed_seconds": round(time.time() - posted_epoch, 1),
    "state": r.headers.get("x-flightwatch-state"),
    "source": r.headers.get("x-flightwatch-source"),
    "cache": r.headers.get("x-flightwatch-cache"),
    "cache_control": r.headers.get("cache-control"),
    "tiles_rendered": r.headers.get("x-flightwatch-tiles-rendered"),
    "tiles_cached": r.headers.get("x-flightwatch-tiles-cached"),
}
log(
    f"GET /flightwatch OR456 before expiry: state={before['state']}, "
    f"source={before['source']}, cache={before['cache']}, "
    f"cc={before['cache_control']}, elapsed={before['elapsed_seconds']}s"
)

wait_seconds = posted_epoch + 135.0 - time.time()
if wait_seconds > 0:
    log(f"WAIT {wait_seconds:.1f}s for the 120 s quiet cutoff")
    time.sleep(wait_seconds)

lookup = client.get(f"{BASE}/api/flightwatch/ops/OR456")
after_map = client.get(
    f"{BASE}/flightwatch", params={"callsign": "OR456", "v": int(time.time())}
)
save_png("opsroom_OR456_expired.png", after_map)
after = {
    "elapsed_seconds": round(time.time() - posted_epoch, 1),
    "lookup_status": lookup.status_code,
    "lookup_error": lookup.json().get("error"),
    "state": after_map.headers.get("x-flightwatch-state"),
    "source": after_map.headers.get("x-flightwatch-source"),
    "cache": after_map.headers.get("x-flightwatch-cache"),
    "cache_control": after_map.headers.get("cache-control"),
}
log(
    f"GET /api/flightwatch/ops/OR456 after quiet: HTTP {after['lookup_status']} "
    f"error={after['lookup_error']}, elapsed={after['elapsed_seconds']}s"
)
log(
    f"GET /flightwatch OR456 after quiet: state={after['state']}, "
    f"source={after['source']}, cache={after['cache']}, "
    f"cc={after['cache_control']}"
)
result = {"callsign": "OR456", "posted_utc": timer.get("posted_utc"), "before": before, "after": after}
(EV / "quiet_drop_result.json").write_text(
    json.dumps(result, indent=2), encoding="utf-8"
)
print("QUIET_DROP_DONE", json.dumps(after))
