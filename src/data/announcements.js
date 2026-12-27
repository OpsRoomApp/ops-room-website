/**
 * Real airline announcement clips for the Pro audio demo.
 *
 * Source: the owner's airline packs in fnx-announcements/Announcements
 * (BAW, DLH, RYR, UAE folders). Converted from OGG to mono MP3 at 48 kbps
 * with loudness normalisation; files are 165-273 KB in public/audio/.
 * peaks: 44 RMS buckets (0..1) read from the real audio, used for the
 * waveform bars. dur/labels match the real files.
 */

export const ANNOUNCEMENTS = [
  {
    id: 'baw',
    airline: 'British Airways',
    code: 'BAW',
    title: 'Boarding welcome',
    src: '/audio/baw-boarding-welcome.mp3',
    duration: 45.5,
    durationLabel: '0:45',
    bytes: 273405,
    peaks: [0.79, 1, 0.67, 0.91, 0.84, 0.36, 0.41, 0.79, 0.71, 0.84, 0.88, 0.89, 1, 0.74, 0.92, 0.75, 0.58, 0.39, 0.95, 0.96, 1, 0.69, 0.73, 0.1, 0.81, 0.94, 0.81, 1, 0.66, 0.22, 0.95, 0.76, 0.91, 0.8, 0.88, 0.73, 0.83, 0.45, 0.77, 0.7, 0.58, 0.63, 0.87, 0.47],
  },
  {
    id: 'dlh',
    airline: 'Lufthansa',
    code: 'DLH',
    title: 'Descent announcement',
    src: '/audio/dlh-descent.mp3',
    duration: 33.9,
    durationLabel: '0:34',
    bytes: 203853,
    peaks: [0.81, 0.78, 0.71, 0.65, 0.83, 0.82, 0.65, 0.66, 0.61, 0.65, 0.72, 0.78, 0.71, 0.76, 0.87, 0.69, 0.8, 0.64, 0.71, 0.64, 0.65, 0.57, 0.72, 0.85, 0.75, 0.58, 1, 0.72, 0.74, 0.8, 0.94, 0.88, 0.32, 0.95, 0.82, 0.53, 1, 0.79, 0.74, 1, 1, 0.39, 0.28, 0.32],
  },
  {
    id: 'ryr',
    airline: 'Ryanair',
    code: 'RYR',
    title: 'Boarding welcome',
    src: '/audio/ryr-boarding-welcome.mp3',
    duration: 41.5,
    durationLabel: '0:42',
    bytes: 249501,
    peaks: [0.85, 0.69, 0.94, 0.81, 0.62, 0.85, 0.82, 0.76, 0.84, 0.78, 0.66, 0.75, 0.75, 0.85, 0.58, 0.64, 0.7, 0.49, 0.9, 0.72, 0.55, 1, 0.83, 1, 0.87, 0.9, 0.76, 1, 0.82, 0.69, 0.64, 0.72, 0.67, 0.79, 0.73, 0.71, 0.97, 0.87, 0.97, 1, 0.89, 0.73, 0.6, 0.43],
  },
  {
    id: 'uae',
    airline: 'Emirates',
    code: 'UAE',
    title: 'Fasten seat belt',
    src: '/audio/uae-fasten-seatbelt.mp3',
    duration: 27.5,
    durationLabel: '0:27',
    bytes: 164973,
    peaks: [0.91, 0.95, 0.95, 0.99, 0.96, 0.98, 0.88, 0.92, 0.89, 0.93, 0.92, 1, 0.94, 0.93, 0.92, 0.94, 0.92, 0.97, 1, 0.96, 0.94, 0.92, 0.94, 1, 0.93, 0.92, 1, 0.95, 0.93, 0.97, 0.93, 0.97, 0.95, 0.97, 0.97, 0.97, 0.97, 1, 0.99, 1, 0.98, 0.91, 0.98, 0.92],
  },
];

export default ANNOUNCEMENTS;
