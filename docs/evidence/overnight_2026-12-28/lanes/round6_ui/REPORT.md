# Round 6: independent UI/QA on 0.96.0 (opsqa profile), tablet check, release gate

Date: 2026-12-29. Build: 0.96.0, commit `0a8aeb9`, installer `OPS_ROOM_Setup_0.96.0.exe`
(180,100,882 bytes, sha256 `903509ebda3da45df6dc2dd427f07b4862d0f9cd202093a24dcab60e61d2f64a`).
No `opsroom-app` code was changed. Nothing was pushed.

## Result in one look

| Lane | Result |
|---|---|
| Release gate against live OCI | 53 pass, 3 skip, 0 fail, exit 0 (`lanes/raw/release_gate/round6_run.txt`) |
| MSFS 2024 tablet package (read-only) | Pass: both packages 0.96.0, all files match dist, layout sizes exact (`lanes/round6_tablet/REPORT.md`) |
| Fresh interactive install as opsqa | Pass: hashes match dist, wizard 7 pages clean at 150%, low copy finding |
| First run (Pro intro, 6 wizard steps, home) | Pass except home banner overlap (R6-02) and See Pro landing (R6-03) |
| 150% sweep (1267x791 CSS, dpr 1.5) | 19/19 modules, 11/11 Settings tabs clean; 2 standalone pages fail (R6-01) |
| 100% sweep (1600x1000, dpr 1) | 19/19 modules, 11/11 Settings tabs, all standalone pages clean |
| Orb (installed exe, all states) | Pass: 11 states at 150% and 100%, 0 clipped, 0 em dashes |
| Bug count | 3 real (1 High at 150%, 1 Medium/High styling, 1 Medium functional), 2 Low, 1 note |

## Ranked bug list

### R6-01 High (150% only): standalone `/vatsim-fids` and `/traffic-board` clip and collide
- At 1267x791 CSS (150% scale) the board rows are 1309 px wide in a 1267 px viewport. The
  STATUS column starts at x=1019 and ends at x=1319 (15 elements outside the right edge).
  The row text runs together and "DELAYED 29 M" is cut at the edge.
- At 1600x1000 (100%) the same pages are clean (`s100/page_traffic-board_settled.png`).
- Note: these are the standalone pages (OPEN FIDS / second-screen board), not the in-app
  VATSIM FIDS module, which is clean at both scales.
- Evidence: `s150/page_vatsim-fids_settled.png`, `s150/page_traffic-board_settled.png`,
  `retest.json` (`150:/vatsim-fids`, `150:/traffic-board`: outside lists, `left 1019 right 1319 vw 1267`),
  `s100/page_traffic-board_settled.png`.
- Not covered by chat A's 150% standalone list.

### R6-02 Medium/High: home Pro banner is hidden by the status strip at 150%
- Viewport 1267x791: banner y=731..783 (h=52), fixed `#statusStrip` top=761, so 22 px of the
  banner is hidden. The "See Pro" button and the "×" (y=740..774) are covered for their
  lower 13 px. Page height = viewport height, so the banner cannot be scrolled into view.
- The top 21 px stay clickable (`elementFromPoint` centre = `pro-banner-link`), so the button works.
- The same crop is visible in chat A's own 150% screenshot (`s150/crop_compare.png`, right side).
- Evidence: `s150/first_03_home.png`, `s150/home_01.png`, `s150/first_run.json` (home.banner),
  `s150/sweep_150.json`.
- At 100% the banner sits fully above the strip (`s100/home_01.png`).

### R6-03 Medium: "See Pro" opens Settings on the Simulator tab and does not show the licence panel
- Click on home "See Pro" lands on `#system` (Settings) with the Simulator tab active:
  headings `Settings STORED ON SIMULATOR PC`, `SIMULATOR`. The LICENCE & PRO panel has
  width 0 (hidden).
- Root cause: `openPro()` in `opsroom.js` line 12446 calls `showPage('system')` and scrolls to
  `#licencePanel` after 60 ms, but `#licencePanel` is `data-settings-category="Display"`
  (`index.html` line 1239) and is hidden unless the Display tab is selected. It needs to switch
  the Settings tab to Display first.
- Evidence: `s150/first_04_see_pro_landing.png`, `s150/first_run.json` (`see_pro_click`:
  `hash #system`, `panel w=0 y=0`), `retest.json` (`150:Settings:Display` shows the panel in
  the Display tab), `s150/settings_display.png`, `s150/dialog_see_pro_licence_panel.png`.

### R6-04 Low (copy): installer wizard keeps default filler subtext
- Every Inno page still shows the stock sub-lines: Welcome "This will install OPS ROOM 0.96.0
  on your computer." / "Click Next to continue.", Licence and Privacy subtitles, Install
  location instructions, Select Start Menu Folder, Installing, Finish.
- `installer/Inno/OpsRoom.iss` `[Messages]` lines 68-81 keep these strings. This is contrary to
  the round-10 note that they were removed.
- One title per page, no clipping, Next disabled until the licence or privacy box is ticked
  (`installer/02_licence_unchecked.png`, `02b_licence_checked.png`, `03_privacy_unchecked.png`).
- Evidence: `installer/01_welcome.png` .. `07b_finish_launch_unchecked.png` (7 pages at real 150%).

### R6-05 Low: split-flap glyph cells overflow (cosmetic)
- `span.flap-char` scroll width 14-18 px in an 11 px cell and 38 px in a 27 px cell (same at 100%
  and 150%). The airport name flap is 776 px scroll width in a 595 px box at 150%.
- Effect: the airport name "FRANKFURT MAIN" shows slight ghosting at 100% (readable), and the
  flap scan always reports 25 clipped items. Visible in `s100/page_vatsim-fids_settled.png` and
  in R6-01 at 150%.

### R6-06 Note (tablet, not user-facing)
- `OPSRoomTablet.html` line 737 has one em dash inside a JS comment. The package version is
  only in `manifest.json`; HTML/JS carry no version string. MSFS 2020 Store/Steam Community
  copies remain 0.25.0 (old) - note only.

## What passed

- Release gate: `python tools/release_gate.py --mint --expect-required` against live OCI:
  53 pass, 3 skip, 0 fail, RESULT PASS, exit 0; DB 59 licences / 5 activations / 0 alerts /
  0 telemetry / 0 challenges before and after; grant mode required (file and container).
  Skips: no Pro pack (x2), expired grant. Output: `lanes/raw/release_gate/round6_run.txt`.
- Tablet: Community `ops-room-tablet` and `ops-room-efb` both package_version 0.96.0, every file
  sha256 equals `opsroom-app/source-dotnet/dist/simobjects/*`, layout sizes/dates exact, no
  missing or extra files. Read-only; nothing modified. (`lanes/round6_tablet/`.)
- Fresh install as opsqa: old build uninstalled, old data backed up, installed to a clean
  profile; `OpsRoom.dll`, `OpsRoom.exe`, `OpsRoom.Launcher.exe`, `OpsRoomLicenceCore.dll` hashes
  match dist; the installer did not start the app.
- First run (1267x791 dpr 1.5): Pro intro modal clean (0 clipped, 0 em dash); host wizard
  6 steps (Welcome/Simulator, Flight planning, Datalink, Community, Preferences, In-sim tablet)
  with Skip All/Back/Continue/Finish, 0 clipped, 0 em dash, 1 title each; home loads.
- 150% sweep (post-setup state, `s150/sweep_150.json`): 19/19 modules load (Status, VATSIM
  FIDS, Dispatch, Briefing, Scratchpad, Flight Watch, Performance, Runway Awareness,
  Network/Comms, Live Map, Datalink, Ground Control, Announcer, Procedures, Logbook,
  Black Box, Career, OBS Tools, Settings); 1 h1 each, 0 clipped, 0 em dashes, 0 filler.
  11/11 Settings tabs load, 1 h1 "Settings", 0 clipped, 0 em dash; cache panel only on
  Maintenance. Standalone pages: 200 except `/streamer` and `/cloud-logbook` 404 on the free
  plan (by design).
- 100% sweep (`s100/sweep_100.json`, 1600x1000 dpr 1): 19/19 modules and 11/11 tabs clean.
  All standalone pages clean after the split-flap settles (`retest.json`), home banner fully
  visible.
- Dialogs: Pro intro, bug report (`s150/dialog_bug_report.png`, clean), Logbook scoring rules.
- Overlap reachability (`retest.json`): every button/heading that overlapped the masthead or
  status strip on modules (Live Map, Ground Control, Announcer, Logbook, Career) and Settings
  tabs (Simulator, Audio and voice, Notifications, Display) clears the bar and is hit by its
  own centre after `scrollIntoView` (inViewport true, overlap negative). Scrollable content
  under fixed bars is not a defect; the home banner (R6-02) is the only non-scrollable case.
- Orb (`orb/`): the installed `OpsRoom.Windows.exe` was launched live as opsqa in `--floating`
  mode against the test server; the collapsed window is 84x84 at 150% and was captured with
  PrintWindow (`orb/01_orb_collapsed_150.png`). All other states were rendered with the app's
  own `--render-toolbar` using the live server settings (`orb/orb_state.json`, `render_log.txt`)
  at 150% (scale 1.5) and 100% (scale 1): collapsed, expanded bar (Deck, Cabin, Chime, Ground
  crew, Check, Intercom, Audio, Options, Power), sheets Cabin, Ground crew, Checklist, Cabin
  audio, Options, Intercom, Intercom "Who to call", hover Hush, and status "First officer
  muted". 0 clipped, 0 em dashes, one header each, consistent icons and labels
  (`orb/02..11_*_150.png`, `*_100.png`).

## Limits of this run

- 150% is the real opsqa display scale (dpr 1.5, CSS viewport 1267x791). 100% is a Playwright
  viewport 1600x1000 at dpr 1, not a native Windows 100% change (opsqa is fixed at 150%).
- The opsqa launcher cannot run while the owner's launcher is running (per-session mutex
  `OpsRoom.Launcher`), so the UI passes drove the installed server's served pages in Playwright
  Chromium with the app-window init class that `AppWindow.cs` injects. The native WebView2
  window itself was not driven this round.
- The installer wizard was captured at 150% only; 100% was not run (the wizard is DPI-unaware).
- Orb: a synthetic PostMessage click on the layered window did not expand the bubble, so the
  live expand/collapse click path was not verified; states were verified through the app's
  renderer and the live collapsed capture.
- MSFS live pass and the owner's app were not touched. `/streamer` and `/cloud-logbook` 404 are
  the designed free-tier responses.

## Needs from the owner

1. Decide if R6-01 (standalone FIDS/traffic board at 150%) and R6-02 (home banner at 150%) are
   fixed for 0.96.1; both are CSS-only. R6-03 is a 3-line JS fix in `openPro()`.
2. R6-04 installer copy: keep or remove the Inno filler lines before release.
3. Real window check on his PC: the home banner at 150% and "See Pro" landing are visible on his
   own install now; the orb click test can be confirmed in the live sim.
4. Free-tier `/streamer` and `/cloud-logbook`: no action unless the 404 is not intended.

## Evidence index

- `installer/` - 7 wizard pages + checked/unchecked states at 150%.
- `s150/` - first run (`first_*`), 150% sweep (`home_01.png`, `mod_*.png`, `settings_*.png`,
  `page_*.png`, dialogs), `sweep_150.json`, `crop_compare.png`.
- `s100/` - 100% sweep (`home_01.png`, `mod_*.png`, `settings_*.png`, `page_*.png`,
  `page_*_settled.png`), `sweep_100.json`.
- `orb/` - 11 states at 150% and 100%, live collapsed capture, `render_log.txt`, `orb_state.json`.
- `retest.json` - settled FIDS/traffic-board scan and overlap reachability.
- `scripts/` - `r6_probe.py`, `r6_diag_home.py`, `r6_probe2.py`, `r6_probe3.py`, `r6_sweep.py`,
  `r6_firstrun.py`, `r6_retest.py`.
- Helper scripts used as opsqa: `C:/Users/Public/opsqa_r6/` (temp; removed after the run).
