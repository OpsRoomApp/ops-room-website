# FreeLLMAPI (OPS ROOM private LLM gateway)

This folder deploys FreeLLMAPI as its own Docker Compose stack in
`/opt/opsroom-freellmapi` on OCI. It does not modify, restart or share files
with any other project.

- Image: `ghcr.io/tashfeenahmed/freellmapi:v0.16.88` (pinned release)
- Container: `opsroom-freellmapi`
- Host port: `127.0.0.1:3001` only (never public)
- Data: named Docker volume `freellmapi-data` at `/app/server/data`
- Restart policy: `unless-stopped` (Docker is enabled on boot)
- Private network: `opsroom-website_opsroom-net`, so the admin-api relay reaches
  `http://opsroom-freellmapi:3001/v1` without exposing the dashboard.
- Host-only `.env`: `ENCRYPTION_KEY` generated once with `openssl rand -hex 32`,
  `PORT=3001`, `HOST_BIND=127.0.0.1`; permissions `600`. Keep `.env` and the
  volume together when upgrading, or provider keys cannot be decrypted.

## Install / update

Create the folder once if needed (`sudo install -d -o opc -g opc /opt/opsroom-freellmapi`),
copy this folder to `/opt/opsroom-freellmapi` on OCI and run:

```bash
cd /opt/opsroom-freellmapi
bash install.sh
```

## Private dashboard (SSH tunnel)

On the local PC:

```bash
ssh -N -L 3001:127.0.0.1:3001 oci
```

Leave that window open, then open `http://localhost:3001` in a browser.
The first visit asks for a setup code. Read it on OCI:

```bash
ssh oci 'cd /opt/opsroom-freellmapi && docker compose logs freellmapi | grep -i "setup code"'
```

Create the dashboard account, paste the Cerebras and OpenRouter keys on the
**Keys** page, then copy the unified `freellmapi-...` key from the Keys page
header into the admin panel Server page (`FO_LLM_API_KEY`). Do not put that key
in code, chat, git or logs.
