# Lane: Stripe + Discord bot (live tests, 2026-12-28/29 UTC)

Raw logs: `lanes/raw/stripe-bot/`. Owner order `cs_test_a0mSoOLRVkhum1…` was not touched.
No card was charged. No Discord message was posted. No bot setting, allowlist or ticket row was changed.

## Tested (live)

### Stripe public routes (https://admin.opsroom.live/api/stripe/*)
Mode: `GET /api/stripe/status` -> `{"ok":true,"enabled":true,"mode":"live","price":"24.99 EUR"}`.
`/api/pro-page.json` -> `{"enabled": false}` (Pro page stays off, as required).

| Test | Result |
|---|---|
| checkout bad email / 190-char email | 400 `bad_email` |
| checkout bad claim token (short, `../../etc/passwd12345`) | 400 `bad_claim_token` |
| checkout empty / invalid JSON / JSON array / form body | before fix 200 and a real Stripe session (bug S2); after fix 400 `bad_request` |
| checkout price tamper fields (`amount_cents`, `price`, `tier`, `quantity`) | ignored; session form still 2499 EUR server-side (verified in code and test) |
| checkout 50 KB body / 100 KB body | 50 KB accepted (under 64k nginx cap); 100 KB -> nginx 413 |
| checkout `X-Forwarded-Proto: http` | 403 `https_required` (tested in unit test; live hit the rate limit first) |
| checkout rate limit | 11th call in a minute -> 429 `rate_limited` with `Retry-After: 60` |
| CORS preflight from `https://evil.example` | 400 `Disallowed CORS origin` |
| order: missing / bad chars (`../../x`) / unknown id | 400 / 400 / 404 `not_found`; no existence leak beyond 404 |
| claim: missing / bad / unknown token | 400 / 400 / 200 `{"status":"pending"}` (unknown token does not leak existence) |
| claim/ack: bad, unknown, empty body | 400 / 404 / 400 |
| webhook no signature, bad signature, bad JSON | 400 `bad_signature` / `bad_signature` / `bad_signature` |
| webhook stale timestamp (-1 h), future (+1 h) with real HMAC | 400 `bad_signature` |
| webhook unknown event type, `payment_intent.payment_failed` | 200 `ignored` (no side effect) |
| webhook `checkout.session.completed` with `payment_status=unpaid` | 200 `pending:true`, no key |
| webhook event missing object id / non-dict data / invalid JSON with valid signature | 400 `bad_request` |
| webhook paid event (fake QA session `cs_live_qa_overnight_0001`, no email, HMAC valid) | 200; one Pro key minted (6 seats, 15 flags, 10-year expiry), order fulfilled; duplicate delivery returned 200 and did **not** mint a second key |
| `GET /order` and `GET /claim` for that paid QA order | returned the key once paid; after refund both return no key (`paid:false`, `status:refunded` / `pending`) |
| `charge.refunded` for the QA order | 200; order `refunded`, licence `revoked`; duplicate refund and unrelated payment_intent are no-ops |
| **replay of `checkout.session.completed` after the refund** | **before fix: new ACTIVE key `OR-7SEX-…` and order back to `fulfilled` (bug S1)**; after fix: order stays `refunded`, no new licence, both keys stay revoked |
| `charge.dispute.created` / `charge.dispute.closed(won)` for an unknown payment_intent | 200, no side effect |
| admin `GET /orders` (cookie): limit 2 / abc / 0 / 100000 | 200 (15 fields, includes email and key; admin only) / 422 / 200 (clamped) / 200 (clamped) |
| admin `POST /orders/{id}/resend-email`: unknown, refunded QA order, blank id | 404 / 409 `not_fulfilled` / 400 |
| `/orders`, `/resend-email`, `/discord/*`, `/api/pro/gift/*` without auth or with bad cookie/bearer | 401 on all; admin session cookie is **not** accepted as bot token (401) |
| `POST /api/pro/gift/dry-run` / `apply` without bot token | 401 `unauthorized` |

Notes: `POST /discord/redeem` verifies live payment with Stripe (`livemode`, paid, amount, currency, charge not
refunded/disputed) before binding; code-read only because it needs the bot token and a real paid order.
Real mail delivery was not sent (no inbox; QA events had no email) — delivery path is covered by unit tests.

### Admin Discord routes (`/api/discord/*`, with admin cookie)
All 14 GET routes return 401 without a cookie and 200 with one (status, analytics, tickets, announcements,
pending-actions, users, beta-testers, audit-logs, audit-logs/types, analytics/tickets, moderation-cases,
automod-config, appeals, staff-allowlist). Bad ids/limits return 422/404 cleanly
(`users/abc` 422, `users/0` 404, `audit-logs?limit=abc` 422, `-5` 422, `999999` 422).
Write routes were only probed with payloads that should fail validation (no Discord post):
bad provider 400, empty identifier 400, bad automod action 400, bad appeal decision 400, missing announcement
fields 400, no auth 401. Problems found in S3.

### Discord bot
- Container `ops-control-bot` up 20 h; image `ops-control-bot-bot`. Log: "Slash commands synced to guild
  1522060678113001473", "Pro cog loaded", "Pro channel #pro ready (Pro role only)".
- Command inventory from host source `/opt/ops-control-bot/src/bot/cogs`: **63** app commands in 31 cogs
  (full list in `raw/stripe-bot/bot_commands.txt`). Heuristic flagged 37 without a guard pattern; manual review
  of the sensitive ones shows runtime guards: `/purge` (owner or Moderator role), `/betatester`
  (admin/Beta Coordinator/Moderator/owner), `/admin *` (`require_owner`), `/announce` (`require_owner_or_admin`),
  `/welcome-test` (`require_owner`), `/scambait-warning` (`is_staff`), quick replies (`default_permissions(manage_messages)` + `_is_staff`).
  `/roles` is self-service only for a fixed role ID list (`SELF_ROLE_IDS`).
- Restricted channels: `discord_channels` table empty; `guild_settings` has only `verify_message` and
  `last_announced_release_version=0.25.1`. Release auto-post and announcements use fixed configured channel IDs;
  the restricted scambait channel only accepts the `/scambait-warning` notice and soft-bans other posters.
- Bot unit suite (throwaway container, no volumes): **317 tests, 10 failures + 7 errors** (member_logs 9,
  photo_of_week 6, scambait 1). Details in `raw/stripe-bot/bot_commands.txt` run + report below.
- Real Discord command/button runs were **blocked** (no Discord client/token in this lane). Needs the owner.

## Bugs

### S1 - HIGH - FIXED, deployed, retested live - Refunded Stripe order gets a new active key on webhook replay
- File: `admin-api/app_stripe.py`, `_fulfil_order` (was line ~635) and `webhook` mail block (~747).
- Cause: `_fulfil_order` only returned early when `status == 'fulfilled' and licence_key`. After a refund
  (`status='refunded'`, `revoked_at` set, licence revoked) a redelivered `checkout.session.completed`
  fell through and created a second licence, set the order back to `fulfilled` and mailed it.
  Stripe re-signs each delivery, so a redelivery from the Stripe dashboard days later is accepted.
- Repro (live, QA order `cs_live_qa_overnight_0001`): signed paid event -> key `OR-DC4Z-…`; signed
  `charge.refunded` -> order `refunded`, key revoked; signed paid event again -> order `fulfilled`, new active
  key `OR-7SEX-SY03-P3Y1-ERNV-WDW1-7TMN-MMQK`. Evidence: `raw/stripe-bot/webhook_refund_replay.txt`.
- Fix: a revoked/refunded/charged-back order returns its row unchanged, never gets a new key; an order that
  already has a licence key reuses it; no mail for revoked orders; `GET /order` and `GET /claim` return no key
  for revoked orders.
- Test: `test_replay_of_completed_after_refund_never_mints_a_new_key` in `tests/test_app_stripe.py`.
- Retest live after deploy: `raw/stripe-bot/retest_webhook.txt` (order stays `refunded`, one key, both revoked,
  order `paid:false`, claim `pending`).

### S2 - MEDIUM - FIXED, deployed, retested live - Malformed checkout body creates a real Stripe session
- File: `admin-api/app_stripe.py`, `checkout` body parse (~line 497).
- Cause: JSON parse failure or a non-object body was silently turned into `{}` and a live checkout session
  was created. 6 live pending sessions were created this way during the probe.
- Fix: non-JSON / non-object body returns 400 `bad_request` before calling Stripe.
- Test: `test_invalid_json_body_rejected_without_creating_a_session`.
- Retest live: bad JSON, empty body, array, form body -> 400; valid `{}` -> 200 with Stripe URL.

### S3 - LOW - OPEN (not my file) - Admin Discord write routes return 500 on bad input; automod PUT accepts `{}` and writes
- File: `admin-api/discord.py`: `create_announcement` line 517 (`await request.json()`) and 520 (`int(body.get("channel_id", 0))`),
  `add_staff_allowlist` line 1153, `update_automod_config` line 1035.
- Actual (live, with admin cookie): invalid JSON -> 500 `Internal Server Error` on all three;
  `channel_id:"abc"`, `channel_id:null`, list body -> 500 on `/announcement`;
  `PUT /automod-config/qa_rule` with `{}` -> 200 and inserts a rule with defaults. No Discord post happened.
  QA row `qa_rule` was deleted; `automod_config` is back to 0 rows.
- Fix needed: parse JSON inside try and return 400; validate `channel_id` as positive int; require explicit
  `action`/`enabled` for automod PUT (the bot only reads named rules `spam`, `excessive_mentions`,
  `excessive_caps`, etc., so the stray row was inert).

### S4 - HIGH - OPEN (bot repo, not deployed) - `/pro redeem` rejects every new 7-group licence key
- File: host `/opt/ops-control-bot/src/bot/cogs/pro.py` line 27:
  `LICENCE_KEY_RE = re.compile(r"^OR-[0-9A-Z]{4}-[0-9A-Z]{4}-[0-9A-Z]{4}-[0-9A-Z]{4}$")` (4 groups only).
- Cause: the DRM hardening round changed minted keys to 7 groups (`OR-XXXX-XXXX-XXXX-XXXX-XXXX-XXXX`, 28 chars),
  used by `tools/licence_admin.py`, `admin-api/app_stripe.new_key()` and gift keys. The bot regex still accepts
  only the old 4-group shape, so every new buyer sees "That does not look like an OPS ROOM licence key. It looks
  like OR-ABCD-EFGH-JKLM-NPQR." and never reaches `admin-api /api/stripe/discord/redeem`.
  `describe(...)` (line 96) and `KEY_SHAPE_MESSAGE` (line 28) also show the old format; `tests/test_pro.py` uses
  only 4-group keys (`OR-ABCD-EFGH-JKLM-NPQR`), so the suite cannot catch it.
- Suggested patch: `r"^OR-(?:[0-9A-Z]{4}-){3,6}[0-9A-Z]{4}$"`; update the hint/error text to the 7-group example;
  add a 7-group test fixture. Needs a bot rebuild/restart (not done: restricted, and host bot source differs
  from the workspace copy).

### S5 - HIGH - OPEN (bot repo, not deployed) - Ticket thread permissions are never granted
- Live log (24 h): `ERROR | Could not grant ticket thread permissions on <thread> for <user>` twice, traceback
  `File "/app/src/bot/cogs/ticket_system.py", line 894, in _grant_channel_permissions (guess):
  await thread.set_permissions(...) -> AttributeError: 'Thread' object has no attribute 'set_permissions'`.
- Cause: discord.py `Thread` has no `set_permissions`; threads inherit overwrites from the parent channel.
  Fix: add the member to the thread with `await thread.add_user(member)` (or set the overwrite on the parent
  channel before creating the thread) and remove the invalid call; update `tests/test_ticket_threads.py`.

### S6 - LOW - OPEN (bot repo) - Release API poll timeouts
- Live log (24 h): 10 x `ERROR | OPS ROOM public releases API request failed` (`aiohttp` `TimeoutError`) plus
  1 GitHub releases timeout. `GET https://opsroom.live/api/public/releases` returned 200 in 0.44 s from this PC.
  Likely a short aiohttp timeout or transient path; raise the timeout, log the URL/status, retry with backoff.

### S7 - INFO - OPEN (bot repo) - Bot test suite is red, host source differs from workspace copy
- Host bot unit tests (throwaway container): 317 run, 10 failures + 7 errors in `tests/test_member_logs.py`,
  `tests/test_photo_of_week.py`, `tests/test_scambait.py`.
- `/opt/ops-control-bot/src/bot/cogs/ticket_system.py` is 1143 lines (md5 d8914860…) while the workspace
  `ops-control-bot/` copy is 784 lines (md5 c97d6a42…). `/opt/ops-control-bot` has uncommitted files and
  `.env.bak_*` files. Any bot fix must be made on the host copy (or the copy synced first).

## QA artefacts and cleanup (done)
- Deleted 7 QA pending `stripe_orders` rows (6 from malformed-body probes + 1 valid retest) by prefix/session id.
- Deleted QA order `cs_live_qa_overnight_0001` and the 2 QA licences (`OR-DC4Z-NY5H-XPHH-XPJB-Z8EQ-4A24-YFHN`,
  `OR-7SEX-SY03-P3Y1-ERNV-WDW1-7TMN-MMQK`); 0 orphan activations removed. Evidence: `raw/stripe-bot/cleanup.txt`.
- `stripe_orders` now holds only the owner order `cs_test_a0mSoOLRVkhum1…` (`fulfilled`), untouched.
- QA automod row `qa_rule` deleted; `automod_config` back to 0 rows.
- The 7 abandoned Stripe Checkout Sessions from the probes still exist in the Stripe dashboard as unpaid
  sessions (no charge, they expire after 24 h).
- `admin-api/app_stripe.py` deployed to OCI and md5-matched (`6b5a1b8695fe8768f5b976019dafe3f9`); admin-api healthy.
- Local changed files (not committed): `admin-api/app_stripe.py`, `admin-api/tests/test_app_stripe.py`.

## Blocked / not run
- Real card payment, real Stripe test-mode events (account is live mode only; no test product/price).
- Real customer e-mail delivery (no test inbox).
- Running Discord commands/buttons as a Discord user (no Discord client or bot token in this lane): needs the
  owner. Suggested spot check after the S4 patch: `/pro redeem <7-group test key>`, `/pro status`, `/roles`,
  `/support`, `/bug`, `/latest`, `/help`, `/purge` as non-staff (must refuse).
- Restart/rebuild of `ops-control-bot` (restricted; no bot change deployed).
