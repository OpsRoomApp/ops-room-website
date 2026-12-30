# Security round 2026-12-30

Attack window: 2026-12-30 05:25 to 05:57 UTC. Target: live opsroom.live,
admin.opsroom.live, OCI host 130.162.232.27, Discord bot, Stripe integration.
All requests were moderate and read-only unless noted. No real admin key or
licence key was printed or copied into this folder. No app build, update.json,
/pro state, PRO_CHECKOUT_ENABLED or app version changed.

## Fixed and verified live or by test

1. Critical: `/downloads/` served the whole releases directory.
   Live proof before: `/downloads/licenses.json` 200 (344 B),
   `/downloads/licenses.json.qa_bak` 200 (1001 B, active legacy Pro QA keys),
   `/downloads/.downloads.jsonl` 200 (33815 B), `/downloads/pricing.json` 200.
   Fix: nginx allows only `latest`, `OPS_ROOM_Setup_*.exe` and
   `OPS_ROOM_v*_Public_Windows_x64.zip`. Retest: internal files 404, latest and
   both installers 200.
   Commit: 4eb792e.

2. Critical: SQL injection in bot `/profile-set`.
   `simulator`, `network`, `opsroom_version` were put into the UPDATE string.
   Fix: fixed column names, bound values, 100-char cap, regression test with a
   quote payload proving another user row is untouched.
   Commit (bot): 903e08b. Deployed; 39 cogs load, 0 failed.

3. High: bot `/betatester` had no role hierarchy check.
   Fix: reuse `check_moderation_hierarchy`; target equal to or above caller or
   bot is refused. Regression test added. Same commit 903e08b.

4. Medium: landing card HTML was rendered with `dangerouslySetInnerHTML` and
   the public upsert could overwrite any card id.
   Fix: script-blocked sandboxed iframe, 20/min per-IP rate limit, first write
   wins. Note: `/api/landing-cards` is not reachable on opsroom.live (404), so
   the public XSS path was not exploitable live today.
   Commit: 9841429. Website build passes (19 routes).

5. Medium: Stripe webhook accepted any signed checkout session, regardless of
   amount, currency, mode or live/test mode.
   Fix: require mode=payment, amount == STRIPE_PRICE_CENTS, currency match,
   livemode match with the configured secret key. 33 tests pass, including a
   new rejection test.
   Commit: 74b2085.

6. Low: transcript store compared ADMIN_API_TOKEN with `!=`.
   Fix: `hmac.compare_digest`. Commit: 6dc0627.

7. Low: admin SPA shell was served on opsroom.live/admin/.
   Fix: nginx returns 404 on the main host; admin.opsroom.live still 200.
   Commit: 4eb792e.

8. Low: npm audit found maplibre-gl 5.24.0 critical (sanitizer bypass) and
   react-router high advisories in website and admin.
   Fix: lockfile updates. `npm audit --omit=dev` now 0 in both. Redeployed
   website. Commit: dba18c1.

9. Low: host `.env` backups were mode 644. Changed to 600 on the host.

## Held

- TLS 1.2/1.3 only, valid Google Trust cert, HSTS on both hosts. Main site has
  X-Frame-Options SAMEORIGIN, nosniff, Referrer-Policy. Admin has DENY,
  nosniff, no-referrer.
- No directory listing; `.git`, `.env`, backups and unknown API paths return
  404 or SPA 404; `/api/` catch-all returns JSON 404. `/downloads/voice.env` 403.
- Licence API: no key 400; made-up key and unknown key return the same 403
  `revoked` (no existence leak); verify/flags/grant/telemetry 403; integrity
  bad shape 400; data without grant 403; oversized body 413; wrong method 405;
  failures hit 429 with Retry-After 60 after the cap.
- Admin API: all tested admin endpoints 401 without a session; forged cookie
  and `alg:none` JWT rejected. OAuth state cookie is HttpOnly, Secure,
  SameSite=Lax, 600 s. Session JWT is HttpOnly, Secure, SameSite=Lax, 8 h, and
  the allowlist is rechecked on each request.
- Stripe: bad signature 400; signed events are idempotent per session; refunds
  and disputes revoke the key; checkout ignores client price/quantity;
  amount is 2499 EUR with no automatic tax (no second tax line).
- Bot: owner-only commands guarded; moderation hierarchy tests pass (23
  tests); no token or key patterns in last 3000 admin-api log lines; nginx log
  format has no IP or query string.
- Public APIs: packs bad/forged tokens 403; bad pack ids 400/404; `/api/fo/chat`
  without licence 401; voice try GET 405, bad JSON 400, empty body 400;
  traversal forms 400.

## Still open (by severity)

- Medium: origin 130.162.232.27 is directly reachable on 443 and
  admin.opsroom.live resolves straight to it, so Cloudflare can be bypassed.
  Fix needs Cloudflare proxy on admin plus origin firewall (owner/server work).
- Medium: exposed on 0.0.0.0: 8787 opsroom-stt-relay, 8001 cleareddirect-backend
  (not our container, untouched), 111 rpcbind. No host firewall change was
  possible without root. Restrict in OCI security list or host firewall.
- Low-Medium: admin panel has one role: any admin can add/remove admins
  (`/api/discord/staff-allowlist`); no audit entry for allowlist changes or
  full key reveals; logout does not revoke a copied JWT (valid up to 8 h);
  rate limiters are in memory and reset on restart.
- Low: `/packs/` still maps the whole packs directory. No manifest or zip files
  exist live today, so no Pro pack is exposed now. Gate `/packs/` by manifest
  tier before Pro packs are added.
- Low: no CSP header on site or admin; admin origin exposes nginx version.
- Low: production CORS allowlist includes localhost origins (credentialed).
- Low: legacy QA keys in `/opt/opsroom-releases/licenses.json.qa_bak` (now not
  web reachable). Recommend delete or revoke old backups.
- Low: Stripe price is not marked tax-inclusive, so receipts have no VAT
  breakdown although the total is 24.99 with no extra tax line. Order lookup
  shows the licence key to anyone with the high-entropy session_id.
- Low (app, read-only): licence key is stored in plain text in
  `%LOCALAPPDATA%\Ops Room\licence\state.json`. Device private key is protected
  by TPM/native key or DPAPI. Requests go only over HTTPS to
  `https://admin.opsroom.live/api/licence`. No DRM change made.

## Untested and why

- Active real licence flows (seat cap on many devices, replay with a real key,
  revoked real OR- key, old build hash): no real key was used or printed;
  exposed keys were legacy format and were not sent.
- Admin OAuth login and admin UI write actions: no admin credentials.
- Signed Stripe webhook and real checkout total: sales closed, no webhook
  secret used, no payment created.
- Discord live slash command in #bot-testing: no interactive Discord user
  session available here. Bot restarted, connected, and unit tests pass.
- App live network capture: code review only, no app run or TLS interception.
- SSH effective settings and host firewall: sshd_config is root-only and no
  root shell was used.
- Python dependency CVE scan: requirements are unpinned and pip-audit is not
  installed. npm audit was run for both frontends.
- Stress/load beyond single moderate requests: not run, to keep the site up.

## Commits (local only, not pushed)

Website (`opsroom-website`, branch main):
- 4eb792e restrict public downloads alias and hide admin shell on main host
- 9841429 sandbox landing card HTML and protect card writes
- 74b2085 verify Stripe webhook amount, currency and mode before fulfilment
- 6dc0627 constant-time token compare for transcript store
- dba18c1 update locked web dependencies for npm audit fixes

Bot (`ops-control-bot`, branch main):
- 903e08b parameterise profile updates and enforce beta tester role hierarchy

Deploy: opsroom-website 8a9b79af6aba healthy, opsroom-admin-api cc585a60902c
healthy, ops-control-bot a56d7590cafb running. Other six containers unchanged.

## Evidence

- requests/01,04,05,07,08,09,11,13,14,17: baseline and pre-fix leaks
- requests/20: licence endpoint probes; requests/21: licence rate limit
- requests/22: public crafted requests (keys masked)
- requests/40,41: live retest after fix and final sanity
- recon/02: TLS; recon/03,06,12: host ports/files/env names
- recon/15,16: STT relay exposure and packs state
- recon/30,31,34: deploy snapshots; recon/35: npm audit
- recon/32,33: logs, SSH, backup permissions
- tests/licence_probe.py: repeatable licence probe script
