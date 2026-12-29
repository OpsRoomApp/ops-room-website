# Overnight live test campaign - 2026-12-28/29

Part 1 of 2. Non-app surfaces only (website, admin, licence API, sync/packs/FO/update, Stripe,
Discord bot, performance, UI). Do NOT edit opsroom-app. Do NOT touch paid keys or the 5 tester keys
beyond read-only checks. Run read-only SSR checks via `ssh -i ~/.ssh/oracle_oci oci '<cmd>'` (opc@130.162.232.27).
Never print secrets. Never restart containers other than opsroom-admin-api / opsroom-website, and only if needed.

## Live targets
- Website: https://opsroom.live  (must show build 0.25.1; /pro must stay off: /api/pro-page.json = {"enabled": false})
- Admin panel: https://admin.opsroom.live  (API same origin /api/*)
- Licence API: https://admin.opsroom.live/api/licence/*  (activate, verify, deactivate, flags, public-keys, ping)
- Sync: /api/sync/*  Packs: /api/packs/*  FO relay: /api/fo/*  Update manifest: /api/update.json, /api/health/update-preview
- Stripe: /api/stripe/*  Voice: /api/voice/*  Pro: /api/pro/*  Live: /api/live/*, /live/<token>
- Discord bot: container `ops-control-bot` (source copy at workspace ../ops-control-bot, host /opt/ops-control-bot)

## Test keys / auth
- Admin session JWT (github user `exzonom`, valid ~12h from 23:30 UTC 2026-12-28): file `/tmp/opsqa/admin_jwt.txt`.
  Use as cookie `opsroom_admin_session=<jwt>` or add cookie in Playwright for domain `admin.opsroom.live`.
  Do NOT commit the JWT. Mounted allowlist: github exzonom; 3 Discord IDs.
- Dedicated test licence key (7-group new format, pro, 6 seats, 15 flags, expires 2026-12-31):
  `OR-CKAG-A7KA-ZQZQ-CZMX-1R77-BA93-9NV8`  (id lic_af2f58445e7376bb, note "QA OVERNIGHT 2026-12-28 TEST KEY - REVOKE AFTER").
  It is inside the admin list of 59+ licences. At the end of the campaign it must be REVOKED and all its
  activation rows deleted. Record every activation/deactivation you make.
- Minting/revoking test keys: `ssh -i ~/.ssh/oracle_oci oci 'docker exec -i opsroom-admin-api python3 - --db /opt/opsroom-licences/licences.sqlite3 <verb> ...' < opsroom-website/tools/licence_admin.py`
  verbs: issue --plan pro --flags ... --seats 6 --days 1 --note ... ; revoke <key> ; activations <key> ; delete-activation <key> <id>
- OCI backups before DB changes: never edit the live DB by hand except delete-activation of test-key rows.
- Playwright: Python `playwright` installed; use `p.chromium.launch(channel="chrome", headless=True)`. Temp files in /tmp/opsqa/<lane>.

## Rules
- Evidence per lane in `docs/evidence/overnight_2026-12-28/lanes/<lane>.md` + raw artifacts in that folder's `raw/`.
- Every bug: title, severity, area, steps, expected, actual, evidence, cause (file:line), fix, retest result.
- Fix at source in opsroom-website repo (local commit only, only your files; never push). Rebuild/deploy only
  the surface you own: website SPA via `cd opsroom-website && npm run build` then copy dist into container OR use
  repo deploy steps from docs/DEPLOY_WORKFLOW.md; admin via `cd opsroom-website/admin && npm run build` then deploy
  admin/dist to OCI (see docs/DEPLOY_WORKFLOW.md). admin-api Python files: scp to /opt/opsroom-website/admin-api/
  then `cd /opt/opsroom-website && docker compose up -d --no-deps --build admin-api`, check health.
- If a deploy step is unclear, report the bug + patch and tell the lead instead of guessing at production.
- Do not commit to git; the lead commits. Do not touch files owned by another lane.
- State clearly: passed / failed / blocked / read-only. No claims without a command output or screenshot.
