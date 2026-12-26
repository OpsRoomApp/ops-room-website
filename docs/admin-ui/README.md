# Admin UI evidence

Screenshots prove each admin UI round before and after the change.

## Layout

```
docs/admin-ui/evidence/
  before/    original crowded UI
  after/     redesigned UI
```

Each folder has 18 routes x 2 widths = 36 PNGs:
`<slug>-1440.png` (1440x900) and `<slug>-390.png` (390x844).

## Routes and slugs

| Slug | Route | Page |
|---|---|---|
| dashboard | `/` | Dashboard |
| login | `/login` | Login |
| analytics | `/analytics` | Analytics |
| releases | `/releases` | Releases |
| upload | `/upload` | Upload |
| health | `/health` | Health |
| pricing | `/pricing` | Pricing |
| licensing | `/licensing` | Licensing |
| roadmap | `/roadmap` | Roadmap |
| discord | `/discord` | Discord admin |
| discord-users | `/discord-users` | Discord users |
| beta-testers | `/beta-testers` | Beta testers |
| discord-audit | `/discord-audit` | Discord audit |
| audit | `/audit` | Audit log |
| support | `/support` | Support |
| bug-reports | `/bug-reports` | Bug reports |
| support-requests | `/support-requests` | Support requests |
| feedback | `/feedback` | Feedback |

## Rerun

From `opsroom-website/`:

1. Start the mock API (terminal 1):
   `python scripts/admin_ui/mock_api.py` (listens on `127.0.0.1:8000`)
2. Start the admin dev server (terminal 2):
   `cd admin && npm install && npm run dev -- --host 127.0.0.1` (port 5174)
3. Take screenshots (terminal 3):
   ```bash
   cd scripts/admin_ui
   npm i playwright          # once; uses installed Edge, no browser download
   node capture.mjs --out ../docs/admin-ui/evidence/after
   ```

Useful flags: `--routes dashboard,licensing --widths 1440,390`,
`--no-full-page`, `--base-url http://127.0.0.1:5174`.

The harness never contacts OCI or the real API. See
`scripts/admin_ui/README.md` for details.
