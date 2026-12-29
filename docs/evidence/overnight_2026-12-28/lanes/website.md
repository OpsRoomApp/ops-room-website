# Lane: WEBSITE-UI (opsroom.live) - overnight 2026-12-28/29

Build tested: live https://opsroom.live after deploy (update.json latest_version 0.25.1,
/api/pro-page.json {"enabled": false}). All calls LIVE. Tool: Python Playwright + Chrome (headless),
curl with browser UA, axe-core 4.10.2 injected into the live pages.

## Numbers

- Route crawl: 25 routes x 2 viewports (1440x900 desktop, 390x844 mobile) = 50 page loads.
  Raw data: `raw/website/crawl.json`, screenshots `raw/website/<name>-<viewport>.png`.
- Widths: 19 routes x 6 widths (360, 390, 820, 1280, 1440, 1920) = 114 loads. No page horizontal
  scroll at any width; the only "clipped" hits were `sr-only` live-region labels (intended).
  Raw: `raw/website/widths.json`.
- Links: 43 internal links crawled from the 18 public pages. Every real internal link returns 200
  (after trailing-slash 301). 18 "non-200" hits were all Cloudflare `/cdn-cgi/l/email-protection`
  rewrites of `mailto:support@opsroom.live`; the rendered DOM still shows `mailto:support@opsroom.live`.
- Assets: 52 referenced assets (images, webp, css, js, ico, audio) all HTTP 200.
- Downloads: installer 155,757,760 bytes, ZIP 208,765,758 bytes, both HTTP 200. SHA-256 checked by
  full download on 2026-12-29:
  - installer `313ea10e5fdb7bfc4442e20ed4d5c69afca5555d53217a276fc504d78e592d3b` = manifest `installer_sha256` OK
  - zip `5ca9043351f2586252a84042cd1d4600fd69379d67941defbb21cd925fe54559` = manifest `sha256` OK
- Accessibility (axe-core, wcag2a/2aa/21a/21aa + best-practice) on 20 routes before: 19 routes with
  at least 1 violation, 5 distinct rules. After fixes: 0 violations on all 20 routes
  (`raw/website/axe.json` before, `raw/website/axe_after.json` after; the /changelog one was fixed in
  the second deploy and rechecked = []).
- Console errors on live pages: 0 (one expected 422 network line on `/transcripts/<bad-id>`, see notes).
- Failed requests: only iframe `net::ERR_ABORTED` when the Live demo iframe navigates between panels
  (normal cancel of the previous frame load; panels all load 200 and console is clean).

## Bugs found and fixed

### W1 - Download page showed the ZIP checksum next to "Installer (.exe)" (wrong result / trust)
- Severity: high (users verify the wrong hash for the installer they download).
- Area: `/download/` card.
- Steps: open https://opsroom.live/download/, compare the SHA-256 row with `/api/update.json`.
- Expected: Format "Installer (.exe)" + SHA-256 `313ea10e5fdb7bfc...` (`installer_sha256`).
- Actual: showed `5ca9043351f25862...`, which is the portable ZIP `sha256`.
- Evidence: before screenshot `raw/website/download-mobile.png` and `raw/website/download-full.png`;
  manifest values above.
- Cause: `src/pages/Download.jsx` line 49 `const sha256 = manifest?.sha256 || '';` ignored
  `installer_sha256` although the card labels the installer.
- Fix: `const sha256 = (installerUrl ? manifest?.installer_sha256 : '') || manifest?.sha256 || '';`
  and the shortened hash now has `title` with the full hash for hover.
- Retest (live after deploy): row reads `SHA-256 313ea10e5fdb7bfc...`,
  title `313ea10e5fdb7bfc4442e20ed4d5c69afca5555d53217a276fc504d78e592d3b`.
  Screenshot `raw/website/after-download-desktop.png`.

### W2 - Em dashes in two page titles
- Severity: cosmetic (copy rule: no em dashes).
- Steps: view page title of `/f/<id>` and `/profile/<name>`.
- Actual: `Landing Report — OPS ROOM` and `<name> — Flight Profile · OPS ROOM`.
- Cause: `src/pages/LandingCard.jsx:25`, `src/pages/PilotProfile.jsx:42`.
- Fix: `Landing Report | OPS ROOM`; `<name> · Flight Profile | OPS ROOM` (same "|" separator as
  all other page titles). No other em/en dash remains in `src/**` (grep = 0).
- Retest: live titles `Landing Report | OPS ROOM` and `qa-no-such-pilot · Flight Profile | OPS ROOM`.

### W3 - Footer headings skipped heading levels on every page (a11y, moderate)
- Severity: moderate (axe `heading-order`, all 19 routes).
- Steps: run axe on `/`; `.footer-col > h4` follows section `h2` (or `h1`).
- Cause: `src/components/Footer.jsx` used `<h4>` for Product / Resources / Community.
- Fix: changed to `<h2>`; CSS selector in `src/index.css:304` `.footer-col h4` -> `.footer-col h2`
  (same size, weight and colour, so no visual change).
- Retest: live footer has 3 `h2`, 0 `h4`; axe `/` and `/discord/` = 0 violations.

### W4 - Support page channel headings skipped from h1 to h3 (a11y, moderate)
- Severity: moderate (axe `heading-order` on `/support/` and `/contact`).
- Cause: `src/pages/Contact.jsx` used `<h3>` for Email support / Documentation / Community before
  the "Send us a message" `<h2>`. CSS `src/pages/support.css:9`.
- Fix: changed to `<h2>`, CSS `.sup-channel h2`. Same look (1rem, margin 0.45rem).
- Retest: axe `/support/` = 0 violations; headings render unchanged (`after-support-desktop`).

### W5 - Inline links in text blocks were colour-only (a11y, serious)
- Severity: serious (axe `link-in-text-block`: WCAG 1.4.1 use of colour).
- Steps: axe `/download/` (`.callout` "Setup Guide" link) and `/discord/` (`.faint` Support and
  mailto links).
- Fix: `src/index.css` added `.callout a, .faint a { text-decoration: underline; text-decoration-color: rgba(0,188,212,0.4); text-underline-offset: 3px; }`
  (same style the prose links already use).
- Retest: axe `/download/` and `/discord/` = 0 violations; computed `textDecorationLine: underline`.

### W6 - `<aside class="dl-aside">` nested inside a section (a11y, moderate, best-practice)
- Severity: moderate (axe `landmark-complementary-is-top-level` on `/download/`).
- Fix: `src/pages/Download.jsx` changed the element to `<div className="dl-aside">` (CSS is class-based).
- Retest: `document.querySelector('.dl-aside').tagName` = `DIV`; axe `/download/` = 0 violations.

### W7 - Changelog note headings started at h3 after the page h1 (a11y, moderate)
- Severity: moderate (axe `heading-order` on `/changelog/`, the only route still failing after W3-W6).
- Cause: `src/pages/Changelog.jsx` mapped markdown h2 to `h3` (`NOTES_MD = { h1: 'h2', h2: 'h3', ... }`)
  while the release version in `.cl-meta` is plain text, not a heading.
- Fix: `NOTES_MD = { h1: 'h2', h2: 'h2', h3: 'h3', h4: 'h4' }` (`.cl-body` styles h2 and h3 at the
  same 1rem size).
- Retest: live `/changelog/` now `h2` "Hotfix", "Bug reports go straight to OPS ROOM" etc.;
  axe = 0 violations, console clean. Before/after screenshots `raw/website/before-changelog-desktop.png`
  and `raw/website/after-changelog-desktop.png`.

## Pages tested (desktop + mobile)

| Route | Result | Notes |
|---|---|---|
| `/` | passed | h1, title, footer `Build v0.25.1`, VATSIM live counts render; More menu opens/closes (Escape, outside click, route change closes); More links navigate; skip link focuses with visible outline |
| `/features/` | passed | module tabs scroll inside the tab strip on mobile (no page overflow) |
| `/flight/` | passed | all 10 phase images 200 (first crawl flagged 8 as "not loaded": they are lazy below the fold; after scroll all load, 0 broken) |
| `/airline-packs/` | passed | 4 clips HTTP 206, play/pause label changes, switching clips pauses the first, no console errors |
| `/screenshots/` | passed | 15 images load; lightbox opens with image, "Close", "1 / 13", PNG link; Escape closes |
| `/demo/` | passed | 5 panels load inside the iframe; step buttons, Back, Next stop all switch panels |
| `/getting-started/` | passed | 6 steps; step click changes title and rail state; progress label updates |
| `/documentation/` | passed | anchors, 4-section TOC, 22 headings |
| `/download/` | passed after W1, W5, W6 | version v0.25.1, installer + ZIP 200, hashes match manifest |
| `/changelog/` | passed | v0.25.1 notes render |
| `/support/`, `/contact` | passed after W4 | native validation blocks empty submit and bad email; no POST sent for invalid data (see notes) |
| `/discord/` | passed after W5 | links underlined |
| `/faq/` | passed | 18 details items; open/close works |
| `/privacy/` | passed | |
| `/appeal/` | passed | empty submit shows both inline errors; 5-char statement shows the 10-char error; no POST sent |
| `/leaderboard/` | passed | tabs All time 50 rows / 30 days 17 / 7 days 11; sort toggles; profile link `/profile/ventra_fs` |
| `/efb-apps/` | passed | |
| `/press/` | passed | |
| `/pro` | passed (intended off) | renders "This page does not exist." title "Page not found: OPS ROOM"; `/api/pro-page.json` = `{"enabled": false}`; no Buy button or link to `/pro` anywhere in `src` |
| `/pro/thanks` | passed (intended off) | NotFound view |
| `/nonexistent-qa-page` | passed | NotFound view (HTTP 200 soft-404, see notes) |
| `/f/qa-test-id` | passed after W2 | "Landing report" empty state, no console error |
| `/transcripts/qa-test-id` | passed | "Transcript unavailable"; see notes |
| `/transcripts/<24 hex>` | passed | "This transcript has expired." + retention copy |
| `/profile/qa-no-such-pilot` | passed after W2 | empty state renders |

## Notes / not bugs (reported, not changed)

- Soft 404: unknown routes and `/pro` return HTTP 200 (nginx SPA fallback) with a NotFound view and
  `noindex` for `/pro`. No change without owner decision (nginx.conf is not this lane's file).
- Trailing slash: `/features`, `/download` etc. 301 to `/features/`, `/download/`. Sitemap entries
  have no trailing slash, so every crawl hits one 301 (harmless).
- `/transcripts/qa-test-id` (bad id format) logs one browser console line "Failed to load resource:
  422" from `/api/v1/transcripts/view/qa-test-id`; the page shows "Transcript unavailable" cleanly.
  Valid-format ids return 404 and the "expired" page. The 422 is admin-api validation (api lane).
- `/version.json` and `/api/version` return the SPA HTML (no such endpoint; the site and app use
  `/api/update.json`, which returns 0.25.1).
- `/support` and `/api/v1/support`: invalid JSON body returns HTTP 200 `{"ok":false,"error":...}`
  (frontend checks `ok !== true`); wrong types (`name: 123`) return the email error first. Live
  ticket submission was not sent (kept the owner's support queue clean); validation path covered.
- Real email link: Cloudflare rewrote `mailto:` in the served HTML for non-JS clients; the live DOM
  after JS is `mailto:support@opsroom.live`.
- Copy audit: no banned marketing words ("seamless", "effortless", "elevate", "unlock the power",
  "next level", etc.) found in `src/**`; "More with Pro" one-liner on `/airline-packs` is original
  owner copy and not gated on the Pro flag (kept, matches previous rounds).

## Deploy

- Local: `npm run build` in `opsroom-website` passed (18 routes prerendered).
- OCI: 7 source files copied to `/opt/opsroom-website/src/...`, website container rebuilt with
  `/home/opc/opsqa_deploy_web.sh` (`docker compose up -d --no-deps --build opsroom-website`),
  `WEBSITE_HEALTH=healthy`. No other container touched. Admin site still 200 after rebuild.

## Changed files (in working tree, not committed)

- opsroom-website/src/pages/Download.jsx
- opsroom-website/src/pages/LandingCard.jsx
- opsroom-website/src/pages/PilotProfile.jsx
- opsroom-website/src/pages/Contact.jsx
- opsroom-website/src/pages/Changelog.jsx
- opsroom-website/src/pages/support.css
- opsroom-website/src/components/Footer.jsx
- opsroom-website/src/index.css
- opsroom-website/docs/evidence/overnight_2026-12-28/lanes/website.md + raw/website/*

## Not tested / blocked

- Real support ticket and appeal POST (would create rows in the owner's live support/appeal DBs).
- External destinations (Discord invite, GitHub) were checked only as links, not opened.
- No view at 125%/150% browser zoom (layout tested by viewport widths 360-1920 CSS px instead).
