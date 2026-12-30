#!/usr/bin/env python3
"""Capture the live opsroom.live home page at 1440, 1024 and 390 wide before edits."""
import json
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[1] / 'before'
OUT.mkdir(parents=True, exist_ok=True)
LIVE = 'https://opsroom.live/'
SIZES = [('1440', 1440, 900), ('1024', 1024, 768), ('390', 390, 844)]

SUMMARY_JS = r"""() => {
  const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.display !== 'none' && s.visibility !== 'hidden'; };
  const secs = [...document.querySelectorAll('main section, main > div > section')].filter(vis).map(e => {
    const r = e.getBoundingClientRect();
    return { cls: e.className || e.id || e.tagName, id: e.id || '', top: Math.round(r.top + scrollY),
      height: Math.round(r.height), headings: [...e.querySelectorAll('h1,h2,h3')].filter(vis).slice(0, 6).map(h => h.innerText.trim().slice(0, 90)),
      imgs: e.querySelectorAll('img').length, buttons: e.querySelectorAll('button,a.btn').length };
  });
  const txt = document.body.innerText || '';
  return {
    title: document.title,
    height: document.documentElement.scrollHeight,
    width: innerWidth,
    scrollWidth: document.documentElement.scrollWidth,
    h1: [...document.querySelectorAll('h1')].filter(vis).map(e => e.innerText.trim()),
    h2Count: document.querySelectorAll('h2').length,
    sectionCount: secs.length,
    sections: secs,
    imgCount: document.images.length,
    emDashes: (txt.match(/\u2014/g) || []).length,
    enDashes: (txt.match(/\u2013/g) || []).length,
    textStart: txt.slice(0, 600),
  };
}"""


def load_all(pg, h):
    height = pg.evaluate('document.documentElement.scrollHeight')
    y = 0
    while y < height:
        pg.evaluate(f'window.scrollTo(0, {y})')
        pg.wait_for_timeout(180)
        y += max(200, int(h * 0.65))
        height = pg.evaluate('document.documentElement.scrollHeight')
    pg.evaluate("document.querySelectorAll('img').forEach(i => { i.loading = 'eager'; i.decoding = 'sync'; })")
    pg.evaluate("Promise.race([Promise.all([...document.images].map(i => i.complete ? Promise.resolve() : new Promise(r => { i.addEventListener('load', r, {once:true}); i.addEventListener('error', r, {once:true}); }))), new Promise(r => setTimeout(r, 5000))])")
    pg.evaluate("document.documentElement.style.scrollBehavior = 'auto';")
    pg.wait_for_timeout(500)
    pg.evaluate("window.scrollTo({top: 0, left: 0, behavior: 'instant'}); document.documentElement.scrollTop = 0; document.body.scrollTop = 0;")
    pg.wait_for_timeout(500)


report = {'captured_at_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'url': LIVE, 'sizes': {}}
with sync_playwright() as p:
    browser = p.chromium.launch(channel='chrome', headless=True, args=['--force-color-profile=srgb'])
    for name, w, h in SIZES:
        ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1)
        pg = ctx.new_page()
        console_errors = []
        page_errors = []
        pg.on('console', lambda m: console_errors.append(m.text) if m.type == 'error' else None)
        pg.on('pageerror', lambda e: page_errors.append(str(e)))
        pg.goto(LIVE, wait_until='load', timeout=60000)
        pg.wait_for_timeout(1200)
        pg.screenshot(path=str(OUT / f'home-{name}-top.png'))
        load_all(pg, h)
        pg.screenshot(path=str(OUT / f'home-{name}-full.png'), full_page=True)
        data = pg.evaluate(SUMMARY_JS)
        data['console_errors'] = console_errors
        data['page_errors'] = page_errors
        report['sizes'][name] = data
        ctx.close()
        print(name, 'height', data['height'], 'sections', data['sectionCount'], 'xoverflow', data['scrollWidth'] - w)
    browser.close()

(OUT / 'summary.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
print(json.dumps(report, indent=2)[:3000])
