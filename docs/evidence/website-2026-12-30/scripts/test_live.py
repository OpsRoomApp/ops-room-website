#!/usr/bin/env python3
"""Post-deploy live checks on https://opsroom.live (website round 2026-12-30)."""
import json
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

EVID = Path(__file__).resolve().parents[1]
OUT = EVID / 'after' / 'live'
OUT.mkdir(parents=True, exist_ok=True)
LIVE = 'https://opsroom.live'
report = {'started': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'pages': {}, 'interactions': {}, 'failures': []}


def load_all(pg, h):
    height = pg.evaluate('document.documentElement.scrollHeight')
    y = 0
    while y < height:
        pg.evaluate(f'window.scrollTo(0, {y})')
        pg.wait_for_timeout(220)
        y += max(200, int(h * 0.6))
        height = pg.evaluate('document.documentElement.scrollHeight')
    pg.wait_for_timeout(800)
    pg.evaluate("Promise.race([Promise.all([...document.images].map(i => i.complete ? Promise.resolve() : new Promise(r => { i.addEventListener('load', r, {once:true}); i.addEventListener('error', r, {once:true}); }))), new Promise(r => setTimeout(r, 6000))])")
    pg.wait_for_timeout(500)
    pg.evaluate("document.documentElement.style.scrollBehavior = 'auto'; window.scrollTo({top: 0, left: 0, behavior: 'instant'});")
    pg.wait_for_timeout(500)


def audit(pg):
    return pg.evaluate(r"""() => {
      const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
      const txt = document.body.innerText || '';
      const h1s = [...document.querySelectorAll('h1')].filter(vis).map(e => (e.innerText || '').trim());
      const proLinks = [...document.querySelectorAll('a[href]')].filter(a => { const raw = a.getAttribute('href') || ''; if (raw.startsWith('#')) return false; const u = new URL(a.href, location.href); return u.origin === location.origin && u.pathname.startsWith('/pro') && !u.pathname.startsWith('/pro/thanks'); }).map(a => a.getAttribute('href'));
      const broken = [...document.images].filter(i => vis(i) && (!i.complete || i.naturalWidth === 0)).map(i => i.currentSrc || i.src);
      return {
        title: document.title, h1s, emDashes: (txt.match(/\u2014/g) || []).length, enDashes: (txt.match(/\u2013/g) || []).length,
        xOverflow: document.documentElement.scrollWidth - innerWidth,
        broken, proLinks: [...new Set(proLinks)],
        noAlt: [...document.images].filter(i => !i.hasAttribute('alt')).length,
        imageCount: document.images.length,
        hasVersion: txt.includes('0.25.1'),
        text: txt.slice(0, 1200),
      };
    }""")


with sync_playwright() as p:
    browser = p.chromium.launch(channel='chrome', headless=True, args=['--autoplay-policy=no-user-gesture-required'])
    for name, w, h in [('desktop', 1440, 900), ('mobile', 390, 844)]:
        ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1)
        pg = ctx.new_page()
        console, pageerr, failed = [], [], []
        pg.on('console', lambda m: console.append(m.text) if m.type == 'error' else None)
        pg.on('pageerror', lambda e: pageerr.append(str(e)))
        pg.on('requestfailed', lambda r: failed.append(f'{r.method} {r.url} {r.failure}'))
        pg.goto(LIVE + '/', wait_until='load', timeout=60000)
        pg.wait_for_timeout(1200)
        pg.screenshot(path=str(OUT / f'home-{name}-top.png'))
        load_all(pg, h)
        res = audit(pg)
        res['consoleErrors'] = console[:]
        res['pageErrors'] = pageerr[:]
        res['failedRequests'] = [f for f in failed if 'ERR_ABORTED' not in f]
        pg.screenshot(path=str(OUT / f'home-{name}-full.png'), full_page=True)
        report['pages'][f'live {name} /'] = res
        if res['h1s'] != ['A first officer who knows your airline.']:
            report['failures'].append({'where': f'live {name} /', 'issues': [f'h1 {res["h1s"]}']})
        if res['emDashes'] or res['enDashes']:
            report['failures'].append({'where': f'live {name} /', 'issues': [f'dashes {res["emDashes"]}/{res["enDashes"]}']})
        if res['xOverflow'] > 1:
            report['failures'].append({'where': f'live {name} /', 'issues': [f'xOverflow {res["xOverflow"]}']})
        if res['broken']:
            report['failures'].append({'where': f'live {name} /', 'issues': [f'broken {res["broken"]}']})
        if res['proLinks']:
            report['failures'].append({'where': f'live {name} /', 'issues': [f'pro links {res["proLinks"]}']})
        if not res['hasVersion']:
            report['failures'].append({'where': f'live {name} /', 'issues': ['0.25.1 not shown']})
        if console or pageerr or res['failedRequests']:
            report['failures'].append({'where': f'live {name} /', 'issues': [f'console={console[:3]} pageerr={pageerr[:3]} failed={res["failedRequests"][:3]}']})

        if name == 'desktop':
            # Real voice relay test on live
            pg.locator('#hear-it .crew-row').first.click()
            pg.wait_for_timeout(700)
            play = {'aria': pg.locator('#hear-it .crew-row').first.get_attribute('aria-pressed'), 'src': pg.evaluate("document.querySelector('#hear-it audio')?.getAttribute('src')")}
            pg.locator('#hear-it .crew-row').first.click()
            pg.locator('#hear-it .crew-row').nth(1).click()
            pg.locator('#hear-it .crew-chip').first.click()
            pg.locator('#hear-it .crew-submit').click()
            pg.wait_for_timeout(600)
            pg.wait_for_function("() => { const s = document.querySelector('#hear-it .crew-status')?.innerText || ''; const b = document.querySelector('#hear-it .crew-submit'); return s && !/speaking|generating|sending|asking|please wait/i.test(s) && !b?.disabled; }", timeout=45000)
            status = pg.locator('#hear-it .crew-status').inner_text()
            src2 = pg.evaluate("document.querySelector('#hear-it .crew-studio--try audio')?.getAttribute('src')")
            report['interactions']['live_voice'] = {'hear': play, 'try_status': status, 'try_src': src2}
            if not src2 or not status:
                report['failures'].append({'where': 'live voice', 'issues': [f'no result: {report["interactions"]["live_voice"]}']})
            # FAQ toggle
            pg.locator('.home-faq-item').first.locator('summary').click()
            if not pg.locator('.home-faq-item').first.evaluate('(e)=>e.open'):
                report['failures'].append({'where': 'live FAQ', 'issues': ['did not open']})

        pg.goto(LIVE + '/pro', wait_until='load', timeout=60000)
        pg.wait_for_timeout(1200)
        res = audit(pg)
        res['consoleErrors'] = []
        report['pages'][f'live {name} /pro'] = res
        pg.screenshot(path=str(OUT / f'pro-off-{name}.png'))
        if res['h1s'] != ['This page does not exist.']:
            report['failures'].append({'where': f'live {name} /pro', 'issues': [f'h1 {res["h1s"]}']})
        if res['proLinks']:
            report['failures'].append({'where': f'live {name} /pro', 'issues': [f'pro links {res["proLinks"]}']})

        pg.goto(LIVE + '/features', wait_until='load', timeout=60000)
        pg.wait_for_timeout(900)
        load_all(pg, h)
        res = audit(pg)
        res['consoleErrors'] = []
        report['pages'][f'live {name} /features'] = res
        if res['proLinks']:
            report['failures'].append({'where': f'live {name} /features', 'issues': [f'pro links {res["proLinks"]}']})
        if res['xOverflow'] > 1 or res['broken']:
            report['failures'].append({'where': f'live {name} /features', 'issues': [f'xOverflow={res["xOverflow"]} broken={res["broken"][:2]}']})

        if name == 'mobile':
            pg.locator('.menu-toggle').click()
            pg.wait_for_timeout(250)
            links = pg.locator('#primary-nav a').all_inner_texts()
            report['interactions']['live_mobile_menu'] = links
            if 'Pro' in [t.strip() for t in links]:
                report['failures'].append({'where': 'live mobile menu', 'issues': ['Pro link visible while OFF']})
            pg.locator('.menu-toggle').click()
        ctx.close()

    # /pro/thanks while switch is off
    ctx = browser.new_context(viewport={'width': 1280, 'height': 800})
    pg = ctx.new_page()
    pg.goto(LIVE + '/pro/thanks', wait_until='load', timeout=60000)
    pg.wait_for_timeout(1000)
    res = audit(pg)
    report['pages']['live /pro/thanks'] = res
    if res['h1s'] != ['This page does not exist.']:
        report['failures'].append({'where': 'live /pro/thanks', 'issues': [f'h1 {res["h1s"]}']})
    ctx.close()
    browser.close()

report['finished'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
report['failure_count'] = len(report['failures'])
(EVID / 'live-results.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
print(json.dumps({'failure_count': report['failure_count'], 'failures': report['failures'], 'interactions': report['interactions'], 'pages': {k: {kk: vv for kk, vv in v.items() if kk in ('h1s','title','xOverflow','broken','proLinks','emDashes','hasVersion','imageCount','consoleErrors','failedRequests')} for k, v in report['pages'].items()}}, indent=2))
