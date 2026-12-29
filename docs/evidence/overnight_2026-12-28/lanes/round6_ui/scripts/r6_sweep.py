"""Round 6 UI sweep on the installed 0.96.0 server UI with the app-window init script.
Usage: python r6_sweep.py 150|100
150: viewport 1267x791, dpr 1.5 (real opsqa Windows 150% CSS viewport; matches the app window at 150%).
100: viewport 1600x1000, dpr 1.
"""
import json, re, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

TAG = sys.argv[1] if len(sys.argv) > 1 else '150'
if TAG == '150':
    VP, DPR, OUT = {'width': 1267, 'height': 791}, 1.5, Path('s150')
else:
    VP, DPR, OUT = {'width': 1600, 'height': 1000}, 1, Path('s100')
BASE = 'http://127.0.0.1:18698'
OUT = Path(r'E:/Ops Room Project/OPS_ROOM_v0_24_106_PUBLIC_BETA_BLACK_BOX_RC4_SOURCE_READY/OPS_ROOM_v0_24_106_SOURCE/opsroom-website/docs/evidence/overnight_2026-12-28/lanes/round6_ui') / OUT.name
OUT.mkdir(parents=True, exist_ok=True)
INIT = "window.__OPSROOM_APP_WINDOW__ = true; (function(){ function m(){ if(!document.documentElement) return false; document.documentElement.classList.add('opsroom-app-window'); return true;} if(m()) return; var mo=new MutationObserver(function(){ if(m()) mo.disconnect(); }); mo.observe(document,{childList:true}); })();"
MODULES = ['Status','VATSIM FIDS','Dispatch','Briefing','Scratchpad','Flight Watch','Performance','Runway Awareness','Network / Comms','Live Map','Datalink','Ground Control','Announcer','Procedures','Logbook','Black Box','Career','OBS Tools','Settings']
STANDALONE = ['/first-officer','/cabin','/streamer','/cloud-logbook','/dispatch-docs','/notifications','/vatsim-fids','/traffic-board','/packs','/roadmap','/voice-training','/intercom/callers','/streamer/cabin','/cabin-overlay','/obs','/legal/EULA.html','/legal/Privacy.html','/cargo']
TABS = ['Simulator','Aircraft adapters','Accounts','Audio and voice','Display','Maps and charts','Devices','Notifications','Maintenance','Floating bubble','Legal']

SCAN = r"""() => {
  const vw = innerWidth, vh = innerHeight;
  const vis = e => { const s = getComputedStyle(e), r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && parseFloat(s.opacity || '1') > 0.05; };
  const sel = e => { const id = e.id ? '#' + e.id : ''; const c = (typeof e.className === 'string' && e.className.trim()) ? '.' + e.className.trim().split(/\s+/).slice(0,2).join('.') : ''; const t = (e.innerText || e.textContent || '').trim().replace(/\s+/g,' ').slice(0,42); return e.tagName.toLowerCase() + id + c + (t ? ' "' + t + '"' : ''); };
  const clipped = [], outside = [], overlaps = [];
  const all = [...document.querySelectorAll('body *')].filter(vis);
  const bars = [...document.querySelectorAll('#statusStrip, .masthead')].filter(vis).map(e => ({e, r: e.getBoundingClientRect(), n: sel(e)}));
  for (const e of all) {
    const s = getComputedStyle(e), txt = (e.innerText || '').trim();
    if ((e.clientWidth > 0 || e.clientHeight > 0) && txt && !['SCRIPT','STYLE','OPTION'].includes(e.tagName)) {
      const clipX = s.overflowX === 'hidden' || s.overflowX === 'clip';
      const clipY = s.overflowY === 'hidden' || s.overflowY === 'clip';
      const nowrap = s.whiteSpace === 'nowrap' || s.whiteSpace === 'pre';
      if ((e.scrollWidth > e.clientWidth + 2 && (clipX || nowrap || s.textOverflow === 'ellipsis')) || (e.scrollHeight > e.clientHeight + 2 && clipY))
        clipped.push({ sel: sel(e), sw: e.scrollWidth, cw: e.clientWidth, sh: e.scrollHeight, ch: e.clientHeight });
    }
    if (txt && ['BUTTON','A','H1','H2','H3','H4','LABEL','SPAN','B','STRONG','SMALL','TD','TH','P','LI','INPUT'].includes(e.tagName)) {
      const r = e.getBoundingClientRect();
      if (r.right > vw + 3 || (r.left < -3 && r.right > 5)) outside.push({ sel: sel(e), left: Math.round(r.left), right: Math.round(r.right), vw });
      if (e.tagName === 'BUTTON' || e.tagName === 'A' || e.tagName === 'H1' || e.tagName === 'H2') {
        for (const b of bars) {
          if (b.e.contains(e)) continue;
          const ix = Math.min(r.right, b.r.right) - Math.max(r.left, b.r.left);
          const iy = Math.min(r.bottom, b.r.bottom) - Math.max(r.top, b.r.top);
          if (ix > 2 && iy > 2) overlaps.push({ sel: sel(e), bar: b.n.split(' ')[0], ix: Math.round(ix), iy: Math.round(iy), barTop: Math.round(b.r.top), y: Math.round(r.y), bottom: Math.round(r.bottom) });
        }
      }
    }
  }
  const bodyText = document.body.innerText || '';
  const attrs = [...document.querySelectorAll('input[placeholder], [aria-label], [title], img[alt]')].filter(vis).map(e => [e.getAttribute('placeholder'), e.getAttribute('aria-label'), e.getAttribute('title'), e.getAttribute('alt')].filter(Boolean).join(' ')).join(' ');
  const emDashes = (bodyText.match(/\u2014/g) || []).length + (attrs.match(/\u2014/g) || []).length;
  const enDashes = (bodyText.match(/\u2013/g) || []).length + (attrs.match(/\u2013/g) || []).length;
  const h1s = [...document.querySelectorAll('h1')].filter(vis).map(e => (e.innerText || '').trim());
  const headings = [...document.querySelectorAll('.page.active .page-heading, .page.active h1, .page.active h2, [role=dialog] h1, [role=dialog] h2, dialog h1, dialog h2, .modal h1, .modal h2')].filter(vis).map(e => (e.innerText || '').trim().replace(/\s+/g,' ').slice(0,70)).filter(Boolean);
  const artifacts = [];
  for (const t of ['undefined','NaN','[object Object]','&amp;','&mdash;','&nbsp;','&#8212;','{{','}}']) if (bodyText.includes(t)) artifacts.push(t);
  const filler = [];
  for (const t of ['lorem ipsum','coming soon','placeholder text','dummy text']) if (bodyText.toLowerCase().includes(t)) filler.push(t);
  return { clipped: clipped.slice(0,25), outside: outside.slice(0,15), overlaps: overlaps.slice(0,15), artifacts: [...new Set(artifacts)], filler: [...new Set(filler)], emDashes, enDashes, h1s, headings, docW: document.documentElement.scrollWidth, docH: document.documentElement.scrollHeight, vw, vh, dpr: devicePixelRatio };
}"""

def scan(pg):
    try:
        return pg.evaluate(SCAN)
    except Exception as ex:
        return {'scan_error': str(ex)[:200]}

def close_dialog(pg):
    for sel in ['#proIntroClose', '#proIntroDismiss', '#bugReportModal [data-close]', '#bugReportModal .close', '#bugReportModal button']:
        try:
            loc = pg.locator(sel).first
            if loc.count() and loc.is_visible():
                loc.click(timeout=1500); return sel
        except Exception:
            pass
    try:
        pg.keyboard.press('Escape')
    except Exception:
        pass
    return 'esc'

res = {'tag': TAG, 'viewport': VP, 'dpr': DPR, 'base': BASE, 'started': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'modules': {}, 'settings_tabs': {}, 'standalone': {}, 'dialogs': {}}
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, channel='chrome')
    ctx = browser.new_context(viewport=VP, device_scale_factor=DPR)
    ctx.add_init_script(INIT)
    pg = ctx.new_page()
    logs, errs, fails = [], [], []
    cur = {'page': 'boot'}
    pg.on('console', lambda m: (logs.append({'page': cur['page'], 'type': m.type, 'text': m.text[:240]}), errs.append({'page': cur['page'], 'text': m.text[:240]}) if m.type == 'error' else None))
    pg.on('pageerror', lambda ex: errs.append({'page': cur['page'], 'text': 'PAGEERROR ' + str(ex)[:240]}))
    pg.on('response', lambda r: fails.append({'page': cur['page'], 'status': r.status, 'url': r.url[:170]}) if r.status >= 400 and 'favicon' not in r.url else None)
    pg.goto(BASE + '/', wait_until='networkidle', timeout=45000)
    pg.wait_for_timeout(3600)
    res['env'] = pg.evaluate("() => ({dpr: devicePixelRatio, vw: innerWidth, vh: innerHeight, ua: navigator.userAgent, htmlClass: document.documentElement.className})")

    # 1. First-run Pro intro
    pro_visible = pg.evaluate("() => { const e = document.getElementById('proIntroOverlay'); if (!e) return false; const s = getComputedStyle(e); return s.display !== 'none' && !e.hidden; }")
    res['first_run'] = {'pro_intro_visible': pro_visible, 'scan': scan(pg), 'text': pg.evaluate("() => (document.getElementById('proIntroOverlay')?.innerText || '').replace(/\\s+/g,' ').trim()")}
    pg.screenshot(path=str(OUT / 'first_01_pro_intro.png'))
    if pro_visible:
        pg.evaluate("document.getElementById('proIntroDismiss').click()")
        pg.wait_for_timeout(1200)

    # 2. Host Setup wizard steps
    wiz = []
    onb_visible = pg.evaluate("() => { const e = document.getElementById('onboardingOverlay'); if (!e) return false; const s = getComputedStyle(e); return s.display !== 'none' && !e.hidden; }")
    if onb_visible:
        for step in range(1, 9):
            info = pg.evaluate("""() => {
              const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
              const root = document.getElementById('onboardingOverlay');
              const texts = root ? [...root.querySelectorAll('h1,h2,h3,h4,strong,label,.onboarding-kicker,[class*=step-title]')].filter(vis).map(e => (e.innerText||'').replace(/\\s+/g,' ').trim().slice(0,90)).filter(Boolean).slice(0,14) : [];
              const btns = root ? [...root.querySelectorAll('button')].filter(vis).map(b => (b.id || '') + ':' + (b.innerText||'').replace(/\\s+/g,' ').trim().slice(0,24)).filter(x => !x.endsWith(':×')) : [];
              const bodyText = root ? (root.innerText || '').replace(/\\s+/g,' ').trim().slice(0,700) : '';
              return {texts, btns, bodyText, em: (bodyText.match(/\u2014/g)||[]).length};
            }""")
            info['scan'] = scan(pg)
            wiz.append(info)
            pg.screenshot(path=str(OUT / f'first_02_wizard_{step}.png'))
            moved = pg.evaluate("""() => {
              const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
              const b = [...document.querySelectorAll('#onboardingOverlay button')].filter(vis).find(x => /^(Continue|Next|Finish|Done)$/i.test((x.innerText||'').trim()));
              if (b) { const t = b.innerText.trim(); b.click(); return 'clicked:' + t; } return 'none';
            }""")
            pg.wait_for_timeout(900)
            if moved == 'none':
                break
            still = pg.evaluate("() => { const e = document.getElementById('onboardingOverlay'); if (!e) return false; const s = getComputedStyle(e); return s.display !== 'none' && !e.hidden; }")
            if not still:
                break
        pg.wait_for_timeout(500)
    res['first_run']['wizard'] = wiz

    # 3. Home after onboarding
    cur['page'] = 'home'
    try:
        pg.evaluate("window.showPage && window.showPage('home')")
    except Exception:
        pass
    pg.wait_for_timeout(1200)
    pg.screenshot(path=str(OUT / 'home_01.png'))
    res['home'] = {'scan': scan(pg), 'banner': pg.evaluate("""() => {
      const b = document.querySelector('#proBannerHome .pro-banner-link'); const x = document.querySelector('#proBannerHome .pro-banner-x'); const st = document.getElementById('statusStrip');
      const f = e => { if (!e) return null; const r = e.getBoundingClientRect(); const cx = Math.round(r.x + r.width/2), cy = Math.round(r.y + r.height/2); const hit = document.elementFromPoint(cx, cy); return {x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height), bottom: Math.round(r.bottom), center: [cx, cy], hit: hit ? (hit.id || hit.className || hit.tagName).toString().slice(0,40) : null}; };
      const sr = st ? st.getBoundingClientRect() : null;
      return {banner: f(document.getElementById('proBannerHome')), seePro: f(b), closeX: f(x), stripTop: sr ? Math.round(sr.top) : null, bannerHidden: document.getElementById('proBannerHome')?.hidden};
    }""")}

    # 4. See Pro target (Settings licence panel) via JS click on home
    try:
        pg.evaluate("document.querySelector('#proBannerHome .pro-banner-link').click()")
        pg.wait_for_timeout(1400)
        pg.screenshot(path=str(OUT / 'dialog_see_pro_licence_panel.png'))
        res['dialogs']['see_pro_target'] = {'url': pg.url, 'hash': pg.evaluate("() => location.hash"), 'visiblePage': pg.evaluate("() => (document.querySelector('.page.active')?.id || '')"), 'scan': scan(pg), 'licencePanel': pg.evaluate("() => { const e = document.getElementById('licencePanel'); if (!e) return null; const r = e.getBoundingClientRect(); return {y: Math.round(r.y), text: (e.innerText||'').replace(/\\s+/g,' ').trim().slice(0,300)}; }")}
    except Exception as ex:
        res['dialogs']['see_pro_target'] = {'error': str(ex)[:200]}

    # 5. Settings tabs
    try:
        cur['page'] = 'settings'
        pg.evaluate("window.showPage && window.showPage('system')")
        pg.wait_for_timeout(1200)
        for t in TABS:
            try:
                btn = pg.locator('#unifiedSettings .settings-navigation nav button').filter(has_text=re.compile('^' + re.escape(t) + '$')).first
                if not btn.count():
                    res['settings_tabs'][t] = {'error': 'tab missing'}; continue
                btn.click(timeout=2500); pg.wait_for_timeout(450)
                sc = scan(pg)
                vis = pg.evaluate("() => { const e = document.getElementById('cacheClearPanel'); if (!e) return null; const b = e.getBoundingClientRect(), s = getComputedStyle(e); return {visible: b.width > 0 && b.height > 0 && s.display !== 'none' && !e.hidden, hidden: e.hidden}; }")
                slug = re.sub(r'[^a-z0-9]+', '_', t.lower()).strip('_')
                pg.screenshot(path=str(OUT / f'settings_{slug}.png'))
                # scroll content to bottom and re-check strip overlap for the tab
                pg.evaluate("() => { const c = document.querySelector('#unifiedSettings .settings-content, #unifiedSettings .settings-panel, .settings-content, main.workspace'); if (c) c.scrollTop = c.scrollHeight; }")
                pg.wait_for_timeout(300)
                sc2 = scan(pg)
                res['settings_tabs'][t] = {'cacheClearPanel': vis, 'scan': sc, 'scan_scrolled_bottom': {'overlaps': sc2.get('overlaps'), 'clipped': sc2.get('clipped')}}
                print(f'{TAG} TAB {t} cache={(vis or {}).get("visible")} clipped={len(sc["clipped"])} overlaps={len(sc["overlaps"])} em={sc["emDashes"]} h1={sc["h1s"]}', flush=True)
            except Exception as ex:
                res['settings_tabs'][t] = {'error': str(ex)[:250]}
                print(f'{TAG} TAB {t} ERROR {str(ex)[:120]}', flush=True)
        cur['page'] = 'settings'
        pg.screenshot(path=str(OUT / 'settings_maintenance_scrolled.png'))
    except Exception as ex:
        res['settings_tabs']['_error'] = str(ex)[:250]

    # 6. Modules
    for m in MODULES:
        cur['page'] = m
        slug = re.sub(r'[^a-z0-9]+', '_', m.lower()).strip('_')
        try:
            pg.evaluate("window.showPage && window.showPage('home')")
            pg.wait_for_timeout(600)
            tile = pg.locator('.module-tile').filter(has_text=re.compile('^' + re.escape(m) + '$')).first
            if not tile.is_visible():
                pg.click('#moduleButton'); pg.wait_for_timeout(350)
            tile.click(timeout=4000); pg.wait_for_timeout(1100)
            sc = scan(pg)
            pg.screenshot(path=str(OUT / ('mod_' + slug + '.png')))
            res['modules'][m] = {'scan': sc}
            print(f'{TAG} MOD {m} clipped={len(sc["clipped"])} overlaps={len(sc["overlaps"])} em={sc["emDashes"]} h1={sc["h1s"]} heads={sc["headings"][:2]}', flush=True)
            if m == 'Logbook':
                try:
                    if pg.locator('#logbookScoringRules').is_visible():
                        pg.locator('#logbookScoringRules').click(timeout=2500); pg.wait_for_timeout(700)
                        pg.screenshot(path=str(OUT / 'dialog_logbook_scoring_rules.png'))
                        res['dialogs']['logbook_scoring_rules'] = {'scan': scan(pg), 'text': pg.evaluate("() => { const e = document.getElementById('logbookScoringRulesDialog'); return e ? (e.innerText||'').replace(/\\s+/g,' ').trim().slice(0,400) : null; }")}
                        close_dialog(pg); pg.wait_for_timeout(400)
                except Exception as ex:
                    res['dialogs']['logbook_scoring_rules'] = {'error': str(ex)[:200]}
        except Exception as ex:
            res['modules'][m] = {'error': str(ex)[:250]}
            print(f'{TAG} MOD {m} ERROR {str(ex)[:120]}', flush=True)

    # 7. Bug report dialog (global FAB on home)
    cur['page'] = 'bug_report'
    try:
        pg.evaluate("window.showPage && window.showPage('home')")
        pg.wait_for_timeout(700)
        if pg.locator('#bugReportButton').is_visible():
            pg.locator('#bugReportButton').click(timeout=2500); pg.wait_for_timeout(800)
            pg.screenshot(path=str(OUT / 'dialog_bug_report.png'))
            res['dialogs']['bug_report'] = {'scan': scan(pg), 'text': pg.evaluate("() => { const e = document.getElementById('bugReportModal'); return e ? (e.innerText||'').replace(/\\s+/g,' ').trim().slice(0,400) : null; }"), 'buttons': pg.evaluate("() => { const e = document.getElementById('bugReportModal'); return e ? [...e.querySelectorAll('button')].filter(b => b.getBoundingClientRect().width > 0).map(b => (b.id||'') + ':' + (b.innerText||'').trim().slice(0,20)) : []; }")}
            close_dialog(pg); pg.wait_for_timeout(400)
    except Exception as ex:
        res['dialogs']['bug_report'] = {'error': str(ex)[:200]}

    # 8. Standalone pages
    for path in STANDALONE:
        cur['page'] = path
        slug = 'page_' + re.sub(r'[^a-z0-9]+', '_', path.lower()).strip('_').replace('_html', '')
        try:
            resp = pg.goto(BASE + path, wait_until='domcontentloaded', timeout=25000); pg.wait_for_timeout(1200)
            sc = scan(pg)
            pg.screenshot(path=str(OUT / (slug + '.png')))
            res['standalone'][path] = {'status': resp.status if resp else 0, 'scan': sc}
            print(f'{TAG} PAGE {path} status={resp.status if resp else 0} clipped={len(sc["clipped"])} overlaps={len(sc["overlaps"])} em={sc["emDashes"]} h1={sc["h1s"][:1]}', flush=True)
        except Exception as ex:
            res['standalone'][path] = {'error': str(ex)[:250]}
            print(f'{TAG} PAGE {path} ERROR {str(ex)[:120]}', flush=True)

    res['errors'] = errs[:40]
    res['failed'] = fails[:40]
    res['console_verbose_count'] = len([l for l in logs if l['type'] != 'error'])
    res['finished'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    (OUT / f'sweep_{TAG}.json').write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding='utf-8')
    print('DONE', TAG, 'errors', len(errs), 'failed', len(fails), flush=True)
    browser.close()
