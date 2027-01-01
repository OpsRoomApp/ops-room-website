/*
 * Airline looks shown on the website (round r22).
 * Each entry maps to one real OPS ROOM capture taken with the airline ICAO
 * override set in the Announcer page. No airline logo strip.
 */
export const AIRLINE_LOOKS = [
  {
    id: 'no-airline',
    name: 'No airline',
    label: 'No airline, default look',
    code: 'Default',
    image: '/screenshots/r22-airline-no-airline.webp',
    alt: 'OPS ROOM in its default graphite look with no airline theme applied',
  },
  {
    id: 'lufthansa',
    name: 'Lufthansa',
    label: 'Lufthansa airline theme',
    code: 'LH',
    image: '/screenshots/r22-airline-lufthansa.webp',
    alt: 'OPS ROOM repainted with the Lufthansa airline theme and logo',
  },
  {
    id: 'easyjet',
    name: 'easyJet',
    label: 'easyJet airline theme',
    code: 'U2',
    image: '/screenshots/r22-airline-easyjet.webp',
    alt: 'OPS ROOM repainted with the easyJet airline theme and logo',
  },
  {
    id: 'austrian',
    name: 'Austrian',
    label: 'Austrian airline theme',
    code: 'OS',
    image: '/screenshots/r22-airline-austrian.webp',
    alt: 'OPS ROOM repainted with the Austrian airline theme and logo',
  },
];

export const LOOK_SCREENS = [
  { id: 'status-board', label: 'Status board' },
];
