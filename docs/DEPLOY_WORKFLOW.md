# Deploy workflow and host-only files

## The one workflow

1. Edit locally on the PC.
2. Commit and push to `main` on GitHub.
3. On OCI: `git pull --ff-only` in `/opt/opsroom-website` and `/opt/ops-control-bot`.
4. Rebuild only the changed service (see below). Never rebuild `opsroom-admin-api`
   while a voice prewarm runs.

## Never drift again

- If a change must be made on OCI only, commit it and push it from OCI the
  same day. Use a local git identity on OCI:
  `git config user.name "exzonom"` and
  `git config user.email "298325233+exzonom@users.noreply.github.com"`.
- Do not leave uncommitted edits in `/opt/opsroom-website`. `app_provotes.py`
  was once untracked while running in the image. It is now in git.
- Do not use `git reset --hard` or `git checkout .` on OCI. They erase
  uncommitted work.

## Host-only files (not in git, by design)

These files hold secrets or per-host settings. They stay on OCI and are never
committed:

| Path | What it is |
|---|---|
| `/opt/opsroom-releases/voice.env` | Azure voice provider keys for the voice relay |
| `/opt/opsroom-releases/pro-page.json` | Pro page settings served at runtime |
| `/opt/opsroom-releases/pricing.json` | Pricing settings served at runtime |
| `/opt/opsroom-website/.env` | Admin API / website secrets (OAuth, JWT, tokens) |
| `/home/opc/opsroom-licences/licences.sqlite3` | Licence, activation and vote SQLite DB (mounted at `/opt/opsroom-licences`) |
| `/home/opc/opsroom-licences/keys/signing.key` | Ed25519 licence signing private key (host only, never in git) |

Licence service env settings on OCI: `LICENCE_OLD_VERIFY_KEYS` (old public
verify keys, optional `@<unix or date>` expiry), `LICENCE_OLD_VERIFY_DAYS`
(default 30), `LICENCE_NONCE_TTL_MINUTES` (default 30), `LICENCE_DEVICE_PROOF`
(`optional` for old app clients, `required` after the app update ships).
The licence admin CLI is tracked in this repo at `tools/licence_admin.py`; keep
it in sync with `/home/opc/opsroom-licences/admin/licence_admin.py` on OCI.

`.gitignore` excludes `.env`, `.env.bak*`, `*.bak`, `*.pre_*.bak`,
`__pycache__/`, `*.pyc` and `.freebuff/`.

## Rebuild commands (only when no prewarm is running)

- Website + admin API: `cd /opt/opsroom-website && docker compose up -d --build`
- Bot: `cd /opt/ops-control-bot && docker compose up -d --build bot`
- Check first that no prewarm runs:
  `ps aux | grep -i prewarm | grep -v grep`
