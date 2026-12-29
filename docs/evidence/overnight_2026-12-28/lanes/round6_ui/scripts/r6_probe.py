import json, re, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:18698'
OUT = Path(r'E:/Ops Room Project/OPS_ROOM_v0_24_106_PUBLIC_BETA_BLACK_BOX_RC4_SOURCE_READY/OPS_ROOM_v0_24_106_SOURCE/opsroom-website/docs/evidence/overnight_2026-12-28/lanes/round6_ui/s150')
OUT.mkdir(parents=True, exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, channel='chrome')
    ctx = browser.new_context(viewport={'width': 1267, 'height': 791}, device_scale_factor=1.5)
    pg = ctx.new_page()
    logs, errs, fails = [], [], []
    pg.on('console', lambda m: (logs.append(m.type + ': ' + m.text[:200]), errs.append(m.text[:200]) if m.type == 'error' else None))
    pg.on('pageerror', lambda ex: errs.append('PAGEERROR ' + str(ex)[:240]))
    pg.on('response', lambda r: fails.append('HTTP ' + str(r.status) + ' ' + r.url[:160]) if r.status >= 400 else None)
    pg.goto(BASE + '/', wait_until='domcontentloaded', timeout=30000)
    pg.wait_for_timeout(3500)
    pg.screenshot(path=str(OUT / '00_first_run.png'))
    info = pg.evaluate("""() => {
      const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
      const dialogs = [...document.querySelectorAll('dialog, .modal, [role=dialog], [class*=modal], [id*=Modal]')].filter(vis).map(e => ({id: e.id, cls: (e.className||'').toString().slice(0,60), text: (e.innerText||'').replace(/\\s+/g,' ').trim().slice(0,300)}));
      const btns = [...document.querySelectorAll('button,a.btn,[role=button]')].filter(vis).map(b => ((b.id||'') + ':' + (b.innerText||'').replace(/\\s+/g,' ').trim().slice(0,40))).slice(0,40);
      return { title: document.title, bodyClass: document.body.className, dpr: devicePixelRatio, vw: innerWidth, vh: innerHeight, dialogs, btns, localStorageKeys: Object.keys(localStorage), h1: [...document.querySelectorAll('h1')].filter(vis).map(e => e.innerText.trim()) };
    }""")
    res = {'ts': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'info': info, 'errors': errs[:20], 'failed': fails[:20], 'console': logs[:40]}
    (OUT / '00_first_run.json').write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(res, indent=1, ensure_ascii=False)[:4000])
    browser.close()
