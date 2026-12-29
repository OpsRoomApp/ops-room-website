# DRM round 2, lane DRM-ENFORCE (server-side grant enforcement)

Date: 2026-12-29. Repo: opsroom-website. No commit, push or deploy by this lane.

## What changed

- `admin-api/licence_guard.py`
  - Added `grant_mode()` reading `LICENCE_GRANT_MODE` (`optional` default, `required`, `off`; unknown values fall back to `optional`).
  - Added `_grant_key_ref()` and `_grant_device_hash()` matching the licence service (sha256 of upper key / of device public key text, first 16 hex).
  - Added `_check_grant_token()`: lazy import of `app_licences.verify_grant()` (single source of Ed25519 crypto; no copy in the guard). Any import or call error fails closed as `bad_grant`.
  - Added `verify_grant_payload()`: checks `typ=grant`, `v=1`, `exp > now`, `lid`, `kref`, required flag present in grant flags, Pro for `require_pro`, `dph` equals hash of `X-Device-Public-Key`, and grant `seat` equals the active activation row of that device.
  - `verify()` now selects `seat_index` with the activation rows and, after the existing licence/seat/proof checks:
    - `off`: grant header ignored.
    - `required`: missing grant -> 403 `grant_required`.
    - any grant header present (optional or required): bad signature/format/binding -> 403 `bad_grant`; expired -> 403 `grant_expired`; missing device public key header -> 403 `bad_grant`; device not an active seat -> 403 `not_activated`.
    - On success the returned licence dict gains `grant: {seat, exp}`. No call site changes needed.
  - Module docstring updated with the grant section, header `X-Opsroom-Grant`, modes and error codes.
  - Failure responses go through `_fail_and_record`, so the existing failed-auth rate limiter applies.

No changes were needed in `app_packs.py`, `app_voice.py`, `app_sync.py`, `app_provotes.py` or `app_live.py`: every Pro route already calls `licence_guard.verify(...)`, so all of them enforce the grant with no call-site edit.

## Routes reviewed (guarded vs public)

| Route | Guard | Grant enforced |
|---|---|---|
| `GET /api/packs/download` | `licence_guard.verify(require_pro=True)` | yes |
| `GET /api/packs/manifest`, `/api/packs/ping` | public metadata | no (by design) |
| `GET /api/packs/file/{token}` | signed, expiring URL issued only after guard pass | n/a |
| `GET /api/voice/voices`, `POST /api/voice/tts` | `licence_guard.verify(flags=VOICE_FLAGS)` | yes |
| `POST /api/voice/prewarm`, `GET /api/voice/stats` | `X-Admin-Token` (no licence) | n/a |
| `GET /api/sync/status`, `POST /api/sync/pull`, `POST /api/sync/push` | `licence_guard.verify(flags=(SYNC_FLAG,))` | yes |
| `GET /api/pro/roadmap/me`, `POST /api/pro/roadmap/vote`, `/unvote` | `licence_guard.verify(require_pro=True, require_device_key=True)` | yes |
| `GET /api/pro/roadmap` | public list | no (by design) |
| `POST /api/live/pages`, `/update`, `/stop` | `licence_guard.verify(flags=(LIVE_FLAG,))` | yes |
| `GET /api/live/{token}`, `/live/{token}` | share token capability | n/a |
| openaip / notams / nms / rainviewer / community / public releases | free public data | no (free features must keep working) |
| fo_relay `/api/fo/chat` | own token + live DB check (other lane, not touched) | own path |

## Error codes added

- `403 bad_grant`: bad grant format/signature, wrong licence, wrong device hash, wrong seat, missing device header, or unavailable verifier.
- `403 grant_expired`: grant ttl is over.
- `403 grant_required`: `LICENCE_GRANT_MODE=required` and no grant header.
- `403 flag_off`: required flag is in the server licence but not in the signed grant.
- `403 not_activated`: grant sent for a device with no active seat.

## Modes and rollout

- `LICENCE_GRANT_MODE=optional` (default now): shipped clients that send no grant keep working through the existing key + device proof checks, which still read the live licence row, flag and active seat on every request. A client that sends a grant must send a valid one.
- `LICENCE_GRANT_MODE=required`: set this in OCI `.env` only after the app chat ships grant support and the tester build passes. Until then a patched client cannot forge a grant, but it can still use the legacy header path; the live server checks remain the barrier.

## Tests

New file `admin-api/tests/test_licence_grant.py`, 15 tests, all pass:
- valid grant accepted on `GET /api/voice/voices` and `GET /api/sync/status`; grant fields, ttl <= 900 s;
- valid grant with full device proof headers accepted;
- expired grant -> `grant_expired`;
- tampered payload, tampered signature, garbage, wrong prefix -> `bad_grant`;
- grant from another licence -> `bad_grant`;
- grant for another device (dph mismatch) -> `bad_grant`;
- grant seat mismatch -> `bad_grant`;
- grant without device header -> `bad_grant`;
- grant for deactivated seat -> `not_activated`;
- grant on revoked licence -> `revoked`;
- optional mode legacy call without grant still 200;
- required mode: missing grant -> `grant_required`, valid grant -> 200;
- off mode ignores garbage grant header -> 200;
- `grant_mode()` value handling;
- `verify_grant_payload()` flag/plan/type checks.

Run results (local, Python 3.12, each file run on its own because script-style tests exit the process):
| Test file | Result |
|---|---|
| tests/test_licence_grant.py | 15 passed |
| tests/test_pro_entitlement.py | 20 passed |
| tests/test_app_packs.py | 27 passed |
| tests/test_app_sync_profiles.py | 16 passed |
| tests/test_app_sync_rank.py | 6 passed |
| tests/test_app_voice.py | 41 passed, 1 skipped |
| tests/test_app_licences.py | 22 passed |

## Open / notes for the lead

- `fo_relay.py` still uses its own token + DB check, not `licence_guard`; if grant enforcement should apply to FO chat two-way, that file needs its own grant check in a later step (not owned by this lane).
- Live behaviour was not tested here (no deploy by this lane). The lead should retest with a minted test key: grant via `POST /api/licence/grant`, call `/api/voice/voices` with `X-Opsroom-Grant`, then revoke and clear seats.
- Residual risk: in `optional` mode a patched client can still call Pro routes with key + device proof if it keeps a valid licence key. Set `LICENCE_GRANT_MODE=required` once the app supports grants. The grant is a 5-minute server-signed capability; it cannot stop a client that exports a valid key from a real device.
