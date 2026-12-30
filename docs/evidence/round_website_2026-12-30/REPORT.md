# Website deploy and live verification: 2026-12-30

Redesign from round 7 shipped to https://opsroom.live. Website only.
Version stays 0.25.1. `update.json` untouched. Pro purchase stays off.
Admin-api, relay and admin UI files were not changed and their containers were not restarted.

## Commits (opsroom-website, pushed to main)

- `1b8de2d` Website: ship the round 7 home redesign (static cockpit palette)
- `3c27b54` Tools: add the draft roadmap data and publish script
- `2d1ebb7` Docs: add round 7 website rebuild evidence
- This evidence folder is the next commit.

## Fixes before shipping

- `src/components/VatsimFIDS.jsx`: the incoming diff added `maxRows = 30`, which would cut any
  caller without the prop to 30 rows. Changed the default to `0` (no limit); only the home panel
  passes `maxRows={10}`, so the component default behaves exactly as HEAD.
- `src/pages/Home.jsx`: pack copy said "from one of the free packs"; the four clips include RYR,
  which is not in the free list. Changed to "from the airline packs".
- `src/components/HomeCabinDeck.jsx`: removed an unused `seatTone` parameter (lint warning).

## Left out

- `docs/evidence/round_pro_2026-12-29/` (17 MB of older app screenshots) was not in the owner's
  list and stays untracked.

## Local checks (before push)

- `npm run lint`: 0 errors, 9 warnings (style warnings only).
- `npm run build`: passed, 20 prerendered routes.
- Local preview with Playwright on 127.0.0.1:4174: all pages 200, 0 console errors, 0 bad
  responses, Pro off, audio loads, no overflow at 390.

## OCI deploy

- Tagged the previous live image `opsroom-website-opsroom-website:pre-website-round`
  (2c82e37a01e1). Backup dir from the earlier round also holds this tag as `pre-round2`.
- `/opt/opsroom-website`: pulled c88195f to 2d1ebb7, clean tree.
- `docker compose build opsroom-website` and `docker compose up -d --no-deps opsroom-website`.
  Website container only (new image c7fe61170d7f). admin-api, relay and control bot not touched.
- No port changes: 80 and 443 only.
- The website image also builds the admin UI from `admin/`; the admin panel still serves
  index-CgV-vTDI.js with the new Billing and Licensing sections (2 string hits).
- Deployed copy matches the pushed commit: server HEAD 2d1ebb7, clean; the live JS asset
  `assets/index-Cnsec7HB.js` has the same sha256 as the file inside the container
  (624aea3718711418...). It differs from the local build only because the server build bakes in
  `VITE_UMAMI_WEBSITE_ID` and `VITE_CARTO_BASEMAP_KEY` from the server `.env`; the CSS asset hash
  is identical to the local build.

## Live checks (https://opsroom.live, real browser via Playwright + curl)

- Pages: all 20 routes return 200 and render (home, features, download, getting-started, pro,
  changelog, support, contact, faq, discord, demo, screenshots, airline-packs, documentation,
  flight, leaderboard, efb-apps, press, privacy, appeal). Report: `report-live.json`.
- Console errors: 0 on every page. One aborted sub-request on /demo (`/demo/panels/home.html`,
  iframe cancelled by navigation), not an error.
- Version: footer shows `Build v0.25.1`; the only version string on the page is 0.25.1.
  `/api/update.json` still reports 0.25.1 (not changed).
- Pro: home button "Coming soon" is disabled with "Checkout is not open yet. Nothing is charged
  today."; /pro shows "Coming soon" and "Checkout is not open yet"; no Stripe or checkout links;
  no enabled buy buttons.
- Home sections render: live panel (VATSIM FIDS default with 10 live EGLL rows, Status Board with
  labelled sample flights and live UTC clock, Live Map canvas with live community feed),
  nine core rows, first officer with 4 crew cards and 8 clips, cabin deck SVG, airline pack
  player (4 rows), 18 modules, career, Pro, closing CTA.
- FO audio: all 8 files `/audio/crew/{iris,miles,sana,rex}-{intro,sample}.mp3` return 200;
  the page player requests return 206. Portraits `/crew/{iris,miles,sana,rex}.jpg` return 200 and
  load in the browser. No broken images.
- VATSIM FIDS: the public website has no separate FIDS page route at HEAD (no page imported
  `VatsimFIDS`; the only caller is the new home live panel, which passes `maxRows={10}`). The
  component default was restored to HEAD behaviour. `public/demo` and all FIDS-related static
  files are unchanged.
- Mobile 390: no horizontal overflow (scroll width 390), all sections stack, 0 console errors.
- Theme: the site declares `color-scheme: dark`; a light-scheme browser context renders the same
  dark navy theme (body background rgb(6,10,17) in both), as designed.

## Screenshots

- `home-1440-dark.png`, `home-1440-dark-viewport.png`
- `home-1440-light.png` (browser set to light; page is dark-only by design)
- `home-390-mobile.png`
- `pro-1440.png`
- `live-fids-1440.png`, `live-status-1440.png`, `live-map-1440.png`
- `report-live.json` (machine results)

## Portrait fix (same day, commit 5242dac)

- `public/crew/{iris,miles,sana,rex}.jpg` replaced byte for byte with the owner's files
  `F:/dOWNLOADS/FO_Iris.jpeg`, `FO_Miles.jpeg`, `FO_Sana.jpeg`, `FO_Rex.jpeg` (2048x2048, no crop,
  no zoom, no recolour). Old images removed. sha256 (first 16): iris b334ee01913fcda6, miles
  13fe8a1ec9c462dc, sana 7230ee90a59e69fd, rex 7044632f378e8e4c.
- Crew card now shows the full 1:1 portrait at the top of the card (`object-fit: contain`, face
  centred) with the flag on the corner. Image URL carries `?v=2026-12-30b`.
- Bios checked against the faces. Miles changed to "Young, relaxed and friendly, with a dry sense
  of humour." Iris, Sana and Rex already matched. Flags checked against the app
  `first_officer_characters.json` (Spanish, British, Indian, American): all correct.
- Live: `/crew/<name>.jpg?v=2026-12-30b` returns 200 and the body hash equals the owner's original
  for all four. Home has 0 console errors at 1440 and 390, no overflow; version still 0.25.1,
  `/pro` still Coming soon, checkout off.
- Note: the plain `/crew/<name>.jpg` URL (no query) still serves the old image from the Cloudflare
  edge cache (nginx sends a 180-day immutable cache header and OCI has no Cloudflare purge token).
  The live page only uses the versioned URL.
- Screenshots: `crew-1440.png`, `crew-390.png`; data: `crew-report-live.json`.

## Rollback (not used)

- Portrait fix rollback image: `opsroom-website-opsroom-website:pre-portrait-fix` on OCI.

- `docker tag opsroom-website-opsroom-website:pre-website-round opsroom-website-opsroom-website:latest`
  then `cd /opt/opsroom-website && docker compose up -d --no-deps opsroom-website`.
- Git revert of 2d1ebb7, 3c27b54, 1b8de2d if a source rollback is needed.
