# Flight Watch Ops Room opt-in: app contract (v1, 2026-12-30)

Status: the site API and the map are live on `https://opsroom.live`. The
Discord bot looks up VATSIM first, then this API. The desktop app side is
**not built in this round**. This file is the handoff for the app chat.

## What the app must add for the link to work

1. **Settings switch, off by default.** Add a visible switch in Settings, for
   example "Share live position on the Flight Watch map (opt-in)". It is OFF
   until the user turns it on. While it is off the app makes no
   `/api/flightwatch` requests and sends no position.
2. **Stable machine id.** Create `device_id` once per machine and keep it
   stable across launches, for example
   `device_id = sha256("opsroom-flightwatch-v1:" + <existing device key>).hexdigest()`.
   It must be 32 to 64 lowercase hex characters and must not be shared
   between machines.
3. **Pair when the switch is turned on.**
   - Ask the site for a one-time, short-lived code:
     `POST /api/flightwatch/optin/code` with `{device_id, callsign}`.
   - Show the code in the app (for example `K7QM-4RT9`, valid 10 minutes) so
     the user sees that pairing happened.
   - Claim it from the same machine:
     `POST /api/flightwatch/optin/claim` with `{code, device_id}`. The code
     is single use and only works with the same `device_id`.
   - Keep the returned `token` (`fwt_...`) in memory only. Do not write it
     to logs or settings files in plain text.
4. **Post live positions while the switch is on and a flight is active.**
   Send one `POST /api/flightwatch/position` every 15 to 30 seconds
   (recommended 20 seconds) with the header `X-Flightwatch-Token: <token>`.
   Stop posting when the switch is off, the app exits, or the flight lands.
5. **Stop when the switch is turned off.** Call
   `POST /api/flightwatch/optin/stop` with the token header, then clear the
   token in the app. The site removes the position and trail at once. If the
   app stops without calling stop, the site drops the flight after 120
   seconds without an update.
6. **Handle errors.**
   - `403 bad_token` (expired or server restarted): re-pair once while the
     switch stays on; if pairing fails, show an error on the switch.
   - `400` errors: fix the field named in `field` and do not retry the same
     bad body in a loop.
   - `429 rate_limited`: wait for `Retry-After` seconds.
   - Offline or 5xx: retry with backoff; keep the switch state visible.

## API base and headers

- Base URL: `https://opsroom.live`
- Request body: JSON, UTF-8, maximum 16 KB (nginx limit).
- Position and stop auth header: `X-Flightwatch-Token: <token>`
- All API responses are JSON with `Cache-Control: no-store`.

## 1. Issue a one-time code

`POST /api/flightwatch/optin/code`

Request:

```json
{"device_id": "0123456789abcdef0123456789abcdef", "callsign": "OR123"}
```

- `device_id`: 32 to 64 lowercase hex characters (required).
- `callsign`: 2 to 10 characters `A-Z0-9` after upper-casing (required).

Response `200`:

```json
{
  "ok": true,
  "code": "K7QM-4RT9",
  "callsign": "OR123",
  "expires_at": "2026-12-30T07:02:00Z",
  "expires_in": 600
}
```

- Code lifetime: 600 seconds. One unused code is kept per device + callsign.
- Rate limits: 10 codes per minute per IP, 5 codes per 10 minutes per device.

## 2. Claim the code for a token

`POST /api/flightwatch/optin/claim`

Request:

```json
{"code": "K7QM-4RT9", "device_id": "0123456789abcdef0123456789abcdef"}
```

Response `200`:

```json
{
  "ok": true,
  "token": "fwt_...",
  "token_type": "flightwatch",
  "callsign": "OR123",
  "expires_at": "2026-12-30T18:52:00Z",
  "expires_in": 43200
}
```

- Token lifetime: 12 hours (43200 seconds). One active token per device +
  callsign; a new claim revokes the older token for that device and callsign.
- Rejections (HTTP 403): `unknown_code`, `code_expired`, `code_used`,
  `device_mismatch`. A malformed `device_id` is `400 invalid_field`.
- Rate limit: 30 claims per minute per IP.

## 3. Post a live position

`POST /api/flightwatch/position`
Header: `X-Flightwatch-Token: fwt_...`

Request fields:

| Field | Required | Type and range |
|---|---|---|
| `type` | yes | Aircraft type, 2 to 16 chars `A-Z0-9/-`, e.g. `A20N` |
| `latitude` | yes | Number, -90 to 90 |
| `longitude` | yes | Number, -180 to 180 |
| `altitude_ft` | yes | Number, 0 to 70000 |
| `groundspeed_kt` | yes | Number, 0 to 1200 |
| `heading_deg` | yes | Number, 0 to 360 (`360` becomes `0`) |
| `departure` | no | 4-character ICAO code or `null` |
| `arrival` | no | 4-character ICAO code or `null` |
| `on_ground` | no | Boolean, default `false` |
| `callsign` | no | If present it must match the token callsign |

Unknown fields are rejected. Missing fields are rejected. Booleans are not
accepted as numbers. `NaN` and infinity are rejected.

Response `200`:

```json
{
  "ok": true,
  "callsign": "OR123",
  "updated_at": "2026-12-30T06:52:10Z",
  "next_update_seconds": 20
}
```

- The callsign comes from the token. The token binds the position to that
  callsign; the same callsign cannot be changed without a new code/claim.
- The server keeps only the latest position and up to 8 trail points in
  memory. There is no disk history.
- The flight appears on the map at once as **OPS ROOM** and is dropped after
  **120 seconds** with no accepted update.
- Errors: `400` with `error` in `missing_field`, `unknown_field`,
  `invalid_field` (plus `field`), `invalid_json`, `callsign_mismatch`;
  `403 bad_token` for a missing, unknown, revoked or expired token; `413
  body_too_large`; `429 rate_limited` with `Retry-After`.
- Rate limits: 20 posts per minute per token, 240 posts per minute per IP.
  Use 15 to 30 second spacing.

Example:

```bash
curl -X POST https://opsroom.live/api/flightwatch/position \
  -H "Content-Type: application/json" \
  -H "X-Flightwatch-Token: fwt_..." \
  -d '{"type":"A20N","latitude":51.6,"longitude":2.5,"altitude_ft":22000,"groundspeed_kt":400,"heading_deg":82,"departure":"EGLL","arrival":"EHAM","on_ground":false}'
```

## 4. Stop sharing

`POST /api/flightwatch/optin/stop`
Header: `X-Flightwatch-Token: fwt_...`
Body: empty, or `{"callsign": "OR123"}` which must match the token callsign.

Response `200`:

```json
{"ok": true, "stopped": true, "callsign": "OR123"}
```

The site removes the token, the live position and the trail, and clears any
cached map for that callsign. A reused token gets `403 bad_token`. Rate
limit: 60 stops per minute per IP.

## What the site exposes publicly

- `GET https://opsroom.live/flightwatch?callsign=<callsign>&v=<unix_seconds>`
  returns a 1200x675 PNG, cached 60 seconds per callsign.
- The bot sets this URL as the embed image with `v = unix_seconds // 60`.
- VATSIM is checked first; if a callsign exists on VATSIM, the VATSIM flight
  is drawn. An Ops Room callsign should not also be online on VATSIM.
- `GET https://opsroom.live/api/flightwatch/ops/<callsign>` returns the live
  telemetry for one active Ops Room flight (source, callsign, type, position,
  altitude, speed, heading, departure, arrival, on_ground, updated_at,
  age_seconds). It returns `404` when the flight is not active or has been
  quiet for 120 seconds.
- There is **no** list endpoint and **no** history endpoint. The public
  lookup does not expose `device_id`, token, trail or any user identity.

## Privacy rules the app must keep

- Default OFF. Nothing is sent before the user turns the switch on.
- The switch stays visible while sharing is on and turning it off stops the
  next request and clears the server state.
- Send only the callsign, aircraft type, position, altitude, ground speed,
  heading, departure/arrival ICAO and on-ground flag. No name, email,
  licence key, machine name or user id.
- Never log the token, the one-time code or `device_id`.
- Sharing ends when the app exits or the flight lands; at worst the site
  drops the flight 120 seconds after the last update.

## App-chat acceptance tests

1. Fresh install: switch is OFF and no `/api/flightwatch` request is made.
2. Turn switch ON: app receives a code, claims it, and the switch shows ON.
3. With a simulated flight: positions arrive every 15 to 30 seconds and
   `https://opsroom.live/flightwatch?callsign=<callsign>` shows the aircraft
   marked OPS ROOM with a trail.
4. Turn switch OFF: app calls stop, the map shows NO AIRCRAFT FOUND, and no
   later position requests are sent.
5. Kill the app while ON: after about 2 minutes the map drops the aircraft.
6. Server returns `403 bad_token`: app re-pairs while ON; repeated failures
   show an error and do not loop tightly.
