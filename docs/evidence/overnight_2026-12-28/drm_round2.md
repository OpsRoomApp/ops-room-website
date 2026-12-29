# DRM round 2: server half built, tested and attacked live; app half as a spec

Date: 2026-12-29 02:15 to 03:40 UTC. Deploy: `add222b` (git only, rebuilt admin-api and
opsroom-website on OCI). No opsroom-app file was edited.
Owner statement: "Crackers use just more than forged keys btw, we need a proper
security and drm."

## 1. Honest threat model first

A determined attacker on their own Windows PC can always patch a local check. The
server half makes sure that a patched or copied client gets no Pro content, and that
sharing or abuse is seen and can be cut off. It cannot make the client binary
uncrackable.

What the server can stop now:
- A patched app that keeps the shipped key headers: every Pro content call still checks
  the live licence row, seat, flags and device proof on the server.
- A copied grant token: a grant is signed, lasts 300 s, is bound to one licence hash,
  one seat and one device key hash. It is refused after revoke, seat release, or expiry.
- Key sharing at scale: per-IP and per-key limits, seat cap, device cap per 24 h, seat
  churn and failed-verify storm detection, flags in admin, auto-revoke with a reason.
- Replay of an old verify: nonce single use, timestamp skew 5 min; attestation adds a
  server challenge (single use, 120 s) and a monotonic counter per seat.
- Silent tampering: the app can report tamper, hook, debugger, clock and crash events
  under a signed device proof; admin sees the count per key; tamper raises an alert.

What the server still cannot stop on a desktop client:
- Unlocking local UI chrome with a patched binary (no server data is released though).
- Memory dump of a live grant from a legitimate running client: usable up to 300 s on
  that device-bound session, until the licence is revoked.
- A cracker who extracts the P-256 device key from a real activated PC and signs
  requests from another PC until the next server check of seat/device (device hash is
  in the activation row; a new device needs a new seat or a copied key + copied file
  store). This is why the app needs a native, non-exportable key store.
- Sharing a whole activated PC (one seat, one machine).
- Low-level binary patching of the client itself (cost raised by obfuscation, native
  core, integrity points; never zero).

## 2. Server design (built)

### 2.1 Short-lived signed Pro feature grants (ORP1)
- `POST /api/licence/grant` body `{key, device_public_key, timestamp, nonce, signature}`.
  Device signs `"OR-Grant\n" + UPPER(key) + "\n" + device_public_key + "\n" + timestamp
  + "\n" + nonce` with its P-256 key (ECDSA SHA-256, base64url DER).
- Server checks: signature, timestamp skew +-300 s, single-use nonce (600 s, shared
  replay cache with the OR-Pro proof), key active and not expired, Pro flag, device
  matches an active seat, per-key and per-IP limits. Uniform 403 `revoked` for
  missing, revoked and expired keys (no key oracle).
- Token: `ORP1.<b64url(payload)>.<b64url(ed25519 sig)>`. Signed by the licence Ed25519
  key over `"ORP1\n" + part`. Payload: `typ:grant, v:1, lid, kref=sha256(key)[:16],
  plan, flags, seat, dph=sha256(device_public_key text)[:16], iat, exp, jti`. TTL
  `LICENCE_GRANT_TTL_SECONDS` = 300 s (60..900), capped at licence expiry. No raw key
  or raw device key in the token. Response: `Cache-Control: no-store`.
- Every Pro route (`/api/packs/download`, `/api/voice/voices|tts`, `/api/sync/status|pull|push`,
  `/api/pro/roadmap/me|vote|unvote`, `/api/live/pages|update|stop`) goes through
  `licence_guard.verify()`. With header `X-Opsroom-Grant` present the guard verifies the
  signature (current and old verify keys), the TTL, `lid`, `kref`, required flag in
  both token and DB, `dph` against `X-Device-Public-Key`, and that the grant seat is
  still an active seat. Errors: 403 `bad_grant`, 403 `grant_expired`, 403
  `grant_required`.
- `LICENCE_GRANT_MODE` env: `optional` (default now: legacy key+proof still accepted
  so the shipped 0.96 app keeps working; a grant that IS sent must be valid), `required`
  (no grant -> 403 grant_required), `off`. Switch to `required` only after chat A ships
  grant support. Note: FO two-way chat (`fo_relay.py`) has its own token check and does
  not read the grant header yet (open item).

### 2.2 Device attestation
- `POST /api/licence/attest/challenge` body `{key, device_public_key}`. Always 200
  (also for unknown keys): `{ok, jti, challenge, expires_at, kid, server_sig}`.
  `server_sig` is an `ORC1` token over `{typ:challenge, jti, challenge, exp, kid}`;
  TTL 120 s; single use; stored in `licence_challenges`.
- `POST /api/licence/attest` body `{key, device_public_key, jti, counter, signature}`.
  Device signs `"OR-Attest\n" + jti + "\n" + UPPER(key) + "\n" + device_public_key +
  "\n" + counter`. Server checks: challenge exists, unused, unexpired, same key and
  device; licence active, not expired, seat active; counter strictly greater than the
  stored `attest_counter` for that seat (else 409 `counter_rollback`); signature valid
  (else 401, challenge kept). On success: challenge marked used, `attest_counter`,
  `last_attest_at`, `last_check_at` updated, returns `{ok, counter, attestation,
  expires_at}` where `attestation` is an `ORC1` receipt `{typ:attest, lid, seat, dph,
  counter, iat, exp, jti}`. Counter is never reset by re-activation.
- `/activate` and `/verify` are unchanged for the 0.96 app (no break).

### 2.3 Sharing and abuse detection
- Alerts in `licence_alerts` (1 h dedupe per kind): `many_devices`, `many_devices_24h`,
  `many_ips` (HMAC-hashed client addresses in memory only, never stored or logged;
  never raw IP), `seat_churn`, `verify_storm`, `tamper`, `auto_revoked`.
- Auto-revoke (`_auto_revoke`, kill switch `LICENCE_ABUSE_AUTO_REVOKE=0`): 12 distinct
  devices per key in 24 h, 20 seat changes in 10 min, or 40 failed verifies in 5 min ->
  `status='revoked'`, `revoke_reason='abuse:<kind>'`, `revoked_at`, all seats revoked,
  `auto_revoked` alert. Manual revoke sets `revoke_reason='admin'`. Admin list shows
  the reason, alert counts and breakdown; admin can pass `reason` on revoke.
- Data added: licences columns `revoke_reason`, `revoked_at`; activations columns
  `attest_counter`, `last_attest_at`, `device_fp`; tables `licence_challenges`,
  `licence_telemetry`. All added by guarded `ALTER TABLE` on the live 817 MB DB at
  startup (verified: columns present, 60 licences readable).

### 2.4 Tamper and crash telemetry (minimal, GDPR safe)
- `POST /api/licence/telemetry` body `{key, device_public_key, nonce, signature,
  app_version, events:[{type, code}]}`; signature over the raw nonce bytes.
- Allowed types `tamper, integrity, hook, debugger, clock, crash, other`; `code`
  cleaned to `[A-Za-z0-9_.-]` max 48; max 16 events; body max 4096 bytes; per-key and
  per-IP rate limit. Stores only aggregate counts per (key, type, code, app_version)
  in `licence_telemetry`. No IP, no device name, no message body, no free text.
  Tamper, integrity, hook and debugger types raise a `tamper` alert.
- Admin: `GET /api/licenses/telemetry?limit=50` (session required) returns masked
  rows; Licensing page has a `Client reports` tab. Empty state: "No tamper or crash
  reports".

## 3. Tests

Run one file at a time in `opsroom-website/admin-api` (each test module sets its own
`LICENCE_DB_PATH` at import; pre-existing pattern):

| File | Tests | Result |
|---|---|---|
| tests/test_drm_round2.py (new) | 23 | pass |
| tests/test_licence_grant.py (new) | 15 | pass |
| tests/test_app_licences.py | 22 | pass |
| tests/test_licence_hardening.py | 20 | pass |
| tests/test_pro_entitlement.py | 20 | pass |
| tests/test_app_packs.py | 27 | pass |
| tests/test_app_sync_profiles.py | 16 | pass |
| tests/test_app_sync_rank.py | 6 | pass |
| tests/test_app_voice.py | 41 pass, 1 skipped | pass |
| tests/test_fo_relay.py + test_usage_meter.py | 42 | pass |

Covered: old-schema migration; grant issue, verify, tamper, expiry, wrong key, old
verify key, TTL clamp, licence-expiry cap; uniform 403 revoked; pro_required;
not_activated; replay; stale timestamp; bad signature; challenge signature and single
use; counter monotonic across re-activation; expired challenge; key/device mismatch;
unknown-key challenge (no oracle); revoke reason; many_ips with no IP stored; seat
churn, 12-device and verify-storm auto-revoke; kill switch; telemetry accept,
aggregate, alert, summary, large body, bad type, unknown key, deactivated device,
revoked licence; grant header on the real guard with every error code and both modes.

## 4. Live results (attack run against add222b)

Script: `lanes/raw/drm_live/attack.py` (repeatable; mints its own QA keys).
48 checks, 48 pass, 0 fail. Evidence: `lanes/drm_live.md`, `lanes/raw/drm_live/attack_result.json`.

| Area | Live result |
|---|---|
| Old flow (0.96 app) | activate 200, verify 200, second seat 200, legacy `/api/voice/voices` without grant 200 |
| Grant happy path | `/api/licence/grant` 200, ttl 300, `no-store`, payload has `kref`/`dph` not the key; voice with `X-Opsroom-Grant` 200; sync with grant + proof 200 |
| Grant attacks | nonce replay 409 `replayed`; tampered token 403 `bad_grant`; no device header 403; other device 403; other licence's grant 403; deactivated seat 403 `not_activated`; revoked key kills an existing grant at once 403 `revoked` |
| Attestation | challenge 200 with valid `ORC1` signature (kid `905IU_e1EO4Divxn`); counter 1 and 2 accepted; same jti 409 `bad_challenge`; counter rollback 409 `counter_rollback`; bad signature 401; unknown key gets a challenge (no oracle); another device's challenge 403; DB `attest_counter=2` |
| Telemetry | tamper + crash accepted; 20 events cut to 16; unknown type 400; bad signature 401; 5 KB body 400; admin list `flagged: true`, `alerts_breakdown {"tamper":1}`; telemetry endpoint masked rows only, 401 without session; revoked key accepted with known device |
| Abuse | seat churn 20 changes -> revoked, reason `abuse:seat_churn`, alerts `seat_churn` + `auto_revoked`, next call 403 `revoked`; 12 devices in 24 h -> 403 `revoked`, reason `abuse:many_devices`, alerts `many_devices`, `many_devices_24h`, `auto_revoked` |
| Leak hunt | 0 hits for full QA key, `ORP1`, `ORC1`, private key material or JWT secret in admin-api and website logs; no full key in admin JSON |
| FO health cache | two calls 0.3 s apart: 442 ms then 217 ms; unit tests prove one probe per TTL |
| Cleanup | 7 QA keys, 10 activations, 6 alerts, 20 telemetry rows, 6 challenge rows deleted; tester keys unchanged; DB 61 licences, 4 activations, 0 alerts, 0 telemetry |

Finding (Low, open, server stays safe): a verify storm from one source IP hits the
per-IP lockout first (6 x 403 then 39 x 429 `rate_limited`), so the 40-per-5-min
per-key storm rule needs at least 3 source addresses to fire. Smallest later fix:
count limiter-rejected attempts into the storm counter. HSTS is absent on
`/api/licence/*` JSON responses because those locations set their own headers (HSTS is
present on the HTML documents, which is what matters).

## 5. App-side spec for chat A (opsroom-app)

Order of work (each item is independent; 1 and 2 are needed before the owner can set
`LICENCE_GRANT_MODE=required`).

### S1. Grant client (required)
- Keep the existing device P-256 key. Add `POST /api/licence/grant` with device proof
  (message and fields in section 2.1). Store the `ORP1` token in memory only, never on
  disk, never in logs, never in crash reports. Refresh when 60% of `ttl` has passed, on
  app start, and after any 403 `grant_expired` or `bad_grant` (one retry, then drop to
  free features).
- Send `X-Opsroom-Grant` together with the existing `X-Licence-Key` and proof headers on
  every Pro call (packs, voice, cloud sync, charts/live). Do not treat a missing grant
  as "Pro unlocked": if the refresh fails, the Pro UI falls back to free state, flight
  and VATSIM features stay on.

### S2. Attestation client (required)
- On activate and then every 30 to 60 minutes and on app start: `attest/challenge` ->
  verify `server_sig` with the public key from `/api/licence/public-keys` (kid match) ->
  sign the `OR-Attest` message with the device key -> `attest`.
- Persist the counter in the same protected store as the device key; increment by 1 per
  attest; never reset it on reinstall or re-activate. If the server returns
  `counter_rollback`, do not loop: show "Licence needs re-activation" and fall back to
  free features. A failed attestation is not a crash; log it once, queue telemetry.

### S3. Native licence core (required for a real step up)
- Move key handling, device key use, grant/attestation signing and token checks into a
  small native library (C++ or Rust, C ABI), loaded by the .NET app. Use Windows CNG
  (`NCryptCreatePersistedKey`) with a non-exportable P-256 key, hardware-backed (TPM)
  when the machine has one; store the counter with DPAPI or the same NCrypt store.
- The native core verifies the Ed25519 signature of `ORP1` grants and `ORC1` receipts
  itself (libsodium) and checks `dph`, `kref`, `exp`, `seat`, and the required flag.
- Do NOT return a single `bool isPro`. Return the data the caller needs: for example
  a decrypted settings blob, a derived feature-key for pack files, or the validated
  response object. A patched `if (isPro)` in the managed layer then unlocks nothing
  that needs real data. Keep the genuine server check as the main control; the client
  check is only for UX and offline hints.

### S4. Obfuscation and anti-tamper (recommended)
- .NET: use a commercial or ConfuserEx-style obfuscator on the licence and UI
  assemblies: rename, control-flow, string encryption, anti-tamper, resource
  encryption. Keep PDBs out of the shipped build. Obfuscate the native core exports and
  strip symbols; do not ship clear error strings such as "licence valid" or endpoint
  names next to them.
- Strings for API paths and header names should be built at run time from parts, not
  stored as plain literals in one place. Keep the crash reporter working.

### S5. Multi-point integrity (recommended)
- Check several independent things at several points: Authenticode signature of the
  main exe and the native core; SHA-256 of own DLLs and the native core against a
  signed manifest; hash of the settings and pack index files; a check before each Pro
  feature call and once at idle, not only at startup.
- Use at least two different mechanisms (native core and managed layer) that do not
  share one return value. On mismatch: report a telemetry event (`integrity`), disable
  Pro data paths, keep free flight features. Fail closed to free, never crash the sim
  link.

### S6. Telemetry client (required, small)
- On tamper signs (debugger detected, hook on the licence DLL, patched file hash,
  clock moved backwards more than allowed, integrity mismatch, crash in the licence
  path) queue a minimal event `{type, code}` (types and codes in section 2.4; no free
  text, no user data, no flight data). Send with the signed device proof at start and
  at most every 10 minutes, batch up to 16. Never block the UI on it. A crash must
  still be written to the local crash log first.

### S7. Release gate checklist
- Grant header sent on all Pro calls; refresh on 403; free fallback tested.
- Attestation runs and survives reinstall with counter > last (no rollback).
- Native core holds the device key non-exportable; managed code has no single boolean
  gate; telemetry sends tamper and crash codes.
- After chat A reports the build ready, the owner sets `LICENCE_GRANT_MODE=required` on
  OCI and the app chat retests. Server side is ready; nothing else is needed for that
  switch.
- Residual risk accepted and written down: local UI unlock by patching cannot be
  stopped; a live grant in memory is usable up to 300 s on that PC; a fully shared PC
  with a valid seat is indistinguishable from the owner at the network layer unless
  abuse thresholds trip.
