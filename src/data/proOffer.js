/*
 * Approved Free vs Pro offer copy (round 0.67.0).
 * Keep it short: the comparison table is capped at 8 rows.
 * Every line here is approved wording. Do not add numbers or claims.
 */

import { PACK_COUNT } from './packs.js';

export { PACK_COUNT };
export const PRICE_EUR = '24.99';
export const PRICE_LINE = '€24.99 once. No subscription.';
export const PRICE_TERMS = ['One payment', 'Up to 6 PCs', 'Yours to keep'];
export const LOGBOOK_LINE =
  'Your logbook follows you. Pro keeps your career and cloud logbook with you, so your hours, rank and flights are there on every PC you fly from.';
export const EVERY_AIRLINE_LINE =
  `Free gives the default announcements. Pro unlocks all ${PACK_COUNT} airline announcement packs and airline backgrounds for the tablet.`;

/* Free vs Pro summary: 8 rows, max. Free column = what stays free forever.
   Pro column = what Pro adds. Matches the app tier list and site copy. */
export const COMPARE_ROWS = [
  {
    label: 'VATSIM features: FIDS, Network, Live Map, Datalink, Ground Control, Runway Awareness',
    free: 'Included',
    pro: 'Included',
  },
  {
    label: 'Dispatch, Briefing, Procedures, Kneeboard, Status',
    free: 'Included',
    pro: 'Included',
  },
  {
    label: 'Black Box recorder, replay and export',
    free: 'Included',
    pro: 'Included',
  },
  {
    label: 'EFB home and MSFS 2024 EFB app',
    free: 'Included',
    pro: 'Included',
  },
  {
    label: 'Announcer voices',
    free: 'Default announcements and local voices',
    pro: 'Cloud neural voices and cabin crew voice packs',
  },
  {
    label: 'Airline announcement packs and backgrounds',
    free: 'Default announcements and one airline background',
    pro: `${PACK_COUNT} airline packs and airline backgrounds for the tablet`,
  },
  {
    label: 'Pilot career',
    free: 'Not included',
    pro: 'Real schedules, pay and rank',
  },
  {
    label: 'Logbook and live page',
    free: 'Local logbook and PIREP filing',
    pro: 'Cloud logbook, PDF export and live flight page',
  },
];
