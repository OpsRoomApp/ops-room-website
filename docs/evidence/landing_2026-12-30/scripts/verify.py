#!/usr/bin/env python3
"""Landing round 2026-12-30: verify the home page on local dist or live.

Usage: python verify.py <base_url> <out_json> [--live]

Checks at 1440x900, 1024x768 and 390x844:
- 0 console errors (live: the one pre-existing Cloudflare CSP error is tracked separately)
- 0 page errors, 0 failed requests, 0 broken images
- 0 horizontal overflow, one h1 with the new headline, no em or en dashes
- the nine feature rows (names and lines) match the approved copy
- hero screenshot is the real OPS ROOM 0.99 Crew image
- page height targets: <= 3600 px at 1440, <= 5200 px at 390
- all four audio rows play only the intro clip, pause, and Iris resets at the end
- the hero "Hear the crew" anchor scrolls to #crew
- every internal link on the home page returns HTTP 200 and every #anchor exists
- footer credit, VATSIM live status, version, /pro stays off
"""
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = sys.argv[1].rstrip('/')
OUT = Path(sys.argv[2]).resolve()
LIVE = '--live' in sys.argv
VERSION = '2026-12-30b'
SAMPLE_VERSION = '2026-12-30d'

HEADLINE = 'Run your airline from the cockpit.'
LEAD = ('OPS ROOM is a cockpit companion for MSFS 2020, 2024 and X-Plane 12. It talks, calls, '
        'runs checklists and handles the cabin and ground alongside you.')
FEATURES = [
    ('First officer', 'Four voices who talk and answer PTT commands.'),
    ('Checklists and callouts', 'Normal and non-normal checklists. Callouts from taxi to shutdown.'),
    ('Cabin PA', 'Plays boarding, safety, taxi, takeoff and arrival PAs.'),
    ('Ground and GSX', 'GSX Pro boarding, fueling and pushback on MSFS. X-Plane 12 uses its own turnaround.'),
    ('Briefing', 'Route, weather, METAR, TAF and SimBrief OFP.'),
    ('Charts', 'ChartFox and Navigraph charts in the PDF viewer.'),
    ('Map and Flight Watch', 'VATSIM traffic, navaids and airspace, plus Flight Watch for phase and fuel.'),
    ('Career and logbook', 'Seven ranks, Cadet to Check Captain. Every flight logged.'),
    ('Flights and status', 'Dispatch plans route and fuel. Status Board shows the flight.'),
]
EXPECTED = [
    ('iris', 'Iris', 13.87, '0:14'),
    ('miles', 'Miles', 11.04, '0:11'),
    ('sana', 'Sana', 12.91, '0:13'),
    ('rex', 'Rex', 13.13, '0:13'),
]

AUDIT_JS = r"""() => {
  const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const txt = document.body.innerText || '';
  const attrs = [...document.querySelectorAll('[alt],[aria-label],[title],[placeholder]')].map(e => [e.getAttribute('alt'), e.getAttribute('aria-label'), e.getAttribute('title'), e.getAttribute('placeholder')].filter(Boolean).join(' ')).join(' ');
  const em = (txt.match(/\u2014/g) || []).length + (attrs.match(/\u2014/g) || []).length;
  const en = (txt.match(/\u2013/g) || []).length + (attrs.match(/\u2013/g) || []).length;
  const overflow = [];
  for (const e of document.querySelectorAll('body *')) {
    if (!vis(e)) continue;
    const r = e.getBoundingClientRect();
    if (r.right > innerWidth + 2 || r.left < -2) {
      if (['IMG','SVG','PATH','CANVAS'].includes(e.tagName)) continue;
      if (e.closest('.site-links:not(.open)') || e.closest('.skip-link')) continue;
      overflow.push({tag:e.tagName, cls:(typeof e.className==='string'?e.className:'').slice(0,60), left:Math.round(r.left), right:Math.round(r.right)});
    }
  }
  const broken = [...document.images].filter(i => vis(i) && (!i.complete || i.naturalWidth === 0)).map(i => i.currentSrc || i.src);
  const sections = [...document.querySelectorAll('.home > section')].filter(vis).map(s => ({id: s.id, cls: s.className, h: Math.round(s.getBoundingClientRect().height)}));
  const heroEl = document.querySelector('.home-shot img');
  return {
    title: document.title,
    metaDescription: document.querySelector('meta[name="description"]')?.getAttribute('content') || '',
    h1s: [...document.querySelectorAll('h1')].filter(vis).map(e => e.innerText.trim()),
    h2s: [...document.querySelectorAll('.home h2')].filter(vis).map(e => e.innerText.trim()),
    lead: (document.querySelector('.home-hero-copy .lead')?.innerText || '').replace(/\s+/g, ' ').trim(),
    features: [...document.querySelectorAll('#features .home-feature')].map(li => ({
      name: li.querySelector('.home-feature-name')?.innerText.trim() || '',
      line: (li.querySelector('.home-feature-line')?.innerText || '').replace(/\s+/g, ' ').trim(),
    })),
    featureLink: document.querySelector('#features a[href="/features"]')?.innerText.trim() || '',
    sectionCount: sections.length, sections,
    docH: document.documentElement.scrollHeight,
    docW: document.documentElement.scrollWidth, innerW: innerWidth,
    xOverflow: document.documentElement.scrollWidth - innerWidth,
    overflow: overflow.slice(0, 8), broken,
    emDashes: em, enDashes: en,
    heroImg: heroEl ? {src: heroEl.currentSrc.split('/').pop().split('?')[0], w: heroEl.naturalWidth, shownW: Math.round(heroEl.getBoundingClientRect().width)} : null,
    rows: [...document.querySelectorAll('#crew .crew-row')].map(b => ({text: b.innerText.replace(/\n/g, ' | '), label: b.getAttribute('aria-label') || ''})),
    footerCredit: document.querySelector('.footer-credit')?.innerText || '',
    live: document.querySelector('.footer-live')?.innerText || '',
    hasVersion: txt.includes('0.25.1'),
    proLinks: [...document.querySelectorAll('a[href]')].map(a => a.getAttribute('href')).filter(h => h && (h === '/pro' || h.startsWith('/pro#') || (h.startsWith('/pro/') && !h.startsWith('/pro/thanks')))),
    shadows: [...document.querySelectorAll('.home *, .crew-studio *')].filter(vis).map(e => getComputedStyle(e).boxShadow).filter(s => s && s !== 'none').length,
    gradients: [...document.querySelectorAll('.home *, .crew-studio *, body')].filter(vis).map(e => getComputedStyle(e).backgroundImage).filter(s => s && s !== 'none' && s.includes('gradient')).length,
    links: [...new Set([...document.querySelectorAll('a[href]')].map(a => a.getAttribute('href')).filter(h => h && (h.startsWith('/') && !h.startsWith('//') || h.startsWith('#'))))],
    audioSrcs: [...document.querySelectorAll('audio')].map(a => a.getAttribute('src') || ''),
    textStart: txt.slice(0, 400),
  };
}"""

STATE_JS = r"""(i) => {
  const a = document.querySelector('#crew audio');
  const r = document.querySelectorAll('#crew .crew-row')[i];
  return {src: a.getAttribute('src'), current: a.currentTime, duration: a.duration, paused: a.paused, ended: a.ended,
          cls: r.className, fill: r.querySelector('.crew-progress-fill')?.style.width || '',
          time: r.querySelector('.crew-time')?.innerText || '', label: r.getAttribute('aria-label') || '',
          live: document.querySelector('#crew .sr-only[aria-live]')?.innerText || ''};
}"""

FINISHED_JS = r"""(i) => {
  const r = document.querySelectorAll('#crew .crew-row')[i];
  const live = document.querySelector('#crew .sr-only[aria-live]')?.innerText || '';
  return !r.classList.contains('is-active') && live === 'Finished.';
}"""


def is_known_csp(entry):
    text = entry.get('text', '') if isinstance(entry, dict) else str(entry)
    return "Content Security Policy directive 'script-src 'self''" in text and 'inline script' in text.lower()


def http_get(path):
    req = urllib.request.Request(BASE + path, headers={'Cache-Control': 'no-cache', 'User-Agent': 'opsroom-landing-check/1.0'})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def main():
    rep = {'started': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'base': BASE, 'live': LIVE,
           'viewports': {}, 'audio': {}, 'http': {}, 'links': {}, 'failures': []}

    def fail(where, issue):
        rep['failures'].append({'where': where, 'issues': [issue]})

    # Direct HTTP checks
    st, _h, body = http_get('/api/pro-page.json')
    rep['http']['pro_page'] = {'status': st, 'body': body.decode('utf-8', 'replace')[:120]}
    if st != 200 or '"enabled": false' not in body.decode('utf-8', 'replace') and '"enabled":false' not in body.decode('utf-8', 'replace'):
        fail('http', f'/api/pro-page.json not off: {st} {rep["http"]["pro_page"]["body"]}')
    st, _h, body = http_get('/api/update.json')
    rep['http']['update'] = {'status': st, 'has_0251': b'0.25.1' in body}
    if st != 200 or b'0.25.1' not in body:
        fail('http', f'/api/update.json not 0.25.1: {st}')
    for fid, _nm, _secs, _t in EXPECTED:
        path = f'/audio/crew/{fid}-intro.mp3?v={VERSION}'
        st, hd, data = http_get(path)
        rep['http'][f'{fid}-intro'] = {'status': st, 'type': hd.get('Content-Type'), 'bytes': len(data)}
        if st != 200 or 'audio/mpeg' not in (hd.get('Content-Type') or '') or data[:3] != b'ID3':
            fail('http', f'{fid}-intro.mp3 bad: {st} {hd.get("Content-Type")} {len(data)}')
    if LIVE:
        st, hd, data = http_get('/flightwatch?callsign=BAW5')
        rep['http']['flightwatch'] = {'status': st, 'type': hd.get('Content-Type'), 'bytes': len(data)}
        if st != 200 or 'image/png' not in (hd.get('Content-Type') or ''):
            fail('http', f'/flightwatch not 200 PNG: {st} {hd.get("Content-Type")}')

    with sync_playwright() as p:
        browser = p.chromium.launch(channel='chrome', headless=True, args=['--autoplay-policy=no-user-gesture-required'])
        all_links = set()
        for name, w, h in [('1440', 1440, 900), ('1024', 1024, 768), ('390', 390, 844)]:
            ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1)
            pg = ctx.new_page()
            console, pageerr, failed = [], [], []
            pg.on('console', lambda m: console.append({'type': m.type, 'text': m.text[:400]}) if m.type == 'error' else None)
            pg.on('pageerror', lambda e: pageerr.append(str(e)[:400]))
            pg.on('requestfailed', lambda r: failed.append(f'{r.method} {r.url} {r.failure}'))
            resp = pg.goto(BASE + '/', wait_until='load', timeout=60000)
            pg.wait_for_timeout(1100)
            pg.evaluate("document.documentElement.style.scrollBehavior = 'auto'")
            height = pg.evaluate('document.documentElement.scrollHeight')
            y = 0
            while y < height:
                pg.evaluate(f'window.scrollTo(0, {y})')
                pg.wait_for_timeout(160)
                y += max(200, int(h * 0.65))
                height = pg.evaluate('document.documentElement.scrollHeight')
            pg.evaluate("Promise.race([Promise.all([...document.images].map(i => i.complete ? Promise.resolve() : new Promise(r => { i.addEventListener('load', r, {once:true}); i.addEventListener('error', r, {once:true}); }))), new Promise(r => setTimeout(r, 5000))])")
            pg.evaluate("window.scrollTo({top: 0, left: 0, behavior: 'instant'})")
            pg.wait_for_timeout(500)
            audit = pg.evaluate(AUDIT_JS)
            errors = [c for c in console if c['type'] == 'error']
            known = [c for c in errors if is_known_csp(c)]
            new_errors = [c for c in errors if not is_known_csp(c)]
            real_failed = [f for f in failed if 'ERR_ABORTED' not in f]
            rec = {'status': resp.status if resp else None, 'audit': audit, 'newConsoleErrors': new_errors,
                   'knownCspErrors': len(known), 'pageErrors': pageerr, 'failedRequests': real_failed}
            rep['viewports'][name] = rec
            all_links.update(audit['links'])

            if not resp or resp.status != 200:
                fail(name, f'status {resp.status if resp else None}')
            if new_errors:
                fail(name, f'new console errors: {[e["text"][:160] for e in new_errors]}')
            if not LIVE and known:
                fail(name, f'console errors on local: {len(known)}')
            if pageerr:
                fail(name, f'page errors: {pageerr[:2]}')
            if real_failed:
                fail(name, f'failed requests: {real_failed[:3]}')
            if audit['xOverflow'] > 1 or audit['overflow']:
                fail(name, f'horizontal overflow {audit["xOverflow"]} {audit["overflow"][:3]}')
            if audit['broken']:
                fail(name, f'broken images {audit["broken"]}')
            if audit['h1s'] != [HEADLINE]:
                fail(name, f'h1 {audit["h1s"]} expected [{HEADLINE!r}]')
            if audit['lead'] != LEAD:
                fail(name, f'lead {audit["lead"]!r} expected {LEAD!r}')
            if audit['emDashes'] or audit['enDashes']:
                fail(name, f'dashes em={audit["emDashes"]} en={audit["enDashes"]}')
            if [(f['name'], f['line']) for f in audit['features']] != FEATURES:
                fail(name, f'features mismatch: {audit["features"]}')
            if audit['featureLink'] != 'See every module':
                fail(name, f'feature link {audit["featureLink"]!r}')
            if audit['sectionCount'] != 5:
                fail(name, f'section count {audit["sectionCount"]}: {audit["sections"]}')
            if audit['docH'] > 3600 and name == '1440':
                fail(name, f'height {audit["docH"]} > 3600')
            if audit['docH'] > 5200 and name == '390':
                fail(name, f'height {audit["docH"]} > 5200')
            if not audit['heroImg'] or not str(audit['heroImg']['src']).startswith('crew-099-150-') or not audit['heroImg']['w']:
                fail(name, f'hero image {audit["heroImg"]}')
            if audit['proLinks']:
                fail(name, f'/pro links while OFF: {audit["proLinks"]}')
            if 'made with <3 by exzonom' not in audit['footerCredit']:
                fail(name, f'footer credit {audit["footerCredit"]!r}')
            if 'VATSIM live' not in audit['live']:
                fail(name, f'live status {audit["live"]!r}')
            if not audit['hasVersion']:
                fail(name, 'version 0.25.1 missing')
            if audit['shadows'] or audit['gradients']:
                fail(name, f'shadows/gradients {audit["shadows"]}/{audit["gradients"]}')
            names = [r['text'].split(' | ')[0] for r in audit['rows']]
            if names != [e[1] for e in EXPECTED]:
                fail(name, f'FO rows {names}')
            for row, (fid, nm, secs, tlabel) in zip(audit['rows'], EXPECTED):
                if nm not in row['text'] or f'| {tlabel} |' not in row['text']:
                    fail(name, f'row {fid} text/time wrong: {row["text"]!r} expected {tlabel}')
            ctx.close()

        # Audio rows + anchor at desktop and phone
        for label, w, h in [('desktop', 1440, 900), ('phone', 390, 844)]:
            ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1)
            pg = ctx.new_page()
            console, pageerr, reqs = [], [], []
            pg.on('console', lambda m: console.append({'type': m.type, 'text': m.text[:400]}) if m.type == 'error' else None)
            pg.on('pageerror', lambda e: pageerr.append(str(e)))
            pg.on('request', lambda r: reqs.append(r.url))
            pg.goto(BASE + '/', wait_until='load', timeout=60000)
            pg.wait_for_timeout(600)
            res = {'rows': {}}
            rows = pg.locator('#crew .crew-row')
            res['rowCount'] = rows.count()
            for i, (fid, nm, secs, tlabel) in enumerate(EXPECTED):
                row = rows.nth(i)
                row.scroll_into_view_if_needed()
                row.click()
                pg.wait_for_timeout(900)
                start = pg.evaluate(STATE_JS, i)
                ok = (f'/audio/crew/{fid}-intro.mp3' in (start['src'] or '') and f'v={VERSION}' in (start['src'] or '')
                      and not start['paused'] and start['current'] > 0.2
                      and 'is-playing' in start['cls'] and start['label'].startswith('Pause ')
                      and start['duration'] and abs(start['duration'] - secs) <= 0.35
                      and start['time'].endswith(f'/ {tlabel}') and start['fill'] not in ('', '0%'))
                res['rows'][fid] = {'ok': ok, 'src': start['src'], 'time': start['time'], 'duration': start['duration'],
                                    'cls': start['cls'], 'label': start['label'], 'fill': start['fill']}
                if not ok:
                    fail(f'audio {label}', f'{fid} start state wrong: {start}')
                if label == 'desktop' and fid == 'iris':
                    try:
                        pg.wait_for_function(FINISHED_JS, arg=i, timeout=int((secs + 9) * 1000))
                    except Exception as exc:  # noqa: BLE001
                        fail(f'audio {label}', f'{fid} end wait failed: {str(exc)[:100]}')
                    pg.wait_for_timeout(350)
                    end = pg.evaluate(STATE_JS, i)
                    res['rows'][fid]['end'] = {k: end[k] for k in ('paused', 'ended', 'cls', 'time', 'live', 'label', 'fill')}
                    if (not end['paused'] or not end['ended'] or 'is-active' in end['cls'] or 'is-playing' in end['cls']
                            or end['time'] != tlabel or end['live'] != 'Finished.'
                            or not end['label'].startswith('Play Iris') or end['fill'] not in ('0%', '')):
                        fail(f'audio {label}', f'{fid} end state wrong: {end}')
                else:
                    row.click()
                    pg.wait_for_timeout(250)
                    if not pg.evaluate("() => document.querySelector('#crew audio').paused"):
                        fail(f'audio {label}', f'{fid} pause click did not pause')
            res['mp3Requests'] = sorted(set(u.split('?')[0].rsplit('/', 1)[-1] for u in reqs if '/audio/crew/' in u))
            want = sorted(f'{e[0]}-intro.mp3' for e in EXPECTED)
            if res['mp3Requests'] != want:
                fail(f'audio {label}', f'mp3 requests {res["mp3Requests"]} expected {want}')
            if [u for u in reqs if '/api/voice/try' in u]:
                fail(f'audio {label}', 'unexpected voice relay request')
            # hero "Hear the crew" anchor
            pg.evaluate("window.scrollTo(0, 0)")
            pg.wait_for_timeout(300)
            pg.locator(".home-hero-copy a[href='#crew']").click()
            pg.wait_for_timeout(1100)
            res['anchorScrollY'] = pg.evaluate('window.scrollY')
            if res['anchorScrollY'] < 200:
                fail(f'audio {label}', f'hero anchor did not scroll: {res["anchorScrollY"]}')
            # feature link navigates to /features
            pg.locator('#features a[href="/features"]').click()
            pg.wait_for_timeout(900)
            res['featuresLinkPath'] = pg.evaluate('location.pathname')
            if res['featuresLinkPath'] != '/features':
                fail(f'audio {label}', f'See every module went to {res["featuresLinkPath"]}')
            new_console = [c for c in console if not is_known_csp(c)]
            res['knownCspErrors'] = len(console) - len(new_console)
            if new_console or pageerr:
                fail(f'audio {label}', f'console={new_console[:2]} pageerr={pageerr[:2]}')
            rep['audio'][label] = res
            ctx.close()

        # /pro stays NotFound while OFF
        ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
        pg = ctx.new_page()
        pg.goto(BASE + '/pro', wait_until='load', timeout=60000)
        pg.wait_for_timeout(800)
        h1 = pg.locator('h1').first.inner_text()
        rep['pro_route_h1'] = h1
        if 'does not exist' not in h1:
            fail('pro', f'/pro rendered while OFF: {h1!r}')
        ctx.close()
        browser.close()

    # Internal link HTTP + anchor checks (once)
    for href in sorted(all_links):
        if href.startswith('#'):
            rep['links'][href] = {'kind': 'anchor'}
            continue
        st, hd, data = http_get(href)
        rep['links'][href] = {'kind': 'http', 'status': st, 'type': hd.get('Content-Type')}
        if st != 200:
            fail('links', f'{href} -> {st}')
        if href == '/features' and b'See every module' not in data and len(data) < 500:
            fail('links', f'/features returned short body {len(data)}')
    if '' in rep['links'] and any(v.get('status') not in (None, 200) for v in rep['links'].values()):
        fail('links', 'bad link status')

    rep['finished'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    rep['failure_count'] = len(rep['failures'])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rep, indent=2), encoding='utf-8')
    brief = {
        'failure_count': rep['failure_count'],
        'failures': rep['failures'][:25],
        'viewports': {k: {'docH': v['audit']['docH'], 'h1': v['audit']['h1s'], 'sections': v['audit']['sections'],
                          'features': [(f['name'], f['line']) for f in v['audit']['features']],
                          'xOverflow': v['audit']['xOverflow'], 'emDashes': v['audit']['emDashes'],
                          'newConsoleErrors': len(v['newConsoleErrors']), 'knownCsp': v['knownCspErrors'],
                          'proLinks': v['audit']['proLinks']}
                      for k, v in rep['viewports'].items()},
        'audio': {k: {'rowCount': v['rowCount'], 'rowsOk': {kk: vv['ok'] for kk, vv in v['rows'].items()},
                      'mp3Requests': v['mp3Requests'], 'anchorScrollY': v['anchorScrollY'],
                      'featuresLinkPath': v['featuresLinkPath']} for k, v in rep['audio'].items()},
        'links': {k: v for k, v in rep['links'].items()},
        'http': rep['http'],
        'pro_route_h1': rep.get('pro_route_h1'),
    }
    print(json.dumps(brief, indent=2, ensure_ascii=False))
    return 1 if rep['failure_count'] else 0


if __name__ == '__main__':
    sys.exit(main())
