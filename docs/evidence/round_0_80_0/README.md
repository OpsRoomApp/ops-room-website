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

## Not done / limits

- No real LLM key was added and no real provider call was made. End-to-end
  two-way chat is proven with a local mock FreeLLMAPI HTTP server only.
- The owner must create the FreeLLMAPI dashboard account, paste Cerebras and
  OpenRouter keys, copy the unified key to Server -> FO_LLM_API_KEY, and restart
  `opsroom-admin-api`.
- Restart all and self-restart are covered by API tests/mocks; live restart was
  tested only for `opsroom-freellmapi`.
- Admin dist was copied into the running container; it is not persisted in the
  website image until the next deliberate website rebuild (not done this round).
- Public website pages and local Pro copy were not published or changed.
