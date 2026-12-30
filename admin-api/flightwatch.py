"""Flight Watch live map + opt-in Ops Room position API (round 2026-12-30).

Public endpoint
---------------
``GET /flightwatch?callsign=XXX`` returns a 1200x675 PNG for Discord embeds.
The map shows the great-circle route between the departure and arrival
airports, both airports labelled by ICAO and name, the aircraft at its live
position with its heading and a short trail, and one compact row with
callsign, type, altitude, ground speed, distance to go and ETA.

Basemap tiles are rendered locally from public-domain Natural Earth vector
data and cached on disk (``FLIGHTWATCH_TILE_DIR``).  No public tile server is
called, so a busy Discord channel cannot hammer a third-party provider.  The
attribution is drawn on every image.

Rendered maps are cached in memory for 60 seconds per callsign.  Honest
states are drawn for no flight found, missing position, stale VATSIM data and
an unavailable/stale VATSIM feed.

Ops Room opt-in (private, in-memory only)
-----------------------------------------
* ``POST /api/flightwatch/optin/code``  issue a short-lived one-time code
  bound to ``device_id`` and ``callsign``.
* ``POST /api/flightwatch/optin/claim`` exchange code + ``device_id`` for a
  bearer token.
* ``POST /api/flightwatch/position``    post a live position (token header).
* ``POST /api/flightwatch/optin/stop``  stop sharing and erase the position.
* ``GET  /api/flightwatch/ops/<callsign>`` lookup one active Ops Room flight
  (used by the bot and by monitoring; there is no list endpoint).

Only the latest live position and a short trail are kept, in process memory.
Nothing is written to disk, no history is kept, and a position is dropped
after 120 seconds without an update.
"""

from __future__ import annotations

import asyncio
import csv
import hashlib
import io
import json
import logging
import math
import os
import re
import secrets
import tempfile
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response
from PIL import Image, ImageDraw, ImageFont

try:  # pragma: no cover - clientip exists in production and in tests
    from clientip import client_ip as _client_ip
except Exception:  # pragma: no cover
    def _client_ip(request: Request) -> str:
        real = request.headers.get("x-real-ip")
        if real:
            return real.split(",")[0].strip()
        if request.client:
            return request.client.host
        return "unknown"

logger = logging.getLogger("opsroom.flightwatch")

router = APIRouter()

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

VATSIM_DATA_URL = os.getenv(
    "FLIGHTWATCH_VATSIM_URL", "https://data.vatsim.net/v3/vatsim-data.json"
)
USER_AGENT = "OpsRoomFlightWatch/1.0 (+https://opsroom.live)"
VATSIM_REFRESH_SECONDS = 20.0
FEED_STALE_SECONDS = 90.0
FEED_TS_STALE_SECONDS = 120.0
RENDER_TTL_SECONDS = 60.0
OPS_QUIET_SECONDS = 120.0
CODE_TTL_SECONDS = 600.0
TOKEN_TTL_SECONDS = 12 * 3600.0
TRAIL_MAX_POINTS = 8
_HTTP_TIMEOUT = 12.0

_DATA_DIR = Path(__file__).resolve().parent / "data"
_AIRPORTS_CSV = _DATA_DIR / "airports.csv"
_LAND_GEOJSON = _DATA_DIR / "ne_50m_land.geojson"
_BORDERS_GEOJSON = _DATA_DIR / "ne_50m_admin_0_boundary_lines_land.geojson"

CALLSIGN_RE = re.compile(r"^[A-Z0-9]{2,10}$")
DEVICE_ID_RE = re.compile(r"^[a-f0-9]{32,64}$")
TYPE_RE = re.compile(r"^[A-Z0-9][A-Z0-9/\-]{1,15}$")
ICAO_RE = re.compile(r"^[A-Z0-9]{3,4}$")
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"

# Image geometry
WIDTH, HEIGHT = 1200, 675
MAP_H = 545
TILE_SIZE = 256

# Palette
OCEAN = (8, 15, 26)
LAND = (19, 30, 44)
COAST = (52, 74, 100)
BORDER = (38, 56, 78)
GRATICULE = (22, 35, 52)
PANEL_BG = (10, 17, 28)
PANEL_LINE = (28, 41, 59)
TEXT = (241, 245, 249)
TEXT_MUTED = (148, 163, 184)
TEXT_DIM = (118, 136, 158)
ACCENT_VATSIM = (56, 189, 248)
PLANE_VATSIM = (250, 204, 21)
ACCENT_OPS = (192, 132, 252)
ACCENT_WARN = (251, 191, 36)
ACCENT_STALE = (251, 146, 60)
ACCENT_ERROR = (248, 113, 113)
ACCENT_NEUTRAL = (148, 163, 184)
ACCENT_ARRIVAL = (52, 211, 153)
ROUTE_CORE = (56, 189, 248)
ROUTE_DIM = (71, 120, 150)
ROUTE_GLOW = (13, 46, 71)


# ---------------------------------------------------------------------------
# Clock helpers (patched by tests)
# ---------------------------------------------------------------------------


def _mono() -> float:
    return time.monotonic()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _fmt_utc(dt: datetime | None, *, fallback: str = "unavailable") -> str:
    if dt is None:
        return fallback
    return dt.astimezone(timezone.utc).strftime("%H:%M:%S UTC")


# ---------------------------------------------------------------------------
# Small validation / formatting helpers
# ---------------------------------------------------------------------------


def _num(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def _is_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _norm_callsign(value: Any) -> str:
    return str(value or "").strip().upper()


def _norm_icao(value: Any) -> str | None:
    text = str(value or "").strip().upper()
    if re.fullmatch(r"[A-Z0-9]{3,4}", text):
        return text
    return None


def _valid_position(lat: Any, lon: Any) -> tuple[float, float] | None:
    lat_f, lon_f = _num(lat), _num(lon)
    if lat_f is None or lon_f is None:
        return None
    if not (-90.0 <= lat_f <= 90.0 and -180.0 <= lon_f <= 180.0):
        return None
    if abs(lat_f) < 1e-9 and abs(lon_f) < 1e-9:
        # Null Island is what broken feeds emit when they lose the fix.
        return None
    return (lat_f, lon_f)


# ---------------------------------------------------------------------------
# Geo math
# ---------------------------------------------------------------------------

EARTH_RADIUS_NM = 3440.065


def haversine_nm(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in nautical miles."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_NM * math.asin(min(1.0, math.sqrt(a)))


def initial_bearing(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def great_circle_points(
    lat1: float, lon1: float, lat2: float, lon2: float, steps: int = 72
) -> list[tuple[float, float]]:
    """Return points along the great circle (spherical slerp), lat/lon."""
    if haversine_nm(lat1, lon1, lat2, lon2) < 0.5:
        return [(lat1, lon1), (lat2, lon2)]
    p1, l1 = math.radians(lat1), math.radians(lon1)
    p2, l2 = math.radians(lat2), math.radians(lon2)
    v1 = (math.cos(p1) * math.cos(l1), math.cos(p1) * math.sin(l1), math.sin(p1))
    v2 = (math.cos(p2) * math.cos(l2), math.cos(p2) * math.sin(l2), math.sin(p2))
    dot = max(-1.0, min(1.0, v1[0] * v2[0] + v1[1] * v2[1] + v1[2] * v2[2]))
    omega = math.acos(dot)
    if omega < 1e-9:
        return [(lat1, lon1), (lat2, lon2)]
    sin_omega = math.sin(omega)
    out: list[tuple[float, float]] = []
    for i in range(steps + 1):
        t = i / steps
        a = math.sin((1.0 - t) * omega) / sin_omega
        b = math.sin(t * omega) / sin_omega
        x = a * v1[0] + b * v2[0]
        y = a * v1[1] + b * v2[1]
        z = a * v1[2] + b * v2[2]
        lat = math.degrees(math.atan2(z, math.sqrt(x * x + y * y)))
        lon = math.degrees(math.atan2(y, x))
        out.append((lat, lon))
    return out


def _unwrap_lon(lon: float, ref: float) -> float:
    while lon - ref > 180.0:
        lon -= 360.0
    while lon - ref < -180.0:
        lon += 360.0
    return lon


def _merc_x(lon: float) -> float:
    return (lon + 180.0) / 360.0


def _merc_y(lat: float) -> float:
    lat = max(-85.05112878, min(85.05112878, lat))
    rad = math.radians(lat)
    return (1.0 - math.asinh(math.tan(rad)) / math.pi) / 2.0


def _merc_y_inv(y: float) -> float:
    return math.degrees(math.atan(math.sinh(math.pi * (1.0 - 2.0 * y))))


# ---------------------------------------------------------------------------
# Airports
# ---------------------------------------------------------------------------

_AIRPORTS: dict[str, "Airport"] | None = None


@dataclass(frozen=True)
class Airport:
    ident: str
    name: str
    lat: float
    lon: float


def _clean_airport_name(value: Any) -> str:
    """Keep glyphs the bundled DejaVu fonts can draw (Latin + punctuation).

    Some airport names start with local-script text (for example Japanese at
    RJAA).  DejaVu has no CJK glyphs, which would render as empty boxes, so
    those characters are dropped and the Latin part is kept.
    """
    chars: list[str] = []
    for ch in str(value or ""):
        code = ord(ch)
        if (
            32 <= code < 0x250
            or 0x1E00 <= code <= 0x1EFF
            or ch in "\u2018\u2019\u201c\u201d\u2013\u2014"
        ):
            chars.append(ch)
        else:
            chars.append(" ")
    return re.sub(r"\s+", " ", "".join(chars)).strip()


def load_airports() -> dict[str, Airport]:
    global _AIRPORTS
    if _AIRPORTS is not None:
        return _AIRPORTS
    table: dict[str, Airport] = {}
    try:
        with open(_AIRPORTS_CSV, "r", encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                ident = (row.get("ident") or "").strip().upper()
                if not ident or ident in table:
                    continue
                lat = _num(row.get("latitude_deg"))
                lon = _num(row.get("longitude_deg"))
                if lat is None or lon is None:
                    continue
                if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
                    continue
                table[ident] = Airport(
                    ident=ident,
                    name=_clean_airport_name(row.get("name")),
                    lat=lat,
                    lon=lon,
                )
    except Exception:
        logger.exception("Could not load airport table %s", _AIRPORTS_CSV)
    _AIRPORTS = table
    return table


def get_airport(ident: Any) -> Airport | None:
    icao = _norm_icao(ident)
    if not icao:
        return None
    return load_airports().get(icao)


# ---------------------------------------------------------------------------
# Self-hosted basemap tiles (Natural Earth, public domain)
# ---------------------------------------------------------------------------

_basemap_lock = threading.Lock()
_basemap_data: dict[str, list[Any]] | None = None


def _load_basemap_data() -> dict[str, list[Any]]:
    """Load Natural Earth land polygons and country border lines.

    Coordinates are stored in normalized Web Mercator space (x, y in 0..1)
    with a bounding box per feature so tile rendering can skip far-away
    geometry quickly.
    """
    global _basemap_data
    if _basemap_data is not None:
        return _basemap_data
    with _basemap_lock:
        if _basemap_data is not None:
            return _basemap_data

        def _project_ring(ring: Any) -> list[tuple[float, float]]:
            pts: list[tuple[float, float]] = []
            for item in ring or []:
                if not isinstance(item, (list, tuple)) or len(item) < 2:
                    continue
                lon, lat = _num(item[0]), _num(item[1])
                if lon is None or lat is None:
                    continue
                pts.append((_merc_x(lon), _merc_y(lat)))
            return pts

        def _bbox(pts: list[tuple[float, float]]) -> tuple[float, float, float, float]:
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            return (min(xs), min(ys), max(xs), max(ys))

        land: list[tuple[tuple[float, float, float, float], list[list[tuple[float, float]]]]] = []
        try:
            with open(_LAND_GEOJSON, "r", encoding="utf-8") as fh:
                doc = json.load(fh)
            for feature in doc.get("features", []):
                geom = feature.get("geometry") or {}
                gtype = geom.get("type")
                coords = geom.get("coordinates") or []
                if gtype == "Polygon":
                    polys = [coords]
                elif gtype == "MultiPolygon":
                    polys = coords
                else:
                    continue
                for poly in polys:
                    rings = []
                    for ring in poly:
                        pts = _project_ring(ring)
                        if len(pts) >= 3:
                            rings.append(pts)
                    if rings:
                        all_pts = [p for r in rings for p in r]
                        land.append((_bbox(all_pts), rings))
        except Exception:
            logger.exception("Could not load land geometry %s", _LAND_GEOJSON)

        borders: list[tuple[tuple[float, float, float, float], list[tuple[float, float]]]] = []
        try:
            with open(_BORDERS_GEOJSON, "r", encoding="utf-8") as fh:
                doc = json.load(fh)
            for feature in doc.get("features", []):
                geom = feature.get("geometry") or {}
                gtype = geom.get("type")
                coords = geom.get("coordinates") or []
                if gtype == "LineString":
                    lines = [coords]
                elif gtype == "MultiLineString":
                    lines = coords
                else:
                    continue
                for line in lines:
                    pts = _project_ring(line)
                    if len(pts) >= 2:
                        borders.append((_bbox(pts), pts))
        except Exception:
            logger.exception("Could not load border geometry %s", _BORDERS_GEOJSON)

        _basemap_data = {"land": land, "borders": borders}
        return _basemap_data


def _tile_cache_dir() -> Path:
    configured = os.getenv("FLIGHTWATCH_TILE_DIR", "/opt/opsroom-releases/flightwatch-tiles")
    path = Path(configured)
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write-test"
        probe.write_bytes(b"ok")
        probe.unlink()
        return path
    except OSError:
        fallback = Path(tempfile.gettempdir()) / "opsroom-flightwatch-tiles"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


def _graticule_step(z: int) -> int:
    if z <= 3:
        return 30
    if z <= 5:
        return 15
    if z == 6:
        return 5
    if z == 7:
        return 2
    return 1


def _render_basemap_tile(z: int, x: int, y: int) -> Image.Image:
    """Render one 256x256 basemap tile from the local Natural Earth data."""
    data = _load_basemap_data()
    n = 1 << z
    scale = n * TILE_SIZE
    ox, oy = x * TILE_SIZE, y * TILE_SIZE
    img = Image.new("RGB", (TILE_SIZE, TILE_SIZE), OCEAN)
    draw = ImageDraw.Draw(img)

    # Graticule on the ocean, before land is drawn over it.
    step = _graticule_step(z)
    lat_lo = _merc_y_inv((oy + TILE_SIZE) / scale)
    lat_hi = _merc_y_inv(oy / scale)
    lon_lo = x / n * 360.0 - 180.0
    lon_hi = (x + 1) / n * 360.0 - 180.0
    start_lat = math.floor(lat_lo / step) * step
    lat = start_lat
    while lat <= lat_hi + step:
        if -85.0 <= lat <= 85.0:
            gy = int(round(_merc_y(lat) * scale - oy))
            if 0 <= gy < TILE_SIZE:
                draw.line([(0, gy), (TILE_SIZE, gy)], fill=GRATICULE, width=1)
        lat += step
    start_lon = math.floor(lon_lo / step) * step
    lon = start_lon
    while lon <= lon_hi + step:
        gx = int(round(((lon + 180.0) / 360.0) * scale - ox))
        if 0 <= gx < TILE_SIZE:
            draw.line([(gx, 0), (gx, TILE_SIZE)], fill=GRATICULE, width=1)
        lon += step

    tile_box = (ox, oy, ox + TILE_SIZE, oy + TILE_SIZE)

    def _intersects(bbox: tuple[float, float, float, float]) -> bool:
        return not (
            bbox[2] * scale < tile_box[0]
            or bbox[0] * scale > tile_box[2]
            or bbox[3] * scale < tile_box[1]
            or bbox[1] * scale > tile_box[3]
        )

    land_fill = LAND
    for bbox, rings in data["land"]:
        if not _intersects(bbox):
            continue
        for index, ring in enumerate(rings):
            pts = [
                (int(round(px * scale - ox)), int(round(py * scale - oy)))
                for px, py in ring
            ]
            if len(pts) >= 3:
                draw.polygon(pts, fill=land_fill if index == 0 else OCEAN)
                if index == 0:
                    draw.line(pts + [pts[0]], fill=COAST, width=1)

    border_width = 1 if z <= 5 else 2
    for bbox, line in data["borders"]:
        if not _intersects(bbox):
            continue
        pts = [
            (int(round(px * scale - ox)), int(round(py * scale - oy)))
            for px, py in line
        ]
        if len(pts) >= 2:
            draw.line(pts, fill=BORDER, width=border_width)

    return img


def get_tile(z: int, x: int, y: int, stats: dict[str, int] | None = None) -> Image.Image:
    """Return a cached basemap tile, rendering it locally on first use."""
    n = 1 << z
    x = x % n
    cache_dir = _tile_cache_dir()
    path = cache_dir / str(z) / str(x) / f"{y}.png"
    try:
        if path.is_file():
            with Image.open(path) as cached:
                image = cached.convert("RGB")
            if stats is not None:
                stats["cached"] = stats.get("cached", 0) + 1
            return image
    except Exception:
        logger.warning("Cached tile unreadable, re-rendering: %s", path)

    image = _render_basemap_tile(z, x, y)
    if stats is not None:
        stats["rendered"] = stats.get("rendered", 0) + 1
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        image.save(tmp, format="PNG", optimize=True)
        os.replace(tmp, path)
    except Exception:
        logger.warning("Could not write basemap tile cache %s", path)
    return image


# ---------------------------------------------------------------------------
# Fonts
# ---------------------------------------------------------------------------

_FONT_REGULAR_CANDIDATES = [
    os.getenv("FLIGHTWATCH_FONT_REGULAR", ""),
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/arial.ttf",
]
_FONT_BOLD_CANDIDATES = [
    os.getenv("FLIGHTWATCH_FONT_BOLD", ""),
    "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "C:/Windows/Fonts/segoeuib.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]
_font_cache: dict[tuple[int, bool], Any] = {}


def _font(size: int, bold: bool = False) -> Any:
    key = (size, bold)
    cached = _font_cache.get(key)
    if cached is not None:
        return cached
    for candidate in _FONT_BOLD_CANDIDATES if bold else _FONT_REGULAR_CANDIDATES:
        if not candidate:
            continue
        try:
            if os.path.isfile(candidate):
                font = ImageFont.truetype(candidate, size)
                _font_cache[key] = font
                return font
        except Exception:
            continue
    font = ImageFont.load_default()
    _font_cache[key] = font
    return font


def _text_width(draw: ImageDraw.ImageDraw, text: str, font: Any) -> float:
    try:
        return float(draw.textlength(text, font=font))
    except Exception:
        bbox = draw.textbbox((0, 0), text, font=font)
        return float(bbox[2] - bbox[0])


def _truncate_text(
    draw: ImageDraw.ImageDraw, text: str, font: Any, max_width: float
) -> str:
    if _text_width(draw, text, font) <= max_width:
        return text
    trimmed = text
    while trimmed and _text_width(draw, trimmed + "...", font) > max_width:
        trimmed = trimmed[:-1]
    return (trimmed.rstrip() + "...") if trimmed else "..."


def _fit_value_font(
    draw: ImageDraw.ImageDraw, text: str, max_width: float, start: int = 28, floor: int = 15
) -> Any:
    size = start
    while size > floor:
        font = _font(size, True)
        if _text_width(draw, text, font) <= max_width:
            return font
        size -= 1
    return _font(floor, True)


def _dashed_line(
    draw: ImageDraw.ImageDraw,
    points: list[tuple[float, float]],
    fill: tuple[int, int, int],
    width: int = 3,
) -> None:
    """Draw a simple dashed polyline by sampling along its segments."""
    if len(points) < 2:
        return
    dash, gap = 9.0, 7.0
    carry = 0.0
    draw_on = True
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        seg_len = math.hypot(x2 - x1, y2 - y1)
        if seg_len <= 0:
            continue
        pos = 0.0
        while pos < seg_len:
            remaining = (dash if draw_on else gap) - carry
            step = min(remaining, seg_len - pos)
            t0 = pos / seg_len
            t1 = (pos + step) / seg_len
            if draw_on:
                draw.line(
                    [
                        (x1 + (x2 - x1) * t0, y1 + (y2 - y1) * t0),
                        (x1 + (x2 - x1) * t1, y1 + (y2 - y1) * t1),
                    ],
                    fill=fill,
                    width=width,
                )
            pos += step
            carry += step
            if carry >= (dash if draw_on else gap) - 1e-6:
                carry = 0.0
                draw_on = not draw_on


# ---------------------------------------------------------------------------
# VATSIM feed cache + trail
# ---------------------------------------------------------------------------


def _parse_iso_utc(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _normalize_vatsim_pilot(pilot: dict[str, Any], updated_at: datetime) -> dict[str, Any]:
    plan = pilot.get("flight_plan") or {}
    callsign = _norm_callsign(pilot.get("callsign"))
    aircraft_raw = str(plan.get("aircraft_short") or plan.get("aircraft") or "").strip()
    aircraft_type = aircraft_raw.split("/")[0].strip().upper() or None
    lat, lon = _num(pilot.get("latitude")), _num(pilot.get("longitude"))
    altitude, groundspeed = _num(pilot.get("altitude")), _num(pilot.get("groundspeed"))
    heading = _num(pilot.get("heading"))
    on_ground = bool(pilot.get("on_ground")) or (
        groundspeed in (0, None) and altitude in (0, None)
    )
    return {
        "source": "vatsim",
        "callsign": callsign,
        "name": str(pilot.get("name") or "").strip(),
        "aircraft": aircraft_raw or None,
        "aircraft_short": aircraft_type,
        "departure": _norm_icao(plan.get("departure")),
        "arrival": _norm_icao(plan.get("arrival")),
        "route": str(plan.get("route") or "").strip() or None,
        "latitude": lat,
        "longitude": lon,
        "altitude": altitude,
        "groundspeed": groundspeed,
        "heading": heading,
        "on_ground": on_ground,
        "updated_at": updated_at,
    }


class _VatsimState:
    def __init__(self) -> None:
        self.lock = asyncio.Lock()
        self.data: dict[str, Any] | None = None
        self.pilots: dict[str, dict[str, Any]] = {}
        self.trails: dict[str, list[tuple[float, float]]] = {}
        self.updated_at: datetime | None = None
        self.last_ok_mono: float | None = None
        self.last_attempt_mono: float = 0.0
        self.last_attempt_utc: datetime | None = None
        self.last_error: str | None = None


_vatsim = _VatsimState()
_vatsim_task: asyncio.Task | None = None


def _update_vatsim_trails(pilots: dict[str, dict[str, Any]]) -> None:
    new_trails: dict[str, list[tuple[float, float]]] = {}
    for callsign, pilot in pilots.items():
        pos = _valid_position(pilot.get("latitude"), pilot.get("longitude"))
        if pos is None:
            continue
        old = _vatsim.trails.get(callsign, [])
        trail = list(old)
        if not trail or haversine_nm(trail[-1][0], trail[-1][1], pos[0], pos[1]) >= 0.2:
            trail.append(pos)
        if len(trail) > TRAIL_MAX_POINTS:
            trail = trail[-TRAIL_MAX_POINTS:]
        new_trails[callsign] = trail
    _vatsim.trails = new_trails


def _ingest_vatsim_data(data: dict[str, Any], *, now_mono: float | None = None) -> None:
    """Parse a VATSIM feed payload into the cache (also used by tests)."""
    pilots_raw = data.get("pilots") or []
    general = data.get("general") or {}
    updated_at = _parse_iso_utc(general.get("update_timestamp")) or _utcnow()
    pilots: dict[str, dict[str, Any]] = {}
    for pilot in pilots_raw:
        if not isinstance(pilot, dict):
            continue
        callsign = _norm_callsign(pilot.get("callsign"))
        if not callsign or not CALLSIGN_RE.match(callsign):
            continue
        pilots[callsign] = _normalize_vatsim_pilot(pilot, updated_at)
    _vatsim.data = data
    _vatsim.pilots = pilots
    _vatsim.updated_at = updated_at
    _vatsim.last_ok_mono = _mono() if now_mono is None else now_mono
    _vatsim.last_attempt_mono = _vatsim.last_ok_mono
    _vatsim.last_attempt_utc = _utcnow()
    _vatsim.last_error = None
    _update_vatsim_trails(pilots)
    _ops.purge()


async def _fetch_vatsim_json() -> dict[str, Any]:
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(_HTTP_TIMEOUT),
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    ) as client:
        response = await client.get(VATSIM_DATA_URL)
        response.raise_for_status()
        data = response.json()
    if not isinstance(data, dict) or not isinstance(data.get("pilots"), list):
        raise ValueError("unexpected VATSIM feed shape")
    return data


async def refresh_vatsim(*, force: bool = False) -> None:
    """Refresh the VATSIM feed cache at most once per 20 seconds."""
    now = _mono()
    if not force and _vatsim.last_error is None and _vatsim.data is not None:
        if now - _vatsim.last_attempt_mono < VATSIM_REFRESH_SECONDS:
            return
    async with _vatsim.lock:
        now = _mono()
        if not force and _vatsim.data is not None:
            if now - _vatsim.last_attempt_mono < VATSIM_REFRESH_SECONDS:
                return
        if not force and _vatsim.data is None and _vatsim.last_error is not None:
            if now - _vatsim.last_attempt_mono < 5.0:
                return
        _vatsim.last_attempt_mono = now
        _vatsim.last_attempt_utc = _utcnow()
        try:
            data = await _fetch_vatsim_json()
            _ingest_vatsim_data(data)
            logger.info("VATSIM feed refreshed: %d pilots", len(_vatsim.pilots))
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - feed failure must not crash
            _vatsim.last_error = str(exc)[:200] or exc.__class__.__name__
            logger.warning("VATSIM feed fetch failed: %s", _vatsim.last_error)


def _feed_status() -> str:
    """Return 'ok', 'stale' or 'down' for the VATSIM cache."""
    if _vatsim.data is None or _vatsim.last_ok_mono is None:
        return "down"
    now_mono = _mono()
    if now_mono - _vatsim.last_ok_mono > FEED_STALE_SECONDS:
        return "stale"
    if _vatsim.updated_at is not None:
        age = (_utcnow() - _vatsim.updated_at).total_seconds()
        if age > FEED_TS_STALE_SECONDS:
            return "stale"
    return "ok"


async def _vatsim_loop() -> None:
    while True:
        try:
            await refresh_vatsim()
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            logger.exception("VATSIM refresh loop error")
        await asyncio.sleep(VATSIM_REFRESH_SECONDS)


def start_tasks() -> None:
    """Start the background VATSIM poller (called from app startup)."""
    global _vatsim_task
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    if _vatsim_task is None or _vatsim_task.done():
        _vatsim_task = loop.create_task(_vatsim_loop(), name="flightwatch-vatsim")


# ---------------------------------------------------------------------------
# Ops Room opt-in store (in memory only, no history)
# ---------------------------------------------------------------------------


class OpsError(Exception):
    def __init__(self, status: int, code: str) -> None:
        super().__init__(code)
        self.status = status
        self.code = code


@dataclass
class OpsCode:
    code: str
    device_id: str
    callsign: str
    issued_mono: float
    expires_mono: float
    used: bool = False


@dataclass
class OpsToken:
    token_hash: str
    device_id: str
    callsign: str
    issued_mono: float
    expires_mono: float


@dataclass
class OpsPosition:
    callsign: str
    type: str
    latitude: float
    longitude: float
    altitude_ft: float
    groundspeed_kt: float
    heading_deg: float
    departure: str | None
    arrival: str | None
    on_ground: bool
    updated_at: datetime
    updated_mono: float
    trail: list[tuple[float, float]] = field(default_factory=list)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class OpsRoomStore:
    """In-memory opt-in share state.  Nothing is persisted."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._codes: dict[str, OpsCode] = {}
        self._tokens: dict[str, OpsToken] = {}
        self._positions: dict[str, OpsPosition] = {}

    # -- cleanup -----------------------------------------------------------

    def purge(self) -> None:
        dropped_positions: list[str] = []
        now_mono = _mono()
        with self._lock:
            # Keep expired codes for one extra TTL window so a late claim
            # gets the explicit ``code_expired`` answer, not ``unknown_code``.
            for code in list(self._codes.values()):
                if code.expires_mono + CODE_TTL_SECONDS <= now_mono:
                    self._codes.pop(code.code, None)
            for token_hash, token in list(self._tokens.items()):
                if token.expires_mono <= now_mono:
                    self._tokens.pop(token_hash, None)
            for callsign, pos in list(self._positions.items()):
                if now_mono - pos.updated_mono > OPS_QUIET_SECONDS:
                    self._positions.pop(callsign, None)
                    dropped_positions.append(callsign)
        for callsign in dropped_positions:
            _cache_invalidate(callsign)

    def reset(self) -> None:
        with self._lock:
            self._codes.clear()
            self._tokens.clear()
            self._positions.clear()

    # -- pairing codes -----------------------------------------------------

    def issue_code(self, device_id: str, callsign: str) -> dict[str, Any]:
        self.purge()
        now_mono = _mono()
        now_utc = _utcnow()
        expires_mono = now_mono + CODE_TTL_SECONDS
        with self._lock:
            # One active unused code per device + callsign.
            for code in list(self._codes.values()):
                if (
                    code.device_id == device_id
                    and code.callsign == callsign
                    and not code.used
                ):
                    self._codes.pop(code.code, None)
            if len(self._codes) > 5000:
                raise OpsError(503, "busy")
            while True:
                raw = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
                pretty = f"{raw[:4]}-{raw[4:]}"
                if raw not in self._codes:
                    break
            self._codes[raw] = OpsCode(
                code=raw,
                device_id=device_id,
                callsign=callsign,
                issued_mono=now_mono,
                expires_mono=expires_mono,
            )
        return {
            "code": pretty,
            "callsign": callsign,
            "expires_at": _iso(now_utc + timedelta(seconds=CODE_TTL_SECONDS)),
            "expires_in": int(CODE_TTL_SECONDS),
        }

    def claim_code(self, code: str, device_id: str) -> dict[str, Any]:
        self.purge()
        now_mono = _mono()
        now_utc = _utcnow()
        with self._lock:
            record = self._codes.get(code)
            if record is None:
                raise OpsError(403, "unknown_code")
            if record.expires_mono <= now_mono:
                raise OpsError(403, "code_expired")
            if record.used:
                raise OpsError(403, "code_used")
            if record.device_id != device_id:
                raise OpsError(403, "device_mismatch")
            record.used = True
            callsign = record.callsign
            # Revoke any token previously issued for the same device/flight.
            for token_hash, token in list(self._tokens.items()):
                if token.device_id == device_id and token.callsign == callsign:
                    self._tokens.pop(token_hash, None)
            token = "fwt_" + secrets.token_urlsafe(32)
            expires_mono = now_mono + TOKEN_TTL_SECONDS
            self._tokens[_token_hash(token)] = OpsToken(
                token_hash=_token_hash(token),
                device_id=device_id,
                callsign=callsign,
                issued_mono=now_mono,
                expires_mono=expires_mono,
            )
        return {
            "token": token,
            "token_type": "flightwatch",
            "callsign": callsign,
            "expires_at": _iso(now_utc + timedelta(seconds=TOKEN_TTL_SECONDS)),
            "expires_in": int(TOKEN_TTL_SECONDS),
        }

    def _valid_token(self, token: str) -> OpsToken:
        if not token or len(token) > 128:
            raise OpsError(403, "bad_token")
        self.purge()
        now_mono = _mono()
        with self._lock:
            record = self._tokens.get(_token_hash(token))
            if record is None or record.expires_mono <= now_mono:
                raise OpsError(403, "bad_token")
            return record

    def token_callsign(self, token: str) -> str:
        return self._valid_token(token).callsign

    # -- live positions ----------------------------------------------------

    def post_position(self, token: str, payload: dict[str, Any]) -> dict[str, Any]:
        record = self._valid_token(token)
        now_mono = _mono()
        now_utc = _utcnow()
        with self._lock:
            # Re-check the token under the lock (another stop could race).
            current = self._tokens.get(_token_hash(token))
            if current is None or current.expires_mono <= now_mono:
                raise OpsError(403, "bad_token")
            callsign = record.callsign
            lat = float(payload["latitude"])
            lon = float(payload["longitude"])
            previous = self._positions.get(callsign)
            trail: list[tuple[float, float]] = []
            if previous is not None:
                trail = list(previous.trail)
                moved = haversine_nm(
                    previous.latitude, previous.longitude, lat, lon
                )
                if moved >= 0.05:
                    trail.append((previous.latitude, previous.longitude))
                    if len(trail) > TRAIL_MAX_POINTS:
                        trail = trail[-TRAIL_MAX_POINTS:]
            position = OpsPosition(
                callsign=callsign,
                type=payload["type"],
                latitude=lat,
                longitude=lon,
                altitude_ft=float(payload["altitude_ft"]),
                groundspeed_kt=float(payload["groundspeed_kt"]),
                heading_deg=float(payload["heading_deg"]) % 360.0,
                departure=payload.get("departure"),
                arrival=payload.get("arrival"),
                on_ground=bool(payload.get("on_ground", False)),
                updated_at=now_utc,
                updated_mono=now_mono,
                trail=trail,
            )
            self._positions[callsign] = position
        # If a stale/not-found render was cached before the flight appeared,
        # drop it so the next request shows the aircraft promptly.
        _cache_invalidate_if_not_live_ops(callsign)
        return {
            "callsign": callsign,
            "updated_at": _iso(now_utc),
            "next_update_seconds": 20,
        }

    def stop(self, token: str) -> dict[str, Any]:
        record = self._valid_token(token)
        with self._lock:
            callsign = record.callsign
            for token_hash, item in list(self._tokens.items()):
                if item.device_id == record.device_id and item.callsign == callsign:
                    self._tokens.pop(token_hash, None)
            self._positions.pop(callsign, None)
            for code_key, code in list(self._codes.items()):
                if code.device_id == record.device_id and code.callsign == callsign:
                    self._codes.pop(code_key, None)
        _cache_invalidate(callsign)
        return {"stopped": True, "callsign": callsign}

    def get_active(self, callsign: str) -> OpsPosition | None:
        self.purge()
        with self._lock:
            pos = self._positions.get(callsign)
            if pos is None:
                return None
            if _mono() - pos.updated_mono > OPS_QUIET_SECONDS:
                self._positions.pop(callsign, None)
                _cache_invalidate(callsign)
                return None
            return pos


_ops = OpsRoomStore()


# ---------------------------------------------------------------------------
# Render cache
# ---------------------------------------------------------------------------

_render_cache: dict[str, dict[str, Any]] = {}
_render_cache_lock = threading.Lock()


def _cache_get(callsign: str, now_mono: float) -> tuple[bytes, dict[str, Any], float] | None:
    with _render_cache_lock:
        entry = _render_cache.get(callsign)
        if entry is None:
            return None
        if entry["expires_mono"] <= now_mono:
            _render_cache.pop(callsign, None)
            return None
        remaining = max(1, int(math.ceil(entry["expires_mono"] - now_mono)))
        return entry["png"], dict(entry["meta"]), remaining


def _cache_put(
    callsign: str,
    now_mono: float,
    ttl: float,
    png: bytes,
    meta: dict[str, Any],
) -> None:
    if ttl <= 0:
        return
    with _render_cache_lock:
        if len(_render_cache) > 2000:
            for key in [k for k, v in _render_cache.items() if v["expires_mono"] <= now_mono]:
                _render_cache.pop(key, None)
            while len(_render_cache) > 1500:
                _render_cache.pop(next(iter(_render_cache)))
        _render_cache[callsign] = {
            "expires_mono": now_mono + ttl,
            "png": png,
            "meta": dict(meta),
        }


def _cache_invalidate(callsign: str) -> None:
    with _render_cache_lock:
        _render_cache.pop(callsign, None)


def _cache_invalidate_if_not_live_ops(callsign: str) -> None:
    with _render_cache_lock:
        entry = _render_cache.get(callsign)
        if entry is None:
            return
        meta = entry.get("meta") or {}
        if not (meta.get("source") == "opsroom" and meta.get("state") == "live"):
            _render_cache.pop(callsign, None)


def _cache_reset() -> None:
    with _render_cache_lock:
        _render_cache.clear()


# ---------------------------------------------------------------------------
# Map resolution + rendering
# ---------------------------------------------------------------------------


@dataclass
class RenderInfo:
    state: str  # live, no_position, stale, not_found, feed_down
    callsign: str
    source: str | None = None
    flight: dict[str, Any] | None = None
    dep: Airport | None = None
    arr: Airport | None = None
    position: tuple[float, float] | None = None
    trail: list[tuple[float, float]] = field(default_factory=list)
    updated_at: datetime | None = None
    now: datetime | None = None
    time_prefix: str = "Updated"
    feed_phase: str = "down"  # down / stale
    active_until_mono: float | None = None


def _ops_flight_dict(pos: OpsPosition) -> dict[str, Any]:
    return {
        "source": "opsroom",
        "callsign": pos.callsign,
        "aircraft": pos.type,
        "aircraft_short": pos.type,
        "departure": pos.departure,
        "arrival": pos.arrival,
        "latitude": pos.latitude,
        "longitude": pos.longitude,
        "altitude": pos.altitude_ft,
        "groundspeed": pos.groundspeed_kt,
        "heading": pos.heading_deg,
        "on_ground": pos.on_ground,
        "updated_at": pos.updated_at,
    }


def _resolve_info(callsign: str) -> RenderInfo:
    now_utc = _utcnow()
    feed_status = _feed_status()
    pilot = _vatsim.pilots.get(callsign) if _vatsim.data is not None else None

    if pilot is not None and feed_status == "ok":
        dep = get_airport(pilot.get("departure"))
        arr = get_airport(pilot.get("arrival"))
        pos = _valid_position(pilot.get("latitude"), pilot.get("longitude"))
        if pos is not None:
            trail = list(_vatsim.trails.get(callsign, []))
            return RenderInfo(
                state="live",
                callsign=callsign,
                source="vatsim",
                flight=pilot,
                dep=dep,
                arr=arr,
                position=pos,
                trail=trail,
                updated_at=_vatsim.updated_at,
                now=now_utc,
                time_prefix="Updated",
            )
        return RenderInfo(
            state="no_position",
            callsign=callsign,
            source="vatsim",
            flight=pilot,
            dep=dep,
            arr=arr,
            position=None,
            updated_at=_vatsim.updated_at,
            now=now_utc,
            time_prefix="Updated",
        )

    ops_pos = _ops.get_active(callsign)
    if ops_pos is not None:
        pos = _valid_position(ops_pos.latitude, ops_pos.longitude)
        if pos is not None:
            flight = _ops_flight_dict(ops_pos)
            return RenderInfo(
                state="live",
                callsign=callsign,
                source="opsroom",
                flight=flight,
                dep=get_airport(ops_pos.departure),
                arr=get_airport(ops_pos.arrival),
                position=pos,
                trail=list(ops_pos.trail),
                updated_at=ops_pos.updated_at,
                now=now_utc,
                time_prefix="Updated",
                active_until_mono=ops_pos.updated_mono + OPS_QUIET_SECONDS,
            )

    if feed_status != "ok":
        if pilot is not None and _vatsim.data is not None:
            return RenderInfo(
                state="stale",
                callsign=callsign,
                source="vatsim",
                flight=pilot,
                dep=get_airport(pilot.get("departure")),
                arr=get_airport(pilot.get("arrival")),
                position=None,
                updated_at=_vatsim.updated_at,
                now=now_utc,
                time_prefix="Last updated",
                feed_phase="stale",
            )
        if _vatsim.updated_at is not None:
            updated = _vatsim.updated_at
            prefix = "Last updated"
        else:
            updated = _vatsim.last_attempt_utc
            prefix = "Last checked"
        return RenderInfo(
            state="feed_down",
            callsign=callsign,
            source=None,
            flight=None,
            updated_at=updated,
            now=now_utc,
            time_prefix=prefix,
            feed_phase="stale" if feed_status == "stale" else "down",
        )

    return RenderInfo(
        state="not_found",
        callsign=callsign,
        source=None,
        flight=None,
        updated_at=now_utc,
        now=now_utc,
        time_prefix="Checked",
    )


# -- fit / projection -------------------------------------------------------


@dataclass
class _View:
    zoom: int
    k: float
    world: float
    cx_world: float
    cy_world: float


def _fit_view(points: list[tuple[float, float]]) -> _View:
    """Compute tile zoom, scale and centre for normalized Mercator points."""
    if not points:
        zoom = 2
        world = TILE_SIZE * (1 << zoom)
        return _View(zoom, 1.0, world, 0.5 * world, _merc_y(25.0) * world)

    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    cx_norm = (min_x + max_x) / 2.0
    cy_norm = (min_y + max_y) / 2.0

    pad_x, pad_y = 120.0, 95.0
    avail_w = WIDTH - 2 * pad_x
    avail_h = MAP_H - 2 * pad_y
    span_x = max_x - min_x
    span_y = max_y - min_y

    if span_x < 1e-5 and span_y < 1e-5:
        zoom = 6
        k = 1.0
        world = TILE_SIZE * (1 << zoom)
        return _View(zoom, k, world, cx_norm * world, cy_norm * world)

    eff_x = max(span_x, 1e-4)
    eff_y = max(span_y, 1e-4)
    fit = min(avail_w / (eff_x * TILE_SIZE), avail_h / (eff_y * TILE_SIZE))
    zoom = int(math.floor(math.log2(max(fit, 1.0))))
    zoom = max(2, min(7, zoom))

    world = TILE_SIZE * (1 << zoom)
    k = min(avail_w / (eff_x * world), avail_h / (eff_y * world))
    # If the fit would upscale the 256 px tiles noticeably, step up one
    # zoom level for a crisp render (k then drops below 1).
    if k > 1.35 and zoom < 8:
        zoom += 1

    while True:
        world = TILE_SIZE * (1 << zoom)
        k = max(0.15, min(2.5, min(avail_w / (eff_x * world), avail_h / (eff_y * world))))
        cx_world = cx_norm * world
        cy_world = cy_norm * world
        left = cx_world - (WIDTH / 2) / k
        right = cx_world + (WIDTH / 2) / k
        top = cy_world - (MAP_H / 2) / k
        bottom = cy_world + (MAP_H / 2) / k
        n = 1 << zoom
        cols = int(math.floor(right / TILE_SIZE)) - int(math.floor(left / TILE_SIZE)) + 1
        rows = min(n - 1, int(math.floor(bottom / TILE_SIZE))) - max(
            0, int(math.floor(top / TILE_SIZE))
        ) + 1
        # Keep the tile count bounded even for extreme aspect ratios.
        if cols * max(1, rows) <= 20 or zoom <= 2:
            break
        zoom -= 1

    world = TILE_SIZE * (1 << zoom)
    k = max(0.15, min(2.5, min(avail_w / (eff_x * world), avail_h / (eff_y * world))))
    return _View(zoom, k, world, cx_norm * world, cy_norm * world)


def _screen_point(view: _View, lat: float, lon_unwrapped: float) -> tuple[float, float]:
    wx = _merc_x(lon_unwrapped) * view.world
    wy = _merc_y(lat) * view.world
    sx = WIDTH / 2.0 + (wx - view.cx_world) * view.k
    sy = MAP_H / 2.0 + (wy - view.cy_world) * view.k
    return (sx, sy)


def _draw_basemap(img: Image.Image, view: _View, stats: dict[str, int]) -> None:
    canvas = Image.new("RGB", (WIDTH, MAP_H), OCEAN)
    tile_px = TILE_SIZE * view.k
    tw = max(1, int(round(tile_px)))
    n = 1 << view.zoom
    left = view.cx_world - (WIDTH / 2.0) / view.k
    right = view.cx_world + (WIDTH / 2.0) / view.k
    top = view.cy_world - (MAP_H / 2.0) / view.k
    bottom = view.cy_world + (MAP_H / 2.0) / view.k
    col0 = int(math.floor(left / TILE_SIZE))
    col1 = int(math.floor(right / TILE_SIZE))
    row0 = max(0, int(math.floor(top / TILE_SIZE)))
    row1 = min(n - 1, int(math.floor(bottom / TILE_SIZE)))
    if (col1 - col0 + 1) * (row1 - row0 + 1) > 24:
        # Safety valve: never fetch more than a couple of dozen tiles.
        col0 = min(col0 + 1, col1)
        col1 = max(col0, col1 - 1)
    stats["zoom"] = view.zoom
    for col in range(col0, col1 + 1):
        for row in range(row0, row1 + 1):
            tile = get_tile(view.zoom, col % n, row, stats)
            if tw != TILE_SIZE:
                tile = tile.resize((tw, tw), Image.Resampling.LANCZOS)
            px = int(round(WIDTH / 2.0 + (col * TILE_SIZE - view.cx_world) * view.k))
            py = int(round(MAP_H / 2.0 + (row * TILE_SIZE - view.cy_world) * view.k))
            canvas.paste(tile, (px, py))
    img.paste(canvas, (0, 0))


def _draw_plane(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    heading: float,
    color: tuple[int, int, int],
) -> None:
    rad = math.radians(heading)
    fx, fy = math.sin(rad), -math.cos(rad)
    rx, ry = math.cos(rad), math.sin(rad)
    shape = [
        (0.0, 22.0),
        (4.0, 4.0),
        (18.0, -4.0),
        (18.0, -9.0),
        (4.0, -8.0),
        (3.0, -20.0),
        (-3.0, -20.0),
        (-4.0, -8.0),
        (-18.0, -9.0),
        (-18.0, -4.0),
        (-4.0, 4.0),
    ]
    pts = [(cx + fx * f + rx * r, cy + fy * f + ry * r) for r, f in shape]
    draw.polygon(pts, fill=color)
    draw.line(pts + [pts[0]], fill=(8, 14, 24), width=2)
    # Heading tick ahead of the nose makes the direction obvious at a glance.
    draw.line(
        [(cx + fx * 22, cy + fy * 22), (cx + fx * 36, cy + fy * 36)],
        fill=color,
        width=3,
    )


def _draw_pill(
    draw: ImageDraw.ImageDraw,
    x: float,
    y: float,
    text: str,
    font: Any,
    *,
    fg: tuple[int, int, int] = TEXT,
    bg: tuple[int, int, int] = (9, 15, 25),
    outline: tuple[int, int, int] | None = (45, 62, 84),
    pad_x: int = 12,
    pad_y: int = 7,
    radius: int = 9,
) -> tuple[int, int, int, int]:
    width = _text_width(draw, text, font) + pad_x * 2
    try:
        ascent, descent = font.getmetrics()
        text_h = ascent + descent
    except Exception:
        bbox = draw.textbbox((0, 0), text, font=font)
        text_h = bbox[3] - bbox[1]
    height = text_h + pad_y * 2
    x0, y0 = int(round(x)), int(round(y))
    x1, y1 = x0 + int(round(width)), y0 + height
    draw.rounded_rectangle(
        [x0, y0, x1, y1], radius=radius, fill=bg, outline=outline, width=2
    )
    draw.text((x0 + pad_x, y0 + pad_y), text, font=font, fill=fg)
    return (x0, y0, x1, y1)


def _draw_center_message(
    draw: ImageDraw.ImageDraw,
    title: str,
    lines: list[str],
    accent: tuple[int, int, int],
) -> None:
    title_font = _font(34, True)
    line_font = _font(19)
    line_gap = 8
    title_h = 42
    lines_h = len(lines) * 26 + max(0, len(lines) - 1) * line_gap
    box_h = 26 + title_h + 12 + lines_h + 26
    widths = [_text_width(draw, title, title_font)] + [
        _text_width(draw, line, line_font) for line in lines
    ]
    box_w = max(420, int(max(widths) + 72))
    box_w = min(box_w, WIDTH - 80)
    x0 = (WIDTH - box_w) // 2
    y0 = (MAP_H - box_h) // 2
    draw.rounded_rectangle(
        [x0, y0, x0 + box_w, y0 + box_h],
        radius=16,
        fill=(8, 14, 24),
        outline=accent,
        width=2,
    )
    draw.text(
        (WIDTH / 2, y0 + 26), title, font=title_font, fill=TEXT, anchor="ma"
    )
    line_y = y0 + 26 + title_h + 12
    for line in lines:
        draw.text(
            (WIDTH / 2, line_y), line, font=line_font, fill=TEXT_MUTED, anchor="ma"
        )
        line_y += 26 + line_gap


def _draw_airport(
    draw: ImageDraw.ImageDraw,
    airport: Airport,
    sx: float,
    sy: float,
    role: str,
    side: str,
    accent: tuple[int, int, int],
    *,
    dim: bool = False,
) -> None:
    icao_font = _font(23, True)
    name_font = _font(15)
    role_font = _font(13, True)
    name = airport.name or "Airport"
    while len(name) > 34:
        name = name[:-1].rstrip()
    role_label = role
    line1 = f"{airport.ident}  {role_label}"
    pad_x, pad_y = 11, 8
    w1 = _text_width(draw, line1, icao_font)
    w2 = _text_width(draw, name, name_font)
    bw = int(max(w1, w2, 90) + pad_x * 2)
    bh = 23 + 6 + 16 + pad_y * 2
    gap = 18
    if side == "right":
        bx, by = sx + gap, sy - bh / 2
    elif side == "left":
        bx, by = sx - gap - bw, sy - bh / 2
    elif side == "above":
        bx, by = sx - bw / 2, sy - gap - bh
    else:  # below
        bx, by = sx - bw / 2, sy + gap
    bx = max(10, min(WIDTH - 10 - bw, bx))
    by = max(10, min(MAP_H - 10 - bh, by))

    # Leader line (drawn first so the label box covers its end).
    box_cx, box_cy = bx + bw / 2, by + bh / 2
    draw.line([(sx, sy), (box_cx, box_cy)], fill=(100, 116, 139), width=1)

    marker_color = (226, 232, 240) if not dim else (148, 163, 184)
    draw.ellipse(
        [sx - 10, sy - 10, sx + 10, sy + 10],
        fill=(9, 15, 25),
        outline=accent if not dim else (100, 116, 139),
        width=3,
    )
    draw.ellipse([sx - 3.5, sy - 3.5, sx + 3.5, sy + 3.5], fill=marker_color)

    draw.rounded_rectangle(
        [bx, by, bx + bw, by + bh],
        radius=8,
        fill=(9, 16, 27),
        outline=(48, 66, 90),
        width=1,
    )
    draw.text(
        (bx + pad_x, by + pad_y),
        airport.ident,
        font=icao_font,
        fill=accent if not dim else (170, 186, 204),
    )
    ident_w = _text_width(draw, airport.ident, icao_font)
    draw.text(
        (bx + pad_x + ident_w + 8, by + pad_y + 8),
        role_label,
        font=role_font,
        fill=TEXT_DIM,
    )
    draw.text(
        (bx + pad_x, by + pad_y + 27),
        _truncate_text(draw, name, name_font, bw - pad_x * 2),
        font=name_font,
        fill=TEXT_MUTED,
    )


def _render_image(info: RenderInfo, stats: dict[str, int]) -> bytes:
    img = Image.new("RGB", (WIDTH, HEIGHT), PANEL_BG)
    flight = info.flight or {}
    source = info.source
    is_live = info.state == "live" and info.position is not None
    now = info.now or _utcnow()

    # -- decide the view ----------------------------------------------------
    dep, arr = info.dep, info.arr
    route_latlons: list[tuple[float, float]] = []
    dep_ll: tuple[float, float] | None = None
    arr_ll: tuple[float, float] | None = None
    if dep is not None and arr is not None and dep.ident != arr.ident:
        route_latlons = great_circle_points(dep.lat, dep.lon, arr.lat, arr.lon)
    elif dep is not None:
        dep_ll = (dep.lat, dep.lon)
    elif arr is not None:
        arr_ll = (arr.lat, arr.lon)

    # Unwrap longitudes around the first reference so antimeridian routes
    # stay continuous in the projection.
    ref_lon: float | None = None
    route_unwrapped: list[tuple[float, float]] = []
    if route_latlons:
        ref_lon = route_latlons[0][1]
        prev = ref_lon
        for lat, lon in route_latlons:
            lon_u = _unwrap_lon(lon, prev)
            route_unwrapped.append((lat, lon_u))
            prev = lon_u
        dep_ll = (dep.lat, _unwrap_lon(dep.lon, ref_lon)) if dep is not None else None
        arr_ll = (
            (arr.lat, _unwrap_lon(arr.lon, route_unwrapped[-1][1]))
            if arr is not None
            else None
        )
    elif dep is not None:
        ref_lon = dep.lon
        dep_ll = (dep.lat, dep.lon)
        if arr is not None:
            arr_ll = (arr.lat, _unwrap_lon(arr.lon, ref_lon))
    elif arr is not None:
        ref_lon = arr.lon
        arr_ll = (arr.lat, arr.lon)
    elif info.position is not None:
        ref_lon = info.position[1]

    pos_ll: tuple[float, float] | None = None
    trail_ll: list[tuple[float, float]] = []
    if is_live and info.position is not None:
        ref = ref_lon if ref_lon is not None else info.position[1]
        pos_ll = (info.position[0], _unwrap_lon(info.position[1], ref))
        # Unwrap the trail relative to the aircraft, walking backwards.
        prev = pos_ll[1]
        trail_list: list[tuple[float, float]] = []
        for lat, lon in reversed(info.trail[-TRAIL_MAX_POINTS:]):
            lon_u = _unwrap_lon(lon, prev)
            trail_list.append((lat, lon_u))
            prev = lon_u
        trail_ll = list(reversed(trail_list))

    view_points: list[tuple[float, float]] = []
    for lat, lon in route_unwrapped:
        view_points.append((_merc_x(lon), _merc_y(lat)))
    for point in (dep_ll, arr_ll, pos_ll):
        if point is not None:
            view_points.append((_merc_x(point[1]), _merc_y(point[0])))
    for lat, lon in trail_ll:
        view_points.append((_merc_x(lon), _merc_y(lat)))
    view = _fit_view(view_points)

    _draw_basemap(img, view, stats)
    draw = ImageDraw.Draw(img)

    # -- route + airports ---------------------------------------------------
    if route_unwrapped and info.state not in ("not_found", "feed_down"):
        route_screen = [_screen_point(view, lat, lon) for lat, lon in route_unwrapped]
        if is_live:
            draw.line(route_screen, fill=ROUTE_GLOW, width=10)
            draw.line(route_screen, fill=ROUTE_CORE, width=4)
        else:
            _dashed_line(draw, route_screen, ROUTE_DIM, width=3)

    dep_point = dep_ll[1] if dep_ll is not None else None
    arr_point = arr_ll[1] if arr_ll is not None else None
    dep_screen = _screen_point(view, dep.lat, dep_point) if (dep and dep_point is not None) else None
    arr_screen = _screen_point(view, arr.lat, arr_point) if (arr and arr_point is not None) else None

    if info.state not in ("not_found", "feed_down") and (dep_screen or arr_screen):
        # Work out label sides from the relative positions of the airports.
        dep_side, arr_side = "below", "above"
        if dep_screen and arr_screen:
            dx = arr_screen[0] - dep_screen[0]
            if abs(dx) < 70:
                dep_side, arr_side = "below", "above"
            elif dx > 0:
                dep_side, arr_side = "left", "right"
            else:
                dep_side, arr_side = "right", "left"
        dim_airports = not is_live
        same_airport = (
            dep is not None
            and arr is not None
            and dep.ident == arr.ident
            and dep_screen is not None
        )
        if same_airport:
            _draw_airport(
                draw,
                dep,
                dep_screen[0],
                dep_screen[1],
                "DEP/ARR",
                "right",
                ACCENT_VATSIM,
                dim=dim_airports,
            )
        else:
            if dep is not None and dep_screen is not None:
                _draw_airport(
                    draw,
                    dep,
                    dep_screen[0],
                    dep_screen[1],
                    "DEP",
                    dep_side,
                    ACCENT_VATSIM,
                    dim=dim_airports,
                )
            if arr is not None and arr_screen is not None:
                _draw_airport(
                    draw,
                    arr,
                    arr_screen[0],
                    arr_screen[1],
                    "ARR",
                    arr_side,
                    ACCENT_ARRIVAL,
                    dim=dim_airports,
                )

    # -- trail + aircraft ---------------------------------------------------
    plane_color = ACCENT_OPS if source == "opsroom" else PLANE_VATSIM
    if is_live and pos_ll is not None:
        plane_screen = _screen_point(view, pos_ll[0], pos_ll[1])
        if trail_ll:
            trail_screen = [_screen_point(view, lat, lon) for lat, lon in trail_ll]
            trail_screen.append(plane_screen)
            trail_color = (
                (150, 104, 222) if source == "opsroom" else (214, 170, 32)
            )
            if len(trail_screen) >= 2:
                draw.line(trail_screen, fill=trail_color, width=3)
            for tx, ty in trail_screen[:-1]:
                draw.ellipse(
                    [tx - 2.5, ty - 2.5, tx + 2.5, ty + 2.5], fill=trail_color
                )
        heading = _num(flight.get("heading"))
        if heading is None:
            if len(trail_ll) >= 2:
                heading = initial_bearing(
                    trail_ll[-1][0], trail_ll[-1][1], pos_ll[0], pos_ll[1]
                )
            else:
                heading = 0.0
        heading = float(heading) % 360.0
        _draw_plane(draw, plane_screen[0], plane_screen[1], heading, plane_color)

        # Callsign + heading tag by the aircraft.
        heading_text = f"{int(round(heading)) % 360:03d}\u00b0"
        if source == "opsroom":
            tag_text = f"OPS ROOM  {info.callsign}  {heading_text}"
        else:
            tag_text = f"{info.callsign}  {heading_text}"
        tag_font = _font(19, True)
        tw = _text_width(draw, tag_text, tag_font) + 24
        tx = plane_screen[0] - tw / 2
        ty = plane_screen[1] - 72
        if ty < 10:
            ty = plane_screen[1] + 42
        tx = max(10, min(WIDTH - 10 - tw, tx))
        ty = max(10, min(MAP_H - 10 - 38, ty))
        _draw_pill(
            draw,
            tx,
            ty,
            tag_text,
            tag_font,
            fg=TEXT,
            outline=plane_color,
            pad_x=12,
            pad_y=7,
        )

    # -- honest empty / missing / stale states ------------------------------
    if info.state == "no_position":
        _draw_center_message(
            draw,
            "NO POSITION",
            [
                "Aircraft found, but the latest update has no current position.",
                f"Last updated {_fmt_utc(info.updated_at)}",
            ],
            ACCENT_WARN,
        )
    elif info.state == "stale":
        _draw_center_message(
            draw,
            "NO POSITION",
            [
                "VATSIM data is stale. Showing the route only.",
                f"Last updated {_fmt_utc(info.updated_at)}",
            ],
            ACCENT_STALE,
        )
    elif info.state == "feed_down":
        title = (
            "VATSIM FEED STALE"
            if info.feed_phase == "stale"
            else "VATSIM FEED UNAVAILABLE"
        )
        detail = (
            f"Last updated {_fmt_utc(info.updated_at)}"
            if info.updated_at is not None
            else "No feed update received yet"
        )
        _draw_center_message(
            draw,
            title,
            ["Live positions cannot be shown while the feed is not current.", detail],
            ACCENT_ERROR,
        )
    elif info.state == "not_found":
        _draw_center_message(
            draw,
            "NO AIRCRAFT FOUND",
            [
                f"No active VATSIM or Ops Room flight for {info.callsign}.",
                f"Checked {_fmt_utc(info.updated_at)}",
            ],
            ACCENT_NEUTRAL,
        )

    # -- top overlay: state badge + updated time ----------------------------
    if info.state == "live":
        if source == "opsroom":
            badge, badge_color = "OPS ROOM  \u00b7  OPT-IN LIVE", ACCENT_OPS
        else:
            badge, badge_color = "VATSIM LIVE", ACCENT_VATSIM
    elif info.state == "no_position":
        badge, badge_color = "NO POSITION", ACCENT_WARN
    elif info.state == "stale":
        badge, badge_color = "STALE  \u00b7  VATSIM", ACCENT_STALE
    elif info.state == "feed_down":
        badge = "FEED STALE" if info.feed_phase == "stale" else "FEED DOWN"
        badge_color = ACCENT_ERROR
    else:
        badge, badge_color = "NO DATA", ACCENT_NEUTRAL

    badge_font = _font(16, True)
    badge_text_w = _text_width(draw, badge, badge_font)
    bx0, by0 = 18, 16
    bw = int(badge_text_w + 44)
    bh = 38
    draw.rounded_rectangle(
        [bx0, by0, bx0 + bw, by0 + bh],
        radius=10,
        fill=(8, 14, 24),
        outline=badge_color,
        width=2,
    )
    draw.ellipse(
        [bx0 + 13, by0 + 14, bx0 + 23, by0 + 24], fill=badge_color
    )
    draw.text(
        (bx0 + 31, by0 + 9), badge, font=badge_font, fill=TEXT
    )

    time_text = f"{info.time_prefix} {_fmt_utc(info.updated_at)}"
    time_font = _font(16)
    tw = _text_width(draw, time_text, time_font) + 28
    tx = WIDTH - 18 - tw
    draw.rounded_rectangle(
        [tx, 16, WIDTH - 18, 54],
        radius=10,
        fill=(8, 14, 24),
        outline=(40, 56, 78),
        width=1,
    )
    draw.text((tx + 14, 25), time_text, font=time_font, fill=TEXT_MUTED)

    # -- bottom data panel --------------------------------------------------
    draw.rectangle([0, MAP_H, WIDTH, HEIGHT], fill=PANEL_BG)
    draw.rectangle([0, MAP_H, WIDTH, MAP_H + 2], fill=(30, 44, 62))
    draw.rectangle([0, MAP_H, 260, MAP_H + 2], fill=badge_color if info.state == "live" else (30, 44, 62))

    if info.state == "live" and is_live and info.position is not None:
        lat, lon = info.position
        altitude = _num(flight.get("altitude"))
        groundspeed = _num(flight.get("groundspeed"))
        altitude_text = f"{int(round(altitude)):,} ft" if altitude is not None else "\u2014"
        gs_text = (
            f"{int(round(groundspeed))} kt" if groundspeed is not None else "\u2014"
        )
        dist_text, eta_text = "\u2014", "\u2014"
        if arr is not None:
            dist_nm = haversine_nm(lat, lon, arr.lat, arr.lon)
            dist_text = (
                f"{dist_nm:.1f} NM" if dist_nm < 10 else f"{int(round(dist_nm)):,} NM"
            )
            if groundspeed is not None and groundspeed >= 30:
                if dist_nm <= 1.0:
                    eta_text = "ARR"
                else:
                    eta_dt = now + timedelta(minutes=(dist_nm / groundspeed) * 60.0)
                    eta_text = eta_dt.astimezone(timezone.utc).strftime("%H:%M") + "Z"
    else:
        altitude_text = "\u2014"
        gs_text = "\u2014"
        dist_text = "\u2014"
        eta_text = "\u2014"

    aircraft_type = flight.get("aircraft_short") or flight.get("aircraft")
    if isinstance(aircraft_type, str) and aircraft_type:
        aircraft_type = aircraft_type.split("/")[0].strip().upper()
    else:
        aircraft_type = None
    type_text = aircraft_type or "\u2014"

    columns = [
        ("CALLSIGN", info.callsign, 24, 152),
        ("TYPE", type_text, 200, 112),
        ("ALTITUDE", altitude_text, 336, 170),
        ("GROUND SPEED", gs_text, 530, 160),
        ("DISTANCE TO GO", dist_text, 716, 200),
        ("ETA (UTC)", eta_text, 944, 220),
    ]
    label_font = _font(13, True)
    for label, value, x, max_w in columns:
        draw.text((x, 560), label, font=label_font, fill=TEXT_DIM)
        value_font = _fit_value_font(draw, value, max_w, start=28, floor=15)
        draw.text((x, 584), value, font=value_font, fill=TEXT)
    for sep_x in (184, 320, 514, 700, 932):
        draw.line(
            [(sep_x, 562), (sep_x, 626)], fill=PANEL_LINE, width=1
        )

    # -- attribution strip --------------------------------------------------
    attr_font = _font(13)
    left_text = (
        "Base map: Natural Earth (public domain)  \u00b7  "
        "Tiles rendered and cached on opsroom.live"
    )
    right_text = (
        "Flight data: Ops Room (opt-in)"
        if source == "opsroom"
        else "Flight data: VATSIM"
    )
    draw.line([(24, 641), (WIDTH - 24, 641)], fill=(22, 33, 48), width=1)
    draw.text((24, 649), left_text, font=attr_font, fill=TEXT_DIM)
    right_w = _text_width(draw, right_text, attr_font)
    draw.text((WIDTH - 24 - right_w, 649), right_text, font=attr_font, fill=TEXT_DIM)

    buffer = io.BytesIO()
    img.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def render_flightwatch_map(info: RenderInfo, *, tile_stats: dict[str, int] | None = None) -> bytes:
    """Render one map image; exposed for tests and evidence scripts."""
    stats: dict[str, int] = {} if tile_stats is None else tile_stats
    return _render_image(info, stats)


# ---------------------------------------------------------------------------
# Public map endpoint
# ---------------------------------------------------------------------------


def _image_headers(
    meta: dict[str, Any],
    *,
    cache: str,
    max_age: int,
    tile_stats: dict[str, int] | None = None,
) -> dict[str, str]:
    headers = {
        "Cache-Control": f"public, max-age={max(0, int(max_age))}",
        "X-Content-Type-Options": "nosniff",
        "X-Flightwatch-Cache": cache,
        "X-Flightwatch-State": str(meta.get("state", "unknown")),
        "X-Flightwatch-Source": str(meta.get("source", "none")),
    }
    if tile_stats is not None:
        headers["X-Flightwatch-Tiles-Rendered"] = str(tile_stats.get("rendered", 0))
        headers["X-Flightwatch-Tiles-Cached"] = str(tile_stats.get("cached", 0))
    return headers


@router.get("/flightwatch")
async def flightwatch_map(request: Request, callsign: str = "") -> Response:
    cs = _norm_callsign(callsign)
    if not CALLSIGN_RE.match(cs):
        return JSONResponse(
            {"ok": False, "error": "invalid_callsign"},
            status_code=400,
            headers={"Cache-Control": "no-store"},
        )

    now_mono = _mono()
    cached = _cache_get(cs, now_mono)
    if cached is not None:
        png, meta, remaining = cached
        return Response(
            content=png,
            media_type="image/png",
            headers=_image_headers(meta, cache="hit", max_age=remaining),
        )

    # Refresh the VATSIM cache on demand when the background poller has not
    # run recently (for example right after a restart).
    if now_mono - _vatsim.last_attempt_mono >= VATSIM_REFRESH_SECONDS:
        await refresh_vatsim()

    info = _resolve_info(cs)
    stats: dict[str, int] = {}
    png = render_flightwatch_map(info, tile_stats=stats)

    ttl = RENDER_TTL_SECONDS
    if info.source == "opsroom" and info.active_until_mono is not None:
        ttl = min(ttl, max(0.0, info.active_until_mono - _mono()))
    if info.state in ("not_found", "feed_down"):
        ttl = min(ttl, 30.0)

    meta = {"state": info.state, "source": info.source or "none"}
    _cache_put(cs, _mono(), ttl, png, meta)
    return Response(
        content=png,
        media_type="image/png",
        headers=_image_headers(
            meta, cache="miss", max_age=int(math.ceil(ttl)), tile_stats=stats
        ),
    )


# ---------------------------------------------------------------------------
# Opt-in API helpers
# ---------------------------------------------------------------------------

_RATE_LIMIT: dict[str, deque[float]] = {}
_RATE_LOCK = threading.Lock()


def _rate_limited(key: str, limit: int, window_seconds: float) -> bool:
    now = _mono()
    with _RATE_LOCK:
        bucket = _RATE_LIMIT.setdefault(key, deque())
        while bucket and now - bucket[0] >= window_seconds:
            bucket.popleft()
        if len(bucket) >= limit:
            return True
        bucket.append(now)
        if len(_RATE_LIMIT) > 5000:
            for stale_key in [
                k
                for k, q in _RATE_LIMIT.items()
                if not q or now - q[-1] >= 600.0
            ]:
                _RATE_LIMIT.pop(stale_key, None)
        return False


def _rate_reset() -> None:
    with _RATE_LOCK:
        _RATE_LIMIT.clear()


def _api_json(
    payload: dict[str, Any], status: int = 200, headers: dict[str, str] | None = None
) -> JSONResponse:
    final_headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
    if headers:
        final_headers.update(headers)
    return JSONResponse(payload, status_code=status, headers=final_headers)


def _api_error(status: int, code: str, headers: dict[str, str] | None = None) -> JSONResponse:
    return _api_json({"ok": False, "error": code}, status=status, headers=headers)


async def _read_json_object(request: Request) -> tuple[dict[str, Any] | None, JSONResponse | None]:
    raw = await request.body()
    if len(raw) > 16384:
        return None, _api_error(413, "body_too_large")
    try:
        data = json.loads(raw.decode("utf-8")) if raw else {}
    except Exception:
        return None, _api_error(400, "invalid_json")
    if not isinstance(data, dict):
        return None, _api_error(400, "invalid_json")
    return data, None


def _check_keys(
    data: dict[str, Any], allowed: set[str], required: set[str]
) -> tuple[str | None, str | None]:
    extra = sorted(set(data.keys()) - allowed)
    if extra:
        return "unknown_field", extra[0]
    missing = sorted(required - set(data.keys()))
    if missing:
        return "missing_field", missing[0]
    return None, None


def _norm_code(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return re.sub(r"[\s\-]", "", value).upper()


# ---------------------------------------------------------------------------
# Opt-in endpoints
# ---------------------------------------------------------------------------


@router.post("/api/flightwatch/optin/code")
async def optin_issue_code(request: Request) -> JSONResponse:
    ip = _client_ip(request)
    if _rate_limited(f"code-ip:{ip}", 10, 60.0):
        return _api_error(429, "rate_limited", {"Retry-After": "60"})
    data, error = await _read_json_object(request)
    if error is not None:
        return error
    assert data is not None
    problem, field = _check_keys(data, {"device_id", "callsign"}, {"device_id", "callsign"})
    if problem:
        return _api_json(
            {"ok": False, "error": problem, "field": field}, status=400
        )
    device_id = data.get("device_id")
    if not isinstance(device_id, str) or not DEVICE_ID_RE.match(device_id):
        return _api_json(
            {"ok": False, "error": "invalid_field", "field": "device_id"}, status=400
        )
    callsign = _norm_callsign(data.get("callsign"))
    if not CALLSIGN_RE.match(callsign):
        return _api_json(
            {"ok": False, "error": "invalid_field", "field": "callsign"}, status=400
        )
    if _rate_limited(f"code-dev:{device_id}", 5, 600.0):
        return _api_error(429, "rate_limited", {"Retry-After": "600"})
    try:
        result = _ops.issue_code(device_id, callsign)
    except OpsError as exc:
        return _api_error(exc.status, exc.code)
    return _api_json({"ok": True, **result})


@router.post("/api/flightwatch/optin/claim")
async def optin_claim(request: Request) -> JSONResponse:
    ip = _client_ip(request)
    if _rate_limited(f"claim-ip:{ip}", 30, 60.0):
        return _api_error(429, "rate_limited", {"Retry-After": "60"})
    data, error = await _read_json_object(request)
    if error is not None:
        return error
    assert data is not None
    problem, field = _check_keys(data, {"code", "device_id"}, {"code", "device_id"})
    if problem:
        return _api_json({"ok": False, "error": problem, "field": field}, status=400)
    device_id = data.get("device_id")
    if not isinstance(device_id, str) or not DEVICE_ID_RE.match(device_id):
        return _api_json(
            {"ok": False, "error": "invalid_field", "field": "device_id"}, status=400
        )
    code = _norm_code(data.get("code"))
    if not re.fullmatch(r"[A-Z0-9]{8}", code):
        return _api_error(403, "unknown_code")
    try:
        result = _ops.claim_code(code, device_id)
    except OpsError as exc:
        return _api_error(exc.status, exc.code)
    return _api_json({"ok": True, **result})


@router.post("/api/flightwatch/position")
async def optin_position(request: Request) -> JSONResponse:
    ip = _client_ip(request)
    if _rate_limited(f"pos-ip:{ip}", 240, 60.0):
        return _api_error(429, "rate_limited", {"Retry-After": "60"})
    token = request.headers.get("x-flightwatch-token", "").strip()
    if not token:
        return _api_error(403, "bad_token")
    if _rate_limited(f"pos-tok:{_token_hash(token)[:24]}", 20, 60.0):
        return _api_error(429, "rate_limited", {"Retry-After": "60"})
    try:
        token_callsign = _ops.token_callsign(token)
    except OpsError as exc:
        return _api_error(exc.status, exc.code)

    data, error = await _read_json_object(request)
    if error is not None:
        return error
    assert data is not None
    allowed = {
        "callsign",
        "type",
        "latitude",
        "longitude",
        "altitude_ft",
        "groundspeed_kt",
        "heading_deg",
        "departure",
        "arrival",
        "on_ground",
    }
    required = {
        "type",
        "latitude",
        "longitude",
        "altitude_ft",
        "groundspeed_kt",
        "heading_deg",
    }
    problem, field = _check_keys(data, allowed, required)
    if problem:
        return _api_json({"ok": False, "error": problem, "field": field}, status=400)

    if "callsign" in data:
        body_cs = _norm_callsign(data.get("callsign"))
        if body_cs != token_callsign:
            return _api_json(
                {"ok": False, "error": "callsign_mismatch", "field": "callsign"},
                status=400,
            )

    aircraft_type = data.get("type")
    if not isinstance(aircraft_type, str) or not TYPE_RE.match(aircraft_type.strip().upper()):
        return _api_json(
            {"ok": False, "error": "invalid_field", "field": "type"}, status=400
        )
    aircraft_type = aircraft_type.strip().upper()

    for field_name in ("latitude", "longitude", "altitude_ft", "groundspeed_kt", "heading_deg"):
        if not _is_number(data.get(field_name)):
            return _api_json(
                {"ok": False, "error": "invalid_field", "field": field_name}, status=400
            )
    latitude = float(data["latitude"])
    longitude = float(data["longitude"])
    altitude = float(data["altitude_ft"])
    groundspeed = float(data["groundspeed_kt"])
    heading = float(data["heading_deg"])
    if not (-90.0 <= latitude <= 90.0):
        return _api_json(
            {"ok": False, "error": "invalid_field", "field": "latitude"}, status=400
        )
    if not (-180.0 <= longitude <= 180.0):
        return _api_json(
            {"ok": False, "error": "invalid_field", "field": "longitude"}, status=400
        )
    if not (0.0 <= altitude <= 70000.0):
        return _api_json(
            {"ok": False, "error": "invalid_field", "field": "altitude_ft"}, status=400
        )
    if not (0.0 <= groundspeed <= 1200.0):
        return _api_json(
            {"ok": False, "error": "invalid_field", "field": "groundspeed_kt"},
            status=400,
        )
    if not (0.0 <= heading <= 360.0):
        return _api_json(
            {"ok": False, "error": "invalid_field", "field": "heading_deg"}, status=400
        )
    heading = heading % 360.0

    payload: dict[str, Any] = {
        "type": aircraft_type,
        "latitude": latitude,
        "longitude": longitude,
        "altitude_ft": altitude,
        "groundspeed_kt": groundspeed,
        "heading_deg": heading,
        "departure": None,
        "arrival": None,
        "on_ground": False,
    }
    for field_name in ("departure", "arrival"):
        if field_name in data and data[field_name] is not None:
            value = data[field_name]
            if not isinstance(value, str):
                return _api_json(
                    {"ok": False, "error": "invalid_field", "field": field_name},
                    status=400,
                )
            icao = value.strip().upper()
            if not ICAO_RE.match(icao):
                return _api_json(
                    {"ok": False, "error": "invalid_field", "field": field_name},
                    status=400,
                )
            payload[field_name] = icao
    if "on_ground" in data:
        if not isinstance(data["on_ground"], bool):
            return _api_json(
                {"ok": False, "error": "invalid_field", "field": "on_ground"},
                status=400,
            )
        payload["on_ground"] = data["on_ground"]

    try:
        result = _ops.post_position(token, payload)
    except OpsError as exc:
        return _api_error(exc.status, exc.code)
    return _api_json({"ok": True, **result})


@router.post("/api/flightwatch/optin/stop")
async def optin_stop(request: Request) -> JSONResponse:
    ip = _client_ip(request)
    if _rate_limited(f"stop-ip:{ip}", 60, 60.0):
        return _api_error(429, "rate_limited", {"Retry-After": "60"})
    token = request.headers.get("x-flightwatch-token", "").strip()
    if not token:
        return _api_error(403, "bad_token")
    raw = await request.body()
    if raw:
        if len(raw) > 4096:
            return _api_error(413, "body_too_large")
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            return _api_error(400, "invalid_json")
        if not isinstance(data, dict):
            return _api_error(400, "invalid_json")
        problem, field = _check_keys(data, {"callsign"}, set())
        if problem:
            return _api_json(
                {"ok": False, "error": problem, "field": field}, status=400
            )
        if "callsign" in data:
            try:
                token_callsign = _ops.token_callsign(token)
            except OpsError as exc:
                return _api_error(exc.status, exc.code)
            if _norm_callsign(data.get("callsign")) != token_callsign:
                return _api_json(
                    {"ok": False, "error": "callsign_mismatch", "field": "callsign"},
                    status=400,
                )
    try:
        result = _ops.stop(token)
    except OpsError as exc:
        return _api_error(exc.status, exc.code)
    return _api_json({"ok": True, **result})


@router.get("/api/flightwatch/ops/{callsign}")
async def ops_lookup(callsign: str, request: Request) -> JSONResponse:
    cs = _norm_callsign(callsign)
    if not CALLSIGN_RE.match(cs):
        return _api_json(
            {"ok": False, "error": "invalid_field", "field": "callsign"}, status=400
        )
    ip = _client_ip(request)
    if _rate_limited(f"ops-ip:{ip}", 240, 60.0):
        return _api_error(429, "rate_limited", {"Retry-After": "60"})
    pos = _ops.get_active(cs)
    if pos is None:
        return _api_error(404, "not_found")
    age = max(0.0, _mono() - pos.updated_mono)
    return _api_json(
        {
            "ok": True,
            "source": "opsroom",
            "callsign": pos.callsign,
            "type": pos.type,
            "latitude": pos.latitude,
            "longitude": pos.longitude,
            "altitude_ft": pos.altitude_ft,
            "groundspeed_kt": pos.groundspeed_kt,
            "heading_deg": pos.heading_deg,
            "departure": pos.departure,
            "arrival": pos.arrival,
            "on_ground": pos.on_ground,
            "updated_at": _iso(pos.updated_at),
            "age_seconds": round(age, 1),
        }
    )


def reset_for_tests() -> None:
    """Reset all in-memory state (tests only)."""
    _cache_reset()
    _rate_reset()
    _ops.reset()
    _vatsim.data = None
    _vatsim.pilots = {}
    _vatsim.trails = {}
    _vatsim.updated_at = None
    _vatsim.last_ok_mono = None
    _vatsim.last_attempt_mono = 0.0
    _vatsim.last_attempt_utc = None
    _vatsim.last_error = None
