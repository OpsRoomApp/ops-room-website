/*
 * OPS ROOM Free and Pro copy (one voice).
 * Approved facts only:
 *   6 free announcement packs: DLH, BAW, UAE, BWA, QXE, VOZ.
 *   140 more packs come with Pro.
 *   Every pack looks like the real airline, with its own EFB background and announcements.
 *   Pro is EUR 24.99 including VAT, once, not a subscription, for up to 6 PCs.
 *   VATSIM features stay free forever.
 *   Pro is coming soon. Purchases and activation are not open yet.
 * Every Pro item below comes from the app tier catalogue (TierCatalog.cs) and
 * the real app screens for it.
 */

import { PACK_COUNT } from './packs.js';

export { PACK_COUNT };

export const FREE_PACKS = ['DLH', 'BAW', 'UAE', 'BWA', 'QXE', 'VOZ'];
export const PRO_PACK_COUNT = PACK_COUNT - FREE_PACKS.length; // 140
export const PRICE_EUR = '24.99';
export const PRICE_LINE = '€24.99 including VAT, once. Not a subscription. Up to 6 PCs.';
export const PRICE_TERMS = '€24.99 including VAT · one-time licence · up to 6 PCs';
export const PRICE_SMALL = 'One payment. Not a subscription. Used on up to 6 PCs.';
export const PRO_COMING_SOON = 'Pro is coming soon.';
export const PRO_COMING_SOON_NOTE = 'Checkout and activation are not open yet.';
export const VATSIM_LINE = 'VATSIM features stay free forever.';
export const PRO_LEADS = [
  'First officer and cabin crew voices',
  'Per-airline packs',
  'Pilot career and extra profiles',
  'Cabin service, fleet, taxi, diversion and GSX automation',
  'Cloud logbook and streamer kit',
];
export const PRO_LEADS_LINE =
  'First officer and cabin crew voices, per-airline packs, pilot career and extra profiles, cabin service, fleet, taxi, diversion and GSX automation, cloud logbook and streamer kit.';
export const FREE_PACKS_LINE =
  `6 announcement packs are free: ${FREE_PACKS.join(', ')}. 140 more with Pro.`;
export const PACKS_LOOK_LINE =
  'Every pack looks like the real airline, with its own EFB background and announcements.';
export const EVERY_AIRLINE_LINE = `${PACKS_LOOK_LINE} 6 are free: ${FREE_PACKS.join(', ')}. 140 more with Pro.`;

/* Simulator support lines used on the home, modules and setup pages. */
export const SIMS = ['MSFS 2020', 'MSFS 2024', 'X-Plane 12'];
export const XPLANE_LINE =
  'X-Plane 12 connects through the X-Plane local API. No FSUIPC needed. Telemetry, Flight Watch, Black Box, logbook, dispatch, announcements and radio tuning work on X-Plane 12.';

/* Short Free vs Pro table rows (data used by FreeProTable if a page shows it). */
export const COMPARE_ROWS = [
  {
    label: 'VATSIM features',
    free: 'Free forever',
    pro: 'Free forever',
  },
  {
    label: 'Announcer voices',
    free: 'Default announcements and local voices',
    pro: 'Cloud neural voices, cabin crew voices and voice profile',
  },
  {
    label: 'Airline packs and EFB backgrounds',
    free: '6 free packs: DLH, BAW, UAE, BWA, QXE, VOZ',
    pro: '140 more packs and extra theme packs',
  },
  {
    label: 'First officer',
    free: 'Not included',
    pro: '4 persona crew: faces, voices, rosters, Hush, PTT and callouts',
  },
  {
    label: 'Pilot career',
    free: 'One basic career profile, ranks up to Second Officer',
    pro: 'Command ranks from First Officer, up to 8 career profiles, fleet hangar and wear',
  },
  {
    label: 'Cabin, taxi, diversion and GSX flows',
    free: 'GSX basics and default announcements',
    pro: 'Cabin service and special passengers, taxi live guidance, diversion report, one-press GSX automation',
  },
  {
    label: 'Cloud logbook and streamer kit',
    free: 'Local logbook',
    pro: 'Cloud sync for logbook, career and scratchpad, PDF logbook export, OBS overlays and live flight page',
  },
  {
    label: 'Black Box',
    free: 'Record, replay and export CSV, GPX, KML and .opsbb',
    pro: 'Long recordings and extended exports',
  },
];

/* What every free download includes. */
export const FREE_ITEMS = [
  'All 16 modules: Status, VATSIM FIDS, Dispatch, Briefing, Scratchpad, Flight Watch, Performance, Runway Awareness, Network / Comms, Live Map, Datalink, Ground Control, Announcer, Procedures, Logbook, Black Box, OBS Tools and Settings',
  'VATSIM features stay free forever',
  'Local announcer voices and default announcements',
  '6 free airline packs: DLH, BAW, UAE, BWA, QXE, VOZ',
  'Local logbook and Black Box core with CSV, GPX, KML and .opsbb export',
  'One career profile',
  'No account needed',
];

/* Real Pro items with the app screen that shows each one.
   Used on the home page, the Pro page and the modules page. */
export const PRO_ITEMS = [
  {
    id: 'crew',
    title: 'First officer crew',
    line: 'Four flight officers with their own face, voice and personality. Iris, Rex, Sana and Miles speak as your FO, answer your commands and keep the callouts going from taxi to shutdown.',
    points: ['4 personas: Iris, Rex, Sana, Miles', 'Voices, rosters and chemistry', 'Hush button, favourite or random pick per airline', 'Universal PTT and incoming calls'],
    shot: 'crew-098.png',
    alt: 'OPS ROOM Crew page with the four first officer characters',
  },
  {
    id: 'cabin',
    title: 'Cabin service and passengers',
    line: 'Cabin service timeline, PA quality and score, special passengers and airline SOPs, driven by the same sim events as the announcer.',
    points: ['Cabin service timeline', 'PA quality and score', 'Special passengers', 'Airline SOPs'],
    shot: 'announcer-098.png',
    alt: 'OPS ROOM Announcer with the cabin overview, cabin crew and cabin service sections',
  },
  {
    id: 'career',
    title: 'Career ranks and profiles',
    line: 'Start as a Second Officer and work up to command. Pro adds First Officer and Captain ranks, up to 8 career profiles, pay, reputation and type ratings.',
    points: ['Command ranks from First Officer', 'Up to 8 career profiles', 'Pay, reputation and type ratings', 'Real airline duty lines'],
    shot: 'career-ranks-098.png',
    alt: 'OPS ROOM Career rank ladder with pay and requirements',
  },
  {
    id: 'fleet',
    title: 'Fleet hangar and wear',
    line: 'Every completed flight builds your hangar. Each airframe wears with use, and maintenance costs come out of your career economy.',
    points: ['Per-airframe wear', 'Maintenance tied to the economy', 'Built from completed flights'],
    shot: 'fleet-098.png',
    alt: 'OPS ROOM fleet hangar in the Career page',
  },
  {
    id: 'taxi',
    title: 'Live taxi guidance',
    line: 'Taxi route planning on the Live Map, with follow-me guidance that moves as you taxi.',
    points: ['Taxi route on the Live Map', 'Live follow-me guidance'],
    shot: 'live-map-098.png',
    alt: 'OPS ROOM Live Map with VATSIM traffic and the Ground Route panel',
  },
  {
    id: 'diversion',
    title: 'Diversion report',
    line: 'Automatic diversion detection, then a post-flight diversion report in the logbook.',
    points: ['Automatic diversion detection', 'Post-flight report'],
    shot: 'diversion-098.png',
    alt: 'OPS ROOM logbook diversion report section',
  },
  {
    id: 'gsx',
    title: 'GSX automation',
    line: 'One press runs the GSX flow: boarding, fuel, catering, water, pushback and arrival services, with each service logged against the flight.',
    points: ['One-press GSX flows', 'Every service recorded as a receipt', 'MSFS with GSX Pro'],
    shot: 'ground-098.png',
    alt: 'OPS ROOM Ground Control with GSX services',
  },
  {
    id: 'cloud',
    title: 'Cloud logbook and streamer kit',
    line: 'Your logbook, career and scratchpad follow you to every PC. The streamer kit adds live flight pages and OBS overlays for your stream.',
    points: ['Cloud sync for logbook, career and scratchpad', 'PDF logbook export', 'OBS overlays and live flight page'],
    shot: 'logbook-098.png',
    alt: 'OPS ROOM logbook with flight history and totals',
  },
  {
    id: 'packs',
    title: 'Airline packs and themes',
    line: `6 announcement packs are free: ${FREE_PACKS.join(', ')}. ${PRO_PACK_COUNT} more packs and extra theme packs come with Pro. Each pack brings its own announcements and EFB background.`,
    points: ['140 more airline packs', 'Extra theme packs', 'Announcements and EFB background per airline'],
    shot: 'packs-098.png',
    alt: 'OPS ROOM airline pack screen',
  },
  {
    id: 'voices',
    title: 'Cloud voices and voice profile',
    line: 'Cloud neural announcer and cabin crew voices, voice training with your own correction rules and hotwords, and aviation speech text normalisation.',
    points: ['Cloud neural announcer and cabin crew voices', 'Voice training, correction rules and hotwords', 'Aviation speech text normalisation'],
    shot: 'audio-098.png',
    alt: 'OPS ROOM Audio and voice settings with the local voice pack and voice profile',
  },
  {
    id: 'blackbox',
    title: 'Long Black Box export',
    line: 'Long Black Box recordings and extended exports for longer flights.',
    points: ['Long recordings', 'Extended exports'],
    shot: 'black-box-098.png',
    alt: 'OPS ROOM Black Box replay with flight graphs',
  },
];
