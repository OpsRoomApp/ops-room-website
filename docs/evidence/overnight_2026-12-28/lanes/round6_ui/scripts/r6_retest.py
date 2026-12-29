"""Follow-up checks: settled FIDS pages, scroll reachability of flagged overlaps."""
import json, re, time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:18698'
ROOT = Path(r'E:/Ops Room Project/OPS_ROOM_v0_24_106_PUBLIC_BETA_BLACK_BOX_RC4_SOURCE_READY/OPS_ROOM_v0_24_106_SOURCE/opsroom-website/docs/evidence/overnight_2026-12-28/lanes/round6_ui')
INIT = "window.__OPSROOM_APP_WINDOW__ = true; (function(){ function m(){ if(!document.documentElement) return false; document.documentElement.classList.add('opsroom-app-window'); return true;} if(m()) return; var mo=new MutationObserver(function(){ if(m()) mo.disconnect(); }); mo.observe(document,{childList:true}); })();"
SCAN = open(Path(__file__).with_name('r6_sweep.py'), encoding='utf-8').read().split('SCAN = r"""')[1].split('"""')[0]

def scan(pg):
    try: return pg.evaluate(SCAN)
    except Exception as ex: return {'scan_error': str(ex)[:200]}

res = {'ts': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'fids': {}, 'reach': {}}
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, channel='chrome')
    for tag, vp, dpr, sub in (('150', {'width': 1267, 'height': 791}, 1.5, 's150'), ('100', {'width': 1600, 'height': 1000}, 1, 's100')):
        ctx = browser.new_context(viewport=vp, device_scale_factor=dpr)
        ctx.add_init_script(INIT)
        pg = ctx.new_page()
        pg.goto(BASE + '/', wait_until='networkidle', timeout=45000)
        pg.wait_for_timeout(1500)
        for path in ('/vatsim-fids', '/traffic-board'):
            pg.goto(BASE + path, wait_until='domcontentloaded', timeout=30000)
            pg.wait_for_timeout(7000)
            sc = scan(pg)
            slug = path.strip('/').replace('/', '_')
            pg.screenshot(path=str(ROOT / sub / f'page_{slug}_settled.png'))
            # measure horizontal overflow of the board rows and text boxes
            rows = pg.evaluate("""() => {
              const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
              const out = [];
              const cands = [...document.querySelectorAll('.board-row, .fids-row, .movement-row, tr, [class*=flap-row], [class*=board] > div')].filter(vis).slice(0, 40);
              for (const r of cands) {
                const rb = r.getBoundingClientRect();
                const kids = [...r.children].filter(vis).map(k => { const b = k.getBoundingClientRect(); return {cls: (k.className||'').toString().slice(0,30), l: Math.round(b.left), r: Math.round(b.right), w: Math.round(b.width)}; });
                let ov = [];
                for (let i = 0; i < kids.length; i++) for (let j = i + 1; j < kids.length; j++) {
                  const a = kids[i], b = kids[j];
                  const ix = Math.min(a.r, b.r) - Math.max(a.l, b.l);
                  if (ix > 2) ov.push([i, j, ix]);
                }
                if (kids.length > 1) out.push({cls: (r.className||'').toString().slice(0,40), w: Math.round(rb.width), kids: kids.length, overlaps: ov.slice(0, 6)});
              }
              return out.slice(0, 12);
            }""")
            res['fids'][f'{tag}:{path}'] = {'docW': sc.get('docW'), 'vw': sc.get('vw'), 'docH': sc.get('docH'), 'vh': sc.get('vh'), 'clipped': sc.get('clipped'), 'outside': sc.get('outside'), 'emDashes': sc.get('emDashes'), 'rows': rows}
            print(tag, path, 'settled clipped', len(sc.get('clipped', [])), 'outside', len(sc.get('outside', [])), 'docW', sc.get('docW'), 'vw', sc.get('vw'), flush=True)
        # reachability for flagged module/settings overlaps at 150
        if tag == '150':
            checks = [('Live Map', 'module'), ('Ground Control', 'module'), ('Announcer', 'module'), ('Logbook', 'module'), ('Career', 'module'), ('Settings:Simulator', 'tab'), ('Settings:Audio and voice', 'tab'), ('Settings:Notifications', 'tab'), ('Settings:Display', 'tab')]
            for name, kind in checks:
                pg.goto(BASE + '/', wait_until='domcontentloaded', timeout=30000); pg.wait_for_timeout(1800)
                try:
                    if kind == 'module':
                        tile = pg.locator('.module-tile').filter(has_text=re.compile('^' + re.escape(name) + '$')).first
                        if not tile.is_visible():
                            pg.click('#moduleButton'); pg.wait_for_timeout(350)
                        tile.click(timeout=4000); pg.wait_for_timeout(1100)
                    else:
                        tab = name.split(':', 1)[1]
                        pg.evaluate("window.showPage && window.showPage('system')"); pg.wait_for_timeout(1000)
                        pg.locator('#unifiedSettings .settings-navigation nav button').filter(has_text=re.compile('^' + re.escape(tab) + '$')).first.click(timeout=2500); pg.wait_for_timeout(500)
                    sc = scan(pg)
                    items = []
                    for o in sc.get('overlaps', []):
                        sel = o['sel']
                        # find element by id/class/text heuristic
                        r = pg.evaluate("""(selo) => {
                          const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
                          const all = [...document.querySelectorAll('button,a,h1,h2')].filter(vis);
                          const tag = selo.split(' ')[0];
                          const idm = tag.match(/^([a-z0-9]+)#([^ .]+)/); const clsm = tag.match(/\.([^ "]+)/); const txt = (selo.match(/"([^"]*)"/) || [])[1] || '';
                          let e = null;
                          if (idm) e = document.getElementById(idm[2]);
                          if (!e && clsm) e = all.find(x => (x.className||'').toString().includes(clsm[1]) && (!txt || (x.innerText||'').trim().includes(txt.slice(0,12))));
                          if (!e && txt) e = all.find(x => (x.innerText||'').trim().includes(txt.slice(0,12)));
                          if (!e) return null;
                          e.scrollIntoView({block: 'center', inline: 'nearest'});
                          return true;
                        }""", sel)
                        pg.wait_for_timeout(350)
                        after = pg.evaluate("""(selo) => {
                          const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
                          const all = [...document.querySelectorAll('button,a,h1,h2')].filter(vis);
                          const tag = selo.split(' ')[0];
                          const idm = tag.match(/^([a-z0-9]+)#([^ .]+)/); const clsm = tag.match(/\.([^ "]+)/); const txt = (selo.match(/"([^"]*)"/) || [])[1] || '';
                          let e = null;
                          if (idm) e = document.getElementById(idm[2]);
                          if (!e && clsm) e = all.find(x => (x.className||'').toString().includes(clsm[1]) && (!txt || (x.innerText||'').trim().includes(txt.slice(0,12))));
                          if (!e && txt) e = all.find(x => (x.innerText||'').trim().includes(txt.slice(0,12)));
                          if (!e) return null;
                          const r = e.getBoundingClientRect(); const st = document.getElementById('statusStrip')?.getBoundingClientRect(); const mh = document.querySelector('.masthead')?.getBoundingClientRect();
                          const overlap = st ? Math.min(r.bottom, st.bottom) - Math.max(r.top, st.top) : 0;
                          const overlapTop = mh ? Math.min(r.bottom, mh.bottom) - Math.max(r.top, mh.top) : 0;
                          const cx = Math.round(r.x + r.width/2), cy = Math.round(r.y + r.height/2);
                          const hit = document.elementFromPoint(cx, cy);
                          return {y: Math.round(r.y), bottom: Math.round(r.bottom), stripTop: st ? Math.round(st.top) : null, overlapStrip: Math.round(overlap), overlapMast: Math.round(overlapTop), inViewport: r.top >= (mh ? mh.bottom : 0) && r.bottom <= (st ? st.top : innerHeight), hitSelf: hit === e || (e.contains && e.contains(hit))};
                        }""", sel)
                        items.append({'sel': sel, 'scrolled': bool(r), 'after': after})
                    res['reach'][f'{tag}:{name}'] = items
                    print(tag, name, 'flagged', len(items), 'unreachable', sum(1 for i in items if i['after'] and not i['after']['inViewport']), flush=True)
                except Exception as ex:
                    res['reach'][f'{tag}:{name}'] = {'error': str(ex)[:200]}
        ctx.close()
    browser.close()
(ROOT / 'retest.json').write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding='utf-8')
print('DONE')
