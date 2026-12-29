# DRM round 2, lane DRM-LIVE (red team and live verification)

Date: 2026-12-29 02:26 UTC. Build: opsroom-website commit add222b, deployed on OCI
(admin-api and opsroom-website rebuilt 02:20 UTC). Script:
`lanes/raw/drm_live/attack.py` (run 2, result `attack_result.json`, console log
`attack.out.txt`). 48 checks, 0 failed.

Method: minted 7 QA keys with the full 15 Pro flags, note `QA DRM R2 - REVOKE AFTER`
(one per test group: K1 main, K2 wrong-key/deactivated, K3 seat churn, K4 many
devices, K5 revoked, K6 telemetry, K7 verify storm). Every test used a fresh
EC P-256 device key. No tester key, paid key, Stripe order or opsroom-app file was
touched. Full keys and tokens are not in this file or the logs.

## A. Old flow regression (K1)

| Check | Result |
|---|---|
| activate (seat 1, ORL1 token + next_nonce) | 200, 311 ms |
| verify with nonce signature | 200, 338 ms |
| activate second device (seat 2) | 200 |
| legacy Pro call `GET /api/voice/voices` with key + device key, no grant (optional mode) | 200, 336 ms |

## B. Short-lived Pro grants (ORP1)

| Check | Result |
|---|---|
| `POST /api/licence/grant` with device proof | 200, 369 ms, ttl 300, seat 1, `Cache-Control: no-store` |
| grant payload keys | dph, exp, flags, iat, jti, kref, lid, plan, seat, typ, v (no raw key) |
| `GET /api/voice/voices` with `X-Opsroom-Grant` + key + device key | 200, 284 ms |
| `GET /api/sync/status` with grant + full OR-Pro proof headers | 200, 195 ms |
| same proof nonce replayed | 409 `replayed` |
| grant header without device header | 403 `bad_grant` |
| tampered grant payload, old signature | 403 `bad_grant` |
| K1 grant with another active seat's device header (D2) | 403 `bad_grant` |
| K1 grant with K2 key + K2 device | 403 `bad_grant` |
| grant for deactivated seat (old grant on route / new grant) | 403 `not_activated` / 403 `not_activated` |
| admin revoke with reason (`qa-drm-r2`) then old grant on route, new grant | 403 `revoked`, 403 `revoked` |

## C. Device attestation

| Check | Result |
|---|---|
| `POST /api/licence/attest/challenge` | 200, ORC1 signed challenge, kid `905IU_e1EO4Divxn` |
| `POST /api/licence/attest` counter 1 | 200, counter 1, ORC1 attestation |
| same jti again | 409 `bad_challenge` |
| fresh challenge, counter 1 again | 409 `counter_rollback` |
| fresh challenge, counter 2 | 200, counter 2 |
| bad device signature | 401 `bad_signature` |
| challenge for unknown well-formed key | 200 (same shape, no oracle) |
| challenge issued for D1, attest signed by D2 of the same key | 403 `revoked` |
| DB after C | activation seat 1 attest_counter 2, last_attest_at set; 5 challenges, 2 used |

## D. Telemetry (tamper / crash)

| Check | Result |
|---|---|
| tamper + crash events | 200, accepted 2 |
| unknown type only | 400 `bad_request` |
| 20 events | 200, accepted 16 (truncated) |
| bad signature | 401 `bad_signature` |
| 5 KB body | 400 `bad_request` |
| admin list for K6 | `flagged: true`, `alerts_breakdown: {"tamper": 1}` |
| second report (integrity) after admin revoke | 200 (known device, revoked key) |
| `GET /api/licenses/telemetry?limit=50` | 200, rows masked `OR-****-****-****-K26Z`, kinds crash/integrity/tamper, no full key anywhere in the JSON |
| `GET /api/licenses/telemetry` without session | 401 |

## E. Abuse detection and auto-revoke with reason

| Check | Result |
|---|---|
| seat churn K3: 10 activate/deactivate cycles | all 20 calls 200; DB `status=revoked`, `revoke_reason=abuse:seat_churn`, `revoked_at` set; alerts `seat_churn`, `auto_revoked`; next activate (after limiter cleared) 403 `revoked` |
| many devices K4 (6 seats): 6 activate, 6 deactivate, 6 new activate | 17 x 200, 18th 403 `revoked`; DB `revoke_reason=abuse:many_devices`; alerts `many_devices`, `many_devices_24h`, `auto_revoked` |
| verify storm K7: 45 failed verify calls from one address | 6 x 403 `not_activated`, then 39 x 429 `rate_limited`; K7 remains `active`, no alert, no auto-revoke |
| many IPs | not run live from one address (unit test covers the alert and the no-IP-in-detail rule); addresses are HMAC-hashed in memory only |

Finding (Low): a storm from ONE source is stopped by the existing failure lockout
(20 failures per 10 min per address and per key) long before the per-key
verify_storm threshold (40 failures in 5 min). So the verify_storm alert and
`abuse:verify_storm` auto-revoke need at least 3 source addresses in 5 minutes.
That is safe for the server (the 429 lockout holds and nothing was denied to
other keys), but the storm rule is weaker than the doc implies. Smallest fix for
a later round: count limiter-rejected attempts into the per-key storm counter, or
lower the storm threshold to at most the failure-limit value.

## F. Leak hunt, headers, caches

- admin-api logs (302 lines) and website logs (323 lines) since the run: 0 hits
  for any full QA key, 0 `ORP1.` tokens, 0 `ORC1.` tokens, 0 private key strings,
  0 `JWT_SECRET` hits.
- `GET /api/licenses` JSON: no full key, no grant token.
- `POST /api/licence/grant` response: `Cache-Control: no-store`. HSTS is absent on
  this response because the `/api/licence/` location sets its own `add_header`
  (nginx drops inherited headers); HSTS is present on the admin HTML document,
  which is what browsers need. Note only.
- `GET /api/fo/health` twice, 0.3 s apart: 442 ms then 217 ms, both 200,
  `model=phonellm-mini-alpha-2`, `timeout=8.0` (second call did not probe).

## G. Still beats the server (honest residual list)

1. A patched desktop client that keeps a valid, activated licence key can still
   call Pro routes with key + device proof while `LICENCE_GRANT_MODE=optional`
   (the default). The 0.96 app has no grant support yet; set the mode to
   `required` after the app chat ships grant + attest.
2. A stolen live grant or attestation token works for up to 300 s on that one
   device hash (no server call can stop replay inside the TTL unless the licence
   is revoked).
3. A key exported from a real machine's activation (private device key copied)
   keeps that seat until it is deactivated or the licence is revoked.
4. A fully fake local UI with no server data cannot be stopped server-side; it
   only has content the client already caches (packs, voices).
5. A debugger on the PC can disable local telemetry; telemetry only reports what
   a client chooses to send.
6. Distributed low-rate guessing below the lockout thresholds is bounded by the
   existing per-IP/per-key limiters and not by auto-revoke.

## Cleanup and proof

- Cleanup (script, then one orphan row): deleted 7 QA licences, 10 activations,
  6 alerts, 20 telemetry rows, 5 challenges, plus 1 orphan challenge row for the
  fake key.
- DB before the run: licences 68, activations 4, alerts 0, telemetry 0,
  challenges 0. After cleanup: licences 61, activations 4, alerts 0, telemetry 0,
  challenges 0. 0 licences left with note `QA DRM R2%`.
- Tester keys before and after: T7HE, YEFX, 2VJZ, P30N, 21NR all `active`, 6
  seats, 0 active seats (unchanged). Note: OR-XWX5-R187-ZNKB-21NR had 0 active
  seats at the time of this run (not 1 as in the earlier note); this run did not
  touch it. The only active activation rows in the DB belong to OR-BXJS-...-7JBN
  (not touched).
- All QA keys are gone. A first script run stopped early on a bug in the script
  (wrong unpack of admin_post); its 7 QA keys, 3 activations and 0 alerts were
  removed by its finally-block (68 -> 61 licences). The result above is run 2.
