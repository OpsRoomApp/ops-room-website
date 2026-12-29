# Lane: API-SURFACE (sync, packs, FO relay, update manifest, voice, Pro votes, live pages, public proxies)

Date: 2026-12-29 (UTC, 00:35-01:00). Build live: website 0.25.1, admin-api container built from
`/opt/opsroom-website/admin-api` (local DRM commit 9afb9bc deployed). Raw logs: `raw/apis/`.

Test keys used (both revoked and activation rows deleted at the end):
- A = OR-MV13...ANM6 (lic_23c4184a5676f7d3, pro, 6 seats, 2 days, flags: first_officer, voice.cloud,
  voice.cabin, cloud_logbook, streamer_kit, blackbox.cloud, diversion, fleet, taxi_guidance, packs,
  roadmap, voice.stt, pirep.export)
- B = OR-BBJK...JVRS (lic_2d090fd8643e99ab, pro, 2 seats, 1 day) used only for the seatless/revoked token path.

## Base URLs (confirmed from app code and live probes)
- App API host: `https://admin.opsroom.live` (licence, sync, voice, pro roadmap, packs).
- Public host: `https://opsroom.live` (update.json, fo relay, live pages, community, public releases/roadmap,
  notams/openaip/nms/rainviewer proxies, packs static files).

## Results (all live)

| Area | Checks | Result |
|---|---|---|
| Update manifest `/api/update.json`, `/api/health/update-preview`, `/api/public/releases` | version 0.25.1 both; preview == manifest; download zip HEAD 200 len 208765758; installer HEAD 200 len 155757760; releases n=2 | passed |
| Packs: ping, manifest, download bad id/unknown/bad json, file bad token, free `/packs/` files, `/packs/index.json` | manifest count 0; unknown 404; bad id 400; bad json 400; bad token 403; index.json 200 526788 B (146 packs); BAW ogg 200 995 KB; traversal attempts returned no file | passed (Pro signed-URL flow UNPROVEN: no pack manifest on host) |
| Sync valid: status, push new/update/stale-conflict/delete, pull, pull bad kind, push bad record | 200 / accepted / replaced_by_remote / 400 bad_request / 400 bad_record | passed |
| Sync negative: no key, invalid key, revoked key, http proto spoof, malformed json, long id, 66 KB payload, 201 records, 2 MB+ body, DELETE 405 | 403 invalid_key, 403 invalid_key, 403 revoked, 200 (nginx overwrites X-Forwarded-Proto), 400, 400, 413 payload_too_large, 413 too_many_records, 400, 405 | passed |
| Sync concurrency: 8 parallel pushes to one new record | exactly 1 row, version 1, 1 accepted + 7 replaced_by_remote | passed |
| Sync rate limit (per licence 180/min) | 200 x180, 429 x20, Retry-After 60, first 429 at #180 | passed |
| Voice: voices (20 voices, 4 packs), tts bad voice/provider/json/empty/too long, tts valid voice (miss 688 ms, hit 1.8 ms), tts pack, stats/prewarm wrong admin token, 300 KB body | 400 unknown_voice / bad_request / bad_text; 200 audio/wav; 401 unauthorized; 413 nginx HTML | passed (note: 413 is nginx HTML, not JSON) |
| Voice negative on licence: no key, seatless key, revoked key | 403 invalid_key / not_activated / revoked | passed |
| Pro roadmap: public list (4 items), me/ vote / duplicate / unvote with device key, no-device 400, unknown item 404, seatless/revoked 403, 5-way vote race | 1 accepted + 4 x 409 already_voted; unvote returned votes 0 | passed (note: `/me` and `/vote` require `X-Device-Public-Key`; key alone gives 400 bad_request) |
| Live pages: create, public JSON, public HTML (CSP present, textContent rendering), update, XSS field, unknown token JSON 404 / HTML 404, stop then 404, bad/unknown token update/stop, empty payload, seatless/revoked/no key | passed; stored `<script>` string is rendered with textContent (no execution) | passed |
| Pro roadmap rate limit (60/min per IP) | 200 x60, 429 x15, Retry-After 60 | passed |
| FO relay: status/health, valid token JSON reply, SSE stream (delta events + done), no token, garbage token, bad ORL1 sig, no text, text > 800, malformed json, body > 24 KB, GET 405 | 401 token_required/bad_token; 400 text_required/text_too_long/invalid_json; 413 request_too_large; 405 | passed except upstream reliability (bug 2) |
| FO relay live state check: token with seat deactivated, token after key revoke | 403 `{"ok":false,"error":"revoked"}` in both cases | passed |
| FO relay rate limit (30/min per IP) | 401 x29, 429 x11, Retry-After 60 | passed |
| Community public: leaderboard, live feed, profile (incl. SQLi string), event/live/settings POST without/bad bearer, bad json, connect | 200; 401 Missing/Invalid bearer token; 400 Invalid JSON body; profile query parameterised | passed (bug 4 cosmetic) |
| Public proxies: notams near/icao/bad params/traversal/sync status, openaip status/airspace missing+bad bbox, nms status/ping, rainviewer status (CORS `*`)/tile traversal | 200 / 422 / 400 / 401 / 404 | passed |
| Unknown paths and CORS: unknown /api on admin host, unknown /api on public host, CORS preflight evil vs admin origin | admin 404 JSON; evil origin 400 Disallowed CORS origin; admin origin 200 | bug 1 fixed |
| Logs: admin-api logs during window for key/token values and 500s/Traceback | 0 x 500/Traceback; 1 line contains a key (admin revoke URL path, bug 6) | see bugs |

No route returns an IP address, a licence key in a response body (other than the admin licence list), or a
server traceback.

## Bugs found

### Bug 1 (Medium) - FIXED: unknown /api/* on opsroom.live returned HTTP 200 SPA HTML
- Steps: `GET https://opsroom.live/api/licence/flags` (also `/api/sync/status`, `/api/voice/voices`,
  `/api/pro/roadmap`, `/api/health/update-preview`, `/api/no-such-endpoint`).
- Expected: 404 JSON for an API path that does not exist on the public host.
- Actual: 200 `text/html` 18431 B - the SPA index page (a wrong-host API call looks like success).
- Cause: `nginx.conf` public 443 server block had no `/api/` catch-all, so unknown `/api/` paths fell through
  to `location / { try_files $uri $uri/ /index.html; }`.
- Fix: added `location ^~ /api/ { access_log off; default_type application/json; add_header Cache-Control
  "no-store" always; return 404 '{"ok":false,"detail":"not_found"}'; }` in the public server block
  (`opsroom-website/nginx.conf`). Exact/longer API locations still win.
- Deploy: copied into the running `opsroom-website` container, `nginx -t` ok, `nginx -s reload`; OCI repo
  `nginx.conf` updated (backup `/home/opc/nginx.conf.pre_qa_20261229`). No image rebuild needed, admin dist
  untouched.
- Retest: 3 unknown/wrong-host paths now 404 JSON; 26-route sweep after reload: `/api/update.json`,
  `/api/pro-page.json`, `/api/fo/status`, `/api/fo/health`, `/api/packs/ping`, `/api/packs/manifest`,
  `/api/public/releases`, `/api/public/roadmap`, `/api/community/leaderboard`, `/api/v1/notams/EGLL`,
  `/api/v1/openaip/status`, `/api/v1/rainviewer/status`, `/packs/index.json`, a pack ogg, `/`, `/pro`,
  `/health`, `/live/<bad token>` and admin licence/fo routes all still return the same status as before.

### Bug 2 (High, OPEN - needs owner action): FO two-way chat mostly returns 504 upstream_timeout live
- Steps: valid activated Pro seat token, `POST https://opsroom.live/api/fo/chat {"text":"Say hello..."}`.
- Expected: short reply.
- Actual: relay origin returns 504 `{"ok":false,"error":"upstream_timeout"}` at 3.05 s (verified inside the
  container); via SSE, `event: error` `upstream_timeout`. Success rate for valid-token attempts this window:
  2 replies (2.2 s and 3.2 s) vs 7 timeouts + 2 SSE timeout events (11 attempts, ~18%). Some later SSE calls
  completed in 0.5-0.6 s.
- Cause (proven): upstream FreeLLMAPI, not the relay. Direct probe from the admin-api container to
  `http://opsroom-freellmapi:3001/v1/chat/completions` (model `auto`): 2 of 3 calls had no answer in 25 s.
  `docker logs opsroom-freellmapi` shows repeated provider failures: Google 403 (free tier not available),
  NVIDIA 404/429, OpenRouter 429, Requesty 503, AI Horde 503, Cloudflare qwen empty completions; the relay
  budget is `FO_LLM_TIMEOUT_SECONDS=3` with `FO_LLM_MODEL=auto` (working requests took 2.2-3.2 s, i.e. right
  on the limit).
- Fix: not a code change in `admin-api`. Needs owner decision: fix FreeLLMAPI providers/keys or pin a fast
  model, and/or raise `FO_LLM_TIMEOUT_SECONDS` (env on OCI). Not changed here (owner environment).

### Bug 3 (Low, OPEN - edge): Cloudflare replaced the relay 504 JSON with its HTML page on some calls
- Observed 4 of 6 non-stream timeouts as `text/html` "opsroom.live | 504: Gateway time-out" (Retry-After 120)
  instead of the relay JSON; later calls received the JSON 504. Server-side contract is correct; the app
  treats any non-200 as fallback. Not fixable in code.

### Bug 4 (Low, OPEN - cosmetic): leaderboard echoes unknown period
- `GET /api/community/leaderboard?period=bogus` returns `{"period":"bogus", ...}` with the all-time dataset.
- Cause: `admin-api/community.py` `community_leaderboard` falls through to no date filter but returns the raw
  `period`. Fix would be normalising unknown values to `alltime` (one line); left open to avoid a production
  admin-api rebuild at 02:00 for a cosmetic contract detail.

### Bug 5 (Low, OPEN): stale static manifest at `https://opsroom.live/update.json`
- Returns version `0.25.0` (tracked file `public/update.json`, Aug) while `/api/update.json` is `0.25.1`.
  Nothing in the site or app references it (app uses `/api/update.json`, GitHub fallback is the raw GitHub
  URL). Suggested: delete the tracked file or refresh it. Not deleted here (could have an unknown consumer).

### Bug 6 (Low, OPEN): admin revoke/extend logs the full licence key in the URL
- `POST /api/licenses/OR-.../revoke` is logged by uvicorn in `docker logs opsroom-admin-api` with the full
  key in the path. Admin-only, host log. Suggested: send the key in the body, or suppress the access log line
  for that route. Needs an admin-panel + admin-api change (admin lane owns the panel).

### Note (not a bug): voice `/tts` needs `voice` or `pack`
- `{"text": "..."}` alone returns 400 `bad_request` by design (`_voice_pack_fields` requires exactly one of
  `voice` / `pack`). With a valid `voice` or `pack` it returns audio/wav.

### Note for the lead: tester key OR-...21NR has 1 active activation
- `activations` row for `OR-XWX5-R187-ZNKB-21NR` seat 1, activated 1798502944 (00:29 UTC), nonce refreshed
  00:36 UTC. Not created by this lane (this lane used only keys A and B). Check with the other lanes; the
  brief said tester keys are read-only. Not removed here.

## Cleanup done
- Key A (`lic_23c4...`): status revoked, activation rows deleted (2 seats). Key B (`lic_2d09...`): revoked,
  1 activation row deleted. Both verified: `revoked`, 0 activation rows.
- Tester keys: YEFX, 2VJZ, P30N, T7HE active/pro/6 seats/0 activations, unchanged; 21NR has the 1 row above.
- Live pages: both test pages stopped (public API returns 404; rows purge on next create).
- Roadmap votes: unvoted; votes for the test items back to 0.
- Sync: 2 scratchpad QA records remain under revoked licence A (one deleted tombstone); ids `qa-api-*`,
  `qa-api-conc-*`.
- Logs: admin-api has no 500 or traceback in the window; the only key string is bug 6's revoke URL.

## Files changed by this lane
- `opsroom-website/nginx.conf` (new public `/api/` 404 JSON catch-all).
- `opsroom-website/docs/evidence/overnight_2026-12-28/lanes/apis.md` + `raw/apis/` logs/manifest.
- No admin-api Python code changed; no admin-api rebuild done by this lane.
