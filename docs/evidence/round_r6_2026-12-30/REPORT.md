# Website round r6 report (2026-12-30)

## Commits
- `01754fe` Website: warm redesign, first officer audio and live Pro coming soon page
- `10fb319` Nginx: make Pro page public in comments and allow Cloudflare inline script on public vhost

## Live verify (https://opsroom.live, after-live/after-verify.json)
- `/` and `/pro` at 1440, 1024 and 390: HTTP 200, 0 console errors, 0 horizontal overflow, 0 broken images (home 4/4, pro 6/6).
- Exact hero h1, description, four bullets and the nine-row "What OPS ROOM does." list are present on `/`.
- 8 real audio clip buttons (iris, miles, sana, rex: intro and radio call) played and paused; all 8 mp3 files returned 200.
- 28 internal links checked, 0 errors. Footer credit is "made with <3 by exzonom".
- `/pro` renders the Pro page with "Coming soon", not NotFound. `/api/stripe/status` reports enabled false, sales_open false; `/api/pro-page.json` remains disabled but the page no longer depends on it.
- `/api/update.json` still reports 0.25.1. VATSIM FIDS component was not changed.

## Screenshots
- Before: `before/home-1440.png`, `home-1024.png`, `home-390.png`, `pro-1440.png`, `pro-1024.png`, `pro-390.png`
- After (live): `after-live/home-1440.png`, `home-1024.png`, `home-390.png`, `pro-1440.png`, `pro-1024.png`, `pro-390.png`

## Design and copy
- Warm amber and cream on near black, scoped to Home and Pro with `.site-warm`; other pages and VATSIM FIDS keep existing tokens.
- Home order: hero, first officer and chemistry with real clips, nine core modules, free core proof, Pro with Free vs Pro table and price, download.
- Pro leads with voices, airline packs, career and logbook. Price EUR 24.99 including VAT, paid once, up to 6 PCs small under the price. No headline price. No em or en dashes in changed files.
- Notify uses a real `mailto:support@opsroom.live` link. No buy button while sales are closed.

## Deploy
- Pushed main to github-opsroom; on OCI stashed pre-existing server drift as `stash@{0} pre-r6-deploy-backup-2026-12-30` (not dropped), pulled ff-only to main, rebuilt only the `opsroom-website` container.
- CSP note: public vhost `script-src` now allows `'unsafe-inline'` so Cloudflare's injected inline challenge script runs without a console error. Admin vhost CSP is unchanged. No Cloudflare setting was changed.
