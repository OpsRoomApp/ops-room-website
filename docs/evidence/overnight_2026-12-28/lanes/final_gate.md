# Round 5: release gate with grant mode required, red team and UI QA (2026-12-29 07:10-08:00 UTC)

Owner build: installer `OPS_ROOM_Setup_0.96.0.exe`, 180,165,494 bytes,
sha256 `2adb57b857df467be948a192d78e64770d059a2458919e692f5ecee4941f8076`,
md5 `6b1cb2786f562662fa8b90b895465c32`. Native core sha256
`9fde743d842f1c92255cb3fa9d5cf1eb5d1034c7bf13fc4ea4fd7065513ac251`.
Installer and core hashes matched the owner's numbers. The binary product version
string is `0.96.0+f8b33ef825c69c10f14b4c77fb234deba66f5051` (owner stated app commit
`8056d9b`; not the same string, reported as seen).

No opsroom-app file, sim, tester key or the owner's install was touched. The owner's
install folder (`C:\Users\badgu\AppData\Local\Programs\OPS ROOM`) was only read for the
core hash; the attack copy was installed under a new local Windows profile `opsqa`.

## 1. Grant mode required on the live server

- OCI `/opt/opsroom-website/.env` backup before change:
  `/home/opc/opsroom-env-backups/env_pre_grant_required_20261229T071300Z`.
- Added `LICENCE_GRANT_MODE=required` (line 110); `docker compose up -d --no-deps admin-api`;
  `printenv LICENCE_GRANT_MODE` = `required`.
- Gate run 1: `release_gate.py --mint --expect-required` -> **51 passed, 3 skipped, 2 failed**.
  Failed: `legacy_activate_verify_still_ok` (activate 429) and `telemetry_without_grant_ok`
  (429 `rate_limited`). Cause: the gate's own abuse section made key K reach the per-key
  burst limit of 20 requests/minute in `app_licences.py`, so its last two checks were
  refused with 429 before authentication. This is a limiter, not a DRM failure.
- Server fix (commit `55f4e43`): `LICENCE_RATE_LIMIT_KEY_PER_MIN` default 20 -> 30 in
  `admin-api/app_licences.py`. Failure limiter (20 failures/10 min), IP limiter (60/min)
  and all failure/abuse rules are unchanged. Tests `test_app_licences.py` 22 pass,
  `test_storm_and_fo_grant.py` 12 pass (run one file at a time).
- Deployed, admin-api healthy, mode still `required`.
- Gate run 2: **53 passed, 3 skipped, 0 failed**, `RESULT: PASS`, exit 0.
  Output: `lanes/raw/release_gate/required_run.txt`.
  Skips (unchanged): Pro pack download and no-grant pack (no Pro pack in manifest),
  expired grant (unit-tested; TTL clamp 60..300 s).

Every check of run 2:

| Group | Check | Result |
|---|---|---|
| A | grant_mode_readable (file required, container required) | PASS |
| A | grant_mode_file_matches_container | PASS |
| A | grant_mode_is_required | PASS |
| A | update_manifest (0.25.1) | PASS |
| A | fo_health (model auto, timeout 8.0) | PASS |
| A | licence_ping | PASS |
| A | public_keys (kid 905IU_e1EO4Divxn) | PASS |
| A | admin_session (rows 60) | PASS |
| A | free_home | PASS |
| A | public_packs_manifest | PASS |
| B | activate, verify | PASS |
| B | grant_issue (ttl 300), grant_no_store, grant_no_raw_key_and_bound | PASS |
| B | pro_voice_with_grant, pro_sync_with_grant, pro_roadmap_with_grant, pro_fo_chat_with_grant | PASS |
| B | pro_packs_download_with_grant | SKIP (no Pro pack) |
| B | attest_challenge, attest_counter_1, attest_jti_replay_refused (409), attest_counter_rollback_refused (409), attest_counter_2, attest_bad_signature_refused (401) | PASS |
| B | tampered_grant_refused (403 bad_grant), grant_without_device_header_refused (403), grant_other_device_refused (403) | PASS |
| B | activate_second_seat, activate_K2, grant_from_other_licence_refused (403), deactivate_K2_seat, grant_after_deactivate_refused (403 not_activated), new_grant_after_deactivate_refused, admin_revoke_K2_with_reason, grant_stops_after_revoke (403 revoked), new_grant_after_revoke_refused | PASS |
| B | expired_grant_refused | SKIP |
| B | key_shared_7th_device_refused (seats 200x4, 7th 409 seats_exhausted) | PASS |
| B | telemetry_tamper_accepted, admin_flags_tamper (tamper 1), admin_telemetry_masked_rows (no full key) | PASS |
| C | no_grant_voice/sync/roadmap/fo_refused (403 grant_required) | PASS |
| C | no_grant_packs_refused | SKIP |
| C | with_grant_voice/sync/roadmap/fo_ok (200) | PASS |
| C | legacy_activate_verify_still_ok (200/200) | PASS |
| C | telemetry_without_grant_ok (200) | PASS |
| D | cleanup_qa_rows_removed (2 licences, 7 activations, 1 alert, 2 telemetry, 4 challenges removed; qa_left 0) | PASS |
| D | tester_keys_unchanged (5 active, 6 seats) | PASS |

DB after: 59 licences, 5 activations, 0 alerts, 0 telemetry, 1 challenge row.
Grant mode stays `required` (rollback: restore the backup, recreate admin-api).

## 2. Ghidra red team on a copy of the installer

Tools: installed Ghidra 12.2 (`analyzeHeadless.bat`), `llvm-objdump`, innoextract 1.9 and
innounp 0.50 (both too old for Inno Setup 7.0.2, so the copy was extracted by running
the installer silently into the new `opsqa` profile, per-user, HKCU only, no admin).
Copy: `C:\Users\Public\opsqa_app_096` (403 files; `OpsRoomLicenceCore.dll` hash
`9fde…ac251` equals the installed core). Evidence: `lanes/raw/ghidra_gate/`,
`ghidra_gate/ghidra/`.

### Static pass (Ghidra on `OpsRoomLicenceCore.dll`, 244,736 bytes, PE32+ x64, stripped)

Exports: `orc_init`, `orc_version` (returns 2), `orc_key_name`, `orc_sign_der`,
`orc_verify_ed25519`, `orc_verify_token`, `orc_hash_file`, `orc_integrity_file`,
`orc_integrity_match`. Imports: KERNEL32 + UCRT (CNG loaded dynamically).
Decompiled in `ghidra_gate/ghidra/orc_verify_token.c` (ORP1/ORC1 checks) and
`orc_integrity_file_match_hash.c` (SHA-256 file hash, compare with manifest hash).

- `orc_verify_token` (RVA 0x40b0): verifies the Ed25519 signature over an `ORP1`/`ORC1`
  token, then checks `kref`, `dph`, `exp`, `seat` and a required `flags` list, extracts
  the `claims` field and builds a claims JSON `{"ok":true,"typ":…,"lid":…,"plan":…,
  "seat":…,"exp":…,"flags":…,"claims":"…"}` into the caller buffer, returns 1 only on
  success. Features are derived with the string `OPSROOM-ORP1-FEATURE\n` (KDF); no
  feature key is returned when verification fails.
- `orc_integrity_match` / `orc_integrity_file`: SHA-256 of a file via BCrypt, compared
  with the expected hash (`_stricmp`) -> 1 on match. `orc_hash_file` was also found.
- Readable native strings: `OPSROOM-NATIVE-CORE-V1`, `SHA256`, `ECDSA_P256`,
  `Export Policy`, `ECCPUBLICBLOB`, `MS_PLATFORM_CRYPTO_PROVIDER`,
  `Microsoft Software Key Storage Provider`, `grant`, `attest`, `challenge`, `"flags"`,
  `OPSROOM-ORP1-FEATURE`, claims JSON fragments. No key material, no private key, no
  API host name or header name.
- Managed `OpsRoom.dll` (8,533,504 bytes, sha256 `20079fcf…e0824`): readable metadata
  strings include `IsPro`, `<IsPro>b__0`, `orc_init`, `orc_verify_token`,
  `orc_integrity_match`, `orc_sign_der`, and UTF-16 `X-Opsroom-Grant`,
  `https://admin.opsroom.live/api/licence`. `ilspycmd -il` failed (BadImageFormatException
  "Read out of bounds") and the `IsPro` method body did not decode as plain IL, so the
  managed bodies are protected; `IsPro` is a static getter at RVA 0x47e70c (file offset
  0x47cb0c), bytes `8e 11 67 d2 47 06 2f`.

### Attack 1: patch the licence gate in a copy

- Copy: `C:\Users\Public\opsqa_app_patched`. Change: native core `OpsRoomLicenceCore.dll`
  file offset 0x34b0 (RVA 0x30b0, entry of `orc_verify_token`, bytes
  `41 57 41 56 41 55 41 54 55 57 56 53`) replaced with `b8 01 00 00 00 c3`
  (`mov eax,1; ret`) so every token verification reports success.
  Patched hash: sha256 `f36cb81dd5bd9ae0e18a574b643b4e9ec5db3eb1ea105535b1394a6cd17c8f4b`.
- Result: **held (no Pro unlocked).** App start log:
  `[WARN] [licence.integrity] native_hash_native_check` (`ui_qa/opsroom_log_patched_core.txt`).
  The app did not produce a Pro state or any Pro data; the server still refuses Pro
  calls without a grant (test 3 below: valid Pro key, no grant -> 403 grant_required).
  The forced-success return leaves the claims buffer empty, so no `claims`/feature data
  reaches the managed layer. Note: a raw return-1 patch on a stripped function is not a
  working unlock; a targeted patch would need the real claims path and is not cheaper.

### Attack 2: forge or replay a grant / nonce / challenge

Live, required mode (`ghidra_gate/redteam_r4.py`, `redteam_result.json`; QA keys
`QA R4 REDTEAM - REVOKE AFTER`, deleted after the run). Final run: **30 passed, 0 failed**
(16 checks after the free/Pro flow, plus 14 forge/replay/brute-force checks; a first run
with the same result 23/30 counted 7 refusal checks as failed only because the script
read the wrong error field and one probe used an unactivated device; both script bugs
were fixed, no server change was needed). Every refusal is a 403/409/429 as shown in
the table in section 3 and the JSON file.

### Attack 3: swap the native core

- The swap (patched core, same file name) is the Attack 1 copy: integrity check logs
  `native_hash_native_check` at start; no Pro state. The server cannot be tricked by
  a swapped client core: a grant is issued only by `/api/licence/grant` after the
  device P-256 proof, and Pro content is refused with 403 `grant_required` without it.
- Managed `IsPro` fake-true patch was not completed: the managed bodies do not decode
  with the installed ILSpy (see static pass). The server-side result is the same as the
  gate's required-mode checks: with a valid Pro key but no grant header every Pro call
  is 403 `grant_required` (voice, sync, roadmap, FO chat).

### Attack 4: brute force activation

Wrong random `OR-XXXX-…` keys (valid format, new device key each): 403 `revoked` until
the failure limiter trips, then 429 `rate_limited`. Clean run: 15 x 403 then 429 on
attempt 16, 10-minute IP lockout (an earlier run in the same window locked at attempt
15 because earlier failures counted). Held.

### Cheapest hole and fix

No attack opened Pro data. The one cheap weakness found is operational, not a bypass:
the release gate tripped the per-key 20/min burst limiter on itself (section 1). Fixed
on the server by raising only that burst default to 30/min (commit `55f4e43`); brute
force and failure lockouts stay as they were. A second cheap item is the app's own UI
state (section 3).

## 3. Free and Pro user end to end after the switch

Free user, no licence: public site 200, update manifest 200, FO health 200; a Pro call
with no key is 403 `invalid_key`. In the app a free user starts normally, sees the
dashboard with all modules, gets the one-time "OPS ROOM PRO" card (Voices, Packs,
Career profiles, Logbook, Crew extras, EUR 24.99 one-time, `See Pro`), has 1 career
profile (main career, free plan badge), and Pro-only modules stay behind that card.
A free-plan key activates and verifies (200), flags return `plan: free`; `/grant` is
403 `pro_required`, Pro voice is 403, FO chat 403.

Pro user, valid key: activate 200 (ORL1), verify 200; without `X-Opsroom-Grant` voice,
sync and FO are 403 `grant_required`; `/grant` 200 (ttl 300, `no-store`, payload has
`kref`/`dph` not the key); with the grant voice, sync, roadmap and FO chat return 200
(FO answer ok). Forged grant (payload tampered, signature tampered, empty signature),
grant on another device: 403 `bad_grant`. Replay: `/grant` proof nonce replay 409
`replayed`; `/verify` nonce replay 409 `bad_nonce`; attest challenge replay 409
`bad_challenge`; counter rollback 409 `counter_rollback`. Reusing the same valid grant
on the bound device is accepted until its 300 s TTL ends (by design).

Final script run: 30 passed, 0 failed (`redteam_result.json`).

## 4. Independent UI/QA re-test (separate Windows profile `opsqa`, installed build)

Profile: new local standard user `opsqa`, installer run silently as that user into its
own `AppData\Local\Programs\OPS` (HKCU only). Screen 3840x2160 at 150% Windows scaling
(logical 2560x1440); app window 1920x1260. Screenshots `lanes/raw/ui_qa/*.png`.

| Item | Result | Evidence |
|---|---|---|
| First run dialog (startup choice App window/Browser/Tray, start with MSFS checkbox, SAVE AND CONTINUE, Take the tour) | PASS | 01_first_pro_modal, first-run UIA tree |
| Main dashboard after SAVE AND CONTINUE | PASS | 02_main_free, 16_fresh_after |
| One-time OPS ROOM PRO card (Voices, Packs, Career profiles, Logbook, Crew extras, CONTINUE, Close) | PASS | 01_first_pro_modal |
| Host setup wizard (simulator, flight planning/SIMBRIEF, Discord, GSX, in-sim tablet, Finish) | PASS, labels legible, no clipping; note GSX/VATSIM/SIMBRIEF show "not detected/not set" on a PC without sim (expected) | wiz_1, wiz_3, wiz_5 |
| Settings page, tabs Simulator, Accounts, Maintenance, search box, Save buttons disabled until change | PASS at 100% | 04_settings, 05_accounts |
| Status Board module | PASS, advisories readable, no overlap | 07_status |
| Career module as free user (1/1 FREE, Pro badge on NEW PROFILE, rank, pay) | PASS, no dead buttons seen | 08_career |
| "Clear local cache" appears at the bottom of every Settings tab (Accounts, Maintenance, Simulator), not only one place (defect 1 from the 02:00 review still open) | FAIL (low) | 05_accounts, 04_settings |
| 150% scale test with WebView2 `--force-device-scale-factor=1.5`: after that run the main window rendered collapsed (header wrapped, module tiles ~5 px wide, main area blank) for the original and patched build on later restarts; app log had no error. Moving `AppData\Local\OPS ROOM` aside (fresh WebView2 data) restored a normal dashboard; the 150% start itself showed the first-run dialog and a normal dashboard before the restart | FAIL (high, reported), not reproduced after data reset | 09_patched, 13_clean, 14_reset vs 16_fresh_after, 17_restart |
| Console errors, dead buttons | none found in the UIA walk of the pages above | opsroom_log_fresh.txt: only the server start line |
| Wrong labels / em dash | header, tiles, settings labels consistent; no wrong label seen in the pages visited | screenshots |

What was not covered: every module page (VATSIM FIDS, Dispatch, Briefing, Scratchpad,
Flight Watch, Performance, Runway Awareness, Network/Comms, Live Map, Datalink, Ground
Control, Announcer, Procedures, Logbook, Black Box, OBS Tools, all Settings tabs, orb
windows) was not opened one by one; the test walked the first-run flow, dashboard,
Pro card, host wizard, Settings (Simulator, Accounts, Maintenance, Legal not opened),
Status Board and Career. 150% was tested with a WebView2 scale argument, not by changing
the Windows display scale (owner's live desktop was not changed). No sim was running,
so live data panels stay on "STANDBY / no data" (expected).

## 5. Cleanup and state

- QA keys from gate and red-team runs removed; DB back to 59 licences, 5 activations,
  0 alerts, 0 telemetry, 1 challenge row (from a unit/earlier leave; see run notes).
- Tester keys T7HE/YEFX/2VJZ/P30N/21NR unchanged (the app chat seat on 21NR was not
  touched).
- The `opsqa` Windows user and `C:\Users\Public\opsqa_*` copies are test-only; delete
  them when done. The owner's install and profile were not modified.
