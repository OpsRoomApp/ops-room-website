# Admin UI screenshot harness

Takes repeatable before/after screenshots of the OPS ROOM admin SPA without
touching OCI, OAuth or a real database.

## Files

- `mock_api.py` — local mock of every `/api/...` endpoint the admin pages call
  (realistic fake data). Listens on `127.0.0.1:8000`.
- `capture.mjs` — Playwright script. Captures each route at 1440x900 and
  390x844 into the `--out` folder as `<route>-<width>.png`.

## Prerequisites

- Node 20+ (`node`, `npm`) and Python 3.10+ (`python`).
- Playwright once in this folder (node_modules is git-ignored):
  `npm i playwright`
  The script uses the installed Microsoft Edge (`channel: 'msedge'`) so no
  browser download is needed. On a machine without Edge, change the channel in
  `capture.mjs` to `'chromium'` after `npx playwright install chromium`.

## Run

Terminal 1 — mock API:

```bash
python scripts/admin_ui/mock_api.py
```

Terminal 2 — admin dev server (port 5174, proxies `/api` to 8000):

```bash
cd admin
npm install
npm run dev -- --host 127.0.0.1
```

Terminal 3 — screenshots:

```bash
cd scripts/admin_ui
npm i playwright
node capture.mjs --out ../docs/admin-ui/evidence/after
```

Useful flags:

```bash
node capture.mjs --out /tmp/shots --routes dashboard,licensing --widths 1440,390
node capture.mjs --out /tmp/shots --no-full-page
```

## Notes

- The mock returns `authenticated: true` for `/api/auth/session` so protected
  routes render. For the `login` capture the script sets the cookie
  `mock_anon=1`, which makes the mock answer `authenticated: false`.
- Each route is loaded via the SPA router after the first page load, so the
  session check is done once and the requested path is rendered directly.
- Evidence folders:
  - `docs/admin-ui/evidence/before/` — original UI.
  - `docs/admin-ui/evidence/after/` — redesigned UI.
- This harness never contacts OCI and never writes to the admin API.
