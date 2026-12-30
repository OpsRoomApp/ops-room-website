"""Standalone tests for admin-api/flightwatch.py (round 2026-12-30).

Run:  python tests/test_flightwatch.py

Uses a fake clock, a fake VATSIM feed and a temp tile-cache directory.  No
network calls are made: the VATSIM fetch is patched and the basemap tiles are
rendered locally from the bundled Natural Earth data.
"""

from __future__ import annotations

import io
import os
import re
import sys
import tempfile
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

_TILE_DIR = Path(tempfile.mkdtemp(prefix="opsroom-fw-tiles-"))
os.environ["FLIGHTWATCH_TILE_DIR"] = str(_TILE_DIR)

_API_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_API_DIR))

import flightwatch as fw  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

app = FastAPI()
app.include_router(fw.router)
client = TestClient(app)

_passed = 0
_failed = 0
_FAILURES: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    global _passed, _failed
    if cond:
        _passed += 1
        print(f"  PASS  {name}")
    else:
        _failed += 1
        _FAILURES.append(f"{name} {detail}".strip())
        print(f"  FAIL  {name}  {detail}")


def section(title: str) -> None:
    print(f"\n=== {title} ===")


# ---------------------------------------------------------------------------
# Fake clock
# ---------------------------------------------------------------------------

_START_UTC = datetime(2026, 12, 30, 8, 0, 0, tzinfo=timezone.utc)
_MONO = [1000.0]
_UTC = [_START_UTC]


def fake_mono() -> float:
    return _MONO[0]


def fake_utc() -> datetime:
    return _UTC[0]


fw._mono = fake_mono  # type: ignore[assignment]
fw._utcnow = fake_utc  # type: ignore[assignment]


def advance(seconds: float) -> None:
    _MONO[0] += seconds
    _UTC[0] += timedelta(seconds=seconds)


def reset_state() -> None:
    fw.reset_for_tests()
    fw._vatsim.last_attempt_mono = fw._mono()
    fw._vatsim.last_attempt_utc = fw._utcnow()


DEVICE = "a" * 32
DEVICE_B = "b" * 32


def make_pilot(
    callsign: str = "BAW117",
    *,
    lat=52.1,
    lon=-32.5,
    altitude=37000,
    groundspeed=487,
    heading=74,
    departure="KJFK",
    arrival="EGLL",
    aircraft="B77W/H-SDE",
    aircraft_short="B77W",
    on_ground=False,
):
    return {
        "cid": 123456,
        "name": "Test Pilot",
        "callsign": callsign,
        "latitude": lat,
        "longitude": lon,
        "altitude": altitude,
        "groundspeed": groundspeed,
        "heading": heading,
        "on_ground": on_ground,
        "flight_plan": {
            "aircraft": aircraft,
            "aircraft_short": aircraft_short,
            "departure": departure,
            "arrival": arrival,
            "route": "DCT TEST",
        },
    }


def make_feed(pilots: list[dict], *, updated: datetime | None = None) -> dict:
    return {
        "general": {"update_timestamp": fw._iso(updated or _UTC[0])},
        "pilots": pilots,
    }


def ingest(pilots: list[dict], *, updated: datetime | None = None) -> None:
    fw._ingest_vatsim_data(make_feed(pilots, updated=updated))


async def _fail_fetch():
    raise RuntimeError("simulated outage")


def png_info(data: bytes) -> tuple[int, int, str]:
    image = Image.open(io.BytesIO(data))
    return image.size[0], image.size[1], image.format or ""


def map_get(callsign: str, extra: str = ""):
    return client.get(f"/flightwatch?callsign={callsign}{extra}")


def issue_code(callsign: str = "OR123", device_id: str = DEVICE):
    return client.post(
        "/api/flightwatch/optin/code",
        json={"device_id": device_id, "callsign": callsign},
    )


def claim_code(code: str, device_id: str = DEVICE):
    return client.post(
        "/api/flightwatch/optin/claim",
        json={"code": code, "device_id": device_id},
    )


def post_position(token: str, **overrides):
    body = {
        "type": "A20N",
        "latitude": 51.6,
        "longitude": 2.5,
        "altitude_ft": 37000,
        "groundspeed_kt": 450,
        "heading_deg": 74,
        "departure": "EGLL",
        "arrival": "EHAM",
        "on_ground": False,
    }
    body.update(overrides)
    for key in [k for k, v in body.items() if v is _DROP]:
        body.pop(key)
    return client.post(
        "/api/flightwatch/position",
        json=body,
        headers={"X-Flightwatch-Token": token},
    )


_DROP = object()


# ===========================================================================
print("=== flightwatch tests ===")

# ---------------------------------------------------------------------------
section("1. Live VATSIM flight, render cache and tile cache")
# ---------------------------------------------------------------------------
reset_state()
fw.load_airports()
shutil.rmtree(_TILE_DIR, ignore_errors=True)
_TILE_DIR.mkdir(parents=True, exist_ok=True)

ingest([make_pilot()])
r1 = map_get("BAW117")
check("live map returns 200", r1.status_code == 200, str(r1.status_code))
check("live map is image/png", r1.headers.get("content-type") == "image/png")
w, h, fmt = png_info(r1.content)
check("live map is 1200x675 PNG", (w, h, fmt) == (1200, 675, "PNG"), f"{w}x{h} {fmt}")
check("live map well under Discord 8 MB limit", len(r1.content) < 8 * 1024 * 1024, str(len(r1.content)))
check("live state header", r1.headers.get("x-flightwatch-state") == "live")
check("live source header is vatsim", r1.headers.get("x-flightwatch-source") == "vatsim")
check("first request is a cache miss", r1.headers.get("x-flightwatch-cache") == "miss")
check("cache header public max-age=60", r1.headers.get("cache-control") == "public, max-age=60",
      str(r1.headers.get("cache-control")))
rendered = int(r1.headers.get("x-flightwatch-tiles-rendered", "0"))
cached = int(r1.headers.get("x-flightwatch-tiles-cached", "0"))
check("first render built self-hosted tiles", rendered > 0, f"rendered={rendered} cached={cached}")
live_png = r1.content

r2 = map_get("BAW117", "&v=999")
check("second request within 60 s is a cache hit", r2.headers.get("x-flightwatch-cache") == "hit")
check("cache hit returns identical bytes", r2.content == live_png)
check("v= parameter does not break the cache key", r2.headers.get("x-flightwatch-cache") == "hit")

# Re-render from disk tile cache (clear the image cache only).
fw._cache_reset()
r3 = map_get("BAW117")
check("re-render after cache clear is a miss", r3.headers.get("x-flightwatch-cache") == "miss")
check("re-render reuses disk-cached tiles",
      int(r3.headers.get("x-flightwatch-tiles-rendered", "1")) == 0
      and int(r3.headers.get("x-flightwatch-tiles-cached", "0")) > 0,
      f"rendered={r3.headers.get('x-flightwatch-tiles-rendered')} cached={r3.headers.get('x-flightwatch-tiles-cached')}")

advance(61)
ingest([make_pilot(lat=52.2, lon=-32.0)])
r4 = map_get("BAW117")
check("after 60 s the map re-renders", r4.headers.get("x-flightwatch-cache") == "miss")

# Trail buffer: a moved aircraft accumulates a short trail.
check("VATSIM trail recorded on feed refresh",
      len(fw._vatsim.trails.get("BAW117", [])) == 2,
      str(fw._vatsim.trails.get("BAW117")))

# Invalid callsigns are rejected.
check("missing callsign rejected with 400", client.get("/flightwatch").status_code == 400)
check("bad callsign rejected with 400", map_get("BAD CALL!").status_code == 400)
check("lowercase callsign accepted", map_get("baw117").status_code == 200)

# ---------------------------------------------------------------------------
section("2. No flight found")
# ---------------------------------------------------------------------------
reset_state()
advance(10)
ingest([make_pilot("BAW117")])
r = map_get("ZZZZ99")
check("unknown callsign returns 200 PNG", r.status_code == 200 and r.headers.get("content-type") == "image/png")
check("unknown callsign state is not_found", r.headers.get("x-flightwatch-state") == "not_found")
check("unknown callsign source is none", r.headers.get("x-flightwatch-source") == "none")
w, h, _ = png_info(r.content)
check("not-found image is 1200x675", (w, h) == (1200, 675))
check("not-found image differs from live image", r.content != live_png)
check("not-found checked time in Cache-Control", r.headers.get("cache-control") == "public, max-age=30")
r_cached = map_get("ZZZZ99")
check("not-found result is cached for a short window", r_cached.headers.get("x-flightwatch-cache") == "hit")
advance(31)
ingest([make_pilot("BAW117")])
check("not-found cache expires", map_get("ZZZZ99").headers.get("x-flightwatch-cache") == "miss")

# ---------------------------------------------------------------------------
section("3. Feed down and stale feed")
# ---------------------------------------------------------------------------
reset_state()
fw._fetch_vatsim_json = _fail_fetch  # type: ignore[assignment]
fw._vatsim.last_attempt_mono = fw._mono() - 100
advance(1)
r = map_get("BAW117")
check("feed fetch failure is recorded", fw._vatsim.last_error is not None)
check("feed down returns PNG", r.status_code == 200 and r.headers.get("content-type") == "image/png")
check("feed down state header", r.headers.get("x-flightwatch-state") == "feed_down")
check("feed down source is none", r.headers.get("x-flightwatch-source") == "none")
w, h, _ = png_info(r.content)
check("feed down image is 1200x675", (w, h) == (1200, 675))
feed_down_png = r.content

# Restore a working fetch function.
async def _ok_fetch():
    return make_feed([make_pilot()])


fw._fetch_vatsim_json = _ok_fetch  # type: ignore[assignment]
reset_state()
ingest([make_pilot()])
# Feed becomes stale (last success 100 s ago) and a refresh is not allowed yet.
advance(100)
fw._vatsim.last_attempt_mono = fw._mono()
r = map_get("BAW117")
check("stale VATSIM flight returns stale state", r.headers.get("x-flightwatch-state") == "stale")
check("stale flight keeps vatsim source", r.headers.get("x-flightwatch-source") == "vatsim")
w, h, _ = png_info(r.content)
check("stale image is 1200x675", (w, h) == (1200, 675))

fw._cache_reset()
r = map_get("OTHER1")
check("stale feed with unknown callsign is feed_down", r.headers.get("x-flightwatch-state") == "feed_down")

# Missing position on a fresh feed -> no_position (never a fake plane).
reset_state()
ingest([make_pilot("NOPOS1", lat=None, lon=None)])
fw._vatsim.last_attempt_mono = fw._mono()
r = map_get("NOPOS1")
check("missing position returns 200 PNG", r.status_code == 200 and r.headers.get("content-type") == "image/png")
check("missing position state is no_position", r.headers.get("x-flightwatch-state") == "no_position")
check("missing position image differs from live", r.content != live_png)

# Null Island is treated as no position, not drawn off Africa.
reset_state()
ingest([make_pilot("NOPOS2", lat=0, lon=0)])
fw._vatsim.last_attempt_mono = fw._mono()
check("0,0 position is treated as no_position",
      map_get("NOPOS2").headers.get("x-flightwatch-state") == "no_position")

# ---------------------------------------------------------------------------
section("4. Ops Room opt-in: pairing codes")
# ---------------------------------------------------------------------------
reset_state()
r = client.post("/api/flightwatch/optin/code", json={"device_id": DEVICE})
check("code request missing callsign rejected", r.status_code == 400 and r.json().get("error") == "missing_field")
r = client.post("/api/flightwatch/optin/code", json={"device_id": DEVICE, "callsign": "OR123", "x": 1})
check("code request unknown field rejected", r.status_code == 400 and r.json().get("error") == "unknown_field")
r = issue_code(device_id="not-hex")
check("code request bad device_id rejected", r.status_code == 400 and r.json().get("field") == "device_id")
r = issue_code(callsign="bad callsign")
check("code request bad callsign rejected", r.status_code == 400 and r.json().get("field") == "callsign")

r = issue_code("OR123")
check("valid code request returns 200", r.status_code == 200, r.text)
body = r.json()
code = body.get("code", "")
check("code format XXXX-XXXX", bool(re.fullmatch(r"[A-Z0-9]{4}-[A-Z0-9]{4}", code)), code)
check("code is short lived (600 s)", body.get("expires_in") == 600)
check("code bound to callsign", body.get("callsign") == "OR123")
check("code response sets no-store", r.headers.get("cache-control") == "no-store")

r = claim_code("AAAA-BBBB")
check("unknown code rejected with 403 unknown_code",
      r.status_code == 403 and r.json().get("error") == "unknown_code")
r = claim_code(code, DEVICE_B)
check("code bound to the requesting machine",
      r.status_code == 403 and r.json().get("error") == "device_mismatch")
r = claim_code(code, DEVICE)
check("correct device claims code", r.status_code == 200, r.text)
claim = r.json()
token = claim.get("token", "")
check("claim returns bearer token", token.startswith("fwt_") and len(token) > 30)
check("claim returns callsign", claim.get("callsign") == "OR123")
check("token response sets no-store", r.headers.get("cache-control") == "no-store")
r = claim_code(code, DEVICE)
check("code is single use", r.status_code == 403 and r.json().get("error") == "code_used")

# Expired code.
fw._rate_reset()
r = issue_code("OR456")
code2 = r.json().get("code", "")
advance(601)
r = claim_code(code2)
check("expired code rejected with 403 code_expired",
      r.status_code == 403 and r.json().get("error") == "code_expired", r.text)

# Code issuance rate limit per device.
fw._rate_reset()
statuses = [issue_code("OR700").status_code for _ in range(5)]
r = issue_code("OR700")
check("code issuance is rate limited", statuses == [200] * 5 and r.status_code == 429,
      f"{statuses} then {r.status_code}")

# ---------------------------------------------------------------------------
section("5. Ops Room opt-in: position validation")
# ---------------------------------------------------------------------------
reset_state()
code = issue_code("OR123").json()["code"]
token = claim_code(code).json()["token"]

r = client.post("/api/flightwatch/position", json={"type": "A20N"})
check("missing token rejected", r.status_code == 403 and r.json().get("error") == "bad_token")
r = client.post(
    "/api/flightwatch/position",
    json={"type": "A20N"},
    headers={"X-Flightwatch-Token": "fwt_definitely_not_valid"},
)
check("unknown token rejected", r.status_code == 403 and r.json().get("error") == "bad_token")

r = post_position(token, latitude=_DROP)
check("missing field rejected", r.status_code == 400 and r.json().get("error") == "missing_field"
      and r.json().get("field") == "latitude", r.text)
r = post_position(token, extra="nope")
check("wrong extra field rejected", r.status_code == 400 and r.json().get("error") == "unknown_field")
r = post_position(token, latitude="51.6")
check("wrong field type rejected", r.status_code == 400 and r.json().get("field") == "latitude")
r = post_position(token, latitude=True)
check("boolean masquerading as number rejected", r.status_code == 400 and r.json().get("field") == "latitude")
r = post_position(token, latitude=91)
check("latitude out of range rejected", r.status_code == 400 and r.json().get("field") == "latitude")
r = post_position(token, longitude=-181)
check("longitude out of range rejected", r.status_code == 400 and r.json().get("field") == "longitude")
r = post_position(token, altitude_ft=-10)
check("negative altitude rejected", r.status_code == 400 and r.json().get("field") == "altitude_ft")
r = post_position(token, altitude_ft=90000)
check("altitude over range rejected", r.status_code == 400 and r.json().get("field") == "altitude_ft")
r = post_position(token, groundspeed_kt=1500)
check("groundspeed over range rejected", r.status_code == 400 and r.json().get("field") == "groundspeed_kt")
r = post_position(token, heading_deg=361)
check("heading over 360 rejected", r.status_code == 400 and r.json().get("field") == "heading_deg")
r = post_position(token, type="X")
check("bad aircraft type rejected", r.status_code == 400 and r.json().get("field") == "type")
r = post_position(token, departure="EG")
check("bad departure airport rejected", r.status_code == 400 and r.json().get("field") == "departure")
r = post_position(token, on_ground="yes")
check("bad on_ground rejected", r.status_code == 400 and r.json().get("field") == "on_ground")
r = post_position(token, callsign="OTHER1")
check("mismatched callsign rejected", r.status_code == 400 and r.json().get("error") == "callsign_mismatch")
r = client.post(
    "/api/flightwatch/position",
    content=b"not-json",
    headers={"X-Flightwatch-Token": token, "Content-Type": "application/json"},
)
check("invalid JSON rejected", r.status_code == 400 and r.json().get("error") == "invalid_json")

# Bad fields must not create a position.
check("invalid posts did not store a position", fw._ops.get_active("OR123") is None)
check("ops lookup is 404 before any valid position",
      client.get("/api/flightwatch/ops/OR123").status_code == 404)

# ---------------------------------------------------------------------------
section("6. Ops Room live map, trail, privacy and drop after quiet")
# ---------------------------------------------------------------------------
r = post_position(token)
check("valid position accepted", r.status_code == 200, r.text)
check("position response has next update hint", r.json().get("next_update_seconds") == 20)

look = client.get("/api/flightwatch/ops/OR123")
check("ops lookup returns active flight", look.status_code == 200, look.text)
data = look.json()
check("ops lookup marks source opsroom", data.get("source") == "opsroom")
check("ops lookup has telemetry fields",
      data.get("latitude") == 51.6 and data.get("type") == "A20N"
      and data.get("altitude_ft") == 37000 and data.get("departure") == "EGLL")
check("ops lookup hidden fields not exposed",
      "device_id" not in data and "token" not in data and "trail" not in data)

r = map_get("OR123")
check("ops flight renders as live", r.status_code == 200 and r.headers.get("x-flightwatch-state") == "live")
check("ops map source header is opsroom", r.headers.get("x-flightwatch-source") == "opsroom")
check("ops map cache header is 60 s max", "public, max-age=60" in r.headers.get("cache-control", ""))
w, h, _ = png_info(r.content)
check("ops map is 1200x675 PNG", (w, h) == (1200, 675))
ops_png = r.content

# A VATSIM callsign takes precedence over an Ops Room flight with the same name.
reset_state()
ingest([make_pilot("SAME1")])
code = issue_code("SAME1").json()["code"]
token_same = claim_code(code).json()["token"]
post_position(token_same)
r = map_get("SAME1")
check("VATSIM takes precedence when callsigns collide",
      r.headers.get("x-flightwatch-source") == "vatsim", r.headers.get("x-flightwatch-source"))

# Rebuild the OR123 flight for movement, cache invalidation and expiry tests.
reset_state()
ingest([])  # fresh, empty VATSIM feed so a missing flight is 'not_found'
code = issue_code("OR123").json()["code"]
token = claim_code(code).json()["token"]
post_position(token)
r = map_get("OR123")
check("ops map cached", map_get("OR123").headers.get("x-flightwatch-cache") == "hit")
advance(20)
r = post_position(token, latitude=51.75, longitude=3.4, heading_deg=74)
check("second position accepted", r.status_code == 200)
pos = fw._ops.get_active("OR123")
check("short trail kept in memory", pos is not None and len(pos.trail) == 1, str(pos.trail if pos else None))
advance(15)
post_position(token, latitude=51.9, longitude=4.2, heading_deg=80)
pos = fw._ops.get_active("OR123")
check("trail grows with movement", pos is not None and len(pos.trail) == 2)
check("trail is capped to 8 points", len(pos.trail) <= fw.TRAIL_MAX_POINTS if pos else False)

# Privacy: no list endpoint and no on-disk position history.
check("no public list endpoint", client.get("/api/flightwatch/ops").status_code == 404)
check("no positions collection endpoint", client.get("/api/flightwatch/positions").status_code == 404)
check("no history endpoint", client.get("/api/flightwatch/history/OR123").status_code == 404)
files_before = sorted(str(p) for p in _TILE_DIR.rglob("*") if p.is_file())
check("state is memory only (only basemap tiles on disk)",
      all(p.endswith(".png") for p in files_before), str(files_before[:5]))
check("ops position has no device_id or token", not hasattr(pos, "device_id") and not hasattr(pos, "token"))

# Drop after ~2 minutes quiet, even with a cached render present.
advance(121)  # 121 s since the last position update; cache entry is long gone
ingest([])  # keep the VATSIM feed fresh so the dropped flight reads not_found
r = client.get("/api/flightwatch/ops/OR123")
check("ops flight drops after 120 s quiet (lookup 404)", r.status_code == 404, r.text)
check("position removed from memory", fw._ops.get_active("OR123") is None)
r = map_get("OR123")
check("map returns not_found after quiet drop", r.headers.get("x-flightwatch-state") == "not_found")

# Stop endpoint.
reset_state()
ingest([])
code = issue_code("OR999").json()["code"]
token = claim_code(code).json()["token"]
post_position(token, departure="EGLL", arrival="EHAM")
r = map_get("OR999")
check("flight visible before stop", r.headers.get("x-flightwatch-state") == "live")
r = client.post("/api/flightwatch/optin/stop", headers={"X-Flightwatch-Token": token})
check("stop accepted", r.status_code == 200 and r.json().get("stopped") is True, r.text)
check("stop returns callsign", r.json().get("callsign") == "OR999")
check("stop removes the live position", client.get("/api/flightwatch/ops/OR999").status_code == 404)
r = map_get("OR999")
check("map updates immediately after stop", r.headers.get("x-flightwatch-state") == "not_found")
r = client.post("/api/flightwatch/optin/stop", headers={"X-Flightwatch-Token": token})
check("reusing token after stop rejected", r.status_code == 403 and r.json().get("error") == "bad_token")
r = post_position(token)
check("posting after stop rejected", r.status_code == 403 and r.json().get("error") == "bad_token")
r = client.post("/api/flightwatch/optin/stop")
check("stop without token rejected", r.status_code == 403 and r.json().get("error") == "bad_token")
r = client.post(
    "/api/flightwatch/optin/stop",
    json={"callsign": "NOPE"},
    headers={"X-Flightwatch-Token": "fwt_bad"},
)
check("stop with bad token rejected", r.status_code == 403)

# Token expiry (12 h).
fw._rate_reset()
reset_state()
code = issue_code("OR321").json()["code"]
token = claim_code(code).json()["token"]
advance(12 * 3600 + 1)
fw._vatsim.last_attempt_mono = fw._mono()
fw._vatsim.data = {}
fw._vatsim.pilots = {}
fw._vatsim.updated_at = fw._utcnow()
fw._vatsim.last_ok_mono = fw._mono()
r = post_position(token)
check("expired token rejected", r.status_code == 403 and r.json().get("error") == "bad_token")

# Rate limit on position posts per token.
fw._rate_reset()
reset_state()
code = issue_code("OR555").json()["code"]
token = claim_code(code).json()["token"]
ok = [post_position(token).status_code for _ in range(20)]
r = post_position(token)
check("position posts are rate limited", all(s == 200 for s in ok) and r.status_code == 429,
      f"ok={ok.count(200)} last={r.status_code}")

# ---------------------------------------------------------------------------
section("7. Map geometry helpers")
# ---------------------------------------------------------------------------
check("airport table loaded", len(fw.load_airports()) > 1000)
kennedy = fw.get_airport("KJFK")
heathrow = fw.get_airport("EGLL")
check("airport lookup by ICAO", kennedy is not None and heathrow is not None)
narita = fw.get_airport("RJAA")
check("airport names keep only drawable glyphs",
      narita is not None and narita.name.isascii() and "Narita" in narita.name,
      str(narita.name if narita else None))
dist = fw.haversine_nm(kennedy.lat, kennedy.lon, heathrow.lat, heathrow.lon)
check("KJFK-EGLL great-circle distance is sane", 2900 < dist < 3300, str(dist))
points = fw.great_circle_points(kennedy.lat, kennedy.lon, heathrow.lat, heathrow.lon)
check("great circle samples 73 points", len(points) == 73)
check("great circle starts at departure", abs(points[0][0] - kennedy.lat) < 1e-6 and abs(points[0][1] - kennedy.lon) < 1e-6)
check("great circle ends at arrival", abs(points[-1][0] - heathrow.lat) < 1e-6 and abs(points[-1][1] - heathrow.lon) < 1e-6)
mid_lat = points[36][0]
check("great circle bows north of the straight rhumb line", mid_lat > 50.0, str(mid_lat))

# Antimeridian route (Tokyo to Los Angeles) renders without errors.
reset_state()
ingest([make_pilot("ANA8", lat=37.0, lon=170.0, departure="RJTT", arrival="KLAX")])
check("antimeridian flight renders", map_get("ANA8").status_code == 200)

# World-view render when nothing is found (already covered) and image is not blank.
check("live image has real pixel variance", len(set(Image.open(io.BytesIO(live_png)).convert("RGB").resize((40, 24)).getdata())) > 20)

# ---------------------------------------------------------------------------
print(f"\n=== {_passed} passed, {_failed} failed ===")
if _FAILURES:
    for failure in _FAILURES:
        print("FAILED:", failure)
shutil.rmtree(_TILE_DIR, ignore_errors=True)
sys.exit(1 if _failed else 0)
