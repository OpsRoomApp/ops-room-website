# DRM release gate: grant-required switch and app build sign-off

Owner-facing document. Date: 2026-12-29. Server build: opsroom-website `add222b` plus
round 3 changes. Script: `tools/release_gate.py`. Do not touch opsroom-app files, the
app chat's live files or the running sim.

## 0. Current state (2026-12-29, after round 3)

- `LICENCE_GRANT_MODE` is NOT set on OCI. The effective mode is `optional` (file
  default, container env default).
- Live self-test of `tools/release_gate.py --mint` in optional mode:
  **42 passed, 3 skipped, 0 failed**, exit 0. Output:
  `lanes/raw/release_gate/last_run.txt`.
- Skips: Pro packs download (no Pro pack in `/api/packs/manifest`, count 0; unit
  tested), expired grant (TTL 60..300 s, unit tested; use `--expired-token` to test a
  saved expired token live), required-mode section (runs with `--expect-required`).
- Cleanup after the run: 2 QA keys, 7 activations, 1 alert, 2 telemetry rows, 4
  challenges deleted. DB back to 59 licences, 4 activations, 0 alerts, 0 telemetry,
  0 challenges. Tester keys T7HE/YEFX/2VJZ/P30N/21NR unchanged (active, 6 seats,
  0 active seats).

**Blocker to fix before the required switch (server side, one line):**
`docker-compose.yml` does not pass `LICENCE_GRANT_MODE` into the `admin-api`
container. `licence_guard.py` reads the container environment, so setting
`LICENCE_GRANT_MODE=required` in `/opt/opsroom-website/.env` alone does nothing for
the Pro API routes. `fo_relay.py` reads the mounted `.env` at call time, so FO chat
would see the new value before the Pro routes do. Fix: add
`- LICENCE_GRANT_MODE=${LICENCE_GRANT_MODE:-optional}` to the `admin-api`
`environment:` list in `docker-compose.yml` (next to `LICENCE_DEVICE_PROOF`), deploy
through git, then recreate admin-api. `tools/release_gate.py` checks both values and
fails `grant_mode_file_matches_container` / `grant_mode_is_required` if they differ.
Do NOT switch to `required` until the owner says the app build is ready and that
compose line is deployed.

## 1. Order of operations (do not change the order)

1. **Chat A ships the build** with grant client (S1), attestation client (S2), native
   licence core (S3), obfuscation (S4), multi-point integrity (S5) and telemetry
   client (S6). Chat A states the build SHA-256 and version.
2. **Chat A proves each app-side item live** on a test PC and signs the app-side
   checklist in section 2. Owner or lead re-checks the sign-off.
3. **Optional-mode pre-flight:** `python opsroom-website/tools/release_gate.py --mint`
   must print `RESULT: PASS` (exit 0) against production.
4. **Set required mode (owner only):**
   ```bash
   ssh -i ~/.ssh/oracle_oci oci
   cp /opt/opsroom-website/.env /home/opc/opsroom-env-backups/env_pre_grant_required_$(date -u +%Y%m%dT%H%M%SZ)
   grep -n '^LICENCE_GRANT_MODE=' /opt/opsroom-website/.env || echo 'LICENCE_GRANT_MODE=required' >> /opt/opsroom-website/.env
   cd /opt/opsroom-website && git pull --ff-only
   docker compose up -d --no-deps admin-api          # recreate: loads the compose env line and the .env
   docker exec opsroom-admin-api printenv LICENCE_GRANT_MODE   # must print: required
   ```
   (If the compose line from section 0 is not in yet, add it on OCI first through git:
   commit, push, pull, then recreate. Never edit a file inside the container.)
5. **Required-mode gate:**
   `python opsroom-website/tools/release_gate.py --mint --expect-required`
   must print `RESULT: PASS`: every Pro call without a grant returns 403
   `grant_required`, the same calls with a fresh grant return 200, old `/activate`
   and `/verify` still return 200, free and public routes still return 200.
6. **Watch for 24 h:** in admin -> Licensing check `Client reports` and alert badges;
   in the admin-api logs watch for `403 grant_required`, `403 grant_expired`,
   `abuse:` auto-revoke reasons. Roll back at once if real users see
   `grant_required` before they have the new app build: restore the `.env` backup,
   recreate admin-api, confirm `printenv LICENCE_GRANT_MODE` is `optional`.

Note: the app update channel still serves the old 0.96 build until the owner
publishes the new installer. Old builds do NOT send a grant. Do not switch to
`required` until the new build is the one users get (or accept that 0.96 Pro calls
will be refused with `grant_required`).

### Note for whoever runs the script from the test PC

After an abuse test (verify storm, many failed verifies, failed grant or attest
attempts) the failing IP is blocked by the 20-failures-in-10-minutes limiter
(`LICENCE_FAIL_LIMIT_10MIN`, HTTP 429 `rate_limited`). A re-run inside that
window fails on `activate` with 429 and proves nothing. Wait 10 minutes after
the last failed attempt, then run the script once. Do not re-run it in a loop:
every failed Pro call inside the window adds another failure and extends the
block. The server limiter is working as designed; this is not a gate failure.

## 2. App-side checklist (from drm_round2.md, item by item)

Server side is built and live-tested. Each item below is owned by chat A (app) unless
stated. "Gate" = `tools/release_gate.py` covers the server half.

| Item | Owner | Exact live test to run | Pass criterion |
|---|---|---|---|
| S1 Grant client: fetch ORP1 from `/api/licence/grant` with device proof, keep in memory, send `X-Opsroom-Grant` on every Pro call, refresh at 60% TTL, on 403 `grant_expired`/`bad_grant` retry once then fall back to free | Chat A | On the test PC (not the live sim PC) log in Pro, open a Pro feature (voice list, cloud sync, Pro roadmap or FO chat); in a local proxy or debug log confirm `X-Opsroom-Grant: ORP1.` is sent and no token is written to disk or logs. Wait 6 minutes with the app idle: confirm one refresh call to `/api/licence/grant`. Block `admin.opsroom.live` (firewall or hosts) and wait past 300 s: Pro content stops, free flight features still work, no crash. Try with the wrong system date (+10 min). | Header sent; token not on disk; one refresh after ~3 min; Pro data stops when blocked or expired; app stays usable |
| S2 Attestation client: challenge -> verify `server_sig` (kid from `/api/licence/public-keys`) -> sign `OR-Attest` -> attest; counter persisted and strictly increasing; every 30-60 min | Chat A | Attest once (log shows counter 1). Restart the app: counter 2, server 200. Edit the stored counter file back to 1: next attest gets 409 `counter_rollback`; app shows "Licence needs re-activation", falls back to free, does not loop. Reinstall or re-activate the same seat: counter is > last, not reset. | Counter grows, rollback refused, no loop, seat not reset |
| S3 Native licence core: device P-256 key non-exportable (CNG/TPM), Ed25519 grant/receipt verify in native code, no single bool return | Chat A | Check the device key is non-exportable: run a probe (or certutil/CNG export attempt) against the key store and show export fails. Run `strings` on the native DLL: no plaintext key, no `ORP1`/`OR-Attest` message text next to happy-path code. Inspect the managed caller with ILSpy: the Pro feature needs a data/key return from the native core, not only `IsPro == true`. | Export refused; no plaintext secrets; no single boolean gate in managed code |
| S4 Obfuscation: renamed/encrypted strings, control-flow, PDBs not shipped, native symbols stripped | Chat A | On a copy (temp folder), run `strings` + ILSpy/de4dot. List what is readable: API host names, header names (`X-Opsroom-Grant`, `OR-Attest`), "pro", "licence", endpoint paths. Also confirm crash logs still work. | No readable API host + header + endpoint strings in one place; no PDB in the installer; crash log still written |
| S5 Multi-point integrity: Authenticode + SHA-256 of own DLLs/native core against signed manifest, checked at start and before each Pro call, native + managed, fail closed to free | Chat A | On the copy, change 1 byte in a shipped DLL and in the native core (one at a time), start the copy: telemetry `integrity` event reaches the server (admin -> Client reports), Pro data stops, free features and sim link still work. Also swap in an older file. | Telemetry row appears; Pro data stops; free features keep working; telemetry event type `integrity` |
| S6 Telemetry client: queue `{type, code}`, signed with device proof, at start and every <=10 min, max 16, no free text, never blocks UI | Chat A | Trigger a test tamper event (attach a debugger or flip a local flag), send telemetry: admin shows `tamper` badge and a `Client reports` row with the masked key; no IP or user data anywhere; crash path writes the local crash log first. | Admin row visible; zero personal data; no UI block |
| S7 Release gate for the build: version same everywhere, SHA-256 of installer, smoke check on clean path, previous release kept | Chat A + owner | Install from the final installer on a clean folder. Record SHA-256 and version. Run S1-S6 against production. Chat A signs the table; owner re-checks. | Every line signed; gate script PASS |

Server half already proven live by `tools/release_gate.py` (optional mode, run
2026-12-29): activate/verify, grant issue + TTL 300 + no-store + no raw key, Pro
calls with grant (voice, sync, roadmap, FO chat), attestation counter 1/2, jti
replay 409, counter rollback 409, bad signature 401, tampered grant 403, missing
device header 403, other device header 403, other licence's grant 403, deactivated
seat 403, revoked key kills an existing grant 403, 7th device on a 6-seat key 409
`seats_exhausted`, tamper telemetry accepted and visible in admin, cleanup restored.

## 3. Red-team attack list (each must fail to unlock Pro)

Run these when chat A produces the final installer. Use a copy only. Server-side
items are already proven by `tools/release_gate.py`; the "app copy" column needs the
installer on a test PC.

| Attack | How | Must fail like this | Proved by |
|---|---|---|---|
| Patch the local gate | Ghidra on a copy of the native licence core + managed exe (section 4): flip the licence branch, NOP the check, force `IsPro = true`. Point the patched copy at production with a real Pro key that has no grant (or an expired grant). | Local Pro UI may unlock, but packs, voice, sync, roadmap, FO chat return 403 `grant_required` / `grant_expired` / `bad_grant`. No Pro data. Flight and VATSIM still work. In required mode the legacy key path is dead. | Gate: no-grant calls refused (required-mode run) |
| Replay a token | Replay an old grant (after 300 s), an old attestation receipt (after `exp`), an old `/verify` nonce, an old grant proof nonce. | 403 `grant_expired` / 409 `replayed` / 409 `bad_challenge`; counter rollback 409 | Gate (optional now: nonce replay, tamper, rollback; expired with `--expired-token`) |
| Copy the licence file to another PC | Copy the app data folder (licence file, device key container, counter) to a second PC with a different machine and start the app there. | CNG/DPAPI key does not move to another user or PC (S3): the copy cannot sign -> no grant, no attestation. If the whole store was exportable, the copied device key is the same device hash; it keeps that seat until deactivated or revoked, and cannot grow beyond 6 seats. | App copy (S3) + gate (7th device refused, revoked key stops grant) |
| Roll the clock | Set the Windows clock back 1 day, then forward 1 day, with a valid licence and a stale grant. | Server time is used for `exp`: an expired grant stays refused; local time does not unlock; attestation counter does not roll back; telemetry `clock` event appears. | Gate (server exp/counter) + app copy (local clock event) |
| Use an expired grant | Take a token saved from a gate run and use it after 300 s. | 403 `grant_expired`; the app refreshes once and continues only if the licence is still active. | Gate with `--expired-token` (unit test now) |
| Share a key across devices | Activate the key on 6 devices, then try the 7th. Then try 12 distinct devices in 24 h. | 7th device 409 `seats_exhausted`; 12 distinct devices auto-revoke with reason `abuse:many_devices`; the app shows revoked and clears its token. | Gate (7th device) + round 2 live (12 devices auto-revoke) |
| Share a key from many IPs / failed verify storm | Many devices or many IPs on one key; 40+ failed verifies on one key (round 3 fix: limiter-rejected attempts count). | Flags `many_ips` (hashed in memory only, IP never stored), auto-revoke `abuse:verify_storm`; 429 lockout holds. | Round 3 tests and live storm test (see lane evidence) |
| Fake local UI | Patch the app to show Pro pages with no server call. | Only cached content is visible; new packs, voices, sync, charts and FO replies need server data behind a valid grant. | Server design; state plainly in sign-off |

What still cannot be stopped on a desktop client (write this in the sign-off):
- A patched binary that unlocks local Pro UI chrome. No server data follows.
- A live grant stolen from the memory of a legitimate running client: usable up to
  300 s, on that device hash only, until the licence is revoked.
- Sharing the whole activated PC (one seat, one machine).
- A skilled cracker with enough time can still bypass client checks. The server
  refusal in required mode is the real control. Never say "uncrackable".

## 4. Ghidra procedure on a copy of the final app build

Do NOT run this now: chat A's build is still in progress and the live app and sim are
running on this PC. Do NOT open or edit `opsroom-app/source-dotnet`, the app chat's
live files, the live install folder or the running sim. Ghidra is installed on this
PC (`ghidraRun` is in PATH; headless: `analyzeHeadless`).

1. Make an evidence folder under temp, never in the project:
   `%TEMP%\opsqa\ghidra_gate\run1\`. Copy the final installer into it. Record
   `certutil -hashfile <installer> SHA256` and the version.
2. Extract or install the copy into `%TEMP%\opsqa\ghidra_gate\app\` only. Never run
   the patch against the live profile; if the copy must start, use an isolated
   Windows user or a sandbox and a test key minted for the attack (note
   `QA R3 GATE - REVOKE AFTER`, deleted after). Record the SHA-256 of the copied main
   exe and native licence DLL before any patch.
3. Static pass first: `strings -n 6` and ILSpy/de4dot on the managed exe/DLLs. Look
   for: API host names, `X-Opsroom-Grant`, `X-Licence-Key`, `/api/licence/grant`,
   `/attest`, `ORP1`, `OR-Attest`, "licence", "pro.", "IsPro", "Entitlement". Write
   the list in the report.
4. Ghidra: `ghidraRun` -> New Project in the temp folder -> Import File (native
   licence DLL with the native loader; managed exe/DLL with the .NET loader when the
   CLR manager is installed) -> analyse with defaults + demangler + .NET -> open
   Decompile window on functions named or referenced near the readable strings.
   Find the check or checks: return value, jump, or flag store.
5. Patch a COPY only: in Ghidra, select the instruction -> right-click -> Patch
   Instruction (or Ctrl+Shift+G) -> change `JNE/JZ` or force `MOV EAX, 1` / `xor eax,
   eax; inc eax` -> Export Program (original format) to a new file under temp. For
   managed code, ILSpy cannot save patches: use dnSpy (edit method -> save module)
   or a hex NOP; for a quick sanity NOP use a hex editor on a copy. Never overwrite
   the file in the evidence folder; keep `original` and `patched` side by side.
6. Run the patched copy in isolation with a QA Pro key that has NO grant (optional
   mode) and again in required mode: observe Pro UI vs server answers. Record every
   Pro call (status and error code) and a screenshot. Expected: local gate may look
   unlocked, server returns 403 `grant_required` (required mode) or legacy works only
   until required mode is on; no Pro data leaks.
7. Optional WebView pass if the app uses a WebView for Pro pages: patch the JS in the
   copy to fake entitlement, reload; the native side and the server must still lock
   the data.
8. Export the report to `lanes/raw/ghidra_gate/`: installer hash, file hashes
   (original vs patched), the strings/ILSpy list, screenshot, status table, patched
   copy hash. Delete the patched copies or keep them under temp only. Revoke and
   delete the attack QA key and its rows (same cleanup SQL as the gate script).

## 5. Sign-off block (fill at the gate)

| Field | Value |
|---|---|
| Date (UTC) | |
| App build version + installer SHA-256 | |
| App-side checklist S1-S6 signed by (chat A) | |
| Optional-mode gate result (`release_gate.py --mint`) | |
| OCI `.env` backup name before the switch | |
| Required-mode gate result (`release_gate.py --mint --expect-required`) | |
| Ghidra / patch attack result (`lanes/raw/ghidra_gate/`) | |
| Owner approval to keep `required` | |
| 24 h watch notes (grant_required / grant_expired / abuse counts) | |
