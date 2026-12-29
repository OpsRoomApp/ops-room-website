import json, time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:18698'
OUT = Path(r'E:/Ops Room Project/OPS_ROOM_v0_24_106_PUBLIC_BETA_BLACK_BOX_RC4_SOURCE_READY/OPS_ROOM_v0_24_106_SOURCE/opsroom-website/docs/evidence/overnight_2026-12-28/lanes/round6_ui/s150')
INIT = "window.__OPSROOM_APP_WINDOW__ = true; (function(){ function m(){ if(!document.documentElement) return false; document.documentElement.classList.add('opsroom-app-window'); return true;} if(m()) return; var mo=new MutationObserver(function(){ if(m()) mo.disconnect(); }); mo.observe(document,{childList:true}); })();"

SCAN = r"""() => {
  const vw = innerWidth, vh = innerHeight;
  const vis = e => { const s = getComputedStyle(e), r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && parseFloat(s.opacity || '1') > 0.05; };
  const sel = e => { const id = e.id ? '#' + e.id : ''; const c = (typeof e.className === 'string' && e.className.trim()) ? '.' + e.className.trim().split(/\s+/).slice(0,2).join('.') : ''; const t = (e.innerText || e.textContent || '').trim().replace(/\s+/g,' ').slice(0,45); return e.tagName.toLowerCase() + id + c + (t ? ' "' + t + '"' : ''); };
  const clipped = [], outside = [], overlaps = [];
  const all = [...document.querySelectorAll('body *')].filter(vis);
  const bars = [...document.querySelectorAll('#statusStrip, .status-strip, .masthead')].filter(vis).map(e => ({e, r: e.getBoundingClientRect(), n: sel(e)}));
  for (const e of all) {
    const s = getComputedStyle(e), txt = (e.innerText || '').trim();
    if (e.clientWidth > 0 || e.clientHeight > 0) {
      const clipX = s.overflowX === 'hidden' || s.overflowX === 'clip';
      const clipY = s.overflowY === 'hidden' || s.overflowY === 'clip';
      const nowrap = s.whiteSpace === 'nowrap' || s.whiteSpace === 'pre';
      if (txt && ((e.scrollWidth > e.clientWidth + 2 && (clipX || nowrap || s.textOverflow === 'ellipsis')) || (e.scrollHeight > e.clientHeight + 2 && clipY)))
        clipped.push({ sel: sel(e), sw: e.scrollWidth, cw: e.clientWidth, sh: e.scrollHeight, ch: e.clientHeight });
    }
    if (txt && ['BUTTON','A','H1','H2','H3','H4','LABEL','SPAN','B','STRONG','SMALL','TD','TH','P','LI','INPUT'].includes(e.tagName)) {
      const r = e.getBoundingClientRect();
      if (r.right > vw + 3 || (r.left < -3 && r.right > 5)) outside.push({ sel: sel(e), left: Math.round(r.left), right: Math.round(r.right), vw });
      if (e.tagName === 'BUTTON' || e.tagName === 'A') {
        for (const b of bars) {
          if (e.closest('#' + (b.e.id || '__none')) || b.e.contains(e)) continue;
          const ix = Math.min(r.right, b.r.right) - Math.max(r.left, b.r.left);
          const iy = Math.min(r.bottom, b.r.bottom) - Math.max(r.top, b.r.top);
          if (ix > 2 && iy > 2) overlaps.push({ sel: sel(e), bar: b.n, ix: Math.round(ix), iy: Math.round(iy), top: Math.round(b.r.top) });
        }
      }
    }
  }
  const bodyText = document.body.innerText || '';
  const attrs = [...document.querySelectorAll('input[placeholder], [aria-label], [title], img[alt]')].filter(vis).map(e => [e.getAttribute('placeholder'), e.getAttribute('aria-label'), e.getAttribute('title'), e.getAttribute('alt')].filter(Boolean).join(' ')).join(' ');
  const emDashes = (bodyText.match(/\u2014/g) || []).length + (attrs.match(/\u2014/g) || []).length;
  const enDashes = (bodyText.match(/\u2013/g) || []).length;
  const h1s = [...document.querySelectorAll('h1')].filter(vis).map(e => (e.innerText || '').trim());
  const headings = [...document.querySelectorAll('.page.active h1, .page.active .page-heading h1, .page.active h2, [role=dialog] h1, [role=dialog] h2, dialog h1, dialog h2, .modal h1, .modal h2')].filter(vis).map(e => (e.innerText || '').trim().replace(/\s+/g,' ').slice(0,70));
  const artifacts = [];
  for (const t of ['undefined','NaN','[object Object]','&amp;','&mdash;','&nbsp;','&#8212;','{{','}}']) if (bodyText.includes(t)) artifacts.push(t);
  const filler = [];
  for (const t of ['lorem ipsum','coming soon','placeholder text','dummy text','todo','tbd']) if (bodyText.toLowerCase().includes(t)) filler.push(t);
  return { clipped: clipped.slice(0,25), outside: outside.slice(0,15), overlaps: overlaps.slice(0,15), artifacts: [...new Set(artifacts)], filler: [...new Set(filler)], emDashes, enDashes, h1s, headings, docW: document.documentElement.scrollWidth, docH: document.documentElement.scrollHeight, vw, vh };
}"""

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
    res = {}
    res['pro_intro'] = pg.evaluate(SCAN)
    pg.evaluate("document.getElementById('proIntroDismiss').click()")
    pg.wait_for_timeout(1200)
    pg.screenshot(path=str(OUT / '04_host_wizard_step1.png'))
    # dump wizard structure
    wiz = []
    for step in range(1, 8):
        info = pg.evaluate("""() => {
          const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
          const root = document.querySelector('.host-setup, #hostSetup, [class*=onboard], [class*=wizard], [class*=setup-modal], [id*=hostSetup]');
          const all = root ? [...root.querySelectorAll('*')].filter(vis) : [];
          const btns = [...document.querySelectorAll('button')].filter(vis).filter(b => /Skip|Continue|Back|Finish|Next|Done|Close|×/.test(b.innerText || '') || /close/i.test(b.id || b.className || '')).map(b => ({text: (b.innerText||'').replace(/\\s+/g,' ').trim(), id: b.id, cls: (b.className||'').toString().slice(0,40)}));
          const texts = root ? [...root.querySelectorAll('h1,h2,h3,h4,strong,label,.kicker,[class*=step],[class*=title]')].filter(vis).map(e => (e.innerText||'').replace(/\\s+/g,' ').trim().slice(0,80)).filter(Boolean).slice(0,20) : [];
          const sel = root ? [...root.querySelectorAll('select')].filter(vis).map(s => ({id: s.id, val: s.value, opts: [...s.options].map(o => o.textContent.trim()).slice(0,10)})) : [];
          const checks = root ? [...root.querySelectorAll('input[type=checkbox],input[type=radio]')].filter(vis).map(i => ({id: i.id, checked: i.checked, label: (i.closest('label')?.innerText || '').replace(/\\s+/g,' ').trim().slice(0,60)})) : [];
          return { rootFound: !!root, rootCls: root ? (root.id + '.' + (root.className||'').toString().slice(0,50)) : '', texts, btns, sel, checks };
        }""")
        wiz.append(info)
        if step < 7:
            moved = pg.evaluate("""() => {
              const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
              const b = [...document.querySelectorAll('button')].filter(vis).find(x => /^Continue$|^Next$|^Finish$|^Done$/i.test((x.innerText||'').trim()));
              if (b) { b.click(); return 'clicked:' + b.innerText.trim(); } return 'none';
            }""")
            pg.wait_for_timeout(800)
            pg.screenshot(path=str(OUT / f'04_host_wizard_step{step+1}.png'))
            if moved == 'none':
                break
    res['wizard'] = wiz
    # close wizard via Skip All if present
    pg.evaluate("""() => { const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; }; const b = [...document.querySelectorAll('button')].filter(vis).find(x => /Skip All|Close|×/i.test((x.innerText||'').trim())); if (b) b.click(); }""")
    pg.wait_for_timeout(1200)
    pg.screenshot(path=str(OUT / '05_after_wizard_close.png'))
    res['after_wizard'] = pg.evaluate(SCAN)
    # open See Pro modal by JS click
    pg.evaluate("document.querySelector('#proBannerHome .pro-banner-link').click()")
    pg.wait_for_timeout(1200)
    pg.screenshot(path=str(OUT / '06_pro_modal.png'))
    res['pro_modal'] = pg.evaluate(SCAN)
    res['pro_modal_dom'] = pg.evaluate("""() => {
      const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
      const ds = [...document.querySelectorAll('dialog[open], .modal, [role=dialog], [class*=modal], [id*=Modal], [class*=paywall], [id*=Paywall]')].filter(vis).map(e => ({id: e.id, cls: (e.className||'').toString().slice(0,60), text: (e.innerText||'').replace(/\\s+/g,' ').trim().slice(0,500)}));
      return { dialogs: ds, bodyClass: document.body.className };
    }""")
    res['errors'] = errs[:20]; res['failed'] = fails[:20]
    (OUT / '04_flow_probe.json').write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding='utf-8')
    print('WIZ', json.dumps(wiz, ensure_ascii=False)[:3500])
    print('PRO', json.dumps(res['pro_modal_dom'], ensure_ascii=False)[:1500])
    print('SCAN after wizard', {k: v for k, v in res['after_wizard'].items() if k in ('clipped','outside','overlaps','emDashes','h1s','headings','artifacts')})
    print('SCAN pro modal', {k: v for k, v in res['pro_modal'].items() if k in ('clipped','outside','overlaps','emDashes','h1s','headings','artifacts')})
    print('ERRS', errs[:10], 'FAILS', fails[:10])
    browser.close()
