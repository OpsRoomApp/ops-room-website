# Round 3, lane STORM + FO GRANT

Date: 2026-12-29 (UTC), overnight QA round 3. Repo: opsroom-website.
Not committed or deployed by this lane: the lead commits, pushes, rebuilds admin-api and
runs `lanes/raw/storm_fo_grant/retest.py` live.

## 1. Verify-storm counting (admin-api/app_licences.py)

### Defect (live finding from round 2)
45 failed `/api/licence/verify` calls from one IP for one key gave 6 x 403 then 39 x 429
`rate_limited`. The per-IP/per-key limiter rejected first, so `_deny()` never ran and
`_register_verify_storm()` was never called. The 40-per-5-min per-key `verify_storm` rule
could only trip from 3 or more source addresses.

### Fix
`_limit(request, key)` now records the attempt into the per-key verify-storm counter when
it rejects the request and `key` is a well-formed, normalised licence key
(`normalize_key` returned a key). Changes:
- `_fail_limiter.blocked(...)` and `_ip_limiter/_key_limiter.allow(...)` are checked without
  early returns; when blocked and `key` is non-empty, `_register_verify_storm(key)` runs
  before returning the same 429 `rate_limited` JSON with `Retry-After: 60`.
- The limiter itself is unchanged. `_VFAIL` holds a 5-minute sliding window per key; at
  `LICENCE_ABUSE_VFAIL_LIMIT_5MIN` (default 40) the existing path records the
  `verify_storm` alert and calls `_auto_revoke(conn, key, "abuse:verify_storm")` (status
  revoked, reason, revoked_at, seats revoked), respecting `LICENCE_ABUSE_AUTO_REVOKE=0`.
- Garbage keys never reach the counter: `normalize_key("not-a-real-key")` is `""`, so
  `key` is empty and nothing is recorded per key. Unknown but well-formed keys only
  touch the in-memory counter; `_register_verify_storm` returns without a DB write when
  the licence row does not exist.
- Applies to every endpoint that calls `_limit` with a key: activate, verify, deactivate,
  flags, grant, attest/challenge, attest, telemetry.

### Tests (admin-api/tests/test_storm_and_fo_grant.py, 12 tests)
- `VerifyStormFromLimiterTests.test_one_ip_limiter_rejections_trip_storm_at_40`: key rate
  limit 3/min, fail limit high, VFAIL limit 40; 40 failed verifies from one IP produce
  401/409 then 429, and the key is revoked with reason `abuse:verify_storm`, alerts
  `verify_storm` + `auto_revoked`, 0 active seats; after limiters reset the next call is
  403 `revoked`.
- `test_ten_limiter_rejections_stay_active`: 10 attempts -> still active, no alerts.
- `test_garbage_key_never_counts_and_creates_no_alert`: 45 garbage-key attempts -> no
  `_VFAIL` entry, no alerts, real key still active.
- `test_kill_switch_still_flags_without_revoking`: `LICENCE_ABUSE_AUTO_REVOKE=0`, VFAIL
  limit 5, 8 attempts -> `verify_storm` alert present, no `auto_revoked`, key active.

## 2. FO relay reads X-Opsroom-Grant (admin-api/fo_relay.py)

### Before
`/api/fo/chat` verified the ORL1 token and the live licence row/seat itself and ignored
`X-Opsroom-Grant`, so `LICENCE_GRANT_MODE=required` could not be switched on for FO chat.

### After
- New helpers in `fo_relay.py`: `GRANT_HEADER = "x-opsroom-grant"`, `_grant_mode()`,
  `_fo_grant_check(request, payload)`.
- `_grant_mode()` reads `LICENCE_GRANT_MODE` through `_runtime_value` (same mounted
  `/host-opsroom/.env` rule as `FO_LLM_TIMEOUT_SECONDS`), so the owner can flip OCI `.env`
  without a container restart. Values: `optional` (default), `required`, `off`; any other
  value is treated as `optional`.
- In `fo_chat`, after the token/db check passes and before the body is read or the daily
  quota is counted: `grant_why = _fo_grant_check(request, verified_payload)`; a non-empty
  code returns `_err(403, code, "A valid OPS ROOM Pro grant is required for two-way chat.")`.
- Checks when the header is present: `app_licences.verify_grant(token)` (Ed25519 signature
  over `ORP1`, current and old verify keys, typ/v/exp) -> `bad_grant` or `grant_expired`;
  payload `lid` equals the token licence id; `seat` equals the token seat; grant flags
  include `pro.first_officer` (else `flag_off`); live licence row active and unexpired
  (else `revoked`); server flags still include `pro.first_officer` (else `flag_off`);
  `kref == sha256(upper(licence_key))[:16]`; grant seat is an active activation row (else
  `revoked`); when `X-Device-Public-Key` is sent, `dph == sha256(header.strip())[:16]`
  (else `bad_grant`).
- Missing header: `grant_required` (403) only when mode is `required`; `optional` keeps
  the shipped 0.96 app and legacy clients working; `off` ignores the header. With a grant
  header present, it must be valid in every mode except `off`.
- No key, token or device hash is logged; no change to the auth shape (Bearer or
  `X-Opsroom-Licence`).

### Tests (same file, `FoGrantTests`, 8 tests)
valid grant 200 with reply; optional mode no grant 200; required mode no grant 403
`grant_required` and with grant 200; tampered grant and malformed token 403 `bad_grant`;
expired grant 403 `grant_expired`; deactivated seat 403 `revoked`; revoked licence 403
`revoked`; grant with wrong flag 403 `flag_off`; grant for another licence 403
`bad_grant`; device header match 200 and mismatch 403 `bad_grant`.

Note for the lead: `licence_guard.grant_mode()` reads `os.environ` only. It is a sibling
file and was not edited here. If the owner sets `LICENCE_GRANT_MODE=required` in the
mounted `.env` on OCI, FO reads it at once but the Pro routes in licence_guard see it only
after the admin-api container is recreated. Recommend editing `licence_guard.grant_mode()`
to also read the mounted env (or always recreate admin-api when toggling the mode).

## Tests run (each file separately, because each test module sets its own DB path)

```
cd opsroom-website/admin-api
python -m pytest tests/test_storm_and_fo_grant.py -q   -> 12 passed
python -m pytest tests/test_drm_round2.py -q           -> 23 passed
python -m pytest tests/test_app_licences.py -q         -> 22 passed
python -m pytest tests/test_licence_grant.py -q        -> 15 passed
python -m pytest tests/test_licence_hardening.py -q    -> 20 passed
python -m pytest tests/test_fo_relay.py -q             -> 28 passed
python -m pytest tests/test_usage_meter.py -q          -> 14 passed
python tests/test_fo_relay.py                          -> OK
```

## Live status

- Nothing from this lane's code is live yet (deploy pending on the lead).
- Before numbers are from round 2 live evidence (`lanes/drm_live.md`): 45 attempts ->
  6 x 403, 39 x 429, storm rule never fired from one IP.
- After the deploy, run:
  `python opsroom-website/docs/evidence/overnight_2026-12-28/lanes/raw/storm_fo_grant/retest.py`
  It mints two QA keys (`QA R3 STORM - REVOKE AFTER`, `QA R3 FO GRANT - REVOKE AFTER`),
  does 44 one-IP bad verifies, prints status counts and DB state, waits 62 s for the
  per-minute limiter, sends a final verify (expect 403 `revoked`), then mints/activates
  the FO key, fetches a grant, calls `/api/fo/chat` with grant / legacy / tampered grant
  / wrong device header, purges all rows of both QA keys and prints DB counts and the
  tester keys. It does not set `LICENCE_GRANT_MODE` (stays `optional`).

## Files changed
- `admin-api/app_licences.py` (`_limit`)
- `admin-api/fo_relay.py` (`GRANT_HEADER`, `_grant_mode`, `_fo_grant_check`, call in `fo_chat`)
- `admin-api/tests/test_storm_and_fo_grant.py` (new)
- `docs/evidence/overnight_2026-12-28/lanes/storm_fo_grant.md`, `lanes/raw/storm_fo_grant/retest.py`
