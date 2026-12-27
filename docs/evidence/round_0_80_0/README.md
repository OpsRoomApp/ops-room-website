# Round 0.80 evidence - FreeLLMAPI, FO relay, Admin Server page

Date: 2026-12-27 (UTC).

## Deployed on OCI

- FreeLLMAPI: container `opsroom-freellmapi`, image
  `ghcr.io/tashfeenahmed/freellmapi:v0.16.88`, status healthy.
  - Own folder `/opt/opsroom-freellmapi` (compose + host `.env` mode `600`).
  - Host port `127.0.0.1:3001` only; named volume `freellmapi-data` at
    `/app/server/data`; restart policy `unless-stopped`; Docker enabled on boot.
  - Joined external Docker network `opsroom-website_opsroom-net`; admin-api
    reaches it at `http://opsroom-freellmapi:3001/v1`.
  - `/api/ping` and `/livez` return ok. `/api/auth/status` reports
    `needsSetup:true` until the owner creates the dashboard account and adds
    provider keys. No provider key was added by this round.
- Admin API: `opsroom-admin-api` rebuilt and recreated only, status healthy.
  `docker-compose.yml` mounts `/opt/opsroom-website/.env`, the backup directory
  `/home/opc/opsroom-env-backups` and `/var/run/docker.sock`.
- Public relay route `https://opsroom.live/api/fo/` added to `nginx.conf` and
  nginx reloaded without rebuilding the public website container.
- Admin Server page built (`admin/dist`) and copied into the running
  `opsroom-website` container at `/usr/share/nginx/html/admin/`. The public
  website container was not recreated and Pro copy stayed local/uncommitted.
- `FO_RELAY_PUBLIC_KEYS` (active licence public key, public value) and
  `FO_LLM_BASE_URL=http://opsroom-freellmapi:3001/v1` were added to the host
  `.env` after a timestamped backup. `FO_LLM_API_KEY` stays empty until the
  owner creates the FreeLLMAPI dashboard account and pastes the unified key on
  Server -> FO_LLM_API_KEY.

## Private FreeLLMAPI dashboard

```bash
ssh -N -L 3001:127.0.0.1:3001 oci
```

Open `http://localhost:3001`. If the first-run setup code is asked for:

```bash
ssh oci 'cd /opt/opsroom-freellmapi && docker compose logs freellmapi | grep -i "setup code"'
```

Create the dashboard account, add the Cerebras and OpenRouter keys on Keys,
then copy the unified `freellmapi-...` key into the admin panel Server page
(`FO_LLM_API_KEY`) and restart `opsroom-admin-api`. Never paste the key into
chat, git, code or logs.

## FO relay

- Endpoints: `GET /api/fo/health`, `GET /api/fo/status`,
  `POST /api/fo/chat` (JSON or SSE).
- Default base URL `http://127.0.0.1:3001/v1` in code; deployed override
  `http://opsroom-freellmapi:3001/v1`; model `auto`; timeout `3 s`; per-licence
  daily cap `150`; two-sentence cap; clean `503 not_configured` when the key is
  missing, `504 upstream_timeout`, `502 upstream_unavailable`, `429 daily_cap`.
- Live checks (`deployed_routes.txt`): `/api/fo/health` returns HTTP 200 with
  `configured:false`, `upstream_reachable:true`, `upstream_ready:true`,
  `base_url_host:"opsroom-freellmapi:3001"`; `/api/fo/status` returns HTTP 200
  with `available:false`, `auth_required:true`; POST without a Pro token returns
  clean HTTP 401 `token_required`.
- Admin Server API `/api/server/status` returns HTTP 401 without an admin
  session.

## Admin Server page evidence

- Screenshots (real deployed admin panel, real admin session):
  - `server_page_deployed.png` - 8 env keys masked (last 4 only), restart
    buttons for 7 whitelisted OPS ROOM containers, Restart all, last restart
    result/time.
  - `server_page_saved.png` - safe real edit of FreeLLMAPI URL through the page,
    backup filename shown, no full secret shown.
  - `server_page_usage_sample.png` - read-only usage/provider block rendering.
    Marked `usage_sample_mock:true` in `server_page_proof.json`: usage payload
    was mocked to show `rate_limited` / `failing` providers; keys/status are real.
    Live usage currently shows "FreeLLMAPI key is not configured on the server"
    until the owner adds `FO_LLM_API_KEY`.
- `server_page_proof.json`: 8 key rows, masked values only, 0 console errors.
- Real live restart test through the admin API:
  `POST /api/server/restart/opsroom-freellmapi` -> `{ok:true, message:"Restarted"...}`;
  container came back healthy; `last_restart` shown as ok with time
  `2026-12-27T22:37:52+00:00`.
- Safe env edit created backups (`.env.bak.20261227T223504Z`,
  `...223619Z`, `...223805Z`, mode `600`) and audit lines with user `exzonom`,
  key `FO_LLM_BASE_URL`, backup name and UTC time only; no secret values.
  `.env` remains mode `600`.
- `pytest_backend.txt`: 147 passed, 1 skipped across FO relay, Server admin,
  Stripe, licence/backfill, voice and packs tests. New tests: `test_fo_relay.py`
  25 passed; `test_server_admin.py` 10 passed.

## Follow-up: protected FreeLLMAPI dashboard and provider manager (still 2026-12-27)

- Dashboard path: `https://admin.opsroom.live/freellmapi/`. Nginx forwards the
  prefix to admin-api; admin-api checks the admin session before any upstream
  call. Logged-out browser navigation gets `302 /login`; logged-out API/assets
  get `401` JSON. No public port was added; FreeLLMAPI stays on
  `127.0.0.1:3001` and `opsroom.live/freellmapi/` is only the public website SPA.
- admin-api holds its own private FreeLLMAPI dashboard session (stored mode 600
  at `/opt/opsroom-backups/freellmapi-session.json`) and injects it upstream.
  It rewrites root asset/API paths, React Router basename, lazy chunk base,
  redirects and cookie paths; responses are `no-store`; rate limit default 600
  proxied requests/min per admin+IP.
- One-time setup was completed live through `POST /api/server/freellmapi/setup`
  with no setup code typed: admin-api read the `First-run setup code:` line from
  the `opsroom-freellmapi` container logs through the Docker socket. It created
  the private generated dashboard account; no password/token is in API output,
  logs or evidence.
- Server page now has a **FreeLLMAPI providers** section: core providers
  (Cerebras, OpenRouter, NVIDIA, Cloudflare), keyless providers, masked key rows,
  add/replace key, enable/disable, unified key show-once/copy, and the one-click
  **Use as FO_LLM_API_KEY and restart admin-api** action.
- Live unified-key action wrote `FO_LLM_API_KEY` to the host `.env` (backup
  `.env.bak.20261227T231024Z`, mode 600), audited without the value and
  requested admin-api restart. Relay and usage read `FO_LLM_API_KEY` and
  `FO_LLM_BASE_URL` from the mounted host `.env`, because Docker restart keeps
  old container env; relay health now returns `configured:true`, usage returns
  `ok:true` with 9 healthy keyless providers, 0 requests, 0 tokens.
- Live reveal was checked: full key returned only on explicit admin POST with
  `Cache-Control: no-store`, never logged; status stays masked `••••••••9ee4`.
- Provider key add/replace/toggle, setup code paths, unauth blocking, proxy
  rewriting/cookies/redirects/rate limit are proven by 11 new tests in
  `tests/test_freellmapi_admin.py`. Broader relevant tests: 158 passed, 1 skipped
  (`pytest_backend_round080_followup.txt`).
- Evidence: `freellmapi_dashboard_proxied.png`, `freellmapi_dashboard_keys_proxied.png`,
  `freellmapi_logged_out_login.png`, `freellmapi_dashboard_proof.json`,
  `freellmapi_live_checks.json`, updated `server_page_deployed.png`.
- Safety note: the browser talks only to admin.opsroom.live over HTTPS with the
  admin session; provider keys are typed into the admin page, sent to admin-api
  and then server-to-server to FreeLLMAPI, never in URLs/history/logs. The full
  unified key is returned only on the explicit admin reveal/copy action; all
  other responses/audit lines show masked/last-4 values. The Docker socket is
  already trusted by the admin-api container; the admin login is the only gate
  to `/freellmapi/` and `/api/server/freellmapi/*`.

## Not done / limits

- No Cerebras/OpenRouter/NVIDIA/Cloudflare provider key was added (the owner
  adds his own keys in Admin -> Server -> FreeLLMAPI providers). Real-key
  two-way chat is therefore not yet tested with those providers; the 9 keyless
  providers are enabled and healthy in FreeLLMAPI.
- Provider key add/replace/toggle is covered by tests against a mock FreeLLMAPI
  server; only setup, unified key use/reveal, dashboard proxy and usage were
  exercised live on OCI. A fake key was not saved to production.
- Restart all and self-restart are covered by API tests/mocks; live self-restart
  was exercised by the unified-key action (admin-api back healthy in 2 s).
- Admin dist was copied into the running container; it is not persisted in the
  website image until the next deliberate website rebuild (not done this round).
- Public website pages and local Pro copy were not published or changed.
- `.env` backups/audit/session files are mode 600 owned by root inside the
  mounted host backup directory; reading them directly as host `opc` needs root.
