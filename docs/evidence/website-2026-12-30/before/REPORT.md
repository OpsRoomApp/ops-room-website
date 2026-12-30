# Website BEFORE state, 2026-12-30

Captured at 2026-12-30T02:58:52Z (live https://opsroom.live, before any website edits).
Raw data: `live_state.json`, `capture.log`. Lighthouse raw data: `../lighthouse-before/`.

## Live state

| Endpoint | Result |
|---|---|
| `/api/pro-page.json` | `{"enabled": true}` |
| `/api/stripe/status` | `{"ok": true, "enabled": false, "sales_open": false, "mode": "live", "price": "24.99 EUR"}` |
| `/api/update.json` | `latest_version` and `version` = `0.25.1` |

## Screenshots (full page, Chrome headless via Playwright, channel chrome)

| File | Viewport | Status | Title | H1 | Page height | Console / page errors | Horizontal overflow | Broken images |
|---|---|---|---|---|---|---|---|---|
| `home-desktop.png` | 1440x900, DPR 1 | 200 | OPS ROOM: Free Cockpit Ops Suite for MSFS 2020, 2024 & X-Plane 12 | Run the whole flight, from dispatch to debrief. | 11437 px | 0 / 0 | 0 px | 0 |
| `home-mobile.png` | 390x844, DPR 1 | 200 | OPS ROOM: Free Cockpit Ops Suite for MSFS 2020, 2024 & X-Plane 12 | Run the whole flight, from dispatch to debrief. | 16498 px | 0 / 0 | 0 px | 0 |
| `pro-desktop.png` | 1440x900, DPR 1 | 200 | OPS ROOM Pro: Coming soon | OPS ROOM Pro. | 5472 px | 0 / 0 | 0 px | 0 |

Notes:
- Home desktop recorded 500 `net::ERR_ABORTED` requestfailed events on lazy `-400.webp` candidates while the page image srcset switched. All 19 images finished loaded, 0 broken, 0 console errors. Mobile recorded 0 failed requests.
- `/pro` is publicly served right now (HTTP 200, "OPS ROOM Pro: Coming soon", "Pro preview - coming soon", Buy state hidden because `/api/stripe/status` says sales closed).

## Lighthouse 12.8.2, live home page

Run against https://opsroom.live/ on 2026-12-30 with headless Chrome (`--headless=new`), categories performance, accessibility, best-practices, seo.
Files: `home-mobile.json`, `home-mobile.html`, `home-desktop.json`.

| Category | Mobile | Desktop |
|---|---|---|
| Performance | 74 | 81 |
| Accessibility | 100 | 100 |
| Best practices | 82 | 81 |
| SEO | 92 | 92 |

| Metric | Mobile | Desktop |
|---|---|---|
| FCP | 2.7 s | 1.8 s |
| LCP | 3.0 s | 1.8 s |
| TBT | 610 ms | 0 ms |
| CLS | 0 | 0.004 |
| Speed Index | 3.4 s | 2.6 s |
| Time to Interactive | 4.4 s | 1.8 s |
| Total byte weight | 626 KiB | 625 KiB |

Failing or partial audits (mobile unless noted):
- Performance: FCP 0.61, LCP 0.79, TBT 0.49, Speed Index 0.89, TTI 0.83, Max Potential FID 0.04. Render-blocking requests: Google Fonts CSS (Inter, JetBrains Mono) and `/assets/index-DciEfGu6.css` (est. 750 ms mobile, 700 ms desktop). Unused JS est. 96 KiB. Image delivery est. 28 KiB. Long cache TTL on `status-board-098-800.webp` (max-age 4h) and Cloudflare email-decode script.
- Accessibility 100 but manual audit `label-content-name-mismatch` fails on the five `button.crew-row` elements in the "Hear the crew" list: visible row text does not match the `aria-label` ("Play Iris, ..." etc.).
- Best practices: `deprecations` (SharedStorage, StorageType.persistent, Fledge) all come from Cloudflare's `/cdn-cgi/challenge-platform/scripts/jsd/main.js`; `valid-source-maps` missing source map for `/assets/index-BndwQNnY.js`.
- SEO 92: `robots.txt` line 31 `Content-Signal: search=yes,ai-train=no,use=reference` flagged as unknown directive (1 error).
- LCP element on both form factors: the hero `<figure class="home-hero-shot"> <img>` (the 0.98 Status Board screenshot).
