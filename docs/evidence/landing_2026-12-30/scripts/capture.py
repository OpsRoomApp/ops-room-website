#!/usr/bin/env python3
"""Capture and measure the home page at 1440, 1024 and 390 wide.

Usage: python capture.py <url> <out_dir> [label]
Writes <out_dir>/home-<width>-top.png, home-<width>-full.png and <out_dir>/capture.json.
"""
import json
import sys
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

URL = sys.argv[1].rstrip('/')
OUT = Path(sys.argv[2]).resolve()
LABEL = sys.argv[3] if len(sys.argv) > 3 else 'home'
OUT.mkdir(parents=True, exist_ok=True)

AUDIT_JS = r"""() => {
  const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const txt = document.body.innerText || '';
  const attrs = [...document.querySelectorAll('[alt],[aria-label],[title],[placeholder]')].map(e => [e.getAttribute('alt'), e.getAttribute('aria-label'), e.getAttribute('title'), e.getAttribute('placeholder')].filter(Boolean).join(' ')).join(' ');
  const em = (txt.match(/\u2014/g) || []).length + (attrs.match(/\u2014/g) || []).length;
  const en = (txt.match(/\u2013/g) || []).length + (attrs.match(/\u2013/g) || []).length;
  const overflow = [];
  for (const e of document.querySelectorAll('body *')) {
    if (!vis(e)) continue;
    const r = e.getBoundingClientRect();
    if (r.right > innerWidth + 2 || r.left < -2) {
      if (['IMG','SVG','PATH','CANVAS'].includes(e.tagName)) continue;
      if (e.closest('.site-links:not(.open)') || e.closest('.skip-link')) continue;
      overflow.push({tag:e.tagName, cls:(typeof e.className==='string'?e.className:'').slice(0,60), left:Math.round(r.left), right:Math.round(r.right)});
    }
  }
  const broken = [...document.images].filter(i => vis(i) && (!i.complete || i.naturalWidth === 0)).map(i => i.currentSrc || i.src);
  const sections = [...document.querySelectorAll('.home > section')].filter(vis).map(s => ({id: s.id, cls: s.className, h: Math.round(s.getBoundingClientRect().height)}));
  const heroEl = document.querySelector('.home-shot img');
  return {
    title: document.title,
    h1s: [...document.querySelectorAll('h1')].filter(vis).map(e => e.innerText.trim()),
    h2s: [...document.querySelectorAll('.home h2')].filter(vis).map(e => e.innerText.trim()),
    lead: document.querySelector('.home-hero-copy .lead')?.innerText.trim() || '',
    sectionCount: sections.length, sections,
    docH: document.documentElement.scrollHeight,
    docW: document.documentElement.scrollWidth, innerW: innerWidth,
    xOverflow: document.documentElement.scrollWidth - innerWidth,
    overflow: overflow.slice(0, 8), broken,
    emDashes: em, enDashes: en,
    heroImg: heroEl ? {src: heroEl.currentSrc.split('/').pop(), w: heroEl.naturalWidth, shownW: Math.round(heroEl.getBoundingClientRect().width)} : null,
    rows: [...document.querySelectorAll('#crew .crew-row')].map(b => ({text: b.innerText.replace(/\n/g, ' | '), label: b.getAttribute('aria-label') || ''})),
    footerCredit: document.querySelector('.footer-credit')?.innerText || '',
    live: document.querySelector('.footer-live')?.innerText || '',
    proLinks: [...document.querySelectorAll('a[href]')].map(a => a.getAttribute('href')).filter(h => h && (h === '/pro' || h.startsWith('/pro#') || (h.startsWith('/pro/') && !h.startsWith('/pro/thanks')))),
    shadows: [...document.querySelectorAll('.home *, .crew-studio *')].filter(vis).map(e => getComputedStyle(e).boxShadow).filter(s => s && s !== 'none').length,
    gradients: [...document.querySelectorAll('.home *, .crew-studio *, body')].filter(vis).map(e => getComputedStyle(e).backgroundImage).filter(s => s && s !== 'none' && s.includes('gradient')).length,
    links: [...document.querySelectorAll('a[href]')].map(a => a.getAttribute('href')).filter(Boolean).length,
    text: txt.slice(0, 1600),
  };
}"""


def is_known_csp(entry):
    text = entry.get('text', '') if isinstance(entry, dict) else str(entry)
    return "Content Security Policy directive 'script-src 'self''" in text and 'inline script' in text.lower()


report = {'started': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'url': URL, 'viewports': {}}
with sync_playwright() as p:
    browser = p.chromium.launch(channel='chrome', headless=True, args=['--autoplay-policy=no-user-gesture-required'])
    for name, w, h in [('1440', 1440, 900), ('1024', 1024, 768), ('390', 390, 844)]:
        ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1)
        pg = ctx.new_page()
        console, pageerr, failed = [], [], []
        pg.on('console', lambda m: console.append({'type': m.type, 'text': m.text[:400], 'loc': m.location}) if m.type == 'error' else None)
        pg.on('pageerror', lambda e: pageerr.append(str(e)[:400]))
        pg.on('requestfailed', lambda r: failed.append(f'{r.method} {r.url} {r.failure}'))
        resp = pg.goto(URL + '/', wait_until='load', timeout=60000)
        pg.wait_for_timeout(1200)
        pg.screenshot(path=str(OUT / f'home-{name}-top.png'))
        pg.evaluate("document.documentElement.style.scrollBehavior = 'auto'")
        height = pg.evaluate('document.documentElement.scrollHeight')
        y = 0
        while y < height:
            pg.evaluate(f'window.scrollTo(0, {y})')
            pg.wait_for_timeout(180)
            y += max(200, int(h * 0.65))
            height = pg.evaluate('document.documentElement.scrollHeight')
        pg.evaluate("Promise.race([Promise.all([...document.images].map(i => i.complete ? Promise.resolve() : new Promise(r => { i.addEventListener('load', r, {once:true}); i.addEventListener('error', r, {once:true}); }))), new Promise(r => setTimeout(r, 5000))])")
        pg.wait_for_timeout(400)
        pg.evaluate("window.scrollTo({top: 0, left: 0, behavior: 'instant'})")
        pg.wait_for_timeout(500)
        audit = pg.evaluate(AUDIT_JS)
        pg.screenshot(path=str(OUT / f'home-{name}-full.png'), full_page=True)
        errors = [c for c in console if c['type'] == 'error']
        known = [c for c in errors if is_known_csp(c)]
        new_errors = [c for c in errors if not is_known_csp(c)]
        real_failed = [f for f in failed if 'ERR_ABORTED' not in f]
        report['viewports'][name] = {
            'status': resp.status if resp else None,
            'audit': audit,
            'newConsoleErrors': new_errors,
            'knownCspErrors': len(known),
            'pageErrors': pageerr,
            'failedRequests': real_failed,
        }
        print(json.dumps({'width': name, 'status': resp.status, 'docH': audit['docH'], 'h1': audit['h1s'],
                          'h2': audit['h2s'], 'sections': audit['sections'], 'xOverflow': audit['xOverflow'],
                          'newConsoleErrors': len(new_errors), 'knownCsp': len(known), 'failed': real_failed[:3]}, ensure_ascii=False))
        ctx.close()
    browser.close()

report['finished'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
(OUT / 'capture.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
