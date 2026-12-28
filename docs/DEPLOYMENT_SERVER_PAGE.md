# Admin Server page (round 0.80)

The admin panel Server page (`/server`, behind admin login) manages the OPS ROOM
server env keys, restarts OPS ROOM containers by exact name, and shows
FreeLLMAPI usage. Backend: `admin-api/server_admin.py`. Tests:
`admin-api/tests/test_server_admin.py`.

## Host files and mounts (admin-api)

`docker-compose.yml` mounts these into `opsroom-admin-api`:

| Host path | Container path | Purpose |
| --- | --- | --- |
| `/opt/opsroom-website/.env` | `/host-opsroom/.env` | Server env keys edited by the Server page (single-file bind mount, written in place) |
| `/home/opc/opsroom-env-backups` | `/opt/opsroom-backups` | Timestamped `.env` backups, audit log and last restart result (host directory, mode 700) |
| `/var/run/docker.sock` | `/var/run/docker.sock` | Docker Engine API only for the whitelisted container restarts |

Before starting the admin-api container on OCI:

```bash
mkdir -p /home/opc/opsroom-env-backups && chmod 700 /home/opc/opsroom-env-backups
chmod 600 /opt/opsroom-website/.env
```

The env file stays permissions `600` after every edit. Each edit first writes
`.env.bak.YYYYmmddTHHMMSSZ` (mode `600`) in `/home/opc/opsroom-env-backups`.

## Env keys shown and editable

Only these names are managed and returned (masked, last 4; values shorter than
8 characters are fully masked):

- `STRIPE_SECRET_KEY`, `STRIPE_TEST_SECRET_KEY` (optional, for the Billing test card), `STRIPE_WEBHOOK_SECRET`
- `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION`
- `ASSEMBLYAI_API_KEY`
- `RESEND_API_KEY`
- `FO_LLM_API_KEY` (the FreeLLMAPI unified key)
- `FO_LLM_BASE_URL` (label "FreeLLMAPI URL")

API routes (all require the admin session):

- `GET /api/server/status` - masked key list, `restart_needed`, whitelist and
  last restart result/time.
- `PUT /api/server/keys/{name}` body `{"value": "..."}` - validates the key
  name/value, writes `/host-opsroom/.env` in place, makes the backup, appends an
  audit entry and returns the masked key, backup filename and `restart_needed`.
  No full secret is returned. Newlines and control characters are rejected.
- `POST /api/server/restart/{container}` and `POST /api/server/restart-all`
- `GET /api/server/usage` - read-only FreeLLMAPI usage and provider status.

`restart_needed` compares the file value with the running process env, so it
clears after the container restarts with the new `.env`.

Audit: every edit appends a JSON line to `SERVER_AUDIT_LOG`
(`/opt/opsroom-backups/server-audit.jsonl`) with action, admin user (`sub`),
UTC time, key name and backup filename only. Secret values are never logged.

## Restart whitelist

Exact names only:

`opsroom-website`, `opsroom-freellmapi`, `opsroom-umami`, `opsroom-umami-db`,
`opsroom-stt-relay`, `ops-control-bot`, `opsroom-admin-api`.

Anything else (for example `cleareddirect-backend`, `cleareddirect-whisper` or
any name with extra characters) is refused with HTTP 400 `container_not_allowed`
before any Docker call. Restarts use `POST /containers/{name}/restart?t=10` over
the unix socket. `opsroom-admin-api` restarts itself after the response is sent
and is last in Restart all; its pending record is reconciled to `ok` on the next
status call after it comes back. Last result/time is stored in
`SERVER_STATUS_FILE` (`/opt/opsroom-backups/server-restart.json`).

## FreeLLMAPI usage block

`GET /api/server/usage` uses `FO_LLM_API_KEY` and `FO_LLM_BASE_URL` server-side
(never returned) to call FreeLLMAPI `GET /v1/usage` and `GET /v1/providers` with
a 2.5 s timeout. It returns requests, tokens, month/reset time, per-platform
usage, and provider health (`healthy`, `rate_limited`, `invalid`, `unknown`,
`last_error`, `resume_at`, remaining percentage). If the key is missing the
response is `free_llm_not_configured`; if FreeLLMAPI is down it is
`free_llm_unreachable`. No crash, no key material in the response.

`FO_LLM_BASE_URL` defaults in compose to `http://opsroom-freellmapi:3001/v1`
(the private compose network) while FreeLLMAPI's host port stays
`127.0.0.1:3001` for the SSH tunnel. In `server_admin.py` the fallback default is
`http://127.0.0.1:3001/v1`.

## FreeLLMAPI providers and private dashboard (round 0.80 follow-up)

Backend: `admin-api/freellmapi_admin.py`. Tests:
`admin-api/tests/test_freellmapi_admin.py`. The FreeLLMAPI container stays on
`127.0.0.1:3001`; there is no new public port.

All routes below require the normal admin session (`verify_session`) and are
served only through `admin.opsroom.live`:

- `GET /api/server/freellmapi/status` - setup state, masked unified key (last 4),
  managed provider list and masked key rows. Full keys are never returned.
- `POST /api/server/freellmapi/setup` body `{"setup_code": "..."}` (optional) -
  completes FreeLLMAPI first-run setup server-side. If the code is omitted,
  admin-api reads the one-time `First-run setup code:` line from the
  `opsroom-freellmapi` container logs through the Docker socket. It creates a
  private generated dashboard account and saves the session in
  `/opt/opsroom-backups/freellmapi-session.json` (mode 600, never returned).
- `POST /api/server/freellmapi/providers/{platform}/key` body `{"key": "..."}` -
  adds a key (`POST /api/keys`) or replaces the first key for that platform
  (`PATCH /api/keys/{id}` with `{key}`) through FreeLLMAPI. Only core providers
  (`cerebras`, `openrouter`, `nvidia`, `cloudflare`) and keyless providers are
  allowed. Responses and audit logs contain only masked/last-4 values.
- `POST /api/server/freellmapi/providers/{platform}/toggle` body
  `{"enabled": true|false}` - toggles all keys for the platform
  (`PATCH /api/keys/platform/{platform}`). A keyless provider with no row is
  enabled by `POST /api/keys` with `{platform}`. A keyed provider needs a key
  first.
- `POST /api/server/freellmapi/unified-key/reveal` - explicit one-time show/copy
  action; returns the unified key with `Cache-Control: no-store`. Status and
  logs stay masked. Rate limited to 10/min per admin.
- `POST /api/server/freellmapi/use-unified-key` - fetches the unified key
  server-side, writes `FO_LLM_API_KEY` to the host `.env` (timestamped backup,
  mode 600), audits the edit without the value, and requests an admin-api
  self-restart. The key is absent from the response.

FreeLLMAPI v0.16.88 endpoints used (verified in the container):
`GET /api/auth/status`, `POST /api/auth/setup`, `POST /api/auth/login`,
`GET /api/keys/providers`, `GET /api/keys`, `POST /api/keys`,
`PATCH /api/keys/{id}`, `PATCH /api/keys/platform/{platform}`,
`GET /api/settings/api-key`.

### Dashboard proxy

The dashboard is at `https://admin.opsroom.live/freellmapi/`.

- Nginx forwards `^~ /freellmapi/` to `admin-api:8000`; admin-api checks the
  admin session cookie before any upstream call. Logged-out browser navigation
  gets `302 /login` (the admin login); logged-out API calls get `401` JSON. No
  upstream request is made without a valid admin session.
- Admin-api injects its own server-side FreeLLMAPI dashboard session token as
  `Authorization: Bearer ...`; the browser never needs a FreeLLMAPI login. If
  the token is missing and setup is not done, navigation redirects to `/server`.
- Root paths in HTML/JS/CSS (`/assets/`, `/api/`, `/v1/`, `/favicon.svg`,
  `/icons.svg`) are rewritten to `/freellmapi/...`; upstream redirects and
  `Set-Cookie` paths are rewritten; cookies are not forwarded; responses are
  `Cache-Control: no-store`. FreeLLMAPI has no WebSocket routes in v0.16.88;
  nginx still forwards `Upgrade`/`Connection` headers in case one is added.
- Rate limit: `FREELLMAPI_PROXY_RATE_LIMIT_PER_MIN` (default 600 per admin+IP);
  provider/setup/reveal actions share a 60/min per admin limit (reveal 10/min).

## Compose additions (admin-api)

Environment: `ASSEMBLYAI_API_KEY`, `FO_LLM_API_KEY`, `FO_LLM_BASE_URL`,
`FO_LLM_MODEL`, `FO_LLM_TIMEOUT_SECONDS`, `FO_LLM_DAILY_CAP_PER_LICENCE`,
`FO_LLM_USAGE_DB`, `FO_RELAY_PUBLIC_KEYS`, `FO_RELAY_REQUIRE_AUTH`,
`FO_RELAY_TRUST_PROXY`, `SERVER_ENV_FILE`, `SERVER_BACKUP_DIR`,
`SERVER_AUDIT_LOG`, `SERVER_STATUS_FILE`, `SERVER_DOCKER_SOCKET`,
`FREELLMAPI_SESSION_FILE`, `FREELLMAPI_ADMIN_EMAIL`, `FREELLMAPI_CONTAINER`,
`FREELLMAPI_PROXY_RATE_LIMIT_PER_MIN`.

## Security notes

- The Docker socket gives the admin-api container Docker control. Keep the
  container trusted and reachable only through nginx on `admin.opsroom.live`;
  the app-level whitelist is enforced before every Docker call.
- The backup directory is mode `700`; backups and audit logs are mode `600`.
- The Server page is behind the normal admin login (`verify_session`); without a
  valid session every route returns 401.
- `FO_LLM_API_KEY` is the FreeLLMAPI unified key only. It lives in the server
  `.env`/container env, never in the desktop app or admin responses.

## Deploy notes

- `git pull --ff-only` in `/opt/opsroom-website`, then create the backup dir
  (`mkdir -p /home/opc/opsroom-env-backups && chmod 700 /home/opc/opsroom-env-backups`) and rebuild only
  `admin-api`: `docker compose build admin-api && docker compose up -d --no-deps admin-api`.
- Public `/api/fo/` and admin `/api/server/` are proxied by `nginx.conf`. Reload
  nginx config without rebuilding the public website:
  `docker cp /opt/opsroom-website/nginx.conf opsroom-website:/etc/nginx/conf.d/default.conf && docker exec opsroom-website nginx -t && docker exec opsroom-website nginx -s reload`.
- `admin/dist` is gitignored; copy the built admin bundle into the running
  `opsroom-website` container (`/usr/share/nginx/html/admin/`) or rebuild the
  image later. Do not rebuild the public website container for this round.
- Real-key FO relay auth needs the licence public key in `.env`:
  `FO_RELAY_PUBLIC_KEYS=<active public_key from https://admin.opsroom.live/api/licence/public-keys>`.

## Test

```bash
cd admin-api && python -m pytest tests/test_server_admin.py -q
```
