/*
 * OPS ROOM Free and Pro copy (one voice).
 * Approved facts only:
 *   6 free announcement packs: DLH, BAW, UAE, BWA, QXE, VOZ.
 *   140 more packs come with Pro.
 *   Every pack looks like the real airline, with its own EFB background and announcements.
 *   Pro is EUR 24.99 including VAT, once, not a subscription, for up to 6 PCs.
 *   VATSIM features stay free forever.
 *   Pro is coming soon. Purchases and activation are not open yet.
 */

import { PACK_COUNT } from './packs.js';

export { PACK_COUNT };

export const FREE_PACKS = ['DLH', 'BAW', 'UAE', 'BWA', 'QXE', 'VOZ'];
export const PRO_PACK_COUNT = PACK_COUNT - FREE_PACKS.length; // 140
export const PRICE_EUR = '24.99';
export const PRICE_LINE = '€24.99 including VAT, once. Not a subscription. Up to 6 PCs.';
export const PRICE_TERMS = '€24.99 including VAT · one-time licence · up to 6 PCs';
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
    pro: 'First officer and cabin crew voices',
  },
  {
    label: 'Airline packs and EFB backgrounds',
    free: '6 free packs: DLH, BAW, UAE, BWA, QXE, VOZ',
    pro: '140 more with Pro',
  },
  {
    label: 'Pilot career',
    free: 'One basic career',
    pro: 'Full career and extra profiles',
  },
  {
    label: 'Cabin, fleet, taxi, diversion and GSX flows',
    free: 'GSX basics and default announcements',
    pro: 'Cabin service and special passengers, fleet hangar and wear, taxi live guidance, diversion report, GSX automation',
  },
  {
    label: 'Cloud logbook',
    free: 'Local logbook',
    pro: 'Included',
  },
  {
    label: 'Streamer kit',
    free: 'Not included',
    pro: 'Included',
  },
];
