#!/usr/bin/env node
/**
 * Screenshot the OPS ROOM admin SPA at desktop (1440) and narrow (390) widths.
 *
 * Needs: the admin dev server running on --base-url (default http://127.0.0.1:5174)
 * with /api proxied to mock_api.py on 127.0.0.1:8000, and Playwright installed
 * (`npm i playwright` in this folder).
 *
 * Usage:
 *   node capture.mjs --out ../docs/admin-ui/evidence/before
 *   node capture.mjs --out ../docs/admin-ui/evidence/after --base-url http://127.0.0.1:5174
 *   node capture.mjs --out /tmp/shots --routes dashboard,licensing --widths 1440,390
 *
 * Options:
 *   --out <dir>         required, output folder for PNGs
 *   --base-url <url>    default http://127.0.0.1:5174
 *   --routes a,b,c      default: all routes below
 *   --widths 1440,390   default 1440,390
 *   --full-page         default true (use --no-full-page for viewport only)
 *   --settle <ms>       extra wait after network idle (default 600)
 */

import { chromium } from 'playwright';
import { mkdir } from 'node:fs/promises';
import path from 'node:path';

const ROUTES = [
  ['dashboard', '/'],
  ['login', '/login'],
  ['analytics', '/analytics'],
  ['releases', '/releases'],
  ['upload', '/upload'],
  ['health', '/health'],
  ['pricing', '/pricing'],
  ['licensing', '/licensing'],
  ['roadmap', '/roadmap'],
  ['discord', '/discord'],
  ['discord-users', '/discord-users'],
  ['beta-testers', '/beta-testers'],
  ['discord-audit', '/discord-audit'],
  ['audit', '/audit'],
  ['support', '/support'],
  ['bug-reports', '/bug-reports'],
  ['support-requests', '/support-requests'],
  ['feedback', '/feedback'],
];

const HEIGHTS = { 1440: 900, 390: 844 };

function parseArgs(argv) {
  const out = { fullPage: true, settle: 600 };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--out') out.out = argv[++i];
    else if (a === '--base-url') out.baseUrl = argv[++i];
    else if (a === '--routes') out.routes = argv[++i].split(',').map((s) => s.trim()).filter(Boolean);
    else if (a === '--widths') out.widths = argv[++i].split(',').map((s) => Number(s.trim())).filter(Boolean);
    else if (a === '--settle') out.settle = Number(argv[++i]);
    else if (a === '--full-page') out.fullPage = true;
    else if (a === '--no-full-page') out.fullPage = false;
    else if (a === '--help' || a === '-h') { console.log('see header of capture.mjs'); process.exit(0); }
  }
  return out;
}

const args = parseArgs(process.argv.slice(2));
if (!args.out) {
  console.error('Missing --out <dir>');
  process.exit(2);
}
const baseUrl = (args.baseUrl || 'http://127.0.0.1:5174').replace(/\/$/, '');
const widths = args.widths && args.widths.length ? args.widths : [1440, 390];
const wanted = args.routes && args.routes.length ? new Set(args.routes) : null;
const routes = ROUTES.filter(([name]) => !wanted || wanted.has(name));
const outDir = path.resolve(args.out);
await mkdir(outDir, { recursive: true });

const browser = await chromium.launch({ channel: 'msedge', headless: true });
console.log(`playwright: ${browser.version()} (msedge)`);

const results = [];
for (const width of widths) {
  const height = HEIGHTS[width] || 900;
  const context = await browser.newContext({
    viewport: { width, height },
    deviceScaleFactor: 1,
    reducedMotion: 'reduce',
  });
  const page = await context.newPage();
  const consoleErrors = [];
  page.on('pageerror', (e) => consoleErrors.push(`pageerror: ${e.message}`));
  page.on('console', (m) => { if (m.type() === 'error') consoleErrors.push(`console: ${m.text()}`); });

  for (const [name, route] of routes) {
    consoleErrors.length = 0;
    // /login needs the mock session to say "not authenticated"; the mock reads this cookie.
    if (name === 'login') {
      await context.addCookies([{ name: 'mock_anon', value: '1', url: baseUrl }]);
    } else {
      await context.clearCookies({ name: 'mock_anon' });
    }
    // Load once, then route client-side so the session check runs only once.
    await page.goto(baseUrl + (name === 'login' ? '/login' : '/'), { waitUntil: 'domcontentloaded' });
    if (name !== 'login') {
      await page.waitForTimeout(200);
      await page.evaluate((r) => { window.history.pushState({}, '', r); window.dispatchEvent(new PopStateEvent('popstate')); }, route);
    }
    await page.waitForLoadState('networkidle').catch(() => {});
    await page.waitForTimeout(args.settle);
    const file = path.join(outDir, `${name}-${width}.png`);
    await page.screenshot({ path: file, fullPage: args.fullPage });
    const errors = consoleErrors.slice(0, 3);
    results.push({ name, width, route, file, errors });
    console.log(`saved ${path.basename(file)}${errors.length ? `  [errors: ${errors.length}] ${errors[0]}` : ''}`);
  }
  await context.close();
}
await browser.close();

const failed = results.filter((r) => r.errors.length);
console.log(`\n${results.length} screenshots in ${outDir}` + (failed.length ? `; ${failed.length} had console errors` : ''));
if (failed.length) {
  for (const r of failed) console.log(` - ${r.name}@${r.width}: ${r.errors.join(' | ')}`);
}
process.exit(0);
