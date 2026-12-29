# Lane FO-RELIABILITY, overnight QA round 2 (2026-12-29 ~02:00-02:10 UTC)

Files changed (local, NOT committed or deployed by this lane):
- `opsroom-website/admin-api/fo_relay.py`
- `opsroom-website/admin-api/tests/test_fo_relay.py`
- evidence: this file, `lanes/raw/fo_reliability/*`

## 1. /api/fo/health probe cache (code, tested locally)

Before: every `GET /api/fo/health` called `_probe_upstream` -> one HTTP `/readyz`
per request to FreeLLMAPI (measured 290 ms and 268 ms on two back-to-back calls).

After (`fo_relay.py`):
- `DEFAULT_HEALTH_CACHE_SECONDS = 20.0`; env/Server-page value `FO_HEALTH_CACHE_SECONDS`
  (read through `_runtime_value`, so the mounted `.env` wins), clamped 5..120 s.
- `_probe_upstream_cached(base_url)`: in-process dict `{base_url: (expiry_monotonic, result)}`
  guarded by `_health_lock`; a hit within TTL returns the stored
  `(upstream_reachable, upstream_status, upstream_ready, upstream_reason)` without any
  network call. `configured/mock/available/base_url_host/model/timeout/daily_cap`
  still come from the live `_config()` on every call. `reset_for_tests()` clears it.
- `fo_health()` now calls `_probe_upstream_cached`.

Tests added in `tests/test_fo_relay.py`:
- `test_health_probe_is_cached_within_ttl_and_reprobes_after`: two health calls with a
  patched probe -> probe count 1; a different base URL re-probes (2); forcing the cache
  entry to look expired re-probes (3); `reset_for_tests()` clears it (4).
- `test_health_cache_ttl_env_is_clamped`: 999 -> 120, 0 -> 5, garbage -> 20.
- Existing no-leak probe test now clears the cache before the "after shutdown" call.
- `FO_HEALTH_CACHE_SECONDS` added to the test `ENV_NAMES` save/restore list.
- `python -m pytest tests/test_fo_relay.py tests/test_usage_meter.py -q` -> **42 passed**.

Live after lead deploy: check second health call is a cache hit and `/api/fo/health`
reports `model: phonellm-mini-alpha-2` (see finding 2).

## 2. Root cause of the remaining FO 504s: the model pin never reached the relay

Measured on OCI at 02:02 UTC (`lanes/raw/fo_reliability/stale_mount_evidence.txt`):

| Where | FO_LLM_MODEL | FO_LLM_TIMEOUT_SECONDS |
|---|---|---|
| Host `/opt/opsroom-website/.env` (mtime 01:47:07) | `phonellm-mini-alpha-2` | `8` |
| `/host-opsroom/.env` seen inside the running container | `claude-sonnet-4-5` | `8` |
| Process env of the container (set at compose up 01:43:26) | `auto` | `8` |

Cause: `/opt/opsroom-website/.env` is a single-file bind mount into admin-api.
`sed -i` (used at 01:45 and 01:47 UTC to change FO_LLM_MODEL) writes a new file and
renames it over the old path, so the mount stays attached to the old inode and the
container keeps reading `FO_LLM_MODEL=claude-sonnet-4-5`. The container was started
at 01:43:26, before both edits. `/api/fo/health` reported `model=claude-sonnet-4-5`,
which proved it.

Consequences seen live (`lanes/raw/fo_reliability/result_before.json`, 10 valid-token
chats at 02:02 UTC, QA key minted with the full 15 Pro flags and revoked afterwards):
- **6 of 10 passed** (2.06-4.83 s), **4 failed with 504 at ~8.3 s**.
- FreeLLMAPI log for those failures: `req=claude-sonnet-4-5` -> `@cf/qwen/qwen3.8-27b`
  returns "empty completion (reasoning only, no content, finish_reason=length)" after
  ~2-3.7 s -> fallback `nvidia - z-ai/glm-5.3-flash` hangs -> client (relay) cancels at
  8 s. That is the hanging nvidia route the lead saw.
- Direct probe of FreeLLMAPI with `model: phonellm-mini-alpha-2` (same FO system prompt,
  same 10 prompts, from inside the admin-api container): **10 of 10 OK, 0.11-0.47 s**,
  every response served by `cloudflare - @cf/daily-co/phonellm-mini-alpha-2`.
  Log lines: `[Proxy] ... a0 cloudflare - @cf/daily-co/phonellm-mini-alpha-2 req=phonellm-mini-alpha-2`
  then `ok ... lat=111-468ms`. Zero nvidia attempts for `req=phonellm-mini-alpha-2`
  in the last 3 minutes.

### What to do (lead, at deploy time)
1. Deploy admin-api from git as planned: `cd /opt/opsroom-website && docker compose up -d --no-deps --build admin-api`.
   The recreate remounts the current `.env` with `FO_LLM_MODEL=phonellm-mini-alpha-2`.
   No `sed -i` needed. Check `/api/fo/health` shows `"model": "phonellm-mini-alpha-2"`.
2. Run `python opsroom-website/docs/evidence/overnight_2026-12-28/lanes/raw/fo_reliability/retest.py`.
   Expected with the pin active: 10/10 chats, each ~0.1-0.6 s of model time; health call 2
   a cache hit. The script mints its own QA key, tests, and revokes + deletes seats.
3. Operational note for CHANGES.md: editing a single-file bind-mounted `.env` with
   `sed -i` does NOT reach the running container until the container is recreated.
   Use the Server page / an in-place write, or recreate the container after editing.

### Provider toggle (nvidia / z-ai): NOT changed
- Provider status before: `nvidia` enabled, key healthy (`nvap...5M6H`), `cloudflare`
  enabled key healthy, `zhipu`, `ovh`, `kilo` enabled (`raw/fo_reliability/freellmapi_status_before.json`).
- With the model pin actually applied, requests never reach nvidia, so disabling the
  nvidia platform is not needed and would remove a fallback provider. Left enabled.
- If the owner later wants it off anyway (reversible, audit-logged, admin cookie needed):
  `POST https://admin.opsroom.live/api/server/freellmapi/providers/nvidia/toggle`
  with `{"enabled": false}` (or FreeLLMAPI page -> Provider -> NVIDIA off). Reverse with
  `{"enabled": true}`. No keys were added or changed.

## 3. Live retest script
`lanes/raw/fo_reliability/retest.py` (tested `--help` and repo path resolution; it
uses `tools/licence_admin.py` through ssh/docker for mint and cleanup; one ssh call
per admin command so stdin is never shared). Idempotent; `--keep` optional; writes
`fo_retest_result.json` next to itself.

## 4. Cleanup proof (02:06 UTC)
- QA key `OR-41GX-...-ZBW0` (note `QA FO R2 - REVOKE AFTER`): seat 1 deleted,
  status `revoked`, 0 activation rows.
- DB: 60 licences (59 + this revoked QA key), 5 activations.
- Tester keys: 4 active pro 6 seats with 0 seats used; `OR-XWX5-R187-ZNKB-21NR`
  active with 1 seat used (app chat, untouched).

## Verified now vs waiting for deploy
- Verified now: health cache code + 42 tests pass locally; direct FreeLLMAPI 10/10 with
  phonellm; stale-mount root cause proven with file/env evidence; QA key cleaned.
- Waits for lead deploy: health cache live latency, live `/api/fo/chat` count with the
  model pin active (run `retest.py`).
