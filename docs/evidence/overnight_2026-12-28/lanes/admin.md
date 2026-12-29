# Lane ADMIN-UI - admin.opsroom.live live test and fixes

Date: 2026-12-28 23:30 UTC to 2026-12-29 00:25 UTC.
Tester: laned subagent. Build tested: live admin bundle `index-DCKDrc9M.js` /
`index-Bn87f_uB.css` (served by `opsroom-website` container, copied from
`admin/dist` built locally from repo HEAD `9afb9bc` plus this lane's edits).
Session: JWT for allowed GitHub user `exzonom` (cookie `opsroom_admin_session`,
valid 12 h). No secret values are written in this file.

Raw artifacts: `docs/evidence/overnight_2026-12-28/lanes/raw/admin/`
(`crawl.json` with all console and network data, 64 screenshots).

## 1. Unauthenticated access and session checks

| Check | Result |
|---|---|
| 28 admin API GET/POST routes without cookie (licenses, billing/summary, server/status, server/usage, stripe/orders, releases, audit, pricing, health, health/system, health/diagnostics, analytics/counts, analytics/web/*, discord/*, v1/bug-reports, v1/support, v1/feedback, v1/roadmap, v1/notams/sync/status, releases/publish, licenses/generate) | all 401 except public routes below |
| `GET /api/stripe/status` without cookie | 200, public by design: `{"ok":true,"enabled":true,"mode":"live","price":"24.99 EUR"}` (no secret) |
| `POST /api/billing/costs` without cookie | 405 (route is PUT); PUT requires session |
| `/api/auth/session` with malformed JWT, modified signature, tampered payload (`sub=attacker`) | `{"authenticated":false}` and `/api/licenses` 401 in all 3 cases |
| Browser with bad cookie on `/licensing` and `/` | redirected to `/login`, login page renders GitHub and Discord buttons |
| Session expiry while a page is open | FAIL before fix (B7); PASS after fix: API 401 sends the browser to `/login` |
| Mobile drawer | opens on button, `aria-expanded=true`, Escape closes it |
| Logout | not pressed to keep the test session; route inspected and existing |

## 2. Page sweep (20 routes x 2 widths: 1440x900 and 390x844)

Routes: `/` (Dashboard), `/upload`, `/releases`, `/health`, `/server`, `/support`,
`/audit`, `/pricing`, `/licensing`, `/orders`, `/billing`, `/discord`,
`/discord-users`, `/beta-testers`, `/discord-audit`, `/bug-reports`,
`/support-requests`, `/analytics`, `/roadmap`, `/feedback`.

Final sweep: **PASS 40 of 40**. For every route and width: correct path, no
horizontal page overflow, no console error, no page error, no em dash or en
dash in page text, a real page rendered (not stuck on "Verifying session").
Network: only one aborted request in the first pass on mobile `/upload`
(`/api/v1/notams/sync/status` `net::ERR_ABORTED` during navigation), not seen
again in the final sweep. 401 console entry in the 401 redirection test is the
expected status line.

Business numbers seen live: 60-62 licences (5 tester keys active, pro, 6 seats,
0 activations), 1 expired, 1-2 live Stripe orders, 1 billing month row,
17 bug reports, 3 support requests, Discord bot online with 129 users.

No destructive buttons were pressed: no restart, no publish/rollback/archive,
no pricing save/delete, no Server key save, no announcement, no grants, no
resend email, no unmasked reveal of any real customer key beyond reading the
list response (see open findings).

## 3. Licensing page live tests (dedicated keys only)

Keys used (both revoked at the end, 0 activations):

| Key (masked) | Id | Note | Action | Final |
|---|---|---|---|---|
| OR-****-****-****-A98V | lic_8a9d7e334d70d5c8 | QA UI TEST KEY - REVOKE AFTER | Show/Hide, invalid Extend, Extend +1 month (2026-12-31 -> 2027-01-30), Revoke | revoked |
| OR-****-****-****-GY70 | lic_39ebe067d97b17cb | QA UI TEST KEY 2 - REVOKE AFTER | invalid Extend with new message, Extend +1 month (2026-12-31 -> 2027-01-30, error banner cleared), Revoke | revoked |
| store key OPS-****-****-****-5D83 and OPS-****-****-****-906A | store `licenses.json` | QA UI TEST KEY / QA UI GEN 2 | Generate button; not listed (B1) | removed from store JSON by the lane (backup `licenses.json.qa_bak`) |

| Action | Result |
|---|---|
| Show / Hide on an OR- key | PASS: masked `OR-****-****-****-A98V`, Show reveals 7-group key (41 chars), Hide masks again |
| Tabs All/Active/Expired/Revoked | PASS: counts 60/7/1/52 at first pass, rows match count |
| Search box (new) | PASS: `A98V` -> 1 row, `tester licence` -> 5 tester rows, nonsense -> 0 rows with "No licences match this filter." |
| Generate 1 key via UI (POST `/api/licenses/generate`, 200) | PASS after fix: one-time notice shows the new key and Copy; store key is not added to the list (B1, API bug) |
| Extend with `abc` | before: sent `{"months":null}`, showed generic "Failed to extend". After fix: "Months must be a whole number between 1 and 120." and no request sent |
| Extend +1 month | PASS: expiry moves 2026-12-31 -> 2027-01-30, banner cleared on success (after fix) |
| Revoke (confirm dialog text includes masked last 4) | PASS: status becomes revoked, Revoke button gone, overview Active 8->7 Revoked 53->54 |
| Revoke/Extend on other keys | not pressed; dialog handler dismissed any confirm whose message did not contain the dedicated key last 4 |
| Extend button on revoked rows | before: shown and did nothing visible (B4). After fix: hidden on revoked rows, kept on active and expired rows |
| 5 tester keys after lane | untouched: all 5 active, plan pro, 6 seats, 0 activations |
| Plain keys in the list JSON | FAIL (open, see B2): `/api/licenses` returns full `key` for every row |
| `key_masked` field present | PASS: `OR-****-****-****-<last4>` |
| `flagged`/`alerts` fields | PASS: `flagged:false`, `alerts:0` for all rows, nothing flagged |

Screenshots: `desk_licensing.png`, `mob_licensing.png` (before),
`lic_retest_generated.png`, `retest_licensing.png`, `retest_mob_licensing.png`,
`lic_key_row_before.png`, `lic_key_after_extend.png`, `lic_key_after_revoke.png`
(after).

## 4. Bugs found and fixed in this lane (deployed and retested live)

| # | Sev | Area | Cause (file:line) | Fix | Retest |
|---|---|---|---|---|---|
| B3 | wrong result | Licensing | `admin/src/pages/Licensing.jsx` old `handleExtend`/`handleRevoke`/`handleGenerate`: generic error text, no input check, error banner never cleared on success | Validate whole number 1-120 before request; show server `detail`; clear error on success; one-time generated-key notice with Copy | PASS: `lic_retest` run, no console errors |
| B4 | cosmetic/wrong | Licensing | old `Licensing.jsx` showed Extend for revoked keys | Hide Extend when `status === 'revoked'` | PASS: revoked row has only Show |
| B5 | cosmetic | Licensing | stale subtitle "Licence keys issued from the store database. App licences (OR-...) are managed in the licence service." and mixed "license"/"licence" spelling | New subtitle; UK spelling in all strings and dialogs; search field added | PASS (screenshot) |
| B6 | security-UI | Orders | `admin/src/pages/Orders.jsx` printed the full paid licence key in the table | Mask by default, Show/Hide per row, Copy still copies the full key | PASS: page shows `OR-****-****-****-PN4A`, no plain key in page text, Show reveals, Hide masks |
| B7 | wrong result | Session expiry | no global 401 handling; panels stayed with errors after session expiry | `admin/src/main.jsx`: wrap `window.fetch`, on 401 for `/api/*` (except `/api/auth/*`) go to `/login` | PASS: session false + 401 -> `/login`; bad cookie reload -> `/login` |
| B8 | cosmetic | Pricing | header said "Price (USD)" while the tier price is "24.99 EUR"; Checkout panel said "Payments off" while Stripe live is enabled | Header and form label "Price"; Checkout section reads `/api/stripe/status` and shows "Stripe live / Stripe checkout is live in live mode. Price: 24.99 EUR." | PASS: no "USD" text, EUR shown, checkout text live |
| B9 | cosmetic | Upload | "Release notes (Markdown)" label printed twice (`Upload.jsx` label + `ReleaseNotesEditor.jsx` label) | Removed the outer label in `Upload.jsx` | PASS: 1 label |
| B10 | cosmetic | Discord | "2 SimBrief linked" was the sub line of the Announcements stat | Separate stat "SimBrief linked" (value 2) next to Announcements | PASS: stats show both, no wrong sub |
| B11 | copy rule | 7 pages | em dash placeholders in `AuditLog.jsx`, `BugReports.jsx`, `Feedback.jsx`, `SupportRequests.jsx`; en dash ranges in `BugReports.jsx`, `SupportRequests.jsx`, `DiscordAudit.jsx`; em dashes in `Dashboard.jsx:213`, `Health.jsx:49` | Replaced with `-` or a full stop/comma | PASS: 0 em/en dashes in all 20 pages, 40 runs |
| B12 | cosmetic | Licensing | `.notice` class did not exist in `App.css`; first draft used undefined `--accent` | Added `.notice` style using `--acc` | PASS (screenshot) |

## 5. Open findings (owned by admin-api, not fixed in this lane)

| # | Sev | Finding | Evidence | Owner |
|---|---|---|---|---|
| B1 | wrong result | Generate creates and writes the key to `/opt/opsroom-releases/licenses.json` (200 ok) but the key never appears in the list. Cause: `admin-api/licenses.py:180-181` sets `known = {l.get("key") for l in store}` and returns `app_rows + [l for l in store if l.get("key") not in known]`, so every store row is always filtered out. Live: 60 rows before and after generate, 0 rows with `source != app_licence_service`; `grep EF2F7ABA /opt/opsroom-releases/licenses.json` finds the key. | `raw/admin/lic_ui.json`, API log in retest | admin-api (licences.py) |
| B2 | security | `/api/licenses` returns the full plaintext `key` for all 60+ licences to the browser. Masking is visual only. The list should return `key_masked` only, with a separate reveal action per key (audit-logged) if needed. | `raw/admin/lic2.json` (60/60 rows have `key`), `admin-api/licenses.py:70` | admin-api (licences.py) |
| B13 | security | `/api/stripe/orders` also returns the full `licence_key` for paid orders; the Orders table masked it on screen but the JSON still carries it. | `admin-api/app_stripe.py` orders endpoint | admin-api (app_stripe.py, Stripe lane) |

Temporary store keys from the Generate tests were removed from
`/opt/opsroom-releases/licenses.json` (backup `.qa_bak`). The two revoked OR-
test keys stay in the licence DB (revoked, 0 activations) like the earlier QA
keys.

## 6. Files changed (local, not committed)

- `opsroom-website/admin/src/pages/Licensing.jsx`
- `opsroom-website/admin/src/pages/Orders.jsx`
- `opsroom-website/admin/src/pages/Pricing.jsx`
- `opsroom-website/admin/src/pages/Upload.jsx`
- `opsroom-website/admin/src/pages/DiscordAdmin.jsx`
- `opsroom-website/admin/src/pages/AuditLog.jsx`
- `opsroom-website/admin/src/pages/BugReports.jsx`
- `opsroom-website/admin/src/pages/Feedback.jsx`
- `opsroom-website/admin/src/pages/SupportRequests.jsx`
- `opsroom-website/admin/src/pages/DiscordAudit.jsx`
- `opsroom-website/admin/src/pages/Dashboard.jsx`
- `opsroom-website/admin/src/pages/Health.jsx`
- `opsroom-website/admin/src/main.jsx`
- `opsroom-website/admin/src/App.css`
- `opsroom-website/docs/evidence/overnight_2026-12-28/lanes/admin.md` (this file)
- `opsroom-website/docs/evidence/overnight_2026-12-28/lanes/raw/admin/*` (screenshots, crawl.json)

Deployed: `admin/dist` built locally (`npm run build` in `admin/`), copied to
the running `opsroom-website` container at `/usr/share/nginx/html/admin/`,
old hashed assets removed, OCI repo `/opt/opsroom-website/admin/src` and
`admin/dist` updated. No admin-api or other container rebuild was done by
this lane. `Billing.jsx` (uncommitted change from another round) was not
touched.

## 7. Not covered in this lane

- Logout click (kept session), real restart/publish/rollback/delete/save
  buttons (destructive; not pressed), real OAuth GitHub/Discord login
  (no browser account), live Forms with real payments.
- 125% and 150% browser zoom (layout tested at 1440 and 390 CSS px only).
- Mobile table columns scroll inside `.table-wrap` (826 px table in 360 px
  wrap, `overflow-x: auto`); no page overflow.
