# Lane: PUBLIC-WEB (QA round 2, 2026-12-29)

Scope: HSTS, real 404 for unknown routes, one update manifest, transcripts bad id,
deferred MapLibre on the home page. No commit, push or deploy by this lane; the lead
commits, pushes, pulls on OCI and rebuilds `opsroom-website` + `admin-api`.

## Changes

### nginx.conf (public 443 block, opsroom.live)
- Added `add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;`
  after `ssl_protocols`. It is inherited by `location /` and all route locations that
  do not set their own `add_header` (HTML documents, prerendered pages, static files
  not under the asset regex). Added the same header explicitly to `location = /pro`
  and `location = /pro/` (they set their own `add_header`). `includeSubDomains`
  covers opsroom.live subdomains only (admin.opsroom.live, www.opsroom.live).
- `location /`: `try_files $uri $uri/ /index.html;` -> `try_files $uri $uri/ =404;`
  plus `error_page 404 /index.html;`. Unknown paths now return HTTP 404 with the SPA
  shell in the body, so the app renders "This page does not exist." and crawlers see
  a real 404. Missing static assets under the asset regex still return plain nginx 404.
- Added dynamic route locations that stay 200: `^/(?:f|profile|transcripts)/[^/]+/?$`
  and `^/pro/thanks/?$` (`try_files /index.html =404;`). `/pro` and `/pro/` exact
  locations keep 200 + noindex + gating by `/api/pro-page.json` (owner rule: off).
- Added `location = /update.json { return 302 /api/update.json; }`.
- `location = /update.json` old file removed: `public/update.json` deleted.

### nginx.conf (admin 443 block, admin.opsroom.live)
- Added the same HSTS header after `ssl_protocols` (inherited by `location /` and
  the admin SPA routes).

### scripts/prerender.mjs
- Added `/discord` to the prerender ROUTES list. `/discord` is a real app route that
  was not prerendered, so with the new 404 rule it would have 404ed. It is now a
  static page (dist/discord/index.html) like /faq. Build output: 19 routes.

### admin-api/transcripts.py
- `view_transcript` and `transcript_pdf` take `ticket_id: str`, validate with
  `^[0-9]{1,18}$` and return the same 404 JSON `{ok:false, expired:true, message:...}`
  for malformed ids. No 422 from the int path converter any more.

### src/pages/Transcript.jsx
- If the id in the URL is not digits, set the expired/not-found state and do not
  fetch. Prevents the 422 console entry for `/transcripts/<bad-id>`.

### src/pages/Home.jsx, src/components/CommunityMap.jsx, src/pages/home.css
- `CommunityMap` is now `React.lazy`, mounted inside `DeferredCommunityMap`: an
  IntersectionObserver (`rootMargin: 400px`) sets `show=true` only when the section
  is near the viewport. Before that it renders a placeholder using the same panel
  classes (same height, no layout shift). During SSR/prerender `show=false`, so the
  lazy component is never rendered on the server (no SSR change).
- `CommunityMap.jsx`: the MapLibre dynamic import moved from module top-level into
  the mount effect (`loadMaplibre()`), so neither the map code nor `maplibre-gl` is
  requested until the deferred component mounts on scroll.
- `home.css`: `.home-map-holder` flex wrapper so the panel fills the grid row.

## Version mismatch report (single source of truth)
- Stale tracked `public/update.json`: `version` and `latest_version` were `0.25.0`.
- Live manifest `/api/update.json` (`/opt/opsroom-releases/update.json`): `0.25.1`.
- Public site build text: `0.25.1`.
- Public site version was NOT changed. Now `/update.json` returns `302 -> /api/update.json`,
  so only `/opt/opsroom-releases/update.json` is served.

## Before (live, 2026-12-29 ~03:0x UTC)
| Check | Before |
|---|---|
| `GET https://opsroom.live/this-page-does-not-exist-qa` | 200 (soft-404) |
| `GET https://opsroom.live/features/nope` | 200 (soft-404) |
| `GET https://opsroom.live/update.json` | 200, JSON version 0.25.0 |
| `GET /api/v1/transcripts/view/abc` | 422 |
| HSTS header on opsroom.live / admin.opsroom.live | 0 / 0 |
| HTTP -> HTTPS redirect on both hosts | 301 (already working) |

## Local verification (done)
- `python -m pytest tests/test_transcripts_bad_id.py -q` -> 4 passed
  (bad ids `abc`, `12x`, `-1`, `1.5`, `0x10`, `none` -> 404 JSON; unknown numeric -> 404;
  real ticket 77 -> 200 JSON and 200 PDF).
- `npm run build` -> OK, prerender done: 19 routes (incl. /discord), `dist/update.json`
  absent, `dist/index.html` modulepreloads only `index-*.js`, `index-*.css`,
  `rolldown-runtime-*.js`; placeholder `community-live community-map-panel` present;
  0 `maplibre` mentions in `dist/index.html`.
- Local static preview (`python -m http.server 4173 -d dist`) + Playwright:
  - First load: 21 requests, 567,913 JS bytes (main bundle only), 0 requests for
    `maplibre-gl-*.js` or `CommunityMap-*.js`. Map holder box: 666 x 466 px.
  - After scrolling the section into view: `CommunityMap-*.js` (7,547 B),
    `CommunityMap-*.css` (69,808 B, MapLibre styles) and `maplibre-gl-*.js`
    (1,027,752 B raw) load; `canvas.maplibregl-canvas` appears. Holder box height
    unchanged (466.375 -> 466.375), no horizontal overflow.
  - Console 404s on the static preview were only the API calls
    (`/api/community/live`, `/api/community/leaderboard`, `/api/pro-page.json`,
    `/api/update.json`) because the static server has no API; no asset 404s.
- Local `nginx` binary is not available; nginx syntax is verified by careful review
  and must be checked live after deploy (container start + `nginx -t` in container).

## Live retest (run after deploy)
Script: `lanes/raw/public_web/retest.py` (run from its own folder; Playwright writes
`live_home_top.png` and `live_home_map.png` there).
Expected:
- HSTS present on `https://opsroom.live/` and `https://admin.opsroom.live/`; http still
  301 to https on both.
- All 21 known routes 200 (including /discord, /pro, /pro/thanks).
- `/this-page-does-not-exist-qa`, `/features/nope` -> 404 text/html with app body;
  dynamic routes (/transcripts/abc, /transcripts/999999999, /pro/thanks, /f/none) -> 200.
- `/api/pro-page.json` `{"enabled": false}`; `/api/update.json` version 0.25.1.
- `/update.json` -> 302 `/api/update.json`; final body version 0.25.1 (no 0.25.0).
- `/api/v1/transcripts/view/abc`, `12x`, `-1` -> 404 JSON `expired:true`.
- `/transcripts/not-a-number` page: no `/api/v1/transcripts/` request, no console
  errors, h1 shows expired/unavailable.
- Home: no maplibre/CommunityMap request at first paint; canvas loads after scroll;
  no layout shift (<2 px height change); no console errors; no horizontal overflow;
  6 pages (/, /features, /download, /discord, /faq, /changelog) with no console errors.

## Open / notes
- HSTS `includeSubDomains` is set on both hosts; if any future subdomain of
  opsroom.live is HTTP-only it will be upgraded by browsers for a year.
- Cloudflare sits in front of opsroom.live; if Cloudflare has HSTS enabled in SSL/TLS
  settings it may override or add its own header. Live retest checks the header the
  browser receives.
- prerender `/discord` changes the prerendered HTML count from 18 to 19; first load of
  /discord now serves static HTML (faster) and stays 200.
