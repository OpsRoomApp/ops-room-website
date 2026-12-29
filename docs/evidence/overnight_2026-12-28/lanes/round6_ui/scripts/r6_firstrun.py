"""Fresh first-run flow capture at 1267x791 / dpr 1.5 (app-window class). Server data dir must be fresh."""
import json, re, time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:18698'
OUT = Path(r'E:/Ops Room Project/OPS_ROOM_v0_24_106_PUBLIC_BETA_BLACK_BOX_RC4_SOURCE_READY/OPS_ROOM_v0_24_106_SOURCE/opsroom-website/docs/evidence/overnight_2026-12-28/lanes/round6_ui/s150')
INIT = "window.__OPSROOM_APP_WINDOW__ = true; (function(){ function m(){ if(!document.documentElement) return false; document.documentElement.classList.add('opsroom-app-window'); return true;} if(m()) return; var mo=new MutationObserver(function(){ if(m()) mo.disconnect(); }); mo.observe(document,{childList:true}); })();"
SCAN = open(Path(__file__).with_name('r6_sweep.py'), encoding='utf-8').read().split('SCAN = r"""')[1].split('"""')[0]

def scan(pg):
    try: return pg.evaluate(SCAN)
    except Exception as ex: return {'scan_error': str(ex)[:200]}

res = {'ts': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'wizard': []}
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, channel='chrome')
    ctx = browser.new_context(viewport={'width': 1267, 'height': 791}, device_scale_factor=1.5)
    ctx.add_init_script(INIT)
    pg = ctx.new_page()
    logs, errs, fails = [], [], []
    cur = {'page': 'first-run'}
    pg.on('console', lambda m: errs.append(m.text[:200]) if m.type == 'error' else None)
    pg.on('pageerror', lambda ex: errs.append('PAGEERROR ' + str(ex)[:240]))
    pg.goto(BASE + '/', wait_until='networkidle', timeout=45000)
    pg.wait_for_timeout(3600)
    pro_visible = pg.evaluate("() => { const e = document.getElementById('proIntroOverlay'); if (!e) return false; const s = getComputedStyle(e); return s.display !== 'none' && !e.hidden; }")
    pg.screenshot(path=str(OUT / 'first_01_pro_intro.png'))
    res['pro_intro'] = {'visible': pro_visible, 'text': pg.evaluate("() => (document.getElementById('proIntroOverlay')?.innerText || '').replace(/\\s+/g,' ').trim()"), 'scan': scan(pg),
                        'close_buttons': pg.evaluate("() => { const e = document.getElementById('proIntroOverlay'); return e ? [...e.querySelectorAll('button')].map(b => ({id: b.id, text: (b.innerText||'').trim()})) : []; }")}
    # dismiss with the visible CONTINUE button
    pg.locator('#proIntroDismiss').click(timeout=4000)
    pg.wait_for_timeout(1400)
    # wizard
    for step in range(1, 9):
        info = pg.evaluate("""() => {
          const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
          const root = document.getElementById('onboardingOverlay');
          if (!root || getComputedStyle(root).display === 'none' || root.hidden) return null;
          const texts = [...root.querySelectorAll('h1,h2,h3,h4,strong,label,.onboarding-kicker,[class*=step-title]')].filter(vis).map(e => (e.innerText||'').replace(/\\s+/g,' ').trim().slice(0,90)).filter(Boolean).slice(0,14);
          const btns = [...root.querySelectorAll('button')].filter(vis).map(b => (b.id || '') + ':' + (b.innerText||'').replace(/\\s+/g,' ').trim().slice(0,24)).filter(x => !x.endsWith(':×'));
          const bodyText = (root.innerText || '').replace(/\\s+/g,' ').trim().slice(0,800);
          const dots = [...root.querySelectorAll('.onboarding-steps i, .onboarding-step-dot, [class*=dot], [class*=step]')].filter(vis).length;
          return {texts, btns, bodyText, dots, h1: [...root.querySelectorAll('h1')].filter(vis).map(e => e.innerText.trim())};
        }""")
        if info is None:
            break
        info['scan'] = scan(pg)
        pg.screenshot(path=str(OUT / f'first_02_wizard_{step}.png'))
        res['wizard'].append(info)
        moved = pg.evaluate("""() => {
          const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
          const b = [...document.querySelectorAll('#onboardingOverlay button')].filter(vis).find(x => /^(Continue|Next|Finish|Done)$/i.test((x.innerText||'').trim()));
          if (b) { const t = b.innerText.trim(); b.click(); return 'clicked:' + t; } return 'none';
        }""")
        pg.wait_for_timeout(1000)
        if moved == 'none':
            break
    pg.wait_for_timeout(800)
    pg.screenshot(path=str(OUT / 'first_03_home.png'))
    res['home'] = {'scan': scan(pg),
                   'banner': pg.evaluate("""() => {
      const f = e => { if (!e) return null; const r = e.getBoundingClientRect(); const cx = Math.round(r.x + r.width/2), cy = Math.round(r.y + r.height/2); const hit = document.elementFromPoint(cx, cy); return {x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height), bottom: Math.round(r.bottom), hit: hit ? (hit.id || hit.className || hit.tagName).toString().slice(0,40) : null}; };
      const st = document.getElementById('statusStrip'); const sr = st ? st.getBoundingClientRect() : null;
      return {banner: f(document.getElementById('proBannerHome')), seePro: f(document.querySelector('#proBannerHome .pro-banner-link')), closeX: f(document.querySelector('#proBannerHome .pro-banner-x')), stripTop: sr ? Math.round(sr.top) : null};
    }""")}
    # click See Pro via real click (now no overlay)
    try:
        pg.locator('#proBannerHome .pro-banner-link').click(timeout=4000)
        pg.wait_for_timeout(1400)
        pg.screenshot(path=str(OUT / 'first_04_see_pro_landing.png'))
        res['see_pro_click'] = {'ok': True, 'hash': pg.evaluate("() => location.hash"), 'panel': pg.evaluate("() => { const e = document.getElementById('licencePanel'); if (!e) return null; const r = e.getBoundingClientRect(); return {y: Math.round(r.y), w: Math.round(r.width), text: (e.innerText||'').replace(/\\s+/g,' ').trim().slice(0,260)}; }"), 'scan': scan(pg)}
    except Exception as ex:
        res['see_pro_click'] = {'ok': False, 'error': str(ex)[:260]}
    # bug report dialog from Status page
    try:
        pg.evaluate("window.showPage && window.showPage('home')"); pg.wait_for_timeout(600)
        pg.locator('.module-tile').filter(has_text=re.compile('^Status$')).first.click(timeout=4000); pg.wait_for_timeout(900)
        pg.locator('#bugReportButton').click(timeout=3000); pg.wait_for_timeout(800)
        pg.screenshot(path=str(OUT / 'dialog_bug_report.png'))
        res['bug_report'] = {'scan': scan(pg), 'text': pg.evaluate("() => (document.getElementById('bugReportModal')?.innerText || '').replace(/\\s+/g,' ').trim().slice(0,450)"),
                             'buttons': pg.evaluate("() => { const e = document.getElementById('bugReportModal'); return e ? [...e.querySelectorAll('button')].filter(b => b.getBoundingClientRect().width > 0).map(b => (b.id||'') + ':' + (b.innerText||'').trim().slice(0,18)) : []; }")}
        pg.keyboard.press('Escape'); pg.wait_for_timeout(300)
        # close if still open via visible close button
        still = pg.evaluate("() => { const e = document.getElementById('bugReportModal'); return !!(e && !e.hidden && e.getBoundingClientRect().width > 0); }")
        res['bug_report']['still_open_after_esc'] = still
        if still:
            pg.evaluate("() => { const e = document.getElementById('bugReportModal'); const b = [...e.querySelectorAll('button')].find(x => /close|×|cancel/i.test((x.innerText||'') + (x.id||''))); if (b) b.click(); }")
            pg.wait_for_timeout(400)
    except Exception as ex:
        res['bug_report'] = {'error': str(ex)[:220]}
    res['errors'] = errs[:20]; res['failed'] = fails[:20]
    (OUT / 'first_run.json').write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding='utf-8')
    print('PRO', res['pro_intro']['visible'], res['pro_intro']['text'][:120], 'scan', {k: res['pro_intro']['scan'].get(k) for k in ('clipped','overlaps','emDashes','headings')})
    print('WIZ steps', len(res['wizard']))
    for i, w in enumerate(res['wizard']):
        print(' step', i + 1, 'h1', w.get('h1'), 'em', w.get('em', (w['bodyText'].count('\u2014'))), 'clip', len(w['scan'].get('clipped', [])), 'ov', len(w['scan'].get('overlaps', [])), 'texts', w['texts'][:5], 'btns', w['btns'][-3:])
    print('HOME', {k: res['home']['scan'].get(k) for k in ('clipped','overlaps','emDashes','headings','h1s')}, res['home']['banner'])
    print('SEEPRO', json.dumps(res.get('see_pro_click', {}), ensure_ascii=False)[:400])
    print('BUG', json.dumps(res.get('bug_report', {}), ensure_ascii=False)[:600])
    print('ERRS', errs[:10])
    browser.close()
