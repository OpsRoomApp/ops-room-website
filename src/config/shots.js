/*
 * Real OPS ROOM screen files (round 0.69.0 cleanup 2).
 * Every screen is served as WebP at 400, 800 and 1600 px wide, from
 * public/screenshots/webp. The source PNGs stay untouched.
 * Three screens had an old PNG copy in the CDN cache (briefing, live-map,
 * logbook). Their new files carry a version suffix, so no page requests the
 * old URL, and /screenshots/<base>.png is the current full-resolution PNG.
 * logbook needs -3 because an old logbook-2.png was already in the CDN cache.
 */
const VERSIONS = { 'briefing.png': '-2', 'live-map.png': '-2', 'logbook.png': '-3' };

const stem = (file) => file.replace(/\.png$/, '');

export function shotBase(file) {
  return VERSIONS[file] ? `${stem(file)}${VERSIONS[file]}` : stem(file);
}

export function shotWebp(file, width) {
  return `/screenshots/webp/${shotBase(file)}-${width}.webp`;
}

export function shotWebpSet(file, widths = [400, 800, 1600]) {
  return widths.map((w) => `${shotWebp(file, w)} ${w}w`).join(', ');
}

export function shotRaw(file) {
  return VERSIONS[file] ? `/screenshots/${shotBase(file)}.png` : `/screenshots/${file}`;
}
