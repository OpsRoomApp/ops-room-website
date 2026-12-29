# Round 6 tablet package check (read only)

Date: 2026-12-29. Checker: subagent lane `round6_tablet`.
Raw data: `tablet_check.json`. Script: `check_tablet.py`.

Nothing under `opsroom-app` or the MSFS Community folders was changed. MSFS was not
launched. Only this evidence folder was written.

Paths checked:

- Built output (chat A source): `opsroom-app/source-dotnet/dist/simobjects/ops-room-tablet`
  and `opsroom-app/source-dotnet/dist/simobjects/ops-room-efb`.
- MSFS 2024 Store Community:
  `C:/Users/badgu/AppData/Local/Packages/Microsoft.Limitless_8wekyb3d8bbwe/LocalCache/Packages/Community/ops-room-tablet`
  and `.../ops-room-efb`.
- MSFS 2020 Community (note only): Store `.../Microsoft.FlightSimulator_8wekyb3d8bbwe/LocalCache/Packages/Community`
  and Steam `.../Roaming/Microsoft Flight Simulator/Packages/Community`.

## Verdict

| # | Check | Result |
|---|---|---|
| 1 | `manifest.json` package_version reads 0.96.0 (dist and Community) | PASS for tablet and EFB |
| 2 | Every file exists in both trees, sha256 matches, no missing or extra | PASS, 3/3 files each, plus manifest and layout identical |
| 3 | `layout.json` entries: real file, size equals file size, no missing files, valid FILETIME near mtime | PASS, 3/3 entries in each tree, date delta 0.000 s |
| 4 | Version stamp in installed HTML/JS | PARTIAL: 0.96.0 is in `manifest.json` only. HTML and JS carry no 0.96.0 string. Installed copies are byte-identical to dist |
| 5 | Old stale layout (HTML 26190 vs 26410) | FIXED: layout now declares 26410 in dist and Community |
| 6 | MSFS 2020 Community copies | OLD: still 0.25.0 with HTML 17960 bytes (not updated by chat A). Layout matches those old files. No EFB there |

## 1-3. ops-room-tablet (MSFS 2024 Community vs dist)

Manifest: title `OPS ROOM Tablet`, creator `OPS ROOM`, manufacturer `OPS ROOM`,
`package_version` `0.96.0` in both trees, `minimum_game_version` `1.0.0`.
`manifest.json` sha256 `1df0e7ce4ab48d9e1fe8ee8641d739aa1216d722174db70830335ca7282bf50e`
(installed = dist). `layout.json` sha256
`516c44be0e339749508095cc9851d0f4531f2b15e6863af40fcc53d6e276c907` (installed = dist).

| File | Size | Installed = dist sha256 | Match | Layout size (declared / actual) | Layout date UTC | File mtime UTC | Delta |
|---|---|---|---|---|---|---|---|
| `InGamePanels/InGamePanel_OPSRoomTablet.spb` | 688 | `eefc6b563ce52874cac29e17d0cc3dcee888248cc7804e8a9ef5d37cf8df0265` | yes | 688 / 688 | 2026-12-22T07:56:41Z | 2026-12-22T07:56:41Z | 0.000 s |
| `html_ui/InGamePanels/OPSRoomTablet/OPSRoomTablet.html` | 26410 | `7a24bc704bed9b2854d2d63726efefa722b01ff7c3adbdc61e83d5a2b1e2d495` | yes | 26410 / 26410 | 2026-12-28T10:49:51Z | 2026-12-28T10:49:51Z | 0.000 s |
| `html_ui/icons/toolbar/ICON_TOOLBAR_OPS_ROOM.svg` | 1086 | `0db18b14f63700c559710fa0a402925bb82acf3dfb1ac3efb660c3dffee51f38` | yes | 1086 / 1086 | 2026-12-22T07:56:41Z | 2026-12-22T07:56:41Z | 0.000 s |

Missing in Community: none. Extra in Community: none. Files missing from layout: none.
Layout entries without a file: none. Duplicate entries: none.
FILETIME values (raw): svg `134423998014358464`, html `134429285915935712`,
spb `134423998014378448`. All are valid signed 64-bit FILETIME values.

## 4. Version stamp in content

- Tablet `OPSRoomTablet.html` and toolbar SVG: no `0.96.0`, `0.96`, `v0.96` or
  `version` marker. The only version stamp for the package is `manifest.json`
  (`package_version: 0.96.0`).
- EFB `OPSRoomEfb.js`: the only version text is `EfbApiVersion = "1.0.3"` (the
  simulator EFB API version) and `getVersion()` returns an empty string. No
  `0.96.0` marker. Installed copy equals dist byte for byte.
- One em dash exists in `OPSRoomTablet.html` line 737, inside a JS comment
  (`// Open: probe + mount if needed. Closed: do nothing — the sim blocks`).
  It is not user-facing text.

## ops-room-efb (secondary, MSFS 2024 Community vs dist)

Manifest: title `OPS ROOM EFB`, creator/manufacturer `OPS ROOM`,
`package_version` `0.96.0`, `minimum_game_version` `1.0.0`.
`manifest.json` sha256 `ccfdb0b0b0bcfb2fe4f8a66584f64222db72cc925c07c0c3e06d08e89fef380e`
(installed = dist). `layout.json` sha256
`2a061f8bba1b662dc35e86edeb41211c3a3373a9496ee80b402d9b8b956967be`
(installed = dist).

| File | Size | Installed = dist sha256 | Match | Layout size (declared / actual) | Layout date UTC | File mtime UTC | Delta |
|---|---|---|---|---|---|---|---|
| `html_ui/efb_ui/efb_apps/OPSRoomEfb/Assets/app-icon.svg` | 719 | `8d62d62ce799ba8d09cc3e801aea880639e5a4df3a52bcae4cd4d213c3f86c60` | yes | 719 / 719 | 2026-12-22T07:56:41Z | 2026-12-22T07:56:41Z | 0.000 s |
| `html_ui/efb_ui/efb_apps/OPSRoomEfb/OPSRoomEfb.css` | 1754 | `1d24f59c3191669bd6db4db09656085516e503f9f8397be2c4c29145a2484404` | yes | 1754 / 1754 | 2026-12-22T07:56:41Z | 2026-12-22T07:56:41Z | 0.000 s |
| `html_ui/efb_ui/efb_apps/OPSRoomEfb/OPSRoomEfb.js` | 10770 | `ea7df21e04817b88a85039b8a29198e29971fd68aa3f09e744590751880b4bfe` | yes | 10770 / 10770 | 2026-12-22T07:56:41Z | 2026-12-22T07:56:41Z | 0.000 s |

Missing/extra files: none. Layout missing/extra/duplicates: none.

## 6. MSFS 2020 Community folders (note only, not changed)

Both MSFS 2020 Store and MSFS 2020 Steam Community folders contain
`ops-room-tablet` at `package_version: 0.25.0` (old build):

| File | Installed size | Installed sha256 | Equals dist | Layout size (declared / actual) |
|---|---|---|---|---|
| `InGamePanels/InGamePanel_OPSRoomTablet.spb` | 688 | `eefc6b563ce52874...` (same as dist) | yes | 688 / 688 |
| `html_ui/InGamePanels/OPSRoomTablet/OPSRoomTablet.html` | 17960 | `9e1147f82b52ab12...` (old) | no | 17960 / 17960 |
| `html_ui/icons/toolbar/ICON_TOOLBAR_OPS_ROOM.svg` | 1086 | `0db18b14f63700c5...` (same as dist) | yes | 1086 / 1086 |

The 2020 layout files are internally correct for the installed old files, but the
2020 packages were not updated to 0.96.0. No `ops-room-efb` exists in the 2020
folders. This is a report note only; no change was made.
