# Change log: overnight live test campaign, 2026-12-28/29 (UTC)

Every commit, rebuild, deploy, config change and live data change, with the
defect behind it. Times are UTC on 2026-12-29 unless stated.

## Commits

| Time (UTC) | Repo | Commit | What and why |
|---|---|---|---|
| 2026-12-28 23:06 | opsroom-website | 9afb9bc | Earlier DRM round (keys, atomic seats, 14-day tokens, live checks). Pushed with this round. |
| 02:36 | opsroom-website | 7679144 | Overnight live QA round. Website, admin UI, admin API fixes listed below. |
| 02:36 | ops-control-bot | 6cb2d6c | `/pro redeem` rejected new 7-group keys; ticket thread permission call crashed (Thread has no set_permissions). |
| 02:43 | opsroom-website | 049fefd | FO relay read timeout and model from the mounted .env; timeout ceiling 15 s. |

## Website (opsroom.live)

| Time (UTC) | File | Defect | Before | After | Test |
|---|---|---|---|---|---|
| ~00:30 | src/pages/Download.jsx | Installer button showed the portable ZIP SHA-256 | Wrong hash next to Installer (.exe) | Uses `installer_sha256` | Live hash matches manifest; website lane evidence |
| ~00:30 | src/pages/LandingCard.jsx, PilotProfile.jsx | Em dash in page titles | Em dash in `document.title` | Pipe separator | Text scan: 0 em/en dashes in src |
| ~00:30 | src/components/Footer.jsx, index.css | Footer headings started at h4 (skipped levels) | axe violations on every page | h2 headings, same look | axe-core 20 routes: 0 violations |
| ~00:30 | src/pages/Contact.jsx, support.css | /support h3 after h1 | axe heading-order violation | h2 | axe clean |
| ~00:30 | src/index.css | In-text links colour-only | axe link-in-text violation | Underlined | axe clean |
| ~00:30 | src/pages/Download.jsx | `<aside>` nested in section | axe landmark violation | `div` | axe clean |
| ~00:30 | src/pages/Changelog.jsx | Changelog note headings started at h3 | axe heading-order violation | Start at h2 | axe clean |
| 01:37 | docker compose build opsroom-website | Deploy website + admin from repo | Old build | New build, container healthy | Live 5-page Playwright check, 0 console errors |

## Admin panel (admin.opsroom.live)

| Time (UTC) | File | Defect | Before | After | Test |
|---|---|---|---|---|---|
| ~00:40 | admin/src/pages/Licensing.jsx | Error banner stayed after success; bad months gave wrong message; Extend shown on revoked keys; stale subtitle; key from API | Stuck banner, mixed licence/license, no search | Validated 1-120, server message, Extend hidden on revoked, search box, one-time generated key notice with Copy | Live Playwright: reveal/hide/search, 0 console errors |
| 01:36 | admin/src/pages/Licensing.jsx | Show/Revoke/Extend used full key in URL and state | Key sent in URL path | Uses opaque `ref`; Show calls `/api/licenses/reveal` | Live: masked list, Show reveals, Hide restores, search finds 1 row (390 px no overflow) |
| ~00:40 | admin/src/pages/Orders.jsx | Paid licence keys shown in clear | Key visible | Masked; Show/Copy fetch one key from `/api/stripe/orders/{id}/licence-key` | Live: row shows `OR-****-****-****-PN4A`, Show/Copy present |
| ~00:40 | admin/src/main.jsx | Session expiry mid-page left a dead page | Stuck on 401 | 401 sends user to /login | Admin lane evidence |
| ~00:40 | admin/src/pages/Pricing.jsx | "Price (USD)" with EUR value; "Payments off" while live | Wrong label and status | Uses `/api/stripe/status` | Admin lane evidence |
| ~00:40 | admin/src/pages/Upload.jsx | Release notes label printed twice | Duplicate label | One label | Admin lane evidence |
| ~00:40 | admin/src/pages/DiscordAdmin.jsx | "SimBrief linked" shown under Announcements | Wrong stat placement | Own stat | Admin lane evidence |
| ~00:40 | admin/src/pages/{AuditLog,BugReports,Feedback,SupportRequests,DiscordAudit,Dashboard,Health}.jsx | Em/en dashes in UI copy | Dashes in text | Replaced with commas/full stops | Scan + Playwright: 0 dashes on Licensing/Orders |
| 01:37 | docker compose build opsroom-website | Deploy admin dist (built from repo, not copied) | Old admin | Healthy | Live Playwright screenshots |

## Admin API (opsroom-admin-api)

| Time (UTC) | File | Defect | Before | After | Test |
|---|---|---|---|---|---|
| ~00:10 | app_stripe.py | Refunded order received a new active key on webhook replay (High) | Replay minted key, order back to fulfilled | Refunded/charged-back orders never mint or mail; /order and /claim hide key | Live retest on QA order: stays refunded, no new licence; 63 stripe tests |
| ~00:10 | app_stripe.py | Empty/bad JSON checkout created real live Stripe sessions | 6 pending sessions from bad bodies | 400 bad_request | 27+ tests; live 400 |
| 01:36 | app_stripe.py | `/api/stripe/orders` returned full licence keys | Full key in JSON | `licence_key_masked` + `has_licence_key`; new `/orders/{id}/licence-key` reveal | Live: no key in list; reveal 200; 401 without cookie |
| 01:36 | licenses.py | `/api/licenses` returned full keys; Generate key never appeared in list (known-set bug); revoke/extend put key in URL and nginx/uvicorn logs | Plaintext keys in JSON and URLs | Masked + opaque `ref`; `/reveal`; `/revoke` and `/extend` take JSON body; store keys listed | Live: 0 full keys in 70-row list, reveal 200/404, revoke/extend unknown 404, bad months 400; 17 hardening tests |
| 01:36 | discord.py | Malformed JSON / non-int ids returned 500 on 7 routes; `PUT automod-config` with `{}` wrote a rule | 500 / silent row write | `_json_dict` + `_int_field`, empty automod body 400 | Live 7 cases 400; new test file 5 tests pass |
| 01:36 | community.py | `period=bogus` echoed with all-time data | Echoed bogus | Normalised to `alltime` | Live 200 `period: alltime` |
| 01:36 | support.py | Non-string name/email accepted to string coercion | `name: 123` reached email check | Non-string rejected | Live 200 `ok:false`; support smoke 14/14 |
| 01:30 | nginx.conf | Unknown `/api/*` on opsroom.live returned SPA HTML 200 | HTML 200 | JSON 404 | Live: 404 `{"ok":false,"detail":"not_found"}` |
| 01:38 | docker compose build admin-api | Deploy | Old image | Healthy | Live retests above |
| 02:43 | fo_relay.py | FO timeout 2.8 s and model only from container env | 2/11 live chats passed | Reads FO_LLM_TIMEOUT_SECONDS/MODEL from mounted .env, cap 15 s | 26 fo_relay tests; live 6/8 chats after config change |

## Config changes on OCI (host .env, not in git)

| Time (UTC) | Change | Why | Backup |
|---|---|---|---|
| 01:42 | `FO_LLM_TIMEOUT_SECONDS=8` added to `/opt/opsroom-website/.env` | 2.8 s cut off working answers (504) | `/home/opc/opsroom-env-backups/env_pre_fo_timeout_*` |
| 01:45 | `FO_LLM_MODEL=claude-sonnet-4-5` | Tested pin; still 4/8 | `/home/opc/opsroom-env-backups/env_pre_fo_model_*` |
| 01:47 | `FO_LLM_MODEL=phonellm-mini-alpha-2` | Fast stable FreeLLMAPI model (0.1-0.4 s direct) | Same backup dir |
| n/a | No change to `pro-page.json` (still `enabled:false`) or version (0.25.1) | Owner rule | |

## Bot (ops-control-bot)

| Time (UTC) | File | Defect | Before | After | Test |
|---|---|---|---|---|---|
| 02:36 | src/bot/cogs/pro.py | `/pro redeem` rejected all new 7-group keys (High) | 4-group regex only | Accepts 3-6 groups; hint updated | New test; 35 pro+ticket tests pass |
| 02:36 | src/bot/cogs/ticket_system.py | `thread.set_permissions` AttributeError; creator cannot post in ticket thread (High) | Exception every new ticket | Falls back to channel permission overwrite endpoint on thread id; creator already added | New unit test; Discord API acceptance not verified live (no ticket opened) |
| 01:38 | docker compose up -d --build bot | Deploy | Old bot | Healthy, 39 cogs loaded, slash commands synced | Boot log |

## Live data changes

| Time (UTC) | Change | Why | Backup |
|---|---|---|---|
| 01:37 | Git pull on OCI (website 7679144, bot 6cb2d6c) after backing up OCI working diff | Deploy workflow: commit, push, pull | `/home/opc/opsqa_backup_20261229T013656Z/website/` |
| 01:49 | Deleted 12 QA licences, 3 QA activations, 0 alerts from licence DB (only notes `QA %`) | Remove tonight's QA artifacts. Tester keys untouched. | `/home/opc/opsroom-licences/backups/qa_licences_removed_20261229T014907Z.json` |
| 01:49 | Confirmed tester key OR-XWX5 (app chat seat, 1 used) kept; other 4 tester keys 0 used | Owner rule | n/a |

## Deploys after workflow change
No built `dist` or `nginx.conf` was copied into a container after 01:36 UTC.
Both containers and the bot were rebuilt from the pushed commits.

## Known issues left open
See README.md.

## Round 2 (2026-12-29 02:15-03:45 UTC), deploy add222b

| Time (UTC) | File | Defect or task | Before | After | Test |
|---|---|---|---|---|---|
| 02:50 | nginx.conf | HSTS on opsroom.live and admin.opsroom.live | No HSTS header | Strict-Transport-Security max-age=31536000; includeSubDomains on both 443 blocks and /pro | Live header check both hosts, http to https still 301, all pages 200 |
| 03:00 | nginx.conf | Soft-404 for unknown routes (Low SEO) | 200 HTML for any path | 404 with SPA shell (error_page 404 /index.html); real routes and dynamic /f /profile /transcripts /pro/thanks stay 200 | Live: 21 known routes 200, unknown 404, /pro still NotFound |
| 03:00 | public/update.json, nginx.conf | Stale manifest (0.25.0) at /update.json | File 0.25.0 vs /api/update.json 0.25.1 vs site 0.25.1 | File deleted; /update.json 302 to /api/update.json; no version change | Live: /update.json 302, manifest 0.25.1 |
| 03:00 | scripts/prerender.mjs | /discord is a real route but was not prerendered (would 404 after the fix) | Missing static HTML | Added to prerender list (19 routes) | npm run build, live /discord 200 |
| 02:40 | src/pages/Home.jsx, CommunityMap.jsx, home.css | maplibre 270 KB gz loaded at first paint (Low) | maplibre request at first paint | React.lazy + IntersectionObserver (400 px), same height | First paint 571,846 JS bytes, no maplibre; on scroll maplibre + canvas load, height 466.375 to 466.375 px, no console error |
| 02:40 | src/pages/Transcript.jsx, admin-api/transcripts.py | /transcripts/<bad-id> sent 422 and logged console error | Fetch + 422 | Non-digit id: no fetch, expired state; API returns 404 JSON for bad id | 4 new tests; Playwright 0 failed API calls, 0 console errors |
| 02:30 | admin-api/fo_relay.py | /api/fo/health probed upstream every call (Low) | One probe per call | 20 s in-process cache (FO_HEALTH_CACHE_SECONDS 5..120), config fields live | Unit tests probe-once/expiry/url; live 442 ms then 217 ms |
| 02:30 | OCI .env (no edit) | FO 504s: model pin never reached the relay | Container single-file bind mount kept old inode (claude-sonnet-4-5) | Container recreate on deploy remounted .env (phonellm-mini-alpha-2) | /api/fo/health model now phonellm-mini-alpha-2 |
| 03:05 | live config decision | nvidia / z-ai/glm-5.3-flash hanging fallback | Fallback route consumed 8 s | No toggle: pinned model (phonellm-mini-alpha-2) does not use nvidia; nvidia stays as fallback | Direct 10/10 OK 0.11-0.47 s, zero nvidia attempts; live 10/10 OK 0.44-1.02 s |
| 03:20 | admin-api/app_licences.py | DRM round 2 server half: ORP1 grants, attestation challenge/counter, abuse detection with auto-revoke reason, telemetry endpoint, migrations | No grants, no attestation, no tamper telemetry | Endpoints /api/licence/grant, /attest/challenge, /attest, /telemetry; alerts many_devices_24h, many_ips, seat_churn, verify_storm, tamper, auto_revoked | 23 new tests; live 48 checks see drm_round2.md |
| 03:20 | admin-api/licence_guard.py | Pro routes read X-Opsroom-Grant; LICENCE_GRANT_MODE optional/required/off | Key + proof only | Grant verified live on every Pro call; optional default keeps 0.96 app working | 15 new tests; live voice and sync with grant 200, bad grant 403 |
| 03:20 | admin-api/licenses.py, admin/src/pages/Licensing.jsx | Admin: revoke reason, alert breakdown badges, Client reports tab | No reason, no telemetry | Reason shown, 5th tab "Client reports" masked rows, empty state | 20 tests; live 1440/390 no console errors, no overflow, reveal works |
| 03:25 | OCI deploy | Pull add222b, rebuild admin-api and opsroom-website, recreate | Old containers | Both healthy; DB migration added columns and 2 tables | Startup log clean, PRAGMA and counts checked |
| 03:30 | licence DB cleanup | Deleted 2 QA FO R2 keys (revoked, 0 seats) and QA DRM R2 rows | 61 licences | 59 licences, 4 activations, 0 alerts, 0 telemetry, 0 challenges | Backup /opt/opsroom-licences/backups/qa_fo_r2_removed_*.json; tester keys T7HE/YEFX/2VJZ/P30N/21NR unchanged |

## Round 3 (2026-12-29 03:05-03:30 UTC), deploy 2c61970

| Time (UTC) | File | Defect or task | Before | After | Test |
|---|---|---|---|---|---|
| 03:00 | nginx.conf | Client IPs written by nginx access log (owner privacy question) | Default combined log with real client IP (Cloudflare real-ip), query string, referer, UA | `log_format privacy` (time, server, method, `$uri` no query, status, bytes, time) on all 4 server blocks; `error_log crit` | Live sample line; prove.py 0 IP hits |
| 03:00 | admin-api/Dockerfile | Uvicorn access log wrote socket address and query string per request | Access log on | `--no-access-log`; application logs stay | Live admin-api logs: 0 access lines, 0 IP |
| 03:00 | admin-api/clientip.py, support.py, feedback.py, bug_reports.py, appeals.py, auth.py | Raw client IP in support/feedback/bug report `source_ip` and in 6 log lines; appeals fallback file name used IP | Raw IP stored/logged | `ip_ref(ip)` = `h:` + 16 hex salted hash; logs have no IP; appeals fallback uses random hex | test_ip_ref 6/6; support 14/14; bug reports 17/17; feedback 10/10; live prove.py 0 IP |
| 03:02 | licence DB live data (hash_existing_ips.py) | Existing raw IP rows in support (3), feedback (1), bug reports (17) | Raw IP | Masked to `h:<16 hex>` with backup per DB in `/opt/opsroom-backups/*.pre_ip_mask_20261229T030240Z.sqlite3` | 21 rows masked, backups listed |
| 03:00 | admin-api/app_licences.py | Verify storm never fired from one IP: limiter returned 429 first (Low, round 2) | 45 attempts: 6 x 403, 39 x 429, key stayed active | Limiter-rejected attempts on a well-formed key count into the per-key storm counter; 40 in 5 min -> auto-revoke `abuse:verify_storm`; 429s unchanged | 12 new tests; live retest: 19 x 409 + 25 x 429 -> revoked, alerts verify_storm + auto_revoked, next verify 403 revoked; garbage keys not counted |
| 03:00 | admin-api/fo_relay.py | FO chat did not read X-Opsroom-Grant, so grant mode required would block/ignore FO | Token + DB check only | Reads X-Opsroom-Grant with same rule as licence_guard (signature, kref, seat, First Officer flag, device binding, LICENCE_GRANT_MODE from mounted env); errors bad_grant/grant_expired/grant_required/revoked | Tests in test_storm_and_fo_grant (12) + test_fo_relay 28; live via release_gate |
| 03:00 | admin-api/licence_guard.py, docker-compose.yml | grant_mode read only container env; compose did not pass LICENCE_GRANT_MODE | Mode file-only for FO, env-only for Pro routes | Mode read from env then mounted env file (`SERVER_ENV_FILE` or /host-opsroom/.env); compose passes LICENCE_GRANT_MODE default optional | test_grant_mode_reads_mounted_env_file; live release_gate shows file=optional, container=optional |
| 03:00 | admin/src/pages/SupportRequests.jsx | Admin label "Source IP" now shows a hash | "Source IP" | "Source ref" | npm run build OK |
| 03:05 | OCI deploy | Pull 2c61970, rebuild admin-api and opsroom-website, recreate | Old containers | Both healthy, fresh logs | ps, prove.py |
| 03:20 | licence DB live data | Release gate self-test QA keys minted and removed; storm QA keys removed | 59 licences, 5 activations (app chat activated OR-XWX5 seat 03:03, untouched) | 59 licences, 5 activations, 0 alerts, 0 telemetry, 0 challenges | cleanup output, tester keys unchanged |
| 03:25 | tools/release_gate.py (live run after deploy) | Self-test of the release gate in optional mode from this PC | First runs hit the 20-failures/10-min IP limiter (429, self-inflicted after the storm test) | Run after the window cleared: 42 passed, 3 skipped, 0 failed, exit 0; FO chat with grant, voice/sync/roadmap with grant, attestation, 7th device refusal, tamper telemetry, cleanup all pass | Output in lanes/raw/release_gate/last_run_after_deploy.txt; DB after: 59 licences, 5 activations, 0 alerts, 0 telemetry, 0 challenges |

## Round 4 (2026-12-29 03:30-04:00 UTC), deploy 4fbbb8f

| Time (UTC) | File / system | Defect or task | Before | After | Test |
|---|---|---|---|---|---|
| 03:32 | FreeLLMAPI admin API (PATCH /api/keys/platform/cerebras) | Owner's Cerebras key was present but disabled; no Cerebras model rows existed (catalog 2026.12.28 dropped them) | cerebras key enabled=0, 0 cerebras models | Key enabled via admin API; only working model gpt-oss-120b registered via POST /api/models (llama3.1-8b, qwen-3-235b, zai-glm-4.6/4.7, qwen-3-coder-480b, llama-4-maverick, llama-3.3-70b all 404 on this key and were removed) | POST /api/models/721/test OK 213 ms; others removed |
| 03:32 | FreeLLMAPI admin API (PUT /api/fallback, PUT /api/fallback/routing) | No clear FO route order; nvidia z-ai/glm-5.3-flash hanging fallback | Strategy balanced; zhipu first; nvidia z-ai and CF qwen3.8-27b enabled in chain | Strategy priority; order 1 cerebras/gpt-oss-120b, 2 cloudflare/@cf/daily-co/phonellm-mini-alpha-2, 3 cloudflare/@cf/openai/gpt-oss-120b, 4 zhipu/glm-4.5-flash, 5 cloudflare/@cf/meta/llama-3.3-70b-instruct-fp8-fast; nvidia/z-ai/glm-5.3-flash and cloudflare/@cf/qwen/qwen3.8-27b disabled | GET /api/fallback top rows; live forced-failure runs |
| 03:32 | OCI .env (in place, backup env_pre_fo_auto_20261229T033233Z) | FO relay sent a fixed model name instead of the ordered chain | FO_LLM_MODEL=phonellm-mini-alpha-2 | FO_LLM_MODEL=auto | /api/fo/health model auto |
| 03:36 | OCI .env (in place, backup env_pre_fo_maxtokens_*) | Cerebras gpt-oss-120b reasoning used the 96-token cap and returned empty content on about half of requests | FO_LLM_MAX_TOKENS default 96 (half empty, fell back) | FO_LLM_MAX_TOKENS=400; relay still caps to 2 sentences | First run 9/10 cerebras after deploy |
| 03:42 | admin-api/fo_relay.py, docker-compose.yml | _env_int read process env only, so .env changes to FO_LLM_MAX_TOKENS needed a container rebuild (same class as the FO model pin bug) | os.environ only | Mounted .env wins (same rule as _env_float); compose passes FO_LLM_MAX_TOKENS | pytest test_fo_relay + test_usage_meter 42 pass; live: 9/10 Cerebras answers after deploy (fo_routing.md) |
| 03:42 | nginx.conf | HSTS missing on /api/licence/* JSON and other locations that set their own add_header | Server-level HSTS only (locations with add_header lost it) | HSTS add_header inside all 31 locations that set headers (35 HSTS lines total, both hosts) | 16 live URLs both hosts all hsts=1: admin /api/licence/ping 200, activate/grant 405, unknown 404, /api/licenses 401, public 404 catch-all, assets, /pro, 302 redirect |
| 03:43 | OCI deploy | Pull 4fbbb8f, rebuild admin-api and opsroom-website | Old containers | Both healthy, nginx config accepted | ps; live HSTS probes |
| 03:45 | Live FO routing test (fo_routing/retest.py) | 10 real questions with valid Pro grant | 6/10 before (round 2) | 10/10 OK; 9 answered by cerebras/gpt-oss-120b (0.47-0.69 s), 1 fell back to cloudflare phonellm-mini-alpha-2 (0.82 s, cerebras 429 rpm); forced failure (cerebras off) 2/2 answered by phonellm fallback; deep fallback (cerebras+phonellm off) 3/3 answered by cloudflare gpt-oss-120b (1.2-1.8 s); cerebras restored | routing_result.json |
| 03:50 | licence DB cleanup | QA keys from FO routing runs removed | 4 QA R4 keys minted | 59 licences, 5 activations, 0 alerts, 0 telemetry, 0 challenges, 0 QA R4 left | DB counts; tester keys unchanged (21NR has the app chat seat) |

## Round 5 (2026-12-29 07:10-08:00 UTC), final build gate, red team, UI QA

| Time (UTC) | File / system | Task | Before | After | Test |
|---|---|---|---|---|---|
| 07:13 | OCI .env (backup env_pre_grant_required_20261229T071300Z) | Switch grant mode to required for the owner's final build | LICENCE_GRANT_MODE unset (optional) | LICENCE_GRANT_MODE=required; admin-api recreated; printenv required | release_gate --expect-required |
| 07:15 | gate run 1 | release_gate.py --mint --expect-required | - | 51 pass, 3 skip, 2 fail: legacy activate 429 and telemetry 429, because the gate's own abuse section filled the 20/min per-key burst limiter | required_run.txt (run 2) |
| 07:20 | admin-api/app_licences.py (commit 55f4e43, pushed and deployed) | Server fix for the gate's self-lockout | LICENCE_RATE_LIMIT_KEY_PER_MIN default 20 | default 30; failure limiter 20/10 min, IP limiter 60/min unchanged | test_app_licences 22 pass, test_storm_and_fo_grant 12 pass |
| 07:25 | gate run 2 | release_gate.py --mint --expect-required | 2 fail | 53 pass, 3 skip, 0 fail, RESULT PASS, exit 0; QA rows removed; DB 59/5/0/0/1 | required_run.txt |
| 07:30 | Ghidra 12.2 on copy of installer (installed into new opsqa profile; Inno Setup 7.0.2 not readable by innoextract 1.9 / innounp 0.50) | Static pass native core + managed strings | - | 9 orc_* exports; orc_verify_token checks Ed25519, kref, dph, exp, seat, flags, claims; integrity SHA-256 compare; strings no secrets; managed has readable X-Opsroom-Grant and API URL; managed IL protected (ILSpy fails) | ghidra_gate/ghidra/* |
| 07:33 | opsqa_app_patched OpsRoomLicenceCore.dll offset 0x34b0 | Patch orc_verify_token entry to mov eax,1; ret | - | Patched hash f36cb81d...; app start logs [WARN] [licence.integrity] native_hash_native_check; no Pro state or Pro data; server still refuses Pro without grant | 09_patched.png, opsroom_log_patched_core.txt |
| 07:38-07:52 | Live required-mode red team + free/Pro e2e (redteam_r4.py) | Forge/replay/nonce/brute force, free and Pro end to end | - | 30 pass, 0 fail: free anon OK / Pro refused; free key activate+verify 200, grant 403 pro_required; Pro key without grant 403 grant_required on voice/sync/FO; grant 200 ttl 300; voice/sync/roadmap/FO 200; forged/tampered/other-device grant 403 bad_grant; grant nonce replay 409 replayed; verify nonce 409 bad_nonce; attest jti 409 bad_challenge; rollback 409 counter_rollback; brute force 15x403 then 429 | redteam_result.json |
| 07:30-07:55 | Separate Windows profile opsqa, installed 0.96.0 build | Independent UI/QA walk | - | First run, Pro card, host wizard (6 steps), Settings (Simulator/Accounts/Maintenance), Status Board, Career free all OK at 100%; low defect: Clear local cache shown on every Settings tab; high defect: after a WebView2 1.5x scale run the window rendered collapsed on later restarts until the OPS ROOM app data (WebView2) folder was reset; all other pages and real 150% display scaling not covered | ui_qa/*.png |
| 07:55 | Cleanup | QA keys removed; DB back to 59/5/0/0/1; tester keys unchanged; opsqa user and Public copies remain test-only | - | - | DB check |

## Round 6 (2026-12-29 09:30-12:30 UTC), independent UI/QA, tablet check, live release gate (0.96.0, commit 0a8aeb9)

| Time (UTC) | File / system | Task | Before | After | Test |
|---|---|---|---|---|---|
| 09:40 | tools/release_gate.py vs live OCI | Re-run gate after final build | - | 53 pass, 3 skip, 0 fail, RESULT PASS, exit 0; grant mode required in file and container; DB 59/5/0/0/0 before and after; tester keys unchanged | lanes/raw/release_gate/round6_run.txt |
| 09:50 | MSFS 2024 Community ops-room-tablet, ops-room-efb (read-only) | Version stamp, file hashes, layout.json | - | Both package_version 0.96.0; all files sha256 equal dist/simobjects; layout sizes/dates exact; no missing/extra; 1 em dash in a JS comment (OPSRoomTablet.html:737) | lanes/round6_tablet/REPORT.md, tablet_check.json |
| 10:10 | Fresh interactive install as opsqa (final installer) | Wizard pages at real 150%, hashes | old 0.95 data | Installed clean; hashes match dist; installer did not launch app; 7 pages clean, Next disabled until licence/privacy ticked; low: default Inno filler subtext kept (R6-04) | round6_ui/installer/*.png |
| 10:40 | First run as opsqa at 150% (1267x791, dpr 1.5) | Pro intro, 6 wizard steps, home | - | Pro intro and wizard clean (0 clipped, 0 em dash); home Pro banner hidden 22 px under status strip (R6-02); See Pro opens Settings > Simulator with licence panel hidden (R6-03) | round6_ui/s150/first_*.png, first_run.json |
| 11:00 | Installed 0.96.0 UI, 150% sweep | 19 modules, 11 Settings tabs, 23 standalone pages, dialogs | - | 19/19 modules and 11/11 tabs clean (1 h1, 0 clipped, 0 em dash); /streamer and /cloud-logbook 404 on free tier (designed); standalone /vatsim-fids and /traffic-board clipped at 150%: STATUS cut at right edge, 15 elements outside (R6-01); all scrollable overlaps reachable | round6_ui/s150/sweep_150.json, retest.json |
| 11:30 | Installed 0.96.0 UI, 100% sweep (Playwright 1600x1000 dpr 1) | Same set at 100% | - | 19/19 modules, 11/11 tabs; standalone pages clean after split-flap settles; home banner fully visible | round6_ui/s100/sweep_100.json, page_*_settled.png |
| 12:00 | Orb: installed OpsRoom.Windows.exe --floating + --render-toolbar, live settings | Collapsed, expanded, 7 sheets, hover, status at 150% and 100% | - | 0 clipped, 0 em dash, one header each; live collapsed window 84x84 captured | round6_ui/orb/*.png, render_log.txt |
| 12:10 | No opsroom-app changes; nothing pushed | - | - | 3 real bugs (R6-01 High at 150% standalone pages, R6-02 Medium/High home banner at 150%, R6-03 Medium See Pro landing), 2 Low, 1 note | round6_ui/REPORT.md |
