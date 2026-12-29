# Lane DRM-ADMIN: admin licensing view for DRM round 2

Status: code, tests and build complete locally. Not committed, not deployed (the lead
commits, pushes, pulls on OCI, rebuilds and then runs the retest script).

## Files changed (only these)

- `admin-api/licenses.py`
- `admin/src/pages/Licensing.jsx`
- `admin-api/tests/test_licence_hardening.py` (AdminPanelTests only)
- `docs/evidence/overnight_2026-12-28/lanes/drm_admin.md`
- `docs/evidence/overnight_2026-12-28/lanes/raw/drm_admin/retest.py`

## API contract (admin session required on every route)

- `GET /api/licenses` list rows now include:
  - `key_masked`, `ref` (no full `key` field, same as before)
  - `revoke_reason` (string, from `licences.revoke_reason`; empty string if column missing or not revoked)
  - `revoked_at` (ISO string or null, from `licences.revoked_at`; empty if column missing)
  - `alerts_breakdown` ({kind: count} in the last 7 days from `licence_alerts`; {} when none)
  - `flagged` (true when total alerts > 0) and `alerts` (total in the last 7 days)
  - The list does 1 grouped query for alert counts and 1 grouped query for active
    activation counts, not one query per key. It reads `PRAGMA table_info(licences)`
    and only selects `revoke_reason` / `revoked_at` when those columns exist, so it
    works before and after the DRM-CORE migration.
- `POST /api/licenses/revoke` body `{ref, reason?}`:
  - `reason` is cleaned to `[A-Za-z0-9_.:-]`, max 40 chars, default `admin` (invalid
    input is cleaned, not rejected). Stored in `licences.revoke_reason` with
    `licences.revoked_at = now` when the columns exist.
  - Response: `{"ok": true, "license": {"ref", "key_masked", "status": "revoked", "revoke_reason"}}`.
    Never returns the full key.
  - Store keys (JSON file): sets `revoke_reason` and `revoked_at` on the entry too.
- `POST /api/licenses/extend` response now also carries `revoke_reason` (empty when none).
- `GET /api/licenses/telemetry?limit=50`:
  - 401 without admin session. `limit` clamped 1..200.
  - Reads `app_licences.telemetry_summary(limit=...)` when the core module exposes it;
    a missing helper, a missing table or any sqlite error returns `{"ok": true, "rows": []}`.
  - `rows`: `[{key_masked, ref, licence_id, kind, code, app_version, count, last_at}]`.
    Full keys are never returned. The core helper returns `licence_key_masked` + ISO
    `last_at`; the endpoint resolves `ref`/`licence_id` by matching the masked form
    against the licence list and passes ISO timestamps through. It also accepts the
    raw `licence_key` shape used in unit tests.
- Tested against the DRM-CORE `app_licences.py` as it stands locally now
  (`revoke_reason`, `revoked_at`, `attest_counter`, `last_attest_at`,
  `licence_challenges`, `licence_telemetry`, `telemetry_summary` present).

## Licensing page (admin/src/pages/Licensing.jsx)

- Fifth tab `Client reports` next to All / Active / Expired / Revoked (uses the existing
  Tabs component; the search box hides on that tab). Table columns: Key (masked), Kind
  (badge; tamper/integrity/debugger/hook red, clock/crash warn), Code, App version,
  Count, Last seen. Empty state: "No tamper or crash reports". Loads from
  `/api/licenses/telemetry?limit=50` on mount and shows its own error state with Retry.
- Rows: `flagged` badge stays; each entry in `alerts_breakdown` shows a compact badge
  `kind count` (red for tamper, auto_revoked, verify_storm; warn otherwise) with a
  title tooltip "kind: N in the last 7 days".
- Revoked rows show the revoke reason under the status badge (falls back to `admin`).
- Show/Hide reveal by ref, search, Extend and Revoke are unchanged.
- No em dashes or en dashes in the file (checked with a Python count: 0).

## Tests and build

- `cd opsroom-website/admin-api && python -m pytest tests/test_licence_hardening.py -q`
  -> 20 passed (was 17; added reason cleaning, alert breakdown, telemetry auth/shape,
  telemetry with the real masked/ISO helper shape, missing-table tolerance, revoke
  reason stored + listed + default).
- `cd opsroom-website/admin && npm run build` -> built OK.
- No em/en dash in `licenses.py`, `Licensing.jsx`, test file (0 each).

## Not done yet (for the lead)

- Live retest: run `python opsroom-website/docs/evidence/overnight_2026-12-28/lanes/raw/drm_admin/retest.py`
  after deploy (uses the admin cookie in `%TEMP%/opsqa/admin_jwt.txt` or
  `/tmp/opsqa/admin_jwt.txt`). It opens /licensing at 1440 and 390, checks masked
  keys, tabs including Client reports, Show/Hide, Revoke tab, console errors,
  em/en dash and overflow, and writes screenshots + `retest_result.json` next to the
  script. It changes no licence data.
- The core helper's `telemetry_summary` returns masked keys only; the endpoint
  resolves `ref` by masked-key match. If two licences ever share the same last-4,
  one row's `ref` would be empty; `key_masked` is still correct. Core could return
  `ref` directly later if wanted.
