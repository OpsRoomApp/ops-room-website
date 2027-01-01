# opsroom.live website round r22 evidence

Date: 2026-01-01 (UTC)
Site repo: `opsroom-website`
Previous live commit: `1e1ad7e`
App build used for screenshots: OPS ROOM `0.99.20` (installed app, Pro licence active, seat 1)
App version and Pro state unchanged by this round. Website version stays `0.25.1`; Pro stays Coming soon.

## What this round changed

1. Removed the floating detail-crop loupe from every screenshot. The airline section now shows four real captures, one per theme: default no airline, Lufthansa, easyJet, Austrian (ICAO DLH, EZY, AUA in the app theme store; Announcer override checked with EZY and restored to AUTO).
2. Removed the fake interactive HTML seat map. Home and Features now show the real OPS ROOM Cabin screen (seat plan, passenger panel, crew and cabin state) plus truthful cabin facts.
3. First officer chat now has exactly 5 preset questions (3 flight, 2 non-flight) with real Iris answers and playable real audio. No free text, no canned fallback loop, no FO switcher.
4. Varied page composition and screenshot framing. Added subtle scroll reveals (fade/rise, reduced motion respected).
5. Features and Home lead with unique features (talking FO, cabin simulation, live status board, airline themes). Common EFB tools sit lower.
6. Home, Features and Pro each have a different structure and rhythm.
7. Cut oversized vertical gaps. Added spec rows, bullets and comparison tables with real app facts.
8. Removed the airline logo strip. No airline affiliation claim.
9. Rewrote maker and page copy in a grounded human voice.
10. Replaced all old v0.99.x screenshots on public pages with fresh r22 captures.

## Fresh app screenshots (public/screenshots/r22-*.webp, 1600x1000, from live app v0.99.20)

| File | What it shows |
| --- | --- |
| `r22-status-board` | Status Board, default graphite look, no OFP loaded |
| `r22-home` | Home module grid |
| `r22-crew` | Crew page with Iris, Miles, Sana and Rex |
| `r22-cabin` | Real Cabin page: A320 seat plan, passenger panel, doors, crew list, Cold & dark state |
| `r22-announcer` | Announcer page with Cabin overview, crew and passengers panel |
| `r22-announcer-override` | Announcer page with Airline override set to EZY (restored to AUTO after capture) |
| `r22-career`, `r22-packs`, `r22-briefing` | Career/Finances, Packs, Briefing |
| `r22-live-map`, `r22-fids`, `r22-logbook`, `r22-logbook-debrief`, `r22-black-box`, `r22-obs-tools`, `r22-ground`, `r22-audio` | Remaining app screens for secondary pages |
| `r22-airline-no-airline` | Status Board, no airline/default look |
| `r22-airline-lufthansa` | Status Board, Lufthansa theme (DLH) |
| `r22-airline-easyjet` | Status Board, easyJet theme (EZY) |
| `r22-airline-austrian` | Status Board, Austrian theme (AUA) |

Raw captures and manifests: `app_raw/` (`capture_manifest.json`, `capture_manifest_extra.json`, capture scripts). Airline theme captures used an isolated profile copy on a private port, with the app's own theme resolver; the live profile on 8080 was used for the Pro pages and the real Cabin screen. The live app was left on the Home page with the airline override on Automatic.

## First officer presets (fo_presets.json)

Lines are the real OPS ROOM 0.99.20 app fallback replies for Iris from `opsroom-app/source-dotnet/src/OpsRoom/data/first_officer_characters.json`; audio is generated through the app's own `/api/speech/tts/test` with the app's Iris local voice (Phonon Marlowe). Files: `public/audio/fo/iris-{weather,fuel,landing,how-are-you,thanks}.mp3`.

Note: the installed app's two-way LLM relay returned `relay_unavailable` in this build (the live relay requires an `X-Opsroom-Grant` header the app does not send), so the presets use the app's real local FO replies and voice rather than invented lines. All 5 answers were clicked and their audio played in a browser check (`fo_presets.json`).

## Site evidence (1440 and 390)

- `1440/{home,features,pro}.png`, `390/{home,features,pro}.png`: full-page captures of the final preview build, scrolled so every lazy image loaded.
- `report.json`: per-page HTTP status, image counts, headings (one two-tone split per h1/h2, no gradient text), overflow, console errors, loupe count, airline logo strip, old canned chat, fake cabin demo, em/en dashes.
- `problems.json`: `{"problems": [], "checked": 6}`.
- `css_audit.json`: source CSS has 0 pill radii, 0 gradients, 14 circle radii; built CSS checked by the same script.
- `slop/`: baseline and final after AI-detector results (`baseline/report.md`, `after/report.md`, screenshots, copy text, JSON).
- `fo_presets.json`: FO preset lines, audio checks and app clean-state check.

## Limitations / notes

- ZeroGPT still rates each page high (see `slop/after/report.md`). The copy is factual spec text with short lines, and the live panel includes UI strings that detectors read as copy. Real scores are reported as measured; nothing was faked.
- GPTZero and Sapling blocked automated use (browser verification / HTTP 403 bot check); ZeroGPT and Scribbr produced scores. Scribbr's free tier only scores the first 200 words.
- The app's airline theme folders are keyed by ICAO (DLH/EZY/AUA). The Announcer override was verified with EZY; U2/OS labels did not resolve theme folders in the app, so the captures use the real theme keys easyJet=EZY and Austrian=AUA.
- `r22-cabin` is the real Cold & dark state. Cabin stage tiles are indicators without simulator telemetry.
- `r22-packs` shows the installed app's own `BUY PRO` button and `FREE THEME` tags as rendered by the app build; the website still says Coming soon and has no purchase action.
