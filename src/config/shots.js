/*
 * Real OPS ROOM screen files (round 0.69.0 cleanup 2).
 * Every screen is served as WebP at 400, 800 and 1600 px wide, from
 * public/screenshots/webp. The source PNGs stay untouched.
 * Three screens had an old PNG copy in the CDN cache (briefing, live-map,
 * logbook). Their new files carry a -2 version, so no page requests the old
 * URL, and /screenshots/<name>-2.png is the current full-resolution PNG.
 */
const VERSIONED = new Set(['briefing.png', 'live-map.png', 'logbook.png']);

const stem = (file) => file.replace(/\.png$/, '');

export function shotBase(file) {
  return VERSIONED.has(file) ? `${stem(file)}-2` : stem(file);
}

export function shotWebp(file, width) {
  return `/screenshots/webp/${shotBase(file)}-${width}.webp`;
}

export function shotWebpSet(file, widths = [400, 800, 1600]) {
  return widths.map((w) => `${shotWebp(file, w)} ${w}w`).join(', ');
}

export function shotRaw(file) {
  return VERSIONED.has(file) ? `/screenshots/${shotBase(file)}.png` : `/screenshots/${file}`;
}
