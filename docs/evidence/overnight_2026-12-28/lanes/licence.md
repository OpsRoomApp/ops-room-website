# Lane LICENCE-REDTEAM - live licence API and DRM attack pass

Date: 2026-12-29, 00:18-01:30 UTC. Target: live `https://admin.opsroom.live/api/licence/*`, live `/api/fo/chat`,
and the same live `opsroom-admin-api` process over `127.0.0.1:8000` with synthetic `X-Real-IP` per case
(only for negative and burst tests, to avoid locking the real client IP for 10 minutes).
Public endpoint kid at the time: `905IU_e1EO4Divxn`, old keys: 0.

Raw evidence: `raw/licence/` (logs, JSON results, scripts). No source file was changed: no live bug was
found in `app_licences.py`, `licence_guard.py`, `licenses.py` or `tools/licence_admin.py`.

Note on failed lines in the raw logs: Part B shows 7 FAIL lines because my script called the CLI as
`revoke <key>` instead of `revoke --key <key>`, so the keys were not revoked yet. All 7 cases were retested
in Part C after the real revoke and passed. A few 429 lines in Part A/C and internal run 1 came from the
rate limiters after long bursts; each case was retested with a fresh key or synthetic IP and passed
(`internal2.log`).

## Test keys (all minted for this lane, all revoked and freed at the end)

| Key | Note | Seats | Purpose |
|---|---|---|---|
| OR-CKAG-A7KA-ZQZQ-CZMX-1R77-BA93-9NV8 | QA OVERNIGHT (given in campaign brief) | 6 | happy path, token claims, 7th device, role of seat reuse |
| OR-SX97-7HPR-M4TE-2TV1-TQJG-C70K-38XS | QA REDTEAM RACE | 6 | 12-way concurrent activate race |
| OR-QACP-J8QA-ARPA-DSCT-XPWV-R4AR-RQST | QA REDTEAM EXPCAP | 6 | token exp cap, verify after revoke |
| OR-4ZB0-MGJ7-2X0C-FBYG-JYRQ-TWT8-7RBN | QA REDTEAM FLAGS/FO | 6 | real PRO_FLAGS incl. `pro.first_officer`, FO relay checks |
| OR-RCVY-KAPF-CEFG-PJNW-3T66-2VR6-V2EK | QA REDTEAM RATELIMIT | 6 | per-key/per-IP limits |
| OR-6WH6-RCFT-YZSH-9M4E-88W5-52KK-BB5V | QA REDTEAM RATELIMIT2 | 6 | failure lockout, concurrent verify replay |

## Results

### A. Happy path and token (external HTTPS)
- activate with new P-256 device key: 200, seat 1, `next_nonce`, `next_check_hours` 72, `grace_days` 14.
- token `ORL1.<payload>.<sig>`: Ed25519 signature verified against live `/public-keys`; claims: plan `pro`,
  15 flags, seat 1/6, `kid` = live kid, `v` 1, `exp` == `lexp` (min of licence expiry and now + 14 d), TTL 2.965 d
  for a 3-day key. A 1-day key got TTL 0.9986 d == `lexp` and <= 14 d: PASS.
- verify with signature over the issued nonce: 200, new nonce. Replay of the old nonce: 409 `bad_nonce`.
  Wrong signature on the current nonce: 401 `bad_signature`. PASS.
- re-activate same device: 200, same seat 1, no extra seat. PASS.
- seats 2..6 activated OK; 7th distinct device: 409 `seats_exhausted`. PASS.
- `/flags`: active seat 200; device without a seat 403 `revoked`. PASS.
- deactivate: 200 `released_seat`; the next device gets seat 1 again; seats 2..7 all deactivate OK. PASS
  (one external call hit the 60/min per-IP limit at the tail of the burst; retried later, see cleanup).

### B. Concurrency race (external HTTPS, 12 parallel unique devices, 6-seat key)
- 12 parallel `POST /activate`: exactly 6 x 200 (seats 1..6, all unique) and 6 x 409 `seats_exhausted`.
  Total 6.4 s for 12 requests. No oversubscription. PASS.
- same device activate at cap: 200 with its own seat 1, no 7th seat. PASS.
- 8 parallel `POST /verify` with the same valid nonce (fresh key, fresh IP): 1 x 200, 7 x 409 `bad_nonce`.
  PASS (first run showed 3 x 429 only because the key's 20/min limiter was already spent by earlier cases).

### C. Revoked, expired, seatless and tokens after revoke
- Key revoked while a seat is active: verify -> 403 `revoked`, activate -> 403 `revoked`, `/flags` -> 403 `revoked`,
  deactivate -> 403 `revoked`. PASS.
- Signed token from a seat that was deactivated: `/api/fo/chat` -> 403 `revoked`. PASS.
- Signed token from a licence after revoke (still unexpired, ~1 day): `/api/fo/chat` with `X-Opsroom-Licence` -> 403
  `revoked`; same with `Authorization: Bearer` -> 403 `revoked`. PASS.
- Token with no `pro.first_officer` flag: FO -> 403 `pro_required`. PASS.
- Valid FO token (flagged key, active seat, signature valid): FO accepted it and reached the upstream; the
  upstream returned 504 `upstream_timeout` after 3 s (twice). Auth path PASS; see finding F6.
- Forged tokens sent to FO: `alg none`, HS256-with-public-key, Ed25519 signed by a wrong key, garbage,
  non-token: 401 `bad_token` / `bad_signature`. No token accepted. No token: 401 `token_required`. PASS.

### D. Unknown / missing key: no existence leak, constant time
`activate`, `verify`, `deactivate`, `flags` with an absent well-formed 7-group key or an absent legacy 4-group
key all return 403 `{"ok":false,"error":"revoked"}`, the same as a revoked or expired key. PASS.
Timing (12 samples each, distinct synthetic IP, distinct unknown key per sample, live process):

| Case | Status | min | median | max |
|---|---|---|---|---|
| unknown key activate | 403 | 53.0 ms | 54.1 ms | 54.9 ms |
| revoked key activate | 403 | 53.1 ms | 54.1 ms | 56.2 ms |
| missing key field | 400 | 52.7 ms | 52.9 ms | 53.4 ms |

No client IP, key, device key or internal id appears in any response body. PASS.

### E. Malformed and hostile input (41 cases, live process, distinct synthetic IP)
All PASS. Invalid JSON, empty body, HTML content type, JSON array/string/null, 1 MB and 5 MB bodies, 2000-deep
nested JSON, invalid UTF-8, key as number/null/list, 10k-char key, unicode key, SQL injection text, missing or
garbage/RSA/Ed25519/wrong-type/5k device key, missing/wrong-typed/huge nonce and signature, missing headers:
all 400 `bad_request` or clean 403, 2-88 ms, no traceback. Wrong method: 405. `X-Forwarded-Proto: http`: 403
`https_required`. Over HTTPS, nginx caps bodies: 100 kB and 70 kB POST -> 413 HTML from nginx (64k limit). PASS.

### F. Rate limits and lockout (live process)
- per-key limiter: 24 same-device activates in a burst -> 19 x 200 then 5 x 429 (after the first activate, 20
  allowed in the 60 s window), with `Retry-After: 60`. PASS.
- another IP while the key is limited -> still 429 (per-key bucket is shared). PASS.
- failure lockout: 20 failures with 20 distinct unknown keys from one IP, then a valid request from that IP ->
  429 `rate_limited`; the same valid request from another IP -> 200. PASS.
- public endpoints: 125 GET `/public-keys` -> 120 x 200 then 5 x 429. PASS.
- per-IP limiter on licence routes: the external script saw 429 at about 60 requests in 60 s (default 60/min).
  PASS.
- one unknown key hammered repeatedly trips its own 20-failure bucket and then gets 429 (observed, expected).

### G. Logs and privacy (live containers, after all tests)
`docker logs opsroom-admin-api`: 0 matches for any test key, `ORL1.`, test IP, synthetic IP, `x-real-ip`,
`Bearer `. Failure lines are masked (`key=OR-****-****-****-9NV8`). `docker logs opsroom-website`: 0 hits for
`/api/licence/` (access_log off works).
Finding F1: the website container log holds admin calls `POST /api/licenses/OR-..../extend` and `/revoke`
from another lane's test at 00:06-00:10 with the full key in the URL path, client IP and user agent.

### H. Guarded Pro routes (read only)
- `/api/sync/status` with unknown key -> 403 `invalid_key`; with revoked key -> 403 `revoked`. PASS.
- `/api/packs/manifest` is public (200, no key needed) by design. `/api/pro/` has no GET route (404).

## Findings (no source change made by this lane)

| ID | Severity | Finding | Cause | Status |
|---|---|---|---|---|
| F1 | Medium | Admin licence revoke/extend URLs carry the full key in the path and the nginx access log of the `opsroom-website` container writes it with IP and user agent. | `admin-api/licenses.py` routes `/{key}/revoke`, `/{key}/extend`; `nginx.conf` has no `access_log off` for `/api/licenses/`. | Open, not in this lane's files. Owner: lead/API lane. |
| F2 | Low, residual | `/api/licence/verify` is a key-existence oracle for a well-formed key: active key + random device -> 403 `not_activated`; unknown/revoked/expired -> 403 `revoked`. Live proof in `oracle.py`. | `app_licences.py` verify order: state check, then `_find_activation`. Kept for app recovery in the DRM round. | Open by design; 140-bit keys cannot be enumerated, limits are 20 failures/10 min per IP and 20/min per key. |
| F3 | Info | `KEY_RE` in `app_licences.py` and `licence_guard.py` is `{3,6}` groups, so 5- and 6-group keys pass the format check (only 4 and 7 group keys exist). | regex | Open, cosmetic. No such rows exist, so no access. |
| F4 | Low, residual | `deactivate` needs only the key and the device public key, not a signature (proof of possession). | `app_licences.py` deactivate | Known DRM-round residual (app-side proof). |
| F5 | Action | Tester key `OR-XWX5-R187-ZNKB-21NR` has 1 active seat (activated ~00:07 UTC, during another lane's admin test window). I did not touch tester keys. | an external activation row in `activations` | Needs the lead to release it; owner said tester keys stay untouched. |
| F6 | Info | FO relay valid token hit upstream 3 s timeout twice (504 `upstream_timeout`). Not an auth failure. | FreeLLMAPI latency | Hand to the API/FO lane. |

## Cleanup (verified)
- All 6 test keys: status `revoked`, 0 activation rows (all seats deleted with `licence_admin.py delete-activation`).
- Burst alert `many_devices` on the race key (expected, flag-only) deleted: `licence_alerts` total 0.
- Tester keys: 4 of 5 active/pro/6 seats/0 rows; `21NR` has the 1 row from F5.
- `/api/licence/ping` -> 200 `{"ok":true,"kid":"905IU_e1EO4Divxn","old_keys":0}`; `/api/licenses` without cookie -> 401.
  DB totals after cleanup: 67 licences, 7 active, 0 alerts, 5 activation rows.
