# Website round r7 report (2026-12-30)

## Scope

Local rebuild of the opsroom.live landing page only, per `website-redesign-brief.md`.
No deploy, no push, no server step, no `update.json` change. The live site stays
0.25.1. The app repo was not touched by this lane except this round's log at
`docs/changelog/round_2026-12-30_r7-website.md`.

## What changed

- Fixed one static brand palette in `src/index.css`: near-black navy background
  (`#060a11`), lighter navy panels (`#0a1019` / `#0e1622`), ice-blue text
  (`#d7e3f4`), one cool blue accent (`#58b7ff`). Removed the warm `.site-warm`
  amber override; `Layout.jsx` no longer adds `.site-warm`. No gold or amber
  tokens or hardcoded gold colours remain in `src`.
- Rebuilt `src/pages/Home.jsx` and `src/pages/home.css` with this order:
  1. Hero with the exact approved headline, description, four bullets and two
     buttons (`Download for Windows`, `See Pro`), plus the live app panel.
  2. `What OPS ROOM does.` with the existing nine rows, one line each.
  3. `Your first officer.` with two equal highlights and four FO cards.
  4. `Cabin and ground crew.` with a moving top-down cabin deck, Pro badge,
     and two distinct controls shown: `Cabin announcement` (pill) and
     `Open cabin` (rectangular blue-outline control).
  5. `Airline packs.` with the real four-clip announcement player and the six
     free pack codes.
  6. Modules strip with all 18 named modules and one short line each.
  7. `Career and logbook.` with a five-step flow and Pro badge.
  8. One `Ops Room Pro` section: five lead features (Voices, Airline packs,
     Cabin simulation, Career, Logbook), `€24.99 paid once`, `Including VAT`,
     `Coming soon` disabled button, and `Use on up to 6 PCs.` as a small
     footnote under the feature list.
  9. Closing CTA with `Download for Windows`, then the existing footer with
     `made with <3 by exzonom`.
- Added `src/components/HomeLivePanel.jsx`: three tabs (`VATSIM FIDS` default,
  `Status Board`, `Live Map`). VATSIM FIDS uses the live VATSIM feed and shows
  ten departures. Status Board shows recorded sample flights with a live UTC
  clock and visible stepping. Live Map uses the community feed; when the feed
  is empty or unavailable it uses three recorded sample flights labelled
  `RECORDED SAMPLE · 30 DEC 2026`.
- Added `src/components/HomeCabinDeck.jsx`: animated top-down deck with seats,
  exit row, cabin crew and boarding passengers in the app's seat and crew
  visual language. Motion stops under reduced motion.
- Rewrote `src/components/HearTheCrew.jsx` and `crew-studio.css`: four cards
  with the real app portraits (copied to `public/crew/{iris,miles,sana,rex}.jpg`),
  nationality flags, role line, short character line, and two real audio
  controls per FO (intro and radio call). No seventy knots text or clip.
- `CommunityMap.jsx`: optional `sampleFlights` fallback and label; other pages
  keep the existing live-only behaviour.
- `VatsimFIDS.jsx`: optional `maxRows` limit used only by the home panel.
- `announcement-player.css`, `status-board-mini.css`, `career-ladder.css`:
  remaining cyan/amber hard codes changed to the one blue accent.
- `vite.config.js`: local dev and preview proxy `/api` to the existing public
  `https://opsroom.live` API so the Live Map tab behaves like production in
  local preview. Production build still calls same-origin `/api`.

## Files changed

- `src/index.css`
- `src/components/Layout.jsx`
- `src/components/CommunityMap.jsx`
- `src/components/VatsimFIDS.jsx`
- `src/components/HearTheCrew.jsx`
- `src/components/crew-studio.css`
- `src/components/announcement-player.css`
- `src/components/status-board-mini.css`
- `src/components/career-ladder.css`
- `src/components/HomeLivePanel.jsx` (new)
- `src/components/HomeCabinDeck.jsx` (new)
- `src/pages/Home.jsx`
- `src/pages/home.css`
- `vite.config.js`
- `public/crew/iris.jpg`, `miles.jpg`, `sana.jpg`, `rex.jpg` (new, 360 px)
- `docs/evidence/round_r7_2026-12-30/**` (new)
- `docs/changelog/round_2026-12-30_r7-website.md` (round log, in app repo docs)

## Build and checks

- `npm run lint`: 0 errors, 10 pre-existing warnings. No warnings in the new
  home components.
- `npm run build`: passed, 20 routes prerendered. Local preview at
  `http://127.0.0.1:4178/`.
- Home at 1440 and 390: HTTP 200, 0 console errors, 0 horizontal overflow
  (`scrollWidth == clientWidth`). Also checked 1024 and 960 (150% zoom width):
  200, no overflow, 0 console errors.
- Exact hero copy, four bullets, two buttons, nine core rows, all 18 modules,
  footer credit, no `seventy`/`70 knots`, no em/en dash in rendered text.
- Palette scan of all computed colour/background/border values under `.home`
  and `.pro-page`: 0 gold or amber hits. National flag colours are excluded
  from the scan.
- Live panel tabs: FIDS default visible; Status Board visible; Live Map canvas
  mounted with 3 markers and no map error; arrow keys wrap tabs; screenshot
  `live-fids-1440.png`, `live-status-1440.png`, `live-map-1440.png`.
- Audio: all 8 crew clip buttons played and paused (not paused, currentTime
  advanced, then paused); all 4 airline pack rows played and paused; all 8
  crew MP3 URLs returned 200.
- Keyboard: Tab reaches the hero primary button with a visible 2 px solid
  `rgb(88, 183, 255)` outline. Focus-visible rules kept.
- Reduced motion: cabin deck animations, live pulse and smooth scroll all
  computed as disabled.
- `/pro`: HTTP 200, body contains `Coming soon`, no overflow, 0 gold/amber.
- Phone full page height 10,996 px; section screenshots at 390 and 1440 exist
  for all nine sections.

## Screenshots

Folder `docs/evidence/round_r7_2026-12-30/`:
- Full pages: `home-1440.png`, `home-1024.png`, `home-960-150pct.png`,
  `home-390.png`, `pro-1440.png`.
- Every section at desktop and phone:
  `sections/1440-01-hero.png` ... `sections/1440-09-cta.png` and
  `sections/390-01-hero.png` ... `sections/390-09-cta.png`.
- Live panel states: `live-fids-1440.png`, `live-status-1440.png`,
  `live-map-1440.png`.
- Machine-readable checks: `report.json`, `responsive-extra.json`.

## Notes and limits

- The only existing first officer radio-call clips in the app and website are
  the four `*-sample.mp3` files, all spoken as the current listening-page
  departure line ("Contact departure one two four decimal five. Good day.").
  Each FO card uses its matching clip and none is seventy knots. Four distinct
  radio-call lines do not exist in the repo at this time; new clips would need
  to come from the app audio lane.
- The cabin deck is a drawn animated SVG in the app's top-down seat/crew style,
  not a copied app screenshot, so it moves without a video or image payload.
- Owner approval is needed before deploy; live remains 0.25.1 and untouched.
