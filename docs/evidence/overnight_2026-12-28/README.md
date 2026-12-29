# Overnight live test campaign, part 1 (non-app surfaces): final report

Date: 2026-12-28 23:20 UTC to 2026-12-29 02:15 UTC.
Scope: website, admin panel, licence API and DRM, sync/packs/FO/update/voice/Pro/live,
Stripe, Discord bot, performance and reliability. No opsroom-app edit.

Live targets: opsroom.live (build 0.25.1, `/api/pro-page.json` = `{"enabled": false}`,
`/pro` renders the NotFound view), admin.opsroom.live, `/api/licence/*`, `/api/stripe/*`,
`/api/sync/*`, `/api/packs/*`, `/api/fo/*`, `/api/update.json`, ops-control-bot.

## Scoreboard

| Lane | Tested live | Passed | Failed then fixed | Blocked or open |
|---|---|---|---|---|
| Website | 25 routes x 6 widths, 43 links, 52 assets, installer + ZIP hash, controls, axe on 20 routes | all pass | 7 fixed | soft-404 200; support/appeal real POST not sent; zoom 125/150% not checked |
| Admin panel | 20 pages at 1440 and 390, 28 routes without cookie = 401, tampered/expired JWT, Licensing with live keys, mint/extend/revoke on 2 QA keys | all pass | 10 UI fixes, 3 API fixes | OAuth login with real GitHub not run; destructive buttons not pressed |
| Licence API and DRM | Activate, verify, deactivate, 6 seats + 7th, replay, revoked/expired/unknown, forged tokens, 12-way seat race, 41 hostile inputs, rate limits, logs | all pass | 0 DRM bugs | residual: verify oracle for well-formed active key, no deactivate proof, burst alert flag-only (app side) |
| App APIs | update manifest, packs, sync, voice, Pro votes, live pages, FO relay, proxies, CORS, big bodies, races | pass | 1 nginx fix, 1 FO timeout/model fix | FO upstream still ~6/8 (see open) |
| Stripe and bot | 36 route probes, 17 signed webhooks, refund replay, duplicate, failed pay, 63 bot commands | pass | 2 Stripe fixes, 2 bot fixes | live card charge, real email, Discord commands as a user, bot ticket permission not verifiable live |
| Performance | latency p50/p95/p99, origin vs edge, rate limits, 10-min soak 600 req | 0 errors, no drift | n/a | no restarts needed; all containers healthy |

## Bugs fixed and verified live tonight

1. High, Stripe: a refunded order got a new active key when `checkout.session.completed` replayed. Fixed in `app_stripe.py`; live replay stays `refunded`, no new licence.
2. High, bot: `/pro redeem` rejected all new 7-group keys. Fixed regex + hint in `pro.py`; 35 tests; bot rebuilt.
3. High, bot: new ticket thread permissions crashed (`Thread.set_permissions` missing in discord.py 2.7.1). Fixed in `ticket_system.py` with channel permission overwrite fallback; unit test added; live Discord acceptance not checked (no ticket opened).
4. Medium, Stripe: malformed checkout body created real live Stripe sessions. Now 400.
5. Medium, API: unknown `/api/*` on opsroom.live returned SPA HTML 200. Now JSON 404.
6. Medium, admin API: `/api/licenses` and `/api/stripe/orders` returned full keys; Generate key never appeared in list; revoke/extend put keys in URLs and logs. Masked + `ref` + `/reveal`; body routes; store keys listed. Live: 0 full keys in list, reveal 200, unknown 404, bad months 400.
7. Medium, admin API: bad JSON and bad int on 7 Discord admin routes returned 500; empty automod body wrote a rule. Now 400. New tests.
8. Medium, FO relay: 2.8 s timeout cut working answers; model and timeout now read from mounted `.env`, ceiling 15 s. OCI `.env` set timeout 8 s and model `phonellm-mini-alpha-2`.
9. Low, community: `period=bogus` echoed. Now `alltime`.
10. Low, support form: `name: 123` accepted. Non-string rejected.
11. Website: installer showed ZIP hash (High for trust), colour-only links, heading order, em dashes, aside misuse. All fixed, axe clean on 20 routes.
12. Admin UI: stuck error banner, invalid months message, Extend on revoked, masked Orders keys, 401 redirect to login, Pricing currency/status, duplicate Upload label, Discord stat, em dashes, search box. Fixed and screenshot-checked live.

## Fixed, deployed, retested (lead pass, 01:36-02:00 UTC)

- Commits: opsroom-website `7679144`, `049fefd`; ops-control-bot `6cb2d6c`. Pushed to GitHub, pulled on OCI, containers rebuilt (admin-api, opsroom-website, bot). No dist copy or nginx.conf copy into a container.
- Live retest results: see `lanes/final_retest.txt` and screenshots in `lanes/raw/final_review/`.
- Admin Licensing: 70 -> 59 rows after cleanup, all masked, Show reveals `OR-YR8G-S0…`, Hide restores, search finds 1 row, no console errors, no overflow at 1440 or 390.
- Admin Orders: 1 owner order, masked `OR-****-****-****-PN4A`, Copy present, no full key in JSON, no console errors.
- Website: home, download, pro, support, changelog load with 0 console errors, no overflow, 0 em dashes, 0.25.1 shown, /pro NotFound.
- Bot: rebuilt, 39 cogs loaded, 0 failed, slash commands synced.

## Cleanup done today

- 12 QA licences and their 3 activation rows deleted (only rows with note `QA %`). Backup: `/home/opc/opsroom-licences/backups/qa_licences_removed_20261229T014907Z.json` (600).
- Tester keys: 4 have 0 seats; OR-XWX5-R187-ZNKB-21NR keeps 1 seat for the app chat (left alone by owner order).
- Licence DB: 59 licences, 5 activations, 0 alerts. `/api/licence/ping` OK.
- Stripe: QA order and 2 QA licences deleted; only the owner's order row remains. 7 unpaid abandoned Stripe Checkout Sessions from the probes expire in 24 h.

## Still open or blocked

| Item | Severity | Status | Owner action |
|---|---|---|---|
| FO chat upstream: 6 of 8 live valid-token chats after fix (was 2 of 11). Failures are 8 s deadline or 502 when FreeLLMAPI's free provider is rate-limited or returns empty completion. | High | Partly fixed | In FreeLLMAPI dashboard add a second provider key or disable the hanging `nvidia / z-ai/glm-5.3-flash` route; then retest. |
| Cloudflare replaces some origin 504 JSON bodies with its HTML 504 page. | Low | Open | Edge behaviour; app falls back on non-200. |
| `public/update.json` serves stale 0.25.0 at `/update.json` (unused; `/api/update.json` is 0.25.1). | Low | Open | Remove or redirect in a later round. |
| Home loads maplibre (270 KB gz) at first paint. | Low | Open | Lazy-load on visibility in a later round. |
| `/api/fo/health` probes upstream on every call. | Low | Open | Cache 15-30 s in a later round. |
| No HSTS header on either host; CSP not set. | Low | Open | Decide policy before adding headers. |
| `/transcripts/<bad-id>` logs one browser 422. | Cosmetic | Open | Validate id in Transcript.jsx. |
| Unknown routes and `/pro` return HTTP 200 soft-404; sitemap URLs 301 to trailing slash. | Low (SEO) | Open | nginx/prerender change in a later round. |
| `licences.sqlite3` is 817 MB, 99.9% `voice_cache`; two 817 MB backups exist. Disk 138 GB free. | Low | Open | Separate DB or prune voice cache and old backups. |
| Bot ticket-thread permission fix is unit-tested only. | High (verify) | Deployed | Open one support ticket in Discord and confirm the creator can post and attach. |
| Tester key OR-XWX5 keeps 1 seat. | n/a | By design | App chat is using it; release after Pro tests. |

## Files and evidence

- `CHANGES.md`: every change with time, file, defect, before/after, test.
- `BRIEF.md`: shared lane brief.
- `lanes/website.md`, `lanes/admin.md`, `lanes/licence.md`, `lanes/apis.md`, `lanes/stripe-bot.md`, `lanes/perf.md`: per-lane matrices and raw logs under `lanes/raw/`.
- `lanes/final_retest.txt`, `lanes/final_review/`: lead live retests after the 01:36-02:00 UTC deploys.

## Round 2 closed items (deploy add222b, 2026-12-29 ~03:25 UTC)

Closed and verified live: HSTS on both hosts; real 404 for
unknown public routes; /update.json now 302 to /api/update.json (stale 0.25.0 file
removed, site stays 0.25.1); /api/fo/health 20 s cache; /transcripts/<bad-id> no fetch
and 404 JSON; maplibre no longer in first paint (loads on scroll, no shift); FO chat
10/10 live with pinned model phonellm-mini-alpha-2 (0.44-1.02 s). The earlier note
"FO 6 of 8" is superseded by a container remount bug: the model pin in host .env never
reached the running container because a single-file bind mount kept the old inode.

Still open after round 2:
- Real Discord ticket permission check (High, needs a real ticket) and real card payment
  test (owner).
- LICENCE_GRANT_MODE stays optional until chat A ships grant support; FO two-way chat
  has its own token check and does not read X-Opsroom-Grant yet.
- verify storm from a single source IP hits the per-IP lockout before the 40-per-5-min
  per-key rule; raise it by counting limiter-rejected attempts later (server stays safe).
- HSTS is absent on /api/licence/* JSON responses (those locations set their own
  headers); present on HTML documents.
- Other round 1 open items not in this round (soft-404 done; stale update.json done; see
  list above for the rest): /api/fo/health done, maplibre done, transcripts done.

## Round 3 (deploy 2c61970, 2026-12-29 ~03:05 UTC)

- IP logging audit: `ip_logging.md`. nginx privacy log format (no IP, no query string), uvicorn access log off, raw IPs removed from 6 app log lines and from new support/feedback/bug report rows (`source_ip` is now `h:<16 hex>` salted hash). 21 existing raw-IP rows masked with backups. Live proof (prove.py): this PC's IP 0 hits in opsroom-website, opsroom-admin-api, opsroom-freellmapi, opsroom-stt-relay, ops-control-bot logs; 0 licence keys, 0 JWTs, 0 ORL1/ORP1/ORC1 tokens, 0 64-hex strings; licence DB has no IP column. What remains: Cloudflare at the edge keeps visitor IPs under its own policy; FreeLLMAPI and STT relay containers write some IPv4s in their own logs; old container logs kept old lines until the recreate; Umami keeps its own analytics policy.
- Verify storm: limiter-rejected attempts now count per key; live one-IP test tripped `abuse:verify_storm` at 44 attempts (19 x 409 + 25 x 429) and the key was revoked; next verify 403 revoked. Garbage keys are not counted.
- FO relay now reads `X-Opsroom-Grant`; cert mode comes from env or mounted .env for both FO and Pro routes (`LICENCE_GRANT_MODE` still optional; owner has not switched it).
- Release gate: `release_gate.md` + `tools/release_gate.py` (optional pre-flight and `--expect-required` post-switch), app checklist S1-S7 with exact tests, red-team list, Ghidra procedure on a copy only.
- Open: real Discord ticket, real card payment, app-side grant/attest/native core build (chat A), Ghidra run when chat A produces the final installer, grant mode switch to required after owner says app is ready.
