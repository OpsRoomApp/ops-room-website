# OPS ROOM 0.99.0 app screenshots for the website (100% and 150% DPI)

Captured 2026-12-30 from the installed Windows build at
`C:\Users\badgu\AppData\Local\Programs\OPS ROOM`.

## How they were captured

- Launched the installed `OpsRoom.Launcher.exe --port 19062 --tray` against a throw-away profile
  under the system temp folder (seeded `launcher.mode=tray`, `setup_done=true`,
  `cockpit.floating_windows=false`, so no first-run window, browser or floating orb opened).
- `OPSROOM_LAUNCHER_NO_BROWSER=1` was set. The launcher spawned the installed `OpsRoom.exe`
  from the same folder.
- `/api/health` returned `version: 0.99.0`; `/api/tier/status` returned `plan: free`,
  `licensed: false`. `/api/launcher/status` returned `mode: tray`, `setup_done: true`,
  `first_run: false`, `floating_windows: false`.
- Drove the local UI with Playwright (Chrome, headless) with the same
  `opsroom-app-window` class the desktop app window injects. External requests were allowed
  so Live Map tiles could paint. A sample SimBrief plan (DLH7AM, EDDF-EDDM, Lufthansa A320
  D-AIHM, FL230) and a continuously refreshed EDDF ground telemetry file were supplied
  through `OPSROOM_PLAN_FILE` and `OPSROOM_TELEMETRY_FILE`.
- `100` = viewport 1600x1000, deviceScaleFactor 1 -> raw PNG 1600x1000.
- `150` = viewport 1267x791, deviceScaleFactor 1.5 -> raw PNG 1901x1187.
- No licence was activated. Pro areas show the real free-tier preview/locked state.
- 0 console errors and 0 page errors in both viewports. No "OPS ROOM is not responding"
  toast in any kept capture.
- Stopped only our own launcher process tree (`taskkill /T /PID`) and verified port 19062
  closed. Other running `OpsRoom.exe` processes were left alone. The real user profile was
  not opened or modified. The first launcher pass was discarded because another process
  stopped it mid-run; the clean pass in this folder is the second run on port 19062.

## Files

- `raw-100/<name>-100.png`: untouched 1600x1000 captures.
- `raw-150/<name>-150.png`: untouched 1901x1187 captures (150% Windows scale).
- `final/<name>-099.png`: web-ready 1600x1000 PNG from the 100% capture.
- `final-150/<name>-099.png`: web-ready 1600x1000 PNG from the 150% capture (resized from 1901x1187).
- `webp/<name>-099-{1600,800,400}.webp`: WebP from the 100% capture (quality 82, method 6).
- `webp-150/<name>-099-{1600,800,400}.webp`: WebP from the 150% capture.
- `manifest.json`: per-capture route, viewport, pixel size, notes, text sample, locked/Pro markers.
- `logs/`: launcher log, server log and backend log from the clean run.
- `capture_099.py`: reproducible capture script.

## Captures (12 screens at both 100% and 150%)

| Name | Screen | What is real in the frame |
|---|---|---|
| `status-board` | Status Board | Loaded sample DLH7AM EDDF-EDDM Lufthansa A320 D-AIHM, FL230, EDDF live position 360 FT. |
| `crew` | Crew (`/first-officer`) | Free tier: Iris with Play sample, Iris/Miles/Rex/Sana strip, "What Pro Unlocks" list, unlock banner. |
| `announcer` | Announcer | Cabin overview, "Cabin crew and passengers PRO", "Cabin service timeline PRO", PA in cockpit. |
| `career` | Career | Main career profile (1/1 FREE), Cadet rank, 0% to Second Officer, pay, reputation, contract, type ratings. |
| `live-map` | Live Map | World map with VATSIM layer toggles and the Ground Route (Pro) panel. |
| `ground` | Ground Control | Turnaround/status, ground crew, service sequence, GSX/manual service panel. |
| `logbook` | Logbook | Progress, career totals, current flight, flight records, flight debrief. |
| `logbook-debrief` | Logbook (scrolled) | Flight Debrief and Fleet Hangar PRO section. |
| `black-box` | Black Box | Flight data recorder, black box indexed, add-ons, download. |
| `obs-tools` | OBS Tools | Overlay setup, layout/canvas, data fields, browser source URL, labels. |
| `audio` | Settings > Audio and voice | Output devices, volumes, radio/cabin PA character, callout volume, test buttons. |
| `packs` | Theme & airline packs (`/packs`) | Free-tier licence box, 6 Pro theme packs, airline background note. The app page itself shows a BUY PRO button; no purchase was attempted. |

## Notes for using them on the website

- Use `final/` + `webp/` (100%) for dense feature cards: more rows fit in one frame.
- Use `final-150/` + `webp-150/` where larger UI text reads better; both sets are 1600x1000
  after export, so layouts do not need different aspect ratios.
- The Crew, Announcer, Career, Packs and Logbook frames are truthful free-tier views and show
  PRO badges. Captions should not call them fully unlocked Pro screens.
- The Packs frame shows a BUY PRO button inside the installed app. That button is part of
  the 0.99.0 build, not the website.
