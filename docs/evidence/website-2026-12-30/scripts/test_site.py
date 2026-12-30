#!/usr/bin/env python3
"""Website round 2026-12-30: functional, layout and link checks on the local dist build.

Servers (scripts/serve_test.py):
  4183 PRO OFF, sales OFF  (matches live after deploy)
  4184 PRO ON,  sales OFF
  4185 PRO ON,  sales ON (Buy button visible; checkout endpoint returns 503)

Writes JSON + screenshots to docs/evidence/website-2026-12-30/after/ and test-results.json.
"""
import json
import re
import sys
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

EVID = Path(__file__).resolve().parents[1]
OUT = EVID / 'after'
OUT.mkdir(parents=True, exist_ok=True)
OFF = 'http://127.0.0.1:4183'
ON = 'http://127.0.0.1:4184'
BUY = 'http://127.0.0.1:4185'

ROUTES = [
    '/', '/features', '/flight', '/airline-packs', '/screenshots', '/demo', '/getting-started',
    '/documentation', '/download', '/changelog', '/support', '/contact', '/discord', '/faq',
    '/privacy', '/appeal', '/leaderboard', '/efb-apps', '/press', '/pro',
]
VIEWPORTS = [
    ('desktop', 1440, 900),
    ('laptop', 1280, 800),
    ('tablet', 768, 1024),
    ('mobile', 390, 844),
    ('small', 360, 740),
]

AUDIT_JS = r"""() => {
  const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const txt = document.body.innerText || '';
  const attrs = [...document.querySelectorAll('[alt],[aria-label],[title],[placeholder]')].map(e => [e.getAttribute('alt'), e.getAttribute('aria-label'), e.getAttribute('title'), e.getAttribute('placeholder')].filter(Boolean).join(' ')).join(' ');
  const em = (txt.match(/\u2014/g) || []).length + (attrs.match(/\u2014/g) || []).length;
  const en = (txt.match(/\u2013/g) || []).length + (attrs.match(/\u2013/g) || []).length;
  const inHScroll = e => { for (let p = e.parentElement; p && p !== document.body; p = p.parentElement) { const cs = getComputedStyle(p); if ((cs.overflowX === 'auto' || cs.overflowX === 'scroll') && p.scrollWidth > p.clientWidth + 2) return true; } return false; };
  const overflow = [];
  for (const e of document.querySelectorAll('body *')) {
    if (!vis(e)) continue;
    const r = e.getBoundingClientRect();
    if (r.right > innerWidth + 2 || r.left < -2) {
      if (['IMG','SVG','PATH','CANVAS'].includes(e.tagName)) continue;
      if (e.closest('.site-links:not(.open)') || e.closest('.skip-link')) continue;
      if (inHScroll(e)) continue;
      overflow.push({tag:e.tagName, cls:(typeof e.className==='string'?e.className:'').slice(0,60), left:Math.round(r.left), right:Math.round(r.right), w:Math.round(r.width)});
    }
  }
  const broken = [...document.images].filter(i => vis(i) && (!i.complete || i.naturalWidth === 0)).map(i => i.currentSrc || i.src);
  const imgs = [...document.images].filter(vis).map(i => ({src: i.currentSrc.split('/').pop(), alt: i.getAttribute('alt') || '', w: i.naturalWidth}));
  const noAlt = [...document.images].filter(i => !i.hasAttribute('alt')).length;
  const h1s = [...document.querySelectorAll('h1')].filter(vis).map(e => (e.innerText || '').trim());
  const proLinks = [...document.querySelectorAll('a[href]')].filter(a => { const raw = a.getAttribute('href') || ''; if (raw.startsWith('#')) return false; const u = new URL(a.href, location.href); return u.origin === location.origin && u.pathname.startsWith('/pro') && !u.pathname.startsWith('/pro/thanks'); }).map(a => a.getAttribute('href'));
  const emptyLinks = [...document.querySelectorAll('a[href]')].filter(a => !(a.getAttribute('href') || '').trim()).length;
  const buttonsNoName = [...document.querySelectorAll('button')].filter(b => vis(b) && !((b.innerText || '').trim() || b.getAttribute('aria-label') || b.getAttribute('title'))).length;
  const artifacts = [];
  for (const t of ['undefined','NaN','[object Object]','&mdash;','&#8212;','{{','}}']) if (txt.includes(t)) artifacts.push(t);
  return {
    title: document.title,
    h1s, emDashes: em, enDashes: en,
    docW: document.documentElement.scrollWidth, innerW: innerWidth,
    xOverflow: document.documentElement.scrollWidth - innerWidth,
    overflow: overflow.slice(0, 8), broken, noAlt, imageCount: imgs.length, images: imgs.slice(0, 20),
    proLinks: [...new Set(proLinks)], emptyLinks, buttonsNoName, artifacts,
    links: document.querySelectorAll('a[href]').length,
    buttons: document.querySelectorAll('button').length,
    textLen: txt.length,
  };
}"""

def prep(pg, h):
    """Scroll through the page so lazy images load and reveal effects fire, then return to top."""
    height = pg.evaluate('document.documentElement.scrollHeight')
    y = 0
    while y < height:
        pg.evaluate(f'window.scrollTo(0, {y})')
        pg.wait_for_timeout(90)
        y += max(200, int(h * 0.75))
        height = pg.evaluate('document.documentElement.scrollHeight')
    pg.evaluate("Promise.race([Promise.all([...document.images].map(i => i.complete ? Promise.resolve() : new Promise(r => { i.addEventListener('load', r, {once:true}); i.addEventListener('error', r, {once:true}); }))), new Promise(r => setTimeout(r, 2500))])")
    pg.evaluate("document.documentElement.style.scrollBehavior = 'auto'; window.scrollTo({top: 0, left: 0, behavior: 'instant'}); document.documentElement.scrollTop = 0; document.body.scrollTop = 0;")
    pg.wait_for_timeout(250)


report = {'started': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'pages': {}, 'interactions': {}, 'flag_on': {}, 'buy_on': {}, 'failures': []}


def audit(pg, label, expected_h1=None, want_404=False):
    data = pg.evaluate(AUDIT_JS)
    res = {'url': pg.url, **data}
    issues = []
    if res['xOverflow'] > 1 or len(res['overflow']) > 0:
        issues.append(f"horizontal overflow {res['xOverflow']}px: {res['overflow'][:3]}")
    if res['broken']:
        issues.append(f"broken images: {res['broken']}")
    if res['noAlt']:
        issues.append(f"{res['noAlt']} img without alt")
    if res['emDashes'] or res['enDashes']:
        issues.append(f"dashes em={res['emDashes']} en={res['enDashes']}")
    if res['artifacts']:
        issues.append(f"artifacts {res['artifacts']}")
    if res['buttonsNoName']:
        issues.append(f"{res['buttonsNoName']} unnamed buttons")
    if res['emptyLinks']:
        issues.append(f"{res['emptyLinks']} empty links")
    if want_404:
        if 'does not exist' not in res['h1s'][0] if res['h1s'] else True:
            issues.append(f"expected 404 h1, got {res['h1s']}")
    else:
        if len(res['h1s']) != 1:
            issues.append(f"h1 count {len(res['h1s'])}: {res['h1s']}")
        if expected_h1 and res['h1s'] and res['h1s'][0] != expected_h1:
            issues.append(f"h1 {res['h1s'][0]!r} != {expected_h1!r}")
    if issues:
        res['issues'] = issues
        report['failures'].append({'where': label, 'issues': issues})
    return res


with sync_playwright() as p:
    browser = p.chromium.launch(channel='chrome', headless=True, args=['--autoplay-policy=no-user-gesture-required'])

    # ---- 1. All routes at desktop + mobile, flag OFF ----
    for vp_name, w, h in VIEWPORTS:
        ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1)
        pg = ctx.new_page()
        console, pageerr, failed = [], [], []
        pg.on('console', lambda m: console.append(m.text) if m.type == 'error' else None)
        pg.on('pageerror', lambda e: pageerr.append(str(e)))
        pg.on('requestfailed', lambda r: failed.append(f'{r.method} {r.url} {r.failure}'))
        routes = ROUTES if vp_name in ('desktop', 'mobile') else ['/', '/features', '/pro']
        for route in routes:
            console.clear(); pageerr.clear(); failed.clear()
            resp = pg.goto(OFF + route, wait_until='load', timeout=45000)
            pg.wait_for_timeout(900)
            prep(pg, h)
            label = f'{vp_name} {route}'
            want_404 = route == '/pro'
            res = audit(pg, label, want_404=want_404)
            res['status'] = resp.status if resp else None
            if console:
                report['failures'].append({'where': label, 'issues': [f'console errors: {console[:3]}']})
            if pageerr:
                report['failures'].append({'where': label, 'issues': [f'page errors: {pageerr[:3]}']})
            # Failed requests: ignore deliberately aborted lazy image candidates.
            real_failed = [f for f in failed if 'ERR_ABORTED' not in f and '/api/voice/try' not in f]
            if real_failed:
                report['failures'].append({'where': label, 'issues': [f'failed requests: {real_failed[:4]}']})
            if want_404 and res['proLinks']:
                report['failures'].append({'where': label, 'issues': [f'/pro links present while OFF: {res["proLinks"]}']})
            report['pages'][label] = res
            if route == '/pro':
                # /pro must render NotFound while the switch is off
                h1 = res['h1s'][0] if res['h1s'] else ''
                if 'does not exist' not in h1:
                    report['failures'].append({'where': label, 'issues': [f'/pro did not render NotFound while OFF: h1={h1!r}']})
        ctx.close()

    # ---- 2. Home screenshots + interactions (desktop & mobile, OFF) ----
    for vp_name, w, h in [('desktop', 1440, 900), ('mobile', 390, 844)]:
        ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1)
        pg = ctx.new_page()
        console, pageerr = [], []
        pg.on('console', lambda m: console.append(m.text) if m.type == 'error' else None)
        pg.on('pageerror', lambda e: pageerr.append(str(e)))
        pg.goto(OFF + '/', wait_until='load', timeout=45000)
        # Scroll through once to trigger lazy images / reveals.
        height = pg.evaluate('document.documentElement.scrollHeight')
        y = 0
        while y < height:
            pg.evaluate(f'window.scrollTo(0, {y})')
            pg.wait_for_timeout(120)
            y += int(h * 0.8)
            height = pg.evaluate('document.documentElement.scrollHeight')
        pg.evaluate('window.scrollTo(0, 0)')
        pg.wait_for_timeout(500)
        pg.screenshot(path=str(OUT / f'home-{vp_name}-full.png'), full_page=True)
        pg.screenshot(path=str(OUT / f'home-{vp_name}-top.png'))
        # Hero visible in first viewport?
        top = pg.evaluate("""() => { const h=document.querySelector('h1'), img=document.querySelector('.home-hero-shot img'), price=document.querySelector('.home-hero .lead'); const r=e=>e?e.getBoundingClientRect():null; return {h1:r(h), img:r(img), lead:r(price), vh:innerHeight}; }""")
        report['interactions'][f'{vp_name}_hero'] = top
        if not top['h1'] or top['h1']['top'] > h * 0.6:
            report['failures'].append({'where': f'{vp_name} hero', 'issues': ['h1 not above the fold']})
        if not top['img'] or top['img']['top'] > h * 0.9:
            report['failures'].append({'where': f'{vp_name} hero', 'issues': ['hero screenshot not visible near top']})

        if vp_name == 'desktop':
            # FAQ details toggle
            d = pg.locator('.home-faq-item').first
            d.locator('summary').click()
            if not d.evaluate('(e) => e.open'):
                report['failures'].append({'where': 'FAQ', 'issues': ['details did not open']})
            # HearTheCrew: click first row, wait, check state + audio status; then pause
            hc = pg.locator('#hear-it .crew-row').first
            hc.scroll_into_view_if_needed()
            hc.click()
            pg.wait_for_timeout(700)
            pressed = hc.get_attribute('aria-pressed')
            src = pg.evaluate("document.querySelector('#hear-it audio')?.getAttribute('src')")
            report['interactions']['hear_play'] = {'aria_pressed': pressed, 'src': src}
            if pressed != 'true' or not src or 'iris.mp3' not in src:
                report['failures'].append({'where': 'HearTheCrew', 'issues': [f'play row failed: {pressed} {src}']})
            hc.click()
            pg.wait_for_timeout(300)
            paused = hc.get_attribute('class')
            live = pg.locator('#hear-it .crew-studio--hear .sr-only[aria-live]').inner_text()
            report['interactions']['hear_pause'] = {'class': paused, 'live': live, 'aria_pressed': hc.get_attribute('aria-pressed')}
            if 'is-playing' in (paused or '') or 'Paused Iris' not in live:
                report['failures'].append({'where': 'HearTheCrew', 'issues': [f'second click did not pause: class={paused!r} live={live!r}']})
            # TryFirstOfficer: choose Rex, click example, submit, expect fallback saved clip status
            pg.locator('#hear-it .crew-persona').nth(1).click()
            pg.locator('#hear-it .crew-chip').first.click()
            val = pg.locator('#try-fo-text').input_value()
            pg.locator('#hear-it .crew-submit').click()
            pg.wait_for_timeout(1400)
            status = pg.locator('#hear-it .crew-status').inner_text()
            src2 = pg.evaluate("document.querySelector('#hear-it .crew-studio--try audio')?.getAttribute('src')")
            report['interactions']['try_fo'] = {'example': val, 'status': status, 'audio_src': src2}
            if val != 'Positive rate. Gear up.':
                report['failures'].append({'where': 'TryFirstOfficer', 'issues': [f'example chip did not fill input: {val!r}']})
            if not status or 'saved' not in status.lower():
                report['failures'].append({'where': 'TryFirstOfficer', 'issues': [f'fallback status missing: {status!r}']})
            if not src2:
                report['failures'].append({'where': 'TryFirstOfficer', 'issues': ['no audio source after submit']})
            # Header More menu + Escape
            more = pg.locator('.site-more-btn')
            if more.count() and more.is_visible():
                more.click()
                if not pg.locator('#more-menu').is_visible():
                    report['failures'].append({'where': 'Header More', 'issues': ['menu did not open']})
                pg.keyboard.press('Escape')
                pg.wait_for_timeout(100)
                if pg.locator('#more-menu').count():
                    report['failures'].append({'where': 'Header More', 'issues': ['Escape did not close menu']})
            # in-page CTA anchor works
            pg.locator('.home-hero-copy a[href="#hear-it"]').click()
            pg.wait_for_timeout(700)
            pos = pg.evaluate("window.scrollY")
            report['interactions']['hero_anchor_scrollY'] = pos
            if pos < 300:
                report['failures'].append({'where': 'Hero anchor', 'issues': [f'did not scroll: {pos}']})
        else:
            # Mobile menu open, links, close
            pg.locator('.menu-toggle').click()
            pg.wait_for_timeout(250)
            open_cls = pg.locator('#primary-nav').get_attribute('class')
            link_texts = pg.locator('#primary-nav a').all_inner_texts()
            report['interactions']['mobile_menu'] = {'class': open_cls, 'links': link_texts}
            if 'open' not in (open_cls or ''):
                report['failures'].append({'where': 'mobile menu', 'issues': ['menu did not open']})
            if any('Pro' == t.strip() for t in link_texts):
                report['failures'].append({'where': 'mobile menu', 'issues': ['Pro link visible while flag OFF']})
            pg.locator('.menu-toggle').click()
            pg.wait_for_timeout(150)

        real_console = [c for c in console if not ('503' in c and 'Failed to load resource' in c)]
        if real_console or pageerr:
            report['failures'].append({'where': f'{vp_name} home interactions', 'issues': [f'console={real_console[:3]} pageerr={pageerr[:3]}']})
        ctx.close()

    # ---- 3. Flag ON, sales OFF (4174) ----
    for vp_name, w, h in [('desktop', 1440, 900), ('mobile', 390, 844)]:
        ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1)
        pg = ctx.new_page()
        console, pageerr = [], []
        pg.on('console', lambda m: console.append(m.text) if m.type == 'error' else None)
        pg.on('pageerror', lambda e: pageerr.append(str(e)))
        pg.goto(ON + '/', wait_until='load', timeout=45000)
        pg.wait_for_timeout(700)
        prep(pg, h)
        pg.screenshot(path=str(OUT / f'home-{vp_name}-proon-full.png'), full_page=True)
        home_audit = audit(pg, f'ON {vp_name} /')
        nav_texts = pg.locator('#primary-nav a').all_inner_texts()
        footer_pro = pg.locator('.site-footer a[href="/pro"]').count()
        home_pro = pg.locator('main a[href="/pro"]').count()
        report['flag_on'][f'{vp_name}_home'] = {'nav': nav_texts, 'footerPro': footer_pro, 'homePro': home_pro, 'proLinks': home_audit['proLinks']}
        if 'Pro' not in [t.strip() for t in nav_texts] or footer_pro < 1:
            report['failures'].append({'where': f'ON {vp_name} home', 'issues': ['Pro links missing when flag ON']})
        # Go to /pro
        resp = pg.goto(ON + '/pro', wait_until='load', timeout=45000)
        pg.wait_for_timeout(800)
        prep(pg, h)
        pro_audit = audit(pg, f'ON {vp_name} /pro', expected_h1='A first officer, a working cabin and a career.')
        pro_audit['status'] = resp.status if resp else None
        report['flag_on'][f'{vp_name}_pro'] = {
            'h1s': pro_audit['h1s'],
            'title': pro_audit['title'],
            'buyButton': pg.locator('.buy-btn').count(),
            'comingSoon': pg.locator('.pro-state-line').all_inner_texts(),
            'text': pg.locator('main').inner_text()[:600],
            'proLinks': pro_audit['proLinks'],
        }
        if pg.locator('.buy-btn').count() != 0:
            report['failures'].append({'where': f'ON {vp_name} /pro', 'issues': ['Buy button visible with sales OFF']})
        if 'does not exist' in ' '.join(pro_audit['h1s']):
            report['failures'].append({'where': f'ON {vp_name} /pro', 'issues': ['Pro page did not render when flag ON']})
        # full-page screenshot only desktop
        if vp_name == 'desktop':
            pg.screenshot(path=str(OUT / 'pro-desktop-full.png'), full_page=True)
            pg.screenshot(path=str(OUT / 'pro-desktop-top.png'))
        if console or pageerr:
            report['failures'].append({'where': f'ON {vp_name} /pro', 'issues': [f'console={console[:3]} pageerr={pageerr[:3]}']})
        ctx.close()

    # ---- 4. Flag ON, sales ON (4175): Buy button appears, checkout 503 handled ----
    ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
    pg = ctx.new_page()
    console, pageerr = [], []
    pg.on('console', lambda m: console.append(m.text) if m.type == 'error' else None)
    pg.on('pageerror', lambda e: pageerr.append(str(e)))
    pg.goto(BUY + '/pro', wait_until='load', timeout=45000)
    pg.wait_for_timeout(900)
    btn = pg.locator('.buy-btn')
    state = {'count': btn.count(), 'text': btn.inner_text() if btn.count() else ''}
    if btn.count():
        btn.click()
        pg.wait_for_timeout(900)
        state['errorNote'] = pg.locator('.buy-note--error').all_inner_texts()
        state['buttonAfter'] = pg.locator('.buy-btn').inner_text()
    state['console'] = console[:3]
    state['pageerr'] = pageerr[:3]
    report['buy_on'] = state
    if not btn.count():
        report['failures'].append({'where': 'sales ON /pro', 'issues': ['Buy button missing']})
    elif not any('not open yet' in t for t in state.get('errorNote', [])):
        report['failures'].append({'where': 'sales ON /pro', 'issues': [f'checkout 503 not handled: {state}']})
    ctx.close()
    browser.close()

report['finished'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
report['failure_count'] = len(report['failures'])
out = EVID / 'test-results.json'
out.write_text(json.dumps(report, indent=2), encoding='utf-8')
print(json.dumps({'failure_count': report['failure_count'], 'failures': report['failures'][:20], 'pages_checked': len(report['pages']), 'interactions': report['interactions'], 'flag_on': {k: {kk: vv for kk, vv in v.items() if kk in ('nav','footerPro','homePro','h1s','buyButton','comingSoon')} for k, v in report['flag_on'].items()}, 'buy_on': report['buy_on']}, indent=2))
sys.exit(1 if report['failure_count'] else 0)
