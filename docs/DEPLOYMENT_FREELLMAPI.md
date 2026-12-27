# FreeLLMAPI deployment (private, own container)

FreeLLMAPI is the OPS ROOM LLM gateway. It runs on OCI as its own container in
its own folder and is never exposed to the internet. Only the admin-api FO
relay talks to it, over the private Docker network or loopback on the host.

## Layout on OCI

| Item | Value |
|---|---|
| Folder | `/opt/opsroom-freellmapi` (only `docker-compose.yml`, `README.md`, `.env`) |
| Image | `ghcr.io/tashfeenahmed/freellmapi:v0.16.88` (pinned) |
| Container | `opsroom-freellmapi` |
| Host port | `127.0.0.1:3001` only (not `0.0.0.0`) |
| Named volume | `freellmapi-data` -> `/app/server/data` (SQLite `freeapi.db`) |
| Network | `opsroom-website_opsroom-net` (external), DNS name `opsroom-freellmapi` |
| Restart | `restart: unless-stopped`; `docker.service` is enabled on boot |
| Host `.env` | `ENCRYPTION_KEY` (64 hex, generated once), `PORT=3001`, `HOST_BIND=127.0.0.1`; chmod `600` |
| Secrets | None committed. Provider keys are pasted in the dashboard by the owner and encrypted at rest with `ENCRYPTION_KEY`. |

The admin-api container reaches the gateway at
`http://opsroom-freellmapi:3001/v1` over the private `opsroom-net` bridge. On
the OCI host itself the base URL is `http://127.0.0.1:3001/v1`. Neither path is
reachable from the public internet.

## Deploy / update

Files live in `opsroom-website/deploy/freellmapi/`. On OCI:

```bash
ssh oci
# one-time, if the folder does not exist yet:
sudo install -d -o opc -g opc /opt/opsroom-freellmapi
# copy deploy/freellmapi/{docker-compose.yml,install.sh,README.md} into /opt/opsroom-freellmapi
cd /opt/opsroom-freellmapi
bash install.sh
```

`install.sh` keeps an existing `.env`, creates it once with a fresh
`ENCRYPTION_KEY` (umask 077, chmod 600), pulls the pinned image and runs
`docker compose up -d`. It never prints the key and never restarts other
containers.

## Verify

```bash
ssh oci 'docker ps --filter name=^/opsroom-freellmapi$ --format "{{.Names}} {{.Image}} {{.Status}} {{.Ports}}"; \
  docker inspect opsroom-freellmapi --format "restart={{.HostConfig.RestartPolicy.Name}} volume={{range .Mounts}}{{.Name}}:{{.Destination}} {{end}}"; \
  ss -ltn | grep :3001; \
  curl -s http://127.0.0.1:3001/api/ping; echo; \
  curl -s http://127.0.0.1:3001/livez; echo; \
  docker exec opsroom-admin-api python -c "import urllib.request; print(urllib.request.urlopen(\"http://opsroom-freellmapi:3001/api/ping\", timeout=3).read().decode())"'
```

Expected: container `opsroom-freellmapi` healthy, port `127.0.0.1:3001` only,
`/api/ping` returns `{"status":"ok",...}`, `/livez` returns `{"status":"ok",...}`.
`/api/auth/status` reports `needsSetup:true` until the owner creates the
dashboard account. `/readyz` may already report ready for built-in keyless
upstreams; the Cerebras and OpenRouter keys are still added by the owner in the
dashboard.

## Open the dashboard privately (SSH tunnel, no public admin page)

The dashboard is not reverse-proxied and not exposed. On the local PC:

```bash
ssh -N -L 3001:127.0.0.1:3001 oci
```

Keep that terminal open. Then open `http://localhost:3001` in the browser.

If the dashboard asks for a first-run setup code, read it on OCI:

```bash
ssh oci 'cd /opt/opsroom-freellmapi && docker compose logs freellmapi | grep -i "setup code"'
```

Create the dashboard account, open **Keys**, paste the Cerebras and OpenRouter
keys, reorder the fallback chain, and copy the unified `freellmapi-...` key
from the Keys page header. Paste that unified key into the admin panel
**Server → Keys → FO_LLM_API_KEY** (or the host `.env`) and restart
`opsroom-admin-api`. Do not put the key in chat, git, code or logs.

## Operations

```bash
ssh oci 'cd /opt/opsroom-freellmapi && docker compose logs --tail=100 freellmapi'
ssh oci 'cd /opt/opsroom-freellmapi && docker compose restart freellmapi'
ssh oci 'cd /opt/opsroom-freellmapi && docker compose pull && docker compose up -d'
```

Backup: back up `/opt/opsroom-freellmapi/.env` (chmod 600) and the volume
`freellmapi-data`. Keep both together; without the same `ENCRYPTION_KEY` the
provider keys in the database cannot be decrypted.

## What the FO relay uses

- `FO_LLM_BASE_URL=http://opsroom-freellmapi:3001/v1` in the admin-api container
  (default code value `http://127.0.0.1:3001/v1`, model `auto`).
- `FO_LLM_API_KEY` = the unified `freellmapi-...` key. It stays only in the
  admin-api container environment (from the host `.env`) and is never returned
  to the app or admin UI.
- Admin panel usage reads `GET /v1/usage` and `GET /v1/providers` with that
  unified key: requests, tokens, which provider served, and which providers are
  rate-limited, invalid or failing.
- Real-key FO relay auth reads `FO_RELAY_PUBLIC_KEYS` (the active public key
  from `https://admin.opsroom.live/api/licence/public-keys`; public, not secret)
  from the admin-api container env. Add it to `/opt/opsroom-website/.env` before
  restarting admin-api. Without it, signed Pro tokens cannot be verified and the
  relay returns `auth_not_configured`; the app falls back quietly to one-way
  chatter.
- Public `/api/fo/` is proxied by `opsroom-website/nginx.conf` (unbuffered SSE,
  `access_log off`). Admin `/api/server/` already goes through the admin
  subdomain `/api/` proxy.
