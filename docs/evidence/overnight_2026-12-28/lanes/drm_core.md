# DRM round 2, lane DRM-CORE (server licence service)

Date: 2026-12-29 (UTC), overnight QA round 2.
Owner file: `opsroom-website/admin-api/app_licences.py`.
New tests: `opsroom-website/admin-api/tests/test_drm_round2.py`.
Not committed or deployed by this lane: the lead commits, pushes, rebuilds admin-api
and runs the live red-team pass.

## What changed

1. **Short-lived signed Pro grants (ORP1)**
   - `issue_grant(row_like, seat, device_public_key_b64, ttl=None, now=None) -> str`
   - `verify_grant(token, now=None) -> (payload | None, code)` with codes `""`, `bad_grant`, `grant_expired`. Does not query the DB.
   - Format: `ORP1.<b64url(json)>.<b64url(ed25519 sig)>`; signature over `b"ORP1\n" + b64url(json)` with the active licence signing key. `verify_grant` also accepts old verify keys inside `LICENCE_OLD_VERIFY_KEYS` (same rotation window as ORL1).
   - Payload keys: `typ:"grant"`, `v:1`, `lid` (licence_id), `kref` (sha256(key)[:16]), `plan`, `flags` (server flags copy), `seat`, `dph` (sha256(device_public_key text)[:16]), `iat`, `exp`, `jti`.
   - TTL: `LICENCE_GRANT_TTL_SECONDS` default 300 s, clamped 60..900; `exp` never later than the licence `expires_at`.
   - `POST /api/licence/grant` body `{key, device_public_key, timestamp, nonce, signature}`. Device signs `"OR-Grant\n" + UPPER(key) + "\n" + device_public_key + "\n" + timestamp + "\n" + nonce` (ECDSA P-256 SHA-256, base64url DER; timestamp skew +/-300 s; nonce base64url 16..64 chars, single use 600 s, shared replay cache with the OR-Pro proof).
   - 200: `{ok:true, grant, expires_at (ISO), ttl, plan, flags, seat}` with `Cache-Control: no-store`.
   - Errors: 400 bad_request; 401 stale_timestamp / bad_signature; 409 replayed; 403 `{"ok":false,"error":"revoked"}` for missing, revoked or expired key (same body); 403 `not_activated` when the device has no active seat; 403 `pro_required` for a non-Pro licence; 429 rate_limited; 503 signing_key_missing.
   - Every successful or failed grant request notes the hashed client address for the abuse check.

2. **Device attestation (signed challenge + monotonic counter)**
   - New table `licence_challenges(jti PK, licence_key, device_salt, device_hash, challenge, expires_at, used_at, created_at)`.
   - New activation columns `attest_counter INTEGER NOT NULL DEFAULT 0`, `last_attest_at INTEGER`.
   - `POST /api/licence/attest/challenge` body `{key, device_public_key}`. Always 200 (also for unknown keys, no oracle): `{ok:true, jti, challenge (b64u 32 random bytes), expires_at, kid, server_sig}`. `server_sig` is `ORC1.<b64url(json)>.<sig>` over `b"ORC1\n"+part`, payload `{typ:"challenge", jti, challenge, exp, kid}`. TTL `LICENCE_ATTEST_CHALLENGE_TTL_SECONDS` default 120 s (clamp 30..600). Rows older than 1 h are pruned.
   - `POST /api/licence/attest` body `{key, device_public_key, jti, counter, signature}`. Device signs `"OR-Attest\n" + jti + "\n" + UPPER(key) + "\n" + device_public_key + "\n" + counter` (counter is a non-negative integer up to 2^53). Helper `build_attest_signature(priv, key, device_pub_b64, jti, counter)`.
   - Checks in order: challenge exists, unused, unexpired (else 409 `bad_challenge`); challenge key/device match the request (else 403 `revoked`); licence active and unexpired and device has an active seat (else 403 `revoked`); `counter > stored attest_counter` (else 409 `counter_rollback`); signature valid (else 401 `bad_signature`, challenge not consumed). On success: `used_at` set, `attest_counter`, `last_attest_at`, `last_check_at` updated.
   - 200: `{ok:true, counter, attestation, expires_at}`; `attestation` is `ORC1` signed receipt `{typ:"attest", lid, seat, dph, counter, iat, exp, jti}` (exp up to 900 s, never past licence expiry). No-store.
   - Re-activating the same device does not reset the counter.
   - `/activate` and `/verify` are unchanged so the 0.96 app keeps working. The next app release must use challenge -> attest and counter as the required path.

3. **Abuse detection, flags and auto-revoke with reason**
   - New licence columns `revoke_reason TEXT`, `revoked_at INTEGER`; new activation column `device_fp TEXT` (sha256 of the device public key DER; set on new activation).
   - Alerts in `licence_alerts` (1 h dedupe per kind, existing table):
     - `many_devices` (existing burst check, more distinct devices than seats in `LICENCE_DEVICE_BURST_WINDOW_SECONDS`, default 600 s);
     - `many_devices_24h` (distinct device fingerprints on one key in 24 h, in memory);
     - `many_ips` (distinct client addresses per key in 10 min; addresses are HMAC-SHA256 hashed with `LICENCE_ABUSE_SALT` or a key-derived secret and kept in memory only; never stored or logged);
     - `seat_churn` (new activations + deactivations per key in 10 min);
     - `verify_storm` (failed verify/attest/grant/flags attempts per key in 5 min);
     - `auto_revoked` (detail = reason);
     - `tamper` (from telemetry, detail `telemetry`, no code or IP).
   - Thresholds (env, clamped): `LICENCE_ABUSE_IP_LIMIT_10MIN` 8 (min 2), `LICENCE_ABUSE_DEVICES_24H` 12 (min 7, above the 6-seat cap), `LICENCE_ABUSE_CHURN_LIMIT_10MIN` 20 (min 5), `LICENCE_ABUSE_VFAIL_LIMIT_5MIN` 40 (min 5).
   - Hard signals auto-revoke: devices in 24 h >= limit, seat churn >= limit, verify storm >= limit. `_auto_revoke(conn, key, reason)` sets `status='revoked'`, `revoke_reason` (`abuse:many_devices`, `abuse:seat_churn`, `abuse:verify_storm`), `revoked_at`, revokes all active seats (clears nonce), inserts `auto_revoked` alert, logs masked key only. Kill switch `LICENCE_ABUSE_AUTO_REVOKE=0` disables auto-revoke (flags still recorded).
   - When auto-revoke trips inside an activation, that activation returns 403 `revoked`; the seat row is revoked.
   - `revoke_licence()` (manual/admin) now also sets `revoke_reason='admin'` and `revoked_at`.
   - `many_ips` and `many_devices` burst are flags only, no revoke.

4. **Minimal tamper/crash telemetry (GDPR safe)**
   - New table `licence_telemetry(licence_key, kind, code, app_version, count, first_at, last_at, PRIMARY KEY(licence_key, kind, code, app_version))`.
   - `POST /api/licence/telemetry` body `{key, device_public_key, nonce, signature, app_version, events:[{type, code}]}`. `signature` is ECDSA P-256 SHA-256 (base64url DER) over the raw nonce bytes (same as `/verify`). Body <= 4096 bytes, max 16 events.
   - Allowed types: `tamper, integrity, hook, debugger, clock, crash, other`. Unknown types dropped. `code` sanitised to `[A-Za-z0-9_.-]{1,48}`, otherwise `none`. `app_version` sanitised to `[A-Za-z0-9._-]{1,32}`.
   - Key must exist and the device must match an activation row (active or revoked); else 403 `revoked`. Bad signature 401 `bad_signature`. Empty/oversized/bad body 400.
   - Upserts counts; `tamper|integrity|hook|debugger` also add a `tamper` alert (detail `telemetry`). No IP, device name, free text or raw key is stored.
   - `telemetry_summary(licence_key=None, limit=100)` returns `[{licence_key_masked, kind, code, app_version, count, last_at}]` for the admin view.

5. **Migration**: `init_db()` creates the two new tables and adds the five new columns via guarded `ALTER TABLE` (`_ensure_column`), so an existing database upgrades in place. Tested against a database created with the old schema.

## What the enforce lane must do

- Header: **`X-Opsroom-Grant`** carries the ORP1 token.
- Call `app_licences.verify_grant(token)` -> `(payload, code)`. Map `grant_expired` to 403 `grant_expired`, `bad_grant` to 403 `bad_grant`.
- Then still check the live DB: licence row active and not expired, required flag in the licence row AND in `payload["flags"]`, `payload["seat"]` is an active activation for `payload["lid"]`, and when device proof headers are present `payload["dph"] == sha256(device_public_key text)[:16]` and `payload["kref"] == sha256(key).hexdigest()[:16]`.
- Optional transition env (recommended name `LICENCE_GRANT_MODE`): `optional` (default: legacy key+proof accepted, a present grant must still be valid), `required` (no grant -> 403 `grant_required`). Switch to `required` after the app chat ships grant + attest support.

## Tests run

```
cd opsroom-website/admin-api
python -m pytest tests/test_drm_round2.py -q                         -> 23 passed
python -m pytest tests/test_app_licences.py -q                       -> 22 passed
python -m pytest tests/test_licence_hardening.py -q                  -> 17 passed
python -m pytest tests/test_pro_entitlement.py -q                    -> 20 passed
python -m pytest tests/test_app_packs.py -q                          -> 27 passed
```
Run files one at a time: each test module sets its own `LICENCE_DB_PATH` at import, so
combining them in one pytest call mixes databases (pre-existing pattern, also true before
this change).

`test_drm_round2.py` covers: old-schema migration; grant issue/verify/tamper/expiry/wrong key/old verify key/TTL clamp/licence-expiry cap; uniform 403 revoked for missing/revoked/expired; pro_required; not_activated; replay; stale timestamp; bad signature; challenge signature and single use; counter monotonic across re-activation; expired challenge; key/device mismatch; unknown-key challenge (no oracle); manual revoke reason; many_ips alert and no IP in detail; seat churn auto-revoke; many_devices_24h auto-revoke; verify storm auto-revoke; kill switch; telemetry accept/aggregate/alert/summary/large body/bad type/unknown key/deactivated device/revoked licence; masked-log/no-IP check for grant failures.

## Not covered / residual risk

- A patched desktop client can still fake the device signature only if it extracts a valid seat's P-256 private key from a real machine; that is the app-side problem (storage + native core). Grants limit a stolen token to <= 300 s and one device, and every Pro request still checks the live licence row.
- Grant issuance itself is rate limited per key (20/min) and per IP (60/min); a cracker with a real activated seat can still call `/grant` for that seat. Revocation takes effect on the next request because routes check the DB state.
- No per-IP raw storage anywhere; many_ips uses memory only, so a service restart clears counters.
- The verify storm counter counts failures on well-formed keys; distributed low-rate guessing is bounded by the per-IP/per-key limiters (existing), not by auto-revoke.
- Attestation is implemented server-side but not enforced until the app sends it (the enforce lane / app chat).
- No geo, hardware-backed attestation (TPM/Secure Enclave) or OS code-signing proof on the server: a PC can run a debugger; telemetry only reports it.
