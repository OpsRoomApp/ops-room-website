# Flight Watch live map + Ops Room opt-in: evidence report (2026-12-30)

All times are UTC.

## Outcome

- `https://opsroom.live/flightwatch?callsign=<callsign>` is live and returns a
  1200x675 PNG for Discord embeds.
- The Discord bot sets this URL as the embed image on both snapshot and live
  `/flightwatch` embeds, with a 60-second `v` bucket.
- Ops Room opt-in is live as an API: one-time device-bound codes, 12-hour
  tokens, strict position validation, in-memory live position only, stop
  endpoint, and automatic drop after 120 seconds quiet.
- The bot `/flightwatch` command looks up VATSIM first, then an active Ops
  Room flight, and labels the source in the footer.
- The app side is a design and API contract only. See `APP_CONTRACT.md`.

## What a user sees

- **VATSIM flight:** great-circle route between departure and arrival,
  both airports marked and labelled by ICAO and name, aircraft at its live
  position rotated to its heading with a short trail, callsign/heading tag,
  and one compact row: callsign, type, altitude, ground speed, distance to
  go, ETA (UTC). Header shows `VATSIM LIVE` and `Updated HH:MM:SS UTC`.
- **Ops Room flight:** the same map with violet aircraft, violet trail,
  `OPS ROOM · OPT-IN LIVE` badge, `OPS ROOM <callsign> <heading>` tag, and
  `Flight data: Ops Room (opt-in)` in the attribution strip.
- **No flight found:** world map with `NO AIRCRAFT FOUND`, callsign, and
  `Checked HH:MM:SS UTC`; no fake plane.
- **No position / stale / feed down:** route only or world map with
  `NO POSITION` or `VATSIM FEED UNAVAILABLE`/`FEED STALE`, last updated
  time, and dashes instead of numbers. No fake plane.
- **Stopped or quiet:** `OPS ROOM` stop removes the flight at once; without
  an update the server drops it after 120 seconds.
- **Attribution:** every image shows
  `Base map: Natural Earth (public domain) · Tiles rendered and cached on opsroom.live`
  and the data source (`Flight data: VATSIM` or `Flight data: Ops Room (opt-in)`).

## Basemap and tile policy

CARTO basemap tiles were tested first on 2026-12-30 around 06:36 UTC:
`basemaps.cartocdn.com` (dark_nolabels, dark_all, light_all and legacy
fastly hosts) returned HTTP 200 but blank solid-colour 256x256 tiles, so
CARTO is not usable.

Decision: self-host the basemap from public-domain Natural Earth 50m vector
data (land polygons + country boundary lines) and render tiles locally in
admin-api, cached on disk at `/opt/opsroom-releases/flightwatch-tiles/`
(host directory owned by `opc`). No public tile server is called at runtime.
At 06:52:22 UTC the cache held 63 PNG tiles in 292 KB (`tile_cache_proof.txt`).
A cold live map built 18 tiles; the next map reused 18 cached tiles with
0 rendered (`not_found_headers.txt`). After the admin-api restart, BAW5
rendered with `tiles_rendered=0, tiles_cached=18`.

Rendered maps are cached in memory for 60 s per callsign; the second BAW5
and OR123 requests within 60 s returned `X-Flightwatch-Cache: hit` with
identical bytes and `Cache-Control: public, max-age=<remaining>`. PNG sizes
observed were 56 KB to 224 KB, far below Discord's 8 MB limit.

## Live proof (UTC)

| Time | Check | Result |
|---|---|---|
| 06:49:20 | `GET /flightwatch?callsign=BAW5` (EGLL-RJAA, live VATSIM) | 200 image/png, 223,597 bytes, `state=live`, `source=vatsim`, cache miss, 18 tiles rendered |
| 06:49:22 | BAW5 second request | cache hit, bytes identical, `max-age=53` |
| 06:49:24 | `GET /flightwatch?callsign=THY740` (LTFM-KJFK, live VATSIM) | 200 image/png, 182,325 bytes, live/vatsim |
| 06:49:2x | `GET /flightwatch?callsign=ZZZZ99` | 200 image/png, 59,478 bytes, `state=not_found`, 0 rendered / 18 cached tiles, `max-age=30` |
| 06:50:50 | admin-api redeployed with airport-name glyph fix | healthy |
| 06:51:50 | BAW5 refreshed | 200 image/png, 223,275 bytes, live/vatsim; RJAA label now shows `Narita International`; `tiles_rendered=0`, `tiles_cached=18` |
| 06:51:50 | `POST /api/flightwatch/optin/code` (OR123) | 200, code issued (masked `J8**-**9U`), `expires_in=600` |
| 06:51:50-06:52:05 | 13 live rejection cases | 13/13 matched expected HTTP status + error (`optin_rejections.json`) |
| 06:51:51 | Claim code with correct device | 200, token `fwt_...`, `expires_in=43200`; second claim `403 code_used` |
| 06:51:57-06:52:05 | Three OR123 position posts | 200 each, `next_update_seconds=20`, trail built |
| 06:52:01 | `GET /api/flightwatch/ops/OR123` | 200, `source=opsroom`, no `device_id`, no `token`, no `trail` |
| 06:52:03 | `GET /flightwatch?callsign=OR123` | 200 image/png, 70,779 bytes, `state=live`, `source=opsroom`, cache miss, 15 tiles rendered, `max-age=60`; second call cache hit `max-age=59` |
| 06:52:04 | `GET /api/flightwatch/ops` and `/api/flightwatch/positions` | HTTP 404 (no public list endpoint) |
| 06:52:04 | `POST /api/flightwatch/optin/stop` (OR123) | 200 `stopped=true`; lookup 404 `not_found`; map `state=not_found` 60,273 bytes cache miss; token reuse `403 bad_token` |
| 06:52:05 | `POST /api/flightwatch/optin/code` + claim + position for OR456 | 200; quiet-drop timer started |
| 06:52:41 | `GET /flightwatch?callsign=OR456` before expiry | 200 live/opsroom, 36.1 s after post, 15 cached tiles |
| 06:54:22 | `GET /api/flightwatch/ops/OR456` after quiet (136.7 s) | 404 `not_found` |
| 06:54:22 | `GET /flightwatch?callsign=OR456` after quiet | 200 `state=not_found`, `source=none`, cache miss, `max-age=30` |

Live requests log: `live_requests.log`. Raw headers: `*_headers.txt`.
Images: `live_BAW5.png`, `live_BAW5_refreshed.png`, `live_THY740.png`,
`not_found.png`, `opsroom_OR123.png`, `opsroom_OR123_stopped.png`,
`opsroom_OR456_before_expiry.png`, `opsroom_OR456_expired.png`.

## Tests

- `admin-api/tests/test_flightwatch.py`: **122 passed, 0 failed**
  (`admin_api_tests.txt`). Covers live VATSIM render, cache miss/hit/expiry,
  disk tile cache reuse, no-flight, stale feed, feed-down (patched failed
  fetch recorded), no-position, Null Island, code issue/claim/expiry/single
  use/device binding, 13+ position validation rejections, Ops Room live map,
  VATSIM precedence, trail cap, privacy (no list/history endpoints, memory
  only), quiet drop after 120 s, stop, token expiry, per-token rate limit,
  airport-name glyph cleaning, great-circle geometry and antimeridian
  render.
- `ops-control-bot/tests/test_flightwatch.py`: **20 tests OK**
  (`bot_tests.txt`). Covers the map image URL on snapshot and live embeds
  for VATSIM and Ops Room, 60 s bucket, Ops Room footer/stop note, VATSIM
  then Ops Room fallback, and Ops Room payload mapping.
- Feed-down, stale and no-position states were proven by the automated
  tests and rendered locally with the same code (`feed_down_local.png`,
  `stale_local.png`, `no_position_local.png`). The production VATSIM feed
  was not taken down on purpose.
- The live Discord message itself was not triggered in this session (no
  Discord client action). The bot container was rebuilt, is connected as
  OPS CONTROL#5247, loaded 39 cogs and synced slash commands at 06:50:51.
  Run `/flightwatch <live callsign>` in Discord to see the embed image.

## Unchanged state (captured 06:52:49 UTC)

`unchanged_state.txt`:

- Home `https://opsroom.live/` HTTP 200; `/health` HTTP 200.
- `/api/pro-page.json` = `{"enabled": false}`; `/pro` serves the SPA shell
  with the flag off (no `/pro` state changed).
- `/api/update.json` = `latest_version 0.25.1`, `version 0.25.1`, `channel stable`
  (sha256 `1de3cecad7d20f51ecd84d8e0fcd2c83119ccb5cf8a61847d84fb9a7297c5bc3`).
- `PRO_CHECKOUT_ENABLED` in the admin-api container = `false`.
- FIDS files (`src/components/VatsimFIDS.jsx`, `src/hooks/useVatsimData.js`)
  unchanged; website `src/` changed 0 lines; app repo changed files 0.
- Containers: `opsroom-website` healthy, `opsroom-admin-api` healthy,
  `ops-control-bot` up; other containers untouched.

## Commits (local only, not pushed)

Website repo `opsroom-website` (`main`):

- `b8ca1e7` Flight Watch: add live map renderer and Ops Room opt-in API
- `85c8e2f` Nginx: route the /flightwatch map and Ops Room opt-in API
- `94b0ae1` Flight Watch: strip non-Latin airport name glyphs
- plus the docs/evidence commit for this report.

Bot repo `ops-control-bot` (`main`):

- `2edb14c` Flight Watch: add live map image and Ops Room fallback lookup

Pre-existing unrelated dirty files were not staged or committed.

## Still missing / limits

- **App side is not built.** The app needs the settings switch, machine-bound
  `device_id`, code/claim call, 15-30 s position loop with token header,
  stop call on switch off/exit/landing, and error handling. Exact contract:
  `APP_CONTRACT.md`.
- **No live app was available to post positions.** Ops Room live proof used
  real HTTPS requests from the evidence scripts, which exercise the same
  contract the app will use.
- **Live Discord embed render was not posted** this session; bot embed URL
  is covered by tests and the URL returns the live PNG.
- **Opt-in state is in memory only.** On admin-api restart, pairing codes,
  tokens, positions and trails are cleared; the app must re-pair on
  `403 bad_token`. This is deliberate for privacy (no position history on
  disk).
- **Feed-down and stale states** were not forced on the live feed; they are
  covered by automated tests and local renders from the same renderer.
- **Tiles are self-hosted Natural Earth vectors**, not OSM/CARTO street
  tiles, because CARTO returned blank tiles. Airport labels, coastlines and
  country borders are drawn; there are no city/road labels. Tile cache has
  no pruning (small: 63 files / 292 KB after live tests).
- **Ops Room callsign collision**: VATSIM wins if the same callsign is
  online there. The app/user should pick a callsign not on VATSIM.
- **Rate limits** are in-memory per process; codes > 5000 returns
  `503 busy`. No user accounts or per-user list exist (private by design).

## Evidence index

- `APP_CONTRACT.md` — app chat handoff and acceptance tests.
- `REPORT.md` — this report.
- `live_requests.log` — all live request lines with UTC timestamps.
- `ops_live_test.py`, `ops_quiet_drop_check.py` — live proof scripts.
- `optin_code_response.json`, `optin_rejections.json`,
  `ops_lookup_OR123.json`, `quiet_drop_result.json` — live API results.
- `live_*.png`, `not_found.png`, `opsroom_*.png` — real PNG responses.
- `*_headers.txt`, `tile_cache_proof.txt`, `unchanged_state.txt` — headers,
  tile cache proof and unchanged-state proof.
- `admin_api_tests.txt`, `bot_tests.txt` — test output.
- `no_position_local.png`, `stale_local.png`, `feed_down_local.png` — local
  state renders from the same renderer.
