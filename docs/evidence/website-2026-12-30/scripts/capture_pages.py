#!/usr/bin/env python3
"""Capture after screenshots for the 2026-12-30 website round.

Servers: 4183 = Pro switch OFF, sales OFF (matches live after deploy)
         4184 = Pro switch ON, sales OFF
Full-page captures force lazy images to eager first, because Chromium's
captureBeyondViewport can skip lazy images that are off screen at scroll 0.
"""
from playwright.sync_api import sync_playwright
from pathlib import Path
import time

OUT = Path(__file__).resolve().parents[1] / 'after'
OUT.mkdir(parents=True, exist_ok=True)
OFF = 'http://127.0.0.1:4183'
ON = 'http://127.0.0.1:4184'


def load_all(pg, h):
    height = pg.evaluate('document.documentElement.scrollHeight')
    y = 0
    while y < height:
        pg.evaluate(f'window.scrollTo(0, {y})')
        pg.wait_for_timeout(100)
        y += max(200, int(h * 0.7))
        height = pg.evaluate('document.documentElement.scrollHeight')
    pg.evaluate("document.querySelectorAll('img').forEach(i => { i.loading = 'eager'; i.decoding = 'sync'; })")
    pg.evaluate("Promise.race([Promise.all([...document.images].map(i => i.complete && i.naturalWidth ? Promise.resolve() : new Promise(r => { i.addEventListener('load', r, {once:true}); i.addEventListener('error', r, {once:true}); }))), new Promise(r => setTimeout(r, 4000))])")
    pg.evaluate("document.documentElement.style.scrollBehavior = 'auto';")
    pg.wait_for_timeout(600)
    pg.evaluate("window.scrollTo({top: 0, left: 0, behavior: 'instant'}); document.documentElement.scrollTop = 0; document.body.scrollTop = 0;")
    pg.wait_for_timeout(700)
    assert pg.evaluate('window.scrollY') == 0, pg.evaluate('window.scrollY')


shots = []
with sync_playwright() as p:
    browser = p.chromium.launch(channel='chrome', headless=True, args=['--force-color-profile=srgb'])
    for name, w, h in [('desktop', 1440, 900), ('mobile', 390, 844)]:
        ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1)
        pg = ctx.new_page()
        pg.goto(OFF + '/', wait_until='load')
        pg.wait_for_timeout(700)
        pg.screenshot(path=str(OUT / f'home-{name}-top.png'))
        load_all(pg, h)
        pg.screenshot(path=str(OUT / f'home-{name}-full.png'), full_page=True)
        shots.append(f'home-{name}-top.png, home-{name}-full.png')

        pg.goto(OFF + '/pro', wait_until='load')
        pg.wait_for_timeout(900)
        pg.screenshot(path=str(OUT / f'pro-off-{name}.png'))
        shots.append(f'pro-off-{name}.png')

        pg.goto(ON + '/', wait_until='load')
        pg.wait_for_timeout(900)
        load_all(pg, h)
        pg.screenshot(path=str(OUT / f'home-{name}-proon-full.png'), full_page=True)
        shots.append(f'home-{name}-proon-full.png')

        pg.goto(ON + '/pro', wait_until='load')
        pg.wait_for_timeout(900)
        load_all(pg, h)
        pg.screenshot(path=str(OUT / f'pro-{name}-top.png'))
        pg.screenshot(path=str(OUT / f'pro-{name}-full.png'), full_page=True)
        shots.append(f'pro-{name}-top.png, pro-{name}-full.png')
        ctx.close()
    browser.close()

manifest = {'captured': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'server_off': OFF, 'server_on': ON, 'screens': shots}
(OUT / 'manifest.json').write_text(__import__('json').dumps(manifest, indent=2), encoding='utf-8')
print('\n'.join(shots))
