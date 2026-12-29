import json, re, time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:18698'
OUT = Path(r'E:/Ops Room Project/OPS_ROOM_v0_24_106_PUBLIC_BETA_BLACK_BOX_RC4_SOURCE_READY/OPS_ROOM_v0_24_106_SOURCE/opsroom-website/docs/evidence/overnight_2026-12-28/lanes/round6_ui/s150')
INIT = "window.__OPSROOM_APP_WINDOW__ = true; (function(){ function m(){ if(!document.documentElement) return false; document.documentElement.classList.add('opsroom-app-window'); return true;} if(m()) return; var mo=new MutationObserver(function(){ if(m()) mo.disconnect(); }); mo.observe(document,{childList:true}); })();"

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, channel='chrome')
    ctx = browser.new_context(viewport={'width': 1267, 'height': 791}, device_scale_factor=1.5)
    ctx.add_init_script(INIT)
    pg = ctx.new_page()
    logs, errs, fails = [], [], []
    pg.on('console', lambda m: (logs.append(m.type + ': ' + m.text[:200]), errs.append(m.text[:200]) if m.type == 'error' else None))
    pg.on('pageerror', lambda ex: errs.append('PAGEERROR ' + str(ex)[:240]))
    pg.on('response', lambda r: fails.append('HTTP ' + str(r.status) + ' ' + r.url[:160]) if r.status >= 400 else None)
    pg.goto(BASE + '/', wait_until='networkidle', timeout=40000)
    pg.wait_for_timeout(3200)
    pg.screenshot(path=str(OUT / '01_first_run_pro_intro.png'))
    a = pg.evaluate("""() => {
      const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
      const r = s => { const e = document.querySelector(s); if (!e) return null; const b = e.getBoundingClientRect(); return {x: Math.round(b.x), y: Math.round(b.y), w: Math.round(b.width), h: Math.round(b.height), bottom: Math.round(b.bottom)}; };
      const ov = document.getElementById('proIntroOverlay');
      return { htmlClass: document.documentElement.className, ov: ov ? {rect: r('#proIntroOverlay'), text: (ov.innerText||'').replace(/\\s+/g,' ').trim(), h1: [...ov.querySelectorAll('h1,h2,h3,[class*=head],[id*=Title]')].filter(vis).map(e => e.tagName + ':' + (e.innerText||'').trim())} : null,
        home: { tiles: [...document.querySelectorAll('.module-tile')].map(t => { const b=t.getBoundingClientRect(); return {t:(t.innerText||'').trim(), y:Math.round(b.y), bottom:Math.round(b.bottom)}; }), strip: r('#statusStrip'), banner: r('#proBannerHome'), grid: r('#moduleGrid'), ws: r('main.workspace') } };
    }""")
    print('INTRO', json.dumps(a, ensure_ascii=False)[:1200])
    # dismiss intro
    pg.evaluate("document.getElementById('proIntroDismiss').click()")
    pg.wait_for_timeout(900)
    pg.screenshot(path=str(OUT / '02_home_after_intro.png'))
    b = pg.evaluate("""() => {
      const r = s => { const e = document.querySelector(s); if (!e) return null; const b = e.getBoundingClientRect(); return {x: Math.round(b.x), y: Math.round(b.y), w: Math.round(b.width), h: Math.round(b.height), bottom: Math.round(b.bottom)}; };
      return { strip: r('#statusStrip'), banner: r('#proBannerHome'), grid: r('#moduleGrid'), ws: r('main.workspace'), lastTile: (()=>{ const ts=[...document.querySelectorAll('.module-tile')]; const t=ts[ts.length-1]; const b=t.getBoundingClientRect(); return {y:Math.round(b.y), bottom:Math.round(b.bottom)}; })(), overlayVisible: (()=>{ const e=document.getElementById('proIntroOverlay'); if(!e) return null; const st=getComputedStyle(e); return st.display !== 'none' && !e.hidden; })() };
    }""")
    print('HOME', json.dumps(b, ensure_ascii=False))
    # click See Pro
    try:
        pg.locator('#proBannerHome .pro-banner-link').click(timeout=3000)
        pg.wait_for_timeout(1200)
        pg.screenshot(path=str(OUT / '03_see_pro_modal.png'))
        c = pg.evaluate("""() => {
          const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
          const ds = [...document.querySelectorAll('dialog[open], .modal, [role=dialog], [class*=modal], [class*=pro-], [id*=pro], [id*=Pro]')].filter(vis).map(e => ({tag: e.tagName, id: e.id, cls: (e.className||'').toString().slice(0,60), text: (e.innerText||'').replace(/\\s+/g,' ').trim().slice(0,400), h: [...e.querySelectorAll('h1,h2,h3,strong,b')].filter(vis).slice(0,5).map(x=>x.tagName+':'+(x.innerText||'').trim().slice(0,50))})).filter(x => x.text);
          const btns = [...document.querySelectorAll('button,a.btn')].filter(vis).map(b => (b.id||b.className||'') + ':' + (b.innerText||'').replace(/\\s+/g,' ').trim().slice(0,30)).slice(0,40);
          return { dialogs: ds.slice(0,25), btns };
        }""")
        print('SEEPRO', json.dumps(c, ensure_ascii=False)[:3000])
    except Exception as ex:
        print('SEEPRO ERR', str(ex)[:200])
    print('ERRS', errs[:10]); print('FAILS', fails[:10])
    browser.close()
