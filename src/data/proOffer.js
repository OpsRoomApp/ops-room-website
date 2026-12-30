/*
 * OPS ROOM Free and Pro copy (website round 2026-12-30).
 * Every fact below is checked against the 0.99.0 app source and docs:
 * see docs/evidence/website-2026-12-30/FACTS.md.
 *
 * Price: EUR 24.99 including VAT, once, not a subscription, up to 6 PCs.
 * Checkout sends 2499 EUR with no extra tax line, so the total charged is
 * 24.99 EUR. Never write "plus tax" or "VAT added at checkout".
 * Pro is coming soon. Checkout and activation are not open yet.
 */

import { PACK_COUNT } from './packs.js';

export { PACK_COUNT };

export const FREE_PACKS = ['DLH', 'BAW', 'UAE', 'BWA', 'QXE', 'VOZ'];
export const PRO_PACK_COUNT = PACK_COUNT - FREE_PACKS.length; // 140
export const PRICE_EUR = '24.99';
export const PRICE_LINE = '€24.99 including VAT, once. Not a subscription. Up to 6 PCs.';
export const PRICE_TERMS = 'Paid once · up to 6 PCs';
export const PRICE_SMALL = 'One payment. Not a subscription. Works on up to 6 PCs.';
export const PRICE_TAX_LINE = '€24.99 including VAT. Total charged at checkout: €24.99.';
export const PRICE_TAX_NOTE = 'No extra tax is added at checkout.';
export const PRO_COMING_SOON = 'Pro is coming soon.';
export const PRO_COMING_SOON_NOTE = 'Checkout and activation are not open yet. Nothing is charged.';
export const VATSIM_LINE = 'VATSIM features stay free forever.';
export const PRO_LEADS = [
  'Four first officers with PTT commands and callouts',
  'Cabin service, PA score, special passengers and SOP packs',
  'Seven career ranks, up to 8 profiles and a fleet hangar',
  '140 more airline packs, cloud logbook and streamer kit',
  'GSX automation, live taxi guidance and diversion report',
];
export const PRO_LEADS_LINE =
  'Four first officers, cabin service, seven career ranks, 140 more airline packs, GSX automation, live taxi guidance, cloud logbook and streamer kit.';
export const FREE_PACKS_LINE =
  `6 airline packs are free: ${FREE_PACKS.join(', ')}. ${PRO_PACK_COUNT} more come with Pro.`;
export const PACKS_LOOK_LINE =
  `Packs add airline announcement recordings and backgrounds. ${PACK_COUNT} are in the library: 6 free, ${PRO_PACK_COUNT} with Pro.`;
export const EVERY_AIRLINE_LINE = `${PACKS_LOOK_LINE} 6 are free: ${FREE_PACKS.join(', ')}.`;

/* Simulator support lines used on the home, modules and setup pages. */
export const SIMS = ['MSFS 2020', 'MSFS 2024', 'X-Plane 12'];
export const XPLANE_LINE =
  'X-Plane 12 connects through the X-Plane local API. No FSUIPC needed. Telemetry, Flight Watch, Black Box, logbook, dispatch, announcements and radio tuning work on X-Plane 12.';

/* Free vs Pro rows. Each row tells a free user exactly what changes on payment. */
export const COMPARE_ROWS = [
  {
    label: 'VATSIM features',
    free: 'Free forever: FIDS, Network / Comms, Live Map, Datalink, Ground Control, Runway Awareness',
    pro: 'Free forever. No VATSIM feature is ever put behind Pro',
  },
  {
    label: 'First officer',
    free: 'Crew preview: one sample character, no PTT commands',
    pro: 'All 4 characters, PTT commands for 7 aircraft systems, callouts, Hush, favourite per airline',
  },
  {
    label: 'Cabin',
    free: 'Local announcer voices and default announcements',
    pro: 'Cabin service timeline, PA score, special passengers, purser intercom, SOP packs',
  },
  {
    label: 'Pilot career',
    free: 'One profile. Cadet and Second Officer open',
    pro: 'Up to 8 profiles. First Officer through Check Captain. Contracts, duty lines, type ratings',
  },
  {
    label: 'Airline packs',
    free: '6 packs: DLH, BAW, UAE, BWA, QXE, VOZ',
    pro: '140 more packs, airline backgrounds, extra theme packs',
  },
  {
    label: 'Ground, taxi and diversion',
    free: 'Live Map, airport layout, default ground announcements',
    pro: 'GSX flows on MSFS with GSX Pro, X-Plane 12 native turnaround, live taxi guidance, diversion report',
  },
  {
    label: 'Logbook and streaming',
    free: 'Local logbook. CSV, JSON and overview PDF',
    pro: 'Cloud sync for logbook, career, scratchpad and bindings, A4 PDF, fleet hangar, OBS overlays, live flight page',
  },
  {
    label: 'Voices and Black Box',
    free: 'Local Phonon announcer. Black Box core with CSV, GPX, KML and .opsbb',
    pro: 'Cloud neural voices, speech recognition training, Black Box MP4 clips up to 5 minutes',
  },
];

/* What every free download includes. No module count: the 0.99 sidebar does
   not match the old "16 modules" line. */
export const FREE_ITEMS = [
  'Every VATSIM module: FIDS, Network / Comms, Live Map, Datalink, Ground Control and Runway Awareness',
  'Status Board, Dispatch, Briefing, Scratchpad, Flight Watch, Performance, Procedures, Logbook, Black Box, OBS Tools and Settings',
  'VATSIM features stay free forever',
  'Local announcer voices and default announcements',
  '6 airline packs: DLH, BAW, UAE, BWA, QXE, VOZ',
  'Local logbook and Black Box core with CSV, GPX, KML and .opsbb export',
  'One career profile. Cadet and Second Officer ranks open',
  'No OPS ROOM account needed',
];

/* Real Pro items with the installed 0.99.0 app screen that shows each one.
   Screens were captured at 100% and 150% DPI on 2026-12-30. On a free
   install the Pro sections show the real preview or PRO label. */
export const PRO_ITEMS = [
  {
    id: 'crew',
    title: 'First officer crew',
    line: 'Iris, Miles, Sana and Rex each have their own face, voice and personality. They answer PTT commands for gear, flaps, heading, speed, altitude, autopilot and lights, run callouts from taxi to shutdown, and remember the hours you fly together.',
    points: ['4 first officers: Iris, Miles, Sana, Rex', 'PTT commands for 7 aircraft systems', 'Hush, favourite per airline, incoming calls', 'MSFS and X-Plane 12'],
    shot: 'crew-099.png',
    alt: 'OPS ROOM 0.99 Crew page with Iris, Miles, Rex and Sana and the list of Pro features',
    caption: 'Crew page in OPS ROOM 0.99. Free tier shows the preview; Pro opens the full roster.',
  },
  {
    id: 'cabin',
    title: 'Cabin service and passengers',
    line: 'Cabin service timeline, PA quality score, special passengers and airline SOP packs run off the same sim events as the announcer. Supported add-ons add door and arming checks.',
    points: ['Cabin service timeline and PA score', 'Special passengers and purser intercom', 'SOP packs: DAL, JIA, PIA', 'Turbulence stow and medical advisory'],
    shot: 'announcer-099.png',
    alt: 'OPS ROOM 0.99 Announcer page with the Cabin crew and passengers and Cabin service timeline Pro sections',
    caption: 'Announcer page in OPS ROOM 0.99. The cabin sections carry the PRO label on a free install.',
  },
  {
    id: 'career',
    title: 'Career from Cadet to Check Captain',
    line: 'Every career starts as a Cadet. Hours, sectors, landing quality, pay and reputation move you toward Check Captain. Pro adds First Officer through Check Captain, up to 8 career profiles, extra contracts, type ratings and duty lines built from real airline schedules where available.',
    points: ['7 ranks, Cadet to Check Captain', '1 profile free, up to 8 with Pro', 'Duty lines from real schedules', 'Pay, reputation and type ratings'],
    shot: 'career-099.png',
    alt: 'OPS ROOM 0.99 Career page with the Cadet rank, career record, contract and type ratings',
    caption: 'Career page in OPS ROOM 0.99. Cadet and Second Officer are open on free; Pro opens First Officer and above.',
  },
  {
    id: 'fleet',
    title: 'Fleet hangar and wear',
    line: 'Completed flights build your hangar. Hard landings, overspeed and overweight add wear to each airframe; service resets wear and comes out of your career balance.',
    points: ['Per-airframe wear', 'Service costs from your career balance', 'Built from completed flights'],
    shot: 'logbook-debrief-099.png',
    alt: 'OPS ROOM 0.99 Logbook page with flight records, flight debrief and the Fleet Hangar Pro section',
    caption: 'Logbook debrief and Fleet Hangar in OPS ROOM 0.99.',
  },
  {
    id: 'taxi',
    title: 'Live taxi guidance',
    line: 'Taxi route planning on the Live Map with follow-me guidance that moves as you taxi.',
    points: ['Taxi route on the Live Map', 'Live follow-me guidance', 'Airport surface on the same map'],
    shot: 'live-map-099.png',
    alt: 'OPS ROOM 0.99 Live Map with the ground route Pro panel and VATSIM layers',
    caption: 'Live Map in OPS ROOM 0.99. The Ground Route panel is marked PRO on a free install.',
  },
  {
    id: 'gsx',
    title: 'GSX automation and turnaround',
    line: 'One press runs the GSX departure, arrival or full turnaround flow on MSFS with GSX Pro, and every service is logged against the flight. X-Plane 12 uses its own native nine-step turnaround.',
    points: ['Departure, arrival and turnaround flows', 'GSX Pro on MSFS 2020 and 2024', 'X-Plane 12 native nine-step turnaround'],
    shot: 'ground-099.png',
    alt: 'OPS ROOM 0.99 Ground Control with the turnaround status, service sequence and GSX panel',
    caption: 'Ground Control in OPS ROOM 0.99.',
  },
  {
    id: 'diversion',
    title: 'Diversion report',
    line: 'Automatic diversion detection, then a post-flight diversion report in the logbook and debrief.',
    points: ['Automatic detection', 'Post-flight report in the logbook'],
    shot: 'logbook-099.png',
    alt: 'OPS ROOM 0.99 Logbook page with progress, career totals and flight records',
    caption: 'Logbook in OPS ROOM 0.99. Diversion reports land with the flight debrief.',
  },
  {
    id: 'packs',
    title: 'Airline packs and themes',
    line: '146 airline packs in the library. 6 are free: DLH, BAW, UAE, BWA, QXE and VOZ. Pro adds the other 140, extra theme packs and the airline background library.',
    points: ['146 airline packs: 6 free, 140 with Pro', 'Extra theme packs', 'Announcements and backgrounds'],
    shot: 'packs-099.png',
    alt: 'OPS ROOM 0.99 Theme and airline packs page with the theme pack list and licence box',
    caption: 'Theme and airline packs in OPS ROOM 0.99.',
  },
  {
    id: 'cloud',
    title: 'Cloud logbook and streamer kit',
    line: 'Your logbook, career, scratchpad and aircraft bindings sync across your PCs. The streamer kit adds OBS overlays and an opt-in live flight page, and Pro adds an A4 PDF logbook export.',
    points: ['Sync across your PCs', 'OBS overlays and live flight page', 'A4 PDF logbook export', 'Needs a Pro licence and network'],
    shot: 'obs-tools-099.png',
    alt: 'OPS ROOM 0.99 OBS Tools with the overlay layout, visible data fields and browser source URL',
    caption: 'OBS Tools in OPS ROOM 0.99. The copy URL feeds the overlay in OBS.',
  },
  {
    id: 'voices',
    title: 'Cloud voices and speech training',
    line: 'Cloud neural announcer and cabin crew voices, with local Phonon as the fallback. Speech recognition training learns your correction rules and hotwords, and normalises aviation speech.',
    points: ['Cloud announcer and cabin crew voices', 'Correction rules and hotwords for speech recognition', 'Aviation speech normalisation', 'Local fallback when offline'],
    shot: 'audio-099.png',
    alt: 'OPS ROOM 0.99 Audio and voice settings with outputs, volumes, radio and cabin PA character, and callout volume',
    caption: 'Audio and voice settings in OPS ROOM 0.99.',
  },
  {
    id: 'blackbox',
    title: 'Black Box MP4 clips',
    line: 'Free Black Box records, replays and exports CSV, GPX, KML and .opsbb. Pro extends MP4 clip export from 30 seconds to 5 minutes.',
    points: ['MP4 clips up to 5 minutes', 'Up to 3000 frames', 'CSV, GPX, KML and .opsbb stay free'],
    shot: 'black-box-099.png',
    alt: 'OPS ROOM 0.99 Black Box flight data recorder page',
    caption: 'Black Box in OPS ROOM 0.99.',
  },
];

/* Extra Pro lines for the compact "Also in Pro" list on the home page. */
export const PRO_EXTRAS = [
  'Cloud neural announcer and cabin crew voices, with local fallback',
  'Speech recognition training with your own correction rules and hotwords',
  'Fleet hangar with per-airframe wear and service costs',
  'Live taxi route and follow-me guidance on the Live Map',
  'Automatic diversion report in the logbook and debrief',
  'Black Box MP4 clips up to 5 minutes (3000 frames)',
  'Early access to unfinished features',
  'One licence for up to 6 PCs',
];
