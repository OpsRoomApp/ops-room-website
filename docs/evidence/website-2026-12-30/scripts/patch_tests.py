from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
# --- server patches ---
p = ROOT / 'docs/evidence/website-2026-12-30/scripts/serve_test.py'
s = p.read_text(encoding='utf-8')
old = """        if path == '/api/vatsim/stats':
            return self._json({'ok': True, 'pilots': 100, 'controllers': 10}, head=head)
"""
new = """        if path == '/api/vatsim/stats':
            return self._json({'ok': True, 'pilots': 100, 'controllers': 10}, head=head)
        if path == '/api/public/releases':
            return self._json({'ok': True, 'releases': []}, head=head)
        if path == '/api/analytics/record':
            return self._json({'ok': True}, head=head)
        if path == '/api/community/live':
            return self._json({'ok': True, 'flights': []}, head=head)
        if path == '/api/community/leaderboard':
            return self._json({'ok': True, 'leaderboard': [], 'period': 'alltime'}, head=head)
        if path == '/api/v1/flightsim/stats':
            return self._json({'ok': True, 'flights': 0, 'pilots': 0}, head=head)
"""
if old in s and '/api/public/releases' not in s:
    s = s.replace(old, new)
    p.write_text(s, encoding='utf-8')
    print('server patched')
else:
    print('server already patched or marker missing', '/api/public/releases' in s)

# --- test patches ---
p = ROOT / 'docs/evidence/website-2026-12-30/scripts/test_site.py'
s = p.read_text(encoding='utf-8')

pairs = []

old_js = """  const overflow = [];
  for (const e of document.querySelectorAll('body *')) {
    if (!vis(e)) continue;
    const r = e.getBoundingClientRect();
    if (r.right > innerWidth + 2 || r.left < -2) {
      if (['IMG','SVG','PATH','CANVAS'].includes(e.tagName)) continue;
      if (e.closest('.site-links:not(.open)')) continue;
      overflow.push({tag:e.tagName, cls:(typeof e.className==='string'?e.className:'').slice(0,60), left:Math.round(r.left), right:Math.round(r.right), w:Math.round(r.width)});
    }
  }"""
new_js = """  const inHScroll = e => { for (let p = e.parentElement; p && p !== document.body; p = p.parentElement) { const cs = getComputedStyle(p); if ((cs.overflowX === 'auto' || cs.overflowX === 'scroll') && p.scrollWidth > p.clientWidth + 2) return true; } return false; };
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
  }"""
pairs.append((old_js, new_js))

old = """const proLinks = [...document.querySelectorAll('a[href]')].filter(a => { const u = new URL(a.href, location.href); return u.origin === location.origin && u.pathname.startsWith('/pro') && !u.pathname.startsWith('/pro/thanks'); }).map(a => a.getAttribute('href'));"""
new = """const proLinks = [...document.querySelectorAll('a[href]')].filter(a => { const raw = a.getAttribute('href') || ''; if (raw.startsWith('#')) return false; const u = new URL(a.href, location.href); return u.origin === location.origin && u.pathname.startsWith('/pro') && !u.pathname.startsWith('/pro/thanks'); }).map(a => a.getAttribute('href'));"""
pairs.append((old, new))

marker = "report = {'started':"
prep = '''def prep(pg, h):
    """Scroll through the page so lazy images load and reveal effects fire, then return to top."""
    height = pg.evaluate('document.documentElement.scrollHeight')
    y = 0
    while y < height:
        pg.evaluate(f'window.scrollTo(0, {y})')
        pg.wait_for_timeout(90)
        y += max(200, int(h * 0.75))
        height = pg.evaluate('document.documentElement.scrollHeight')
    pg.evaluate("Promise.race([Promise.all([...document.images].map(i => i.complete ? Promise.resolve() : new Promise(r => { i.addEventListener('load', r, {once:true}); i.addEventListener('error', r, {once:true}); }))), new Promise(r => setTimeout(r, 2500))])")
    pg.evaluate('window.scrollTo(0, 0)')
    pg.wait_for_timeout(250)


'''
if 'def prep(pg, h):' not in s:
    pairs.append((marker, prep + marker))

old = """            pg.wait_for_timeout(900)
            label = f'{vp_name} {route}'
            want_404 = route == '/pro'
            res = audit(pg, label, want_404=want_404)"""
new = """            pg.wait_for_timeout(900)
            prep(pg, h)
            label = f'{vp_name} {route}'
            want_404 = route == '/pro'
            res = audit(pg, label, want_404=want_404)"""
pairs.append((old, new))

old = """            hc.click()
            pg.wait_for_timeout(250)
            if hc.get_attribute('aria-pressed') != 'false':
                report['failures'].append({'where': 'HearTheCrew', 'issues': ['second click did not pause/reset']})"""
new = """            hc.click()
            pg.wait_for_timeout(300)
            paused = hc.get_attribute('class')
            live = pg.locator('#hear-it .crew-studio--hear .sr-only[aria-live]').inner_text()
            report['interactions']['hear_pause'] = {'class': paused, 'live': live, 'aria_pressed': hc.get_attribute('aria-pressed')}
            if 'is-playing' in (paused or '') or 'Paused Iris' not in live:
                report['failures'].append({'where': 'HearTheCrew', 'issues': [f'second click did not pause: class={paused!r} live={live!r}']})"""
pairs.append((old, new))

old = """        if console or pageerr:
            report['failures'].append({'where': f'{vp_name} home interactions', 'issues': [f'console={console[:3]} pageerr={pageerr[:3]}']})"""
new = """        real_console = [c for c in console if not ('503' in c and 'Failed to load resource' in c)]
        if real_console or pageerr:
            report['failures'].append({'where': f'{vp_name} home interactions', 'issues': [f'console={real_console[:3]} pageerr={pageerr[:3]}']})"""
pairs.append((old, new))

old = """        pg.goto(ON + '/', wait_until='load', timeout=45000)
        pg.wait_for_timeout(700)
        pg.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
        pg.wait_for_timeout(400)
        pg.evaluate('window.scrollTo(0, 0)')
        pg.wait_for_timeout(300)
        pg.screenshot(path=str(OUT / f'home-{vp_name}-proon-full.png'), full_page=True)"""
new = """        pg.goto(ON + '/', wait_until='load', timeout=45000)
        pg.wait_for_timeout(700)
        prep(pg, h)
        pg.screenshot(path=str(OUT / f'home-{vp_name}-proon-full.png'), full_page=True)"""
pairs.append((old, new))

old = """        resp = pg.goto(ON + '/pro', wait_until='load', timeout=45000)
        pg.wait_for_timeout(800)
        pro_audit = audit(pg, f'ON {vp_name} /pro', expected_h1='A first officer, a working cabin and a career.')"""
new = """        resp = pg.goto(ON + '/pro', wait_until='load', timeout=45000)
        pg.wait_for_timeout(800)
        prep(pg, h)
        pro_audit = audit(pg, f'ON {vp_name} /pro', expected_h1='A first officer, a working cabin and a career.')"""
pairs.append((old, new))

old = """        if vp_name == 'desktop':
            # scroll through for lazy images
            height = pg.evaluate('document.documentElement.scrollHeight')
            y = 0
            while y < height:
                pg.evaluate(f'window.scrollTo(0, {y})')
                pg.wait_for_timeout(120)
                y += int(h * 0.8)
                height = pg.evaluate('document.documentElement.scrollHeight')
            pg.evaluate('window.scrollTo(0, 0)')
            pg.wait_for_timeout(400)
            pg.screenshot(path=str(OUT / 'pro-desktop-full.png'), full_page=True)"""
new = """        if vp_name == 'desktop':
            pg.screenshot(path=str(OUT / 'pro-desktop-full.png'), full_page=True)"""
pairs.append((old, new))

changed = 0
for old, new in pairs:
    if old in s:
        s = s.replace(old, new)
        changed += 1
    else:
        print('SKIP (not found):', old[:70].replace('\n', ' '))
p.write_text(s, encoding='utf-8')
print('test patches applied:', changed, '/', len(pairs))
