# Lane PERF-RELIABILITY - live performance, rate limits, reliability

Date: 2026-12-29 01:03-01:20 UTC. Tester: client in India (Chinatown egress), origin OCI Frankfurt (130.162.232.27),
Cloudflare edge FRA in front of opsroom.live. No source file changed by this lane. Raw data: `raw/perf/`.
Note: other lanes ran live tests at the same time (website rebuilt 23:55Z, admin dist 00:13Z, admin-api restarted 00:58Z),
so all numbers are under concurrent campaign load, not isolated.

## 1. Latency (client -> edge -> OCI), GET, n=10..40, concurrency 1..4

Script: `httpx` with thread pool, one fresh connection per request, follow redirects. Full table: `raw/perf/http_phase1.json`.

| Endpoint | n | conc | status | p50 ms | p95 ms | p99 ms | max ms | bytes |
|---|---|---|---|---|---|---|---|---|
| site_home | 40 | 4 | 200x40 | 143.4 | 332.4 | 424.2 | 424.2 | 18431 |
| site_features | 20 | 4 | 200x20 | 347.6 | 858.8 | 873.3 | 873.3 | 18605 |
| site_download | 20 | 4 | 200x20 | 158.0 | 224.8 | 227.1 | 227.1 | 11176 |
| site_changelog | 20 | 4 | 200x20 | 359.8 | 473.0 | 536.2 | 536.2 | 9496 |
| site_faq | 20 | 4 | 200x20 | 478.6 | 831.5 | 836.0 | 836.0 | 25469 |
| site_pro | 10 | 2 | 200x10 | 86.2 | 185.6 | 185.6 | 185.6 | 18431 |
| site_update_json | 30 | 4 | 200x30 | 108.0 | 150.6 | 196.7 | 196.7 | 1442 |
| site_health | 30 | 4 | 200x30 | 81.8 | 101.2 | 101.9 | 101.9 | 3 |
| site_public_releases | 20 | 4 | 200x20 | 245.1 | 321.5 | 322.2 | 322.2 | 13809 |
| site_pro_page_json | 20 | 4 | 200x20 | 79.8 | 101.5 | 102.9 | 102.9 | 19 |
| site_js_asset (574 KB gz, CF HIT) | 20 | 4 | 200x20 | 871.5 | 2631.1 | 2753.9 | 2753.9 | 573705 |
| site_image (webp 28 KB, CF HIT) | 20 | 4 | 200x20 | 188.7 | 270.9 | 300.1 | 300.1 | 27742 |
| admin_root | 20 | 4 | 200x20 | 69.5 | 324.5 | 324.8 | 324.8 | 560 |
| admin_ping | 30 | 4 | 200x30 | 78.2 | 121.5 | 124.0 | 124.0 | 41 |
| admin_licenses (with admin session, 69 keys) | 20 | 2 | 200x20 | 131.9 | 212.6 | 284.1 | 284.1 | 24895 |
| admin_billing_summary | 10 | 1 | 200x10 | 381.4 | 510.1 | 510.1 | 510.1 | 4906 |
| admin_server_status | 10 | 1 | 200x10 | 85.8 | 113.5 | 113.5 | 113.5 | 2644 |
| admin_health_system | 10 | 1 | 200x10 | 191.2 | 277.4 | 277.4 | 277.4 | 326 |
| admin_health_diagnostics | 10 | 1 | 200x10 | 173.2 | 201.3 | 201.3 | 201.3 | 3093 |
| admin_discord_status | 10 | 1 | 200x10 | 112.2 | 135.2 | 135.2 | 135.2 | 250 |
| community_leaderboard | 15 | 3 | 200x15 | 184.4 | 447.0 | 525.8 | 525.8 | 7244 |
| public_roadmap | 15 | 3 | 200x15 | 245.6 | 265.0 | 266.4 | 266.4 | 15713 |
| fo_health | 20 | 3 | 200x20 | 401.0 | 747.1 | 764.8 | 764.8 | 257 |
| fo_status | 20 | 3 | 200x20 | 291.0 | 394.2 | 405.7 | 405.7 | 186 |
| packs_manifest | 15 | 3 | 200x15 | 371.6 | 397.3 | 397.5 | 397.5 | 32 |

Not bugs (wrong URL in my probe): `GET /api/analytics/overview` is 404 on admin; the live route is `/api/analytics/web/overview`
(200, 160 ms client / 61 ms server). `GET /api/sync/status` and `GET /api/voice/voices` return 404 on opsroom.live by nginx
design (app routes are served on admin.opsroom.live only; on the public host unknown /api/ paths return
`404 {"ok":false,"detail":"not_found"}`). On admin.opsroom.live they answer 403 `invalid_key` without a licence.
`GET /api/v1/feedback` without session returns 401 `Not authenticated` (admin review route). All 4 checks were re-run.

### Origin vs edge (same OCI box, 10 samples each, `curl --resolve` to 127.0.0.1 and public URL)

| Path | Origin (nginx TLS, med total) | Edge via Cloudflare from FRA (med total) | Edge protocol |
|---|---|---|---|
| `/` | 0.016 s (17 KB) | 0.038 s | HTTP/2 (+`alt-svc h3`) |
| `/api/update.json` | 0.016 s | 0.047 s | HTTP/2 |
| `/health` | 0.016 s | 0.041 s | HTTP/2 |
| `/api/packs/manifest` | 0.018 s | 0.035 s | HTTP/2 |
| `/api/fo/health` | 0.034 s | 0.047 s | HTTP/2 |
| JS bundle (574 KB) | 0.017 s | - | HTTP/2 |

Origin nginx answers in 16-34 ms; server processing is not the bottleneck. Client-side latency in the table above is
dominated by the test client's link to Cloudflare FRA (JS bundle 574 KB at ~660 KB/s median). Direct admin-api server
processing (measured on OCI, 5 samples, `http://127.0.0.1:8000`): `/api/ping` 3 ms, `/api/licenses` 10 ms,
`/api/server/status` 5 ms, `/api/releases` 5 ms, `/api/licence/ping` 2 ms, `/api/packs/manifest` 3 ms,
`/api/fo/health` 22 ms, `/api/community/leaderboard` 6 ms, `/api/public/roadmap` 4 ms, `/api/discord/status` 4 ms,
`/api/analytics/web/overview` 61 ms, `/api/health/system` 95 ms, `/api/health/diagnostics` 97 ms,
`/api/billing/summary` 258 ms (calls Stripe over HTTPS on each call, sync route in threadpool),
`/api/health` 310 ms (external probes, admin-only).

### Caching, compression, TLS

- HTML pages: `server: cloudflare`, `cf-cache-status: DYNAMIC`, zstd (or gzip) compressed, no `Cache-Control` header, `Last-Modified` present. `/api/update.json` and `/api/pro-page.json` and `/api/public/releases` are `no-store`/`no-cache` (correct).
- Static: JS `/assets/*` is `public, max-age=15552000, immutable`, gzip, CF `HIT`; images `max-age=14400`, CF `HIT`, webp. Admin static files: nginx gzip, ETag.
- HTTP/2 + HTTP/3 advertised at the Cloudflare edge (`alt-svc: h3=":443"`). Origin listens HTTP/1.1 only (TLS 1.2/1.3).
- TLS cert: opsroom.live valid 2026-11-30 to 2027-02-28; admin.opsroom.live valid 2026-11-23 to 2027-02-21; certbot renew cron present (twice daily, reloads nginx on renewal).
- Missing `Strict-Transport-Security` on both hosts (see findings; security lane).

### Page weight (Playwright/Chrome, 1440x900, cold context, `raw/perf/pageweight.json`)

| Page | Requests | Transfer | TTFB | DOMContentLoaded | Load | Failed reqs | Console errors |
|---|---|---|---|---|---|---|---|
| https://opsroom.live/ | 39 | 1.42 MB | 358 ms | 1104 ms | 1970 ms | 0 | 0 |
| https://admin.opsroom.live/login | 5 | 32 KB | 455 ms | 963 ms | 964 ms | 0 | 0 |
| https://admin.opsroom.live/ (logged in) | 9 | 36 KB | 520 ms | 843 ms | 844 ms | 0 | 0 |

Top homepage payloads: `maplibre-gl-BT1CC_fZ.js` 270 KB transferred (1.0 MB raw), `index-3nze1z_f.js` 173 KB transferred
(574 KB raw), `index-aB684pJE.css` 25 KB, images 28 KB + 13 KB, favicon 32 KB. All 200/302. Screenshots in `raw/perf/`.

## 2. Rate limits (live, single IP, harmless invalid payloads `{}` - no rows created)

Raw: `raw/perf/ratelimit.json`.

| Endpoint | Configured limit | 1..N result | N+1.. result |
|---|---|---|---|
| POST https://opsroom.live/api/v1/feedback | 10/min per real IP | 10x `200 {"ok":false,"error":"Please provide a short title."}` | `200 {"ok":false,"error":"Too many submissions from this address. Try again later."}` |
| POST https://opsroom.live/api/v1/support | 5/min per real IP | 5x `200 {"ok":false,"error":"Please provide your name."}` | `200 {"ok":false,"error":"Too many messages from this address. Try again later."}` |

Observations:
- Limits work and are keyed to the real visitor IP (nginx `real_ip_header CF-Connecting-IP` with the Cloudflare ranges; admin-api `client_ip` prefers `X-Real-IP`). Shared across opsroom.live and admin.opsroom.live because both host blocks proxy to the same admin-api. **Not shared by edge PoP**: correct per-visitor behaviour.
- The limiter counts a request before payload validation, so 5 invalid posts use the 5/min quota. Low severity.
- These two endpoints answer `200` with `{"ok":false,"error":...}` when limited (app convention, no `429`, no `Retry-After`). The licence and FO endpoints do return `429` + `Retry-After: 60`.
- `/api/fo/health` calls FreeLLMAPI `/readyz` on every request (no cache; 22 ms server-side when healthy, up to 3 s `HEALTH_PROBE_TIMEOUT_SECONDS` if upstream is down). An unauthenticated caller can cause one upstream probe per request. Suggest a 15-30 s in-process cache of the probe result. Not fixed here (owned by API lane / `admin-api/fo_relay.py:929`).

## 3. Body size and auth boundary checks

| Test | Result | Verdict |
|---|---|---|
| POST `/api/licence/activate` 200 KB body | nginx `413 Request Entity Too Large` (limit 64k) | pass |
| POST `/api/fo/chat` 200 KB body | nginx `413` (limit 64k) | pass |
| POST `/api/v1/feedback` 1.0 MB / 2.0 MB | `200` (fields truncated) / nginx `413` (default 1 MB) | bounded, note below |
| POST `/api/v1/support` 1.0 MB / 2.0 MB | `200` / nginx `413` | bounded, note below |
| Admin API 15 GET routes with no session cookie | 13x `401 {"detail":"Not authenticated"}`; `/api/health/update-preview` is public by design (200 manifest); `/api/pricing` 401; `/api/support` and `/api/freellmapi/status` 404 (wrong path) | pass |
| GET `/api/nope` opsroom.live | `404 {"ok":false,"detail":"not_found"}` JSON (no SPA HTML) | pass (website lane's 23:55 fix is live) |
| GET `/api/nope` admin.opsroom.live | `404 {"detail":"Not Found"}` JSON | pass |
| GET `/does-not-exist` opsroom.live | 200 SPA HTML (client renders NotFound) | pass by design |

Note: feedback and support ingest tolerate up to the nginx default 1 MB body while licence/FO/packs/stripe are capped at 64k.
Both handlers truncate each field to `MAX_FIELD_CHARS`, so no data or memory issue; the gap is only nginx config consistency
(`nginx.conf` public server block locations for `/api/v1/feedback`, `/api/v1/support` have no `client_max_body_size`).

## 4. Soak (10 minutes, 1 cycle / 2 s, both URLs) - `raw/perf/soak.json`

Run 01:09:18-01:19:18 UTC, 300 cycles per URL, 600 requests total. During the run other lanes were active.

| URL | n | non-200 | errors | p50 ms | p95 ms | max ms | first-10 avg | last-10 avg |
|---|---|---|---|---|---|---|---|---|
| GET https://admin.opsroom.live/api/ping | 300 | 0 | 0 | 72.7 | 141.9 | 477.6 | 129.7 | 66.4 |
| GET https://opsroom.live/ | 300 | 0 | 0 | 192.6 | 283.5 | 703.3 | 146.2 | 187.2 |

No drift, no timeouts, no errors. admin-api RSS (VmRSS) 85.6 MB at 01:10 -> 90.4 MB at 01:17 -> 87.4 MB at 01:19;
container `docker stats` 59.4 MiB -> 64.5 MiB -> 61.9 MiB. Threads 6. Not a leak signal (small bounce during heavy parallel
testing, then back down); a 6-12 h soak is needed for a real leak statement.

## 5. Reliability snapshot (01:07-01:20 UTC)

| Container | RestartCount | Health | StartedAt (UTC) | OOM | Mem | CPU |
|---|---|---|---|---|---|---|
| opsroom-admin-api | 0 | healthy | 2026-12-29 00:58:08 | false | 62 MiB | 0.1% |
| opsroom-website | 0 | healthy | 2026-12-28 23:55:08 | false | 13 MiB | 0.0% |
| opsroom-stt-relay | 0 | healthy | 2026-12-28 14:09:39 | false | 46 MiB | 0.1% |
| opsroom-freellmapi | 0 | healthy | 2026-12-27 22:37:52 | false | 85 MiB | 0.0% |
| ops-control-bot | 0 | none (no healthcheck defined) | 2026-12-28 05:09:35 | false | 180 MiB | 0.1% |
| opsroom-umami / umami-db | 0 | none / healthy | 2026-08-19 | false | 136 MiB / 950 MiB | 0.0% |

StartedAt above matches this campaign's deploys (website 23:55, admin dist 00:13, admin-api 00:58 by the other lanes).
Host: uptime 131 days 11h, load 0.07-0.52, RAM 10.9 GB total / 4.2 GB used / 6.6 GB available, **swap 3635 MB fully used, 0 free**.
Disk `/` 183 GB, 45 GB used, 138 GB free (25%). Docker logging driver is `json-file` with no `/etc/docker/daemon.json`
rotation limits - container stdout logs grow until Docker's default rotation applies (none configured) (see finding F3).

Logs, last 6 h:
- opsroom-website (nginx): 0 5xx. 2,375 lines / 24 h. Access log entries show real visitor IPs for public routes,
  `access_log off` on licence/packs/stripe/fo/live routes as designed.
- opsroom-admin-api: 9 lines with 5xx, all three Discord admin routes with malformed JSON (see finding F1); 84 error-ish lines / 24 h including tracebacks from those 500s. No other error signatures.
- Background jobs and timers: certbot renew cron present; NOTAM ingest, rainviewer cache, transcript cleanup, allowlist seed start on boot with try/except. No crash/restart observed.
- Striped/expired session and restart recovery were NOT tested here (admin lane owns session expiry; no restart was done by this lane).

## 6. Findings (all reported, none fixed by this lane - files owned elsewhere / no source owned)

### F1 - MEDIUM (wrong result / error handling) - malformed JSON gives HTTP 500 on 3 admin Discord routes
- Reproduce (with admin session cookie):
  - `POST /api/discord/announcement` body `{bad` -> `500 Internal Server Error` (empty body)
  - `PUT /api/discord/automod-config/qa_rule` body `{bad` -> `500`
  - `POST /api/discord/staff-allowlist` body `{bad` -> `500`
- Evidence: 9 5xx lines in `docker logs opsroom-admin-api` since 6 h; my 3 reproductions; tracebacks
  `json.decoder.JSONDecodeError: Expecting property name enclosed in double quotes: line 1 column 2 (char 1)`
  at `/app/discord.py:517 create_announcement`, `/app/discord.py:1035 update_automod_config`,
  `/app/discord.py:1153 add_staff_allowlist`. Earlier test traffic also hit `ValueError: invalid literal for int() ... 'abc'`
  (announcement `channel_id`), `TypeError: int() argument ... NoneType`, `AttributeError: 'list' object has no attribute 'get'`
  (non-object JSON) on the same file.
- Cause: 7 handlers in `opsroom-website/admin-api/discord.py` (lines 322, 517, 758, 1035, 1094, 1153, 1173) call
  `body = await request.json()` with no try/except and assume a dict; `int(body.get("channel_id", 0))` is unvalidated.
- Expected: 400/422 JSON error, no traceback, no 500.
- Fix suggestion (owner: api/bot lane): add a helper that reads the body with a size cap, catches JSON errors, and requires a
  dict; raise `HTTPException(400, "invalid_json")`; validate integer fields with try/except. Add a regression test per route.
- Status: open (not fixed - `discord.py` is not owned by this lane).

### F2 - LOW (performance, not a fault) - home page downloads the map library on first load
- Measured: `https://opsroom.live/` transfers 1.42 MB / 39 requests; `maplibre-gl-BT1CC_fZ.js` = 270 KB compressed
  (1.0 MB raw) loads during initial load. `src/components/CommunityMap.jsx` lazy-imports maplibre (`import('maplibre-gl')`),
  but `src/pages/Home.jsx` mounts `<CommunityMap />` immediately (line 7 import, line 199 usage), so the dynamic import
  fires at first paint even though the map is far below the fold.
- Suggestion (owner: website lane): create the IntersectionObserver first and start the maplibre import only when the map
  container is near the viewport. Expected saving ~270 KB and ~0.25 s on the home load. Not fixed here (performance
  observation only; website lane owns `src/`).

### F3 - LOW/MEDIUM (reliability/disk) - licence DB is 817 MB, 99.9% is `voice_cache`; backlog of 817 MB backups
- Measured on OCI (`/home/opc/opsroom-licences/licences.sqlite3`): size 816.9 MB, 69 licences, 5 activations.
  Table `voice_cache`: 4,743 rows / 199,288 pages (~816 MB). Every other table is <= 6 pages.
  `backups/` is 2.4 GB and holds two pre-hardening copies of 816 MB each.
- Effect: each backup is 817 MB, the DB file is huge for its real data, and a restore/copy takes seconds; disk has 138 GB free so
  not an outage risk today.
- Cause: TTS audio blobs stored in the main licence SQLite DB (`voice_cache`, code in `admin-api/app_voice.py` / `app_licences.py`).
- Suggestion (owner: API/voice lane): move the voice cache to its own SQLite file or an eviction policy (age/size cap) and
  delete the two 817 MB pre-hardening backups after the owner confirms, or compress them. Do not VACUUM live without a backup.
- Status: open, reported only.

### F4 - LOW (rate limit / abuse) - unauthenticated `/api/fo/health` probes upstream on every call
- Covered in section 2. `admin-api/fo_relay.py:929` calls `_probe_upstream` per request with `HEALTH_PROBE_TIMEOUT_SECONDS`
  (3 s). Suggestion: cache the probe result for 15-30 s. Open.

### F5 - LOW (security headers / host hygiene, for the security lane)
- No `Strict-Transport-Security` on opsroom.live or admin.opsroom.live; no CSP. admin.opsroom.live answers directly with
  `Server: nginx/1.31.11` (no Cloudflare), so origin direct exposure has no HSTS.
- Swap is 100% used (3.6 GB, 0 free) while 6.6 GB RAM is free. Not causing errors; flag for the owner to check swap device/usage.
- Docker `json-file` logs have no rotation limits (`/etc/docker/daemon.json` absent); log size not readable by `opc` (root-owned
  `/var/lib/docker`). Suggest setting `log-opts max-size/max-file` on the daemon or per service.

## 7. Not tested / blocked
- No restart of admin-api or opsroom-website was done and none is recommended: 0 restarts, healthy, 0 errors in soak,
  0 5xx on the website, admin-api 5xx only from F1. Restart recovery remains unproven (not needed).
- Load ramp to hundreds of concurrent users was not done on the shared production box (brief limit: concurrency <= 10, and
  the licence lane was testing the same services). Abuse/race testing belongs to the licence/api lanes.
- 6-12 h memory soak not done; 10 min only.
- Nothing outside opsroom containers was touched. No test data was created (all rate-limit tests used invalid payloads). The
  admin session token used for probes was a short-lived test session minted on the server; it was not written to the repo.

## Verdict
Server-side performance is healthy: origin answers 16-34 ms, admin-api handlers are 2-100 ms except billing (Stripe call,
~260 ms) and /api/health (external probes, ~310 ms). 0 errors in a 10-minute soak (600 requests). One real bug found and
reproduced live: F1 (500 on malformed JSON in 3 admin Discord routes, `admin-api/discord.py`). No fix applied by this lane.
