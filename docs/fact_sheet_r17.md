# OPS ROOM website fact sheet, Round 17 (2027-01-01)

Copy for opsroom.live must stay inside these proven facts. Source paths are in
`opsroom-app/source-dotnet` unless marked website.

## Product and platforms

- OPS ROOM is a cockpit operations suite and EFB for MSFS 2020, MSFS 2024 and
  X-Plane 12. Source: `src/OpsRoom/wwwroot/static/index.html`, `src/OpsRoom/Services/StatusService.cs` (simulator list), website `src/data/proOffer.js` (`SIMS`).
- Free download, Windows 10 and 11, no OPS ROOM account needed. Source: website
  `src/data/proOffer.js` (`FREE_ITEMS`), live site copy verified 2027-01-01.
- X-Plane 12 connects through the X-Plane local API, no FSUIPC needed. Source:
  `opsroom-website/src/data/proOffer.js` (`XPLANE_LINE`); code
  `src/OpsRoom/Services/XPlaneLink.cs`.

## First officer and chemistry (the unique hooks)

- Four first officers: Iris (Spanish), Miles (British), Sana (Indian) and Rex
  (American). Source: `src/OpsRoom/wwwroot/static/r7-crew.js` lines 13 to 69 and
  `src/OpsRoom/data/first_officer_characters.json`.
- Personalities, exact wording from the app:
  - Iris: "Bubbly, cheerful and friendly, with the occasional cute roast."
  - Miles: "Unflappable younger first officer with a dry sense of humour."
  - Sana: "Warm, calm and reassuring, precise with every callout."
  - Rex: "Grey-haired veteran, stern, by-the-book and short and direct."
  Source: `r7-crew.js` lines 17, 32, 46, 60; `FirstOfficerCharacters.cs` lines 57 to 100.
- Voices: each has a cloud voice and a local fallback. Iris uses ElevenLabs
  Gigi, Azure Ximena Multilingual and local Phonon Marlowe; Miles uses Azure
  Ethan and Zonos Savannah; Sana uses Azure Ananya and Phonon Hadley; Rex uses
  Azure Lewis and Phonon Preston. Source: `r7-crew.js` lines 19 to 26, 34 to 41,
  48 to 55, 62 to 69.
- Free tier crew: one sample character, no PTT commands. Pro unlocks all four
  characters, PTT commands, callouts, Hush, favourite per airline. Source:
  website `src/data/proOffer.js` `COMPARE_ROWS` "First officer"; app
  `src/OpsRoom/Security/TierCatalog.cs` line 58 (`pro.first_officer`).
- What the FO can do with PTT or typed input: commands for gear, flaps, heading,
  speed, altitude, autopilot and lights; normal and non-normal checklists and
  callouts from taxi to shutdown. Source: `FirstOfficerCommands.cs` lines 96 to
  170, `FirstOfficer.cs` lines 9 to 25, `FirstOfficerConversation.cs` lines 10
  to 15 and 508 to 554.
- Talk about anything: casual speech is transcribed locally and sent to the
  opsroom.live FO relay with streaming tokens and early TTS. Replies are capped
  at two short spoken sentences. Barge-in cancels the relay and stops FO audio.
  Source: `FirstOfficerConversation.cs` lines 10 to 16, 434, 466 to 477, 508 to
  608. Fallback: one-way chatter when the relay or key is not available (same
  file lines 508 to 554). Do not promise unlimited or offline casual chat.
- Chemistry is stored per first officer and per career profile. Source:
  `FirstOfficerChemistry.cs` lines 7 to 22.
- Chemistry inputs are real flight hours together, completed flights, landings,
  landing quality and days in the same airline profile. Points formula: 1 point
  per hour, plus 0.05 per flight, plus 0.03 per landing, plus 0.01 per point of
  average landing quality, plus 0.02 per day up to 30 days. Source:
  `FirstOfficerChemistry.cs` lines 179 to 204.
- Stages and thresholds: Newcomer (0), Regular (1 point), Trusted (5 points),
  Partner (20 points). Tone: formal, friendly, warm, casual. Source:
  `FirstOfficerChemistry.cs` lines 21 to 25, 214 to 227.
- What chemistry changes:
  - Tone gets warmer and more casual; at level 2 and above the FO may use the
    pilot's call name. Source: `FirstOfficerChemistry.cs` lines 743 to 755,
    `FirstOfficerConversation.cs` lines 343 to 366.
  - More roasts unlock: cap 2 at Newcomer, 3 at Regular, 4 at Trusted, all at
    Partner. Source: `FirstOfficerChemistry.cs` lines 229 to 241.
  - Personal lines unlock: none at Newcomer, 1 at Regular, 2 at Trusted, all at
    Partner. Source: `FirstOfficerChemistry.cs` lines 243 to 254.
  - Partner (level 3) unlocks the "act first" offer for characters that allow
    it: Iris and Sana offer to switch landing lights, beacon, taxi lights or
    strobe lights, and say yes to confirm. Miles and Rex do not make offers.
    Source: `FirstOfficerChemistry.cs` lines 784 to 870;
    `src/OpsRoom/data/first_officer_characters.json` (`acts_first` true for
    Iris and Sana, false for Miles and Rex).
  - FO keeps memories of real flights: first flight together, rough landing
    (400 fpm or more), go-around. Source: `FirstOfficerChemistry.cs` lines 277
    to 287, 607 to 609.
  - Level-up lines: Regular "we're a Regular crew now", Trusted "Trusted crew,
    I know your style up here now", Partner "Partner crew, I've got your back".
    Source: `FirstOfficerChemistry.cs` lines 693 to 706.
- Core callouts and checklists never depend on chemistry. Source:
  `FirstOfficerChemistry.cs` lines 12 to 16.
- Say chemistry is Pro/career or crew feature where the app gates it; do not
  say free tier has full chemistry conversation. Source: `TierCatalog.cs`
  line 58 (`pro.first_officer`), `COMPARE_ROWS`.

## Cabin (the seller)

- Free: local announcer voices and default announcements.
- Pro: cabin service timeline, PA quality score, special passengers, purser
  intercom and SOP packs. Source: website `COMPARE_ROWS` "Cabin";
  `src/OpsRoom/Api/CockpitControls.cs` line 67 and 122;
  `src/OpsRoom/Api/PurserRoutes.cs`; `src/OpsRoom/Api/SpecialPaxRoutes.cs`.
- Pro flag `pro.cabin_simulation` covers cabin service, PA quality and score,
  special passengers and airline SOPs. Source: `TierCatalog.cs` line 59.
- Airline packs: 146 total, 6 free (DLH, BAW, UAE, BWA, QXE, VOZ), 140 with Pro.
  Source: `opsroom-website/src/data/packs.js` line 5 and
  `opsroom-website/src/data/proOffer.js` lines 16 to 17.
- Airline packs add announcement recordings, backgrounds and airline callouts.
  Source: `proOffer.js` `PACKS_LOOK_LINE` and `PRO_ITEMS`.

## Career, logbook and Pro tools

- Career ranks: 7 ranks, Cadet, Second Officer, First Officer, Senior First
  Officer, Captain, Training Captain, Check Captain. Source:
  `src/OpsRoom/Services/CareerService.cs` lines 154 to 174.
- Profiles: 1 free, up to 8 with Pro. Source:
  `src/OpsRoom/Services/CareerProfiles.cs` line 19 (`ProLimit = 8`); website
  `COMPARE_ROWS`.
- Free rank access: Cadet and Second Officer open; Pro opens First Officer and
  above. Source: `proOffer.js` `COMPARE_ROWS` "Pilot career".
- Career includes contracts, duty lines, type ratings, pay, reputation and
  passenger experience. Source: website `proOffer.js`; `CareerService.cs`;
  Round 16 type rating work (`Round16TypeRatingTests.cs`).
- Logbook: local logbook free; cloud sync for logbook, career, scratchpad and
  bindings, A4 PDF, fleet hangar, OBS overlays and live flight page with Pro.
  Source: `proOffer.js` `COMPARE_ROWS` "Logbook and streaming";
  `TierCatalog.cs` lines 61 to 64.
- Black Box: core free (CSV, GPX, KML, .opsbb); Pro MP4 clips up to 5 minutes
  and 3000 frames. Source: `proOffer.js` `COMPARE_ROWS`; `PRO_ITEMS` blackbox.
- Ground: Live Map and airport layout free; GSX flows on MSFS with GSX Pro,
  X-Plane 12 native turnaround, live taxi guidance and diversion report are
  Pro. Source: `proOffer.js` `COMPARE_ROWS` "Ground, taxi and diversion".

## Price, licence and availability

- Price: EUR 24.99 including VAT, paid once, not a subscription. Source: user
  brief and website `src/data/proOffer.js` lines 6, 18 to 23.
- 6 PCs per licence. Source: `TierCatalog.cs` line 66 (`pro.seats_2` is the
  legacy flag id, still six seats); user brief. Mention once, small.
- Offline grace: 14 days from the last good check. Source:
  `src/OpsRoom/Security/LicenceService.cs` lines 12 to 25.
- Pro is "Coming soon" on the website only. Checkout is closed; no Buy button
  while `/api/stripe/status` is not enabled. Source: `Pro.jsx` BuyButton
  behavior; website `PRO_CHECKOUT_ENABLED=false` on OCI (read at Round 17
  start). Never write that Pro is active in the website purchase flow.
- Website build version shown in footer is `0.25.1` (`update.json`); do not
  change `update.json` in this round.

## Claims to avoid until proven

- Do not claim a public user count, review score, award, rating or testimonial.
  None is in the app or the site data.
- Do not claim that cloud voices or the casual FO relay work with no network.
  The code falls back to local chat and local voices.
- Do not claim chemistry unlocks aircraft systems beyond the light offers above.
- Do not claim every FO offers to act first. Only Iris and Sana have
  `acts_first: true`.
- Do not call Pro free, or call Free a trial. Free has real modules and VATSIM
  features stay free forever.
- Do not say "Buy" on the site while checkout is off. Use "Coming soon" and a
  notify mailto link.
- Do not use em dashes or en dashes anywhere in site copy.
- Do not claim GSX flows on X-Plane 12. GSX flows are MSFS with GSX Pro;
  X-Plane 12 has its own native turnaround.
