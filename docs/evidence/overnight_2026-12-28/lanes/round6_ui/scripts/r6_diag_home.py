import json, time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:18698'
OUT = Path(r'E:/Ops Room Project/OPS_ROOM_v0_24_106_PUBLIC_BETA_BLACK_BOX_RC4_SOURCE_READY/OPS_ROOM_v0_24_106_SOURCE/opsroom-website/docs/evidence/overnight_2026-12-28/lanes/round6_ui/s150')

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, channel='chrome')
    ctx = browser.new_context(viewport={'width': 1267, 'height': 791}, device_scale_factor=1.5)
    pg = ctx.new_page()
    reqs = []
    pg.on('request', lambda r: reqs.append({'url': r.url, 'type': r.resource_type}))
    pg.on('response', lambda r: reqs.append({'resp': r.status, 'url': r.url}))
    pg.goto(BASE + '/', wait_until='networkidle', timeout=40000)
    pg.wait_for_timeout(4000)
    info = pg.evaluate("""() => {
      const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
      const r = s => { const e = document.querySelector(s); if (!e) return null; const b = e.getBoundingClientRect(); return {x: Math.round(b.x), y: Math.round(b.y), w: Math.round(b.width), h: Math.round(b.height), bottom: Math.round(b.bottom)}; };
      const tiles = [...document.querySelectorAll('.module-tile')].map(t => { const b = t.getBoundingClientRect(); const img = t.querySelector('img'); return {text: (t.innerText||'').trim(), y: Math.round(b.y), bottom: Math.round(b.bottom), w: Math.round(b.width), h: Math.round(b.height), img: img ? {src: img.getAttribute('src'), nat: img.naturalWidth, complete: img.complete} : null, bg: getComputedStyle(t).backgroundImage.slice(0,80)}; });
      const labels = [...document.querySelectorAll('.module-tile')].map(t => { const lab = t.querySelector('.module-label, [class*=label]'); const b = (lab||t).getBoundingClientRect(); return {text: (t.innerText||'').trim(), y: Math.round(b.y), bottom: Math.round(b.bottom)}; });
      const bar = [...document.querySelectorAll('footer, .status-strip, [class*=status-bar], [class*=statusStrip], [id*=statusBar], #statusStrip')].filter(vis).map(e => ({id: e.id, cls: (e.className||'').toString().slice(0,60), r: (() => { const b = e.getBoundingClientRect(); return {y: Math.round(b.y), bottom: Math.round(b.bottom), h: Math.round(b.height)}; })()}));
      const pro = [...document.querySelectorAll('[class*=pro], [id*=pro], [class*=upgrade], [class*=banner]')].filter(vis).map(e => ({id: e.id, cls: (e.className||'').toString().slice(0,70), text: (e.innerText||'').replace(/\\s+/g,' ').trim().slice(0,160), y: Math.round(e.getBoundingClientRect().y), bottom: Math.round(e.getBoundingClientRect().bottom)}));
      const se = document.scrollingElement;
      return {
        dpr: devicePixelRatio, vw: innerWidth, vh: innerHeight, bodyClass: document.body.className,
        htmlClass: document.documentElement.className, bodyZoom: getComputedStyle(document.body).zoom, htmlZoom: getComputedStyle(document.documentElement).zoom,
        htmlFont: getComputedStyle(document.documentElement).fontSize, bodyFont: getComputedStyle(document.body).fontSize,
        deviceScaleLS: localStorage.getItem('opsroom-device-scale'),
        docH: document.documentElement.scrollHeight, bodyH: document.body.scrollHeight, docScrollTop: se.scrollTop, docScrollable: se.scrollHeight > innerHeight,
        tiles, labels, bar, pro,
        images: [...document.images].filter(vis).slice(0,30).map(i => ({src: i.getAttribute('src'), nat: i.naturalWidth, w: Math.round(i.getBoundingClientRect().width)})),
        scripts: [...document.scripts].map(s => s.getAttribute('src')).filter(Boolean).length,
        homeEdit: r('#homeEditBtn'), moduleGrid: r('#moduleGrid'), workspace: r('main.workspace'),
      };
    }""")
    OUT.mkdir(parents=True, exist_ok=True)
    pg.screenshot(path=str(OUT / '00_first_run_networkidle.png'))
    res = {'ts': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'info': info, 'reqs': reqs}
    (OUT / '00_diag_home.json').write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(info, indent=1, ensure_ascii=False)[:7000])
    print('--- reqs', len(reqs))
    for r in reqs:
        if 'resp' in r and r['resp'] >= 400: print('HTTP', r['resp'], r['url'][:160])
        if r.get('type') in ('image', 'font', 'stylesheet', 'script'): print('REQ', r.get('type'), r['url'][:150])
    browser.close()
