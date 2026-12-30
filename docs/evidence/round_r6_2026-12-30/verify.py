import sys, json, asyncio
from pathlib import Path
from playwright.async_api import async_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:4173'
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else 'docs/evidence/round_r6_2026-12-30')
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36'
report = {'base': BASE, 'pages': {}, 'audio': [], 'links': {}, 'errors': []}


async def scroll_all(page):
    await page.evaluate("""async () => {
        const step = Math.max(400, Math.floor(innerHeight * 0.75));
        for (let y = 0; y < document.documentElement.scrollHeight; y += step) {
            window.scrollTo(0, y);
            await new Promise(r => setTimeout(r, 120));
        }
        window.scrollTo(0, 0);
        await new Promise(r => setTimeout(r, 250));
    }""")


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(channel='chrome')
        links = {}
        for path in ['/', '/pro']:
            for w, h in [(1440, 900), (1024, 768), (390, 844)]:
                ctx = await b.new_context(viewport={'width': w, 'height': h}, user_agent=UA)
                page = await ctx.new_page()
                console_errors = []
                page.on('console', lambda m: console_errors.append(m.text) if m.type == 'error' else None)
                page.on('pageerror', lambda e: console_errors.append(str(e)))
                resp = await page.goto(BASE + path, wait_until='networkidle', timeout=60000)
                await scroll_all(page)
                info = await page.evaluate("""() => {
                    const imgs = [...document.images];
                    return {
                        title: document.title,
                        h1: (document.querySelector('h1')||{}).innerText || '',
                        overflow: document.documentElement.scrollWidth - window.innerWidth,
                        broken_images: imgs.filter(i => i.complete && i.naturalWidth === 0).map(i => i.currentSrc || i.src),
                        loaded_images: imgs.filter(i => i.complete && i.naturalWidth > 0).length,
                        total_images: imgs.length,
                        text: document.body.innerText,
                        links: [...document.querySelectorAll('a[href]')].map(a => a.getAttribute('href')),
                        audio_buttons: document.querySelectorAll('.crew-clip').length,
                        footer_credit: (document.querySelector('.footer-credit')||{}).innerText || '',
                        has_coming_soon: document.body.innerText.includes('Coming soon'),
                        has_price: document.body.innerText.includes('24.99')
                    };
                }""")
                missing = []
                if path == '/':
                    for line in [
                        'From cold and dark to shutdown, on one tablet.',
                        'Ops Room is your EFB, first officer, cabin and ground crew in MSFS 2020, 2024 and X-Plane 12. It stays with you from the first checklist to the last logbook entry.',
                        'Charts, briefings and procedures in one place',
                        'A talking first officer who runs checklists and makes the callouts',
                        'Cabin and ground crew that answer you',
                        'Live map, Flight Watch, career and logbook',
                        'What OPS ROOM does.',
                    ]:
                        if line not in info['text']:
                            missing.append(line)
                    if info['text'].count('What OPS ROOM does.') != 1:
                        missing.append('feature heading count')
                if path == '/pro':
                    if 'This page does not exist' in info['text']:
                        missing.append('pro rendered NotFound')
                    if 'What Pro adds' not in info['text']:
                        missing.append('pro content missing')
                if info['footer_credit'] != 'made with <3 by exzonom':
                    missing.append('footer credit')
                links.update({l: path for l in info['links'] if l.startswith('/') and not l.startswith('//')})
                report['pages'][f'{path}@{w}'] = {
                    'status': resp.status if resp else None,
                    'title': info['title'], 'h1': info['h1'], 'overflow': info['overflow'],
                    'broken_images': info['broken_images'],
                    'loaded_images': info['loaded_images'], 'total_images': info['total_images'],
                    'audio_buttons': info['audio_buttons'], 'footer_credit': info['footer_credit'],
                    'has_coming_soon': info['has_coming_soon'], 'has_price': info['has_price'],
                    'console_errors': console_errors, 'missing_copy': missing,
                }
                if console_errors or info['overflow'] != 0 or info['broken_images'] or missing:
                    report['errors'].append(f'{path}@{w}: console={len(console_errors)} overflow={info["overflow"]} broken={len(info["broken_images"])} missing={missing}')
                await ctx.close()

        ctx = await b.new_context(viewport={'width': 1440, 'height': 900}, user_agent=UA)
        page = await ctx.new_page()
        await page.goto(BASE + '/', wait_until='networkidle', timeout=60000)
        await page.locator('#first-officer').scroll_into_view_if_needed()
        await page.wait_for_timeout(400)
        buttons = page.locator('.crew-clip')
        n = await buttons.count()
        for i in range(n):
            btn = buttons.nth(i)
            label = await btn.get_attribute('aria-label')
            await btn.click()
            await page.wait_for_timeout(900)
            state = await page.evaluate("""() => { const a = document.querySelector('audio'); return a ? {src: a.currentSrc || a.src || '', paused: a.paused, ready: a.readyState, time: a.currentTime, duration: a.duration, error: a.error ? a.error.code : null} : null }""")
            await btn.click()
            await page.wait_for_timeout(150)
            state['paused_after_second_click'] = await page.evaluate("() => { const a = document.querySelector('audio'); return a ? a.paused : null }")
            state['label'] = label
            report['audio'].append(state)
            if not state.get('src') or state.get('error') is not None or state.get('paused_after_second_click') is not True:
                report['errors'].append(f'audio row {i} {label}: {state}')
        request = ctx.request
        for cid in ['iris', 'miles', 'sana', 'rex']:
            for kind in ['intro', 'sample']:
                url = f'{BASE}/audio/crew/{cid}-{kind}.mp3'
                r = await request.get(url)
                report['links'][f'/audio/crew/{cid}-{kind}.mp3'] = r.status
                if r.status != 200 or len(await r.body()) < 1000:
                    report['errors'].append(f'audio file {url} status={r.status}')
        await ctx.close()

        ctx = await b.new_context(user_agent=UA)
        req = ctx.request
        for href in sorted(set(links)):
            check = href.split('#')[0] or '/'
            try:
                r = await req.get(BASE + check, timeout=30000)
                report['links'][href] = r.status
                if r.status >= 400:
                    report['errors'].append(f'link {href} status {r.status}')
            except Exception as e:
                report['links'][href] = f'error: {e}'
                report['errors'].append(f'link {href} error {e}')
        await ctx.close()
        await b.close()

    (OUT / 'after-verify.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps({
        'pages': {k: {'status': v['status'], 'overflow': v['overflow'], 'console_errors': len(v['console_errors']), 'broken_images': len(v['broken_images']), 'images': f"{v['loaded_images']}/{v['total_images']}", 'audio_buttons': v['audio_buttons'], 'h1': v['h1'][:55]} for k, v in report['pages'].items()},
        'audio_count': len(report['audio']),
        'audio_ok': all(a.get('src') and a.get('error') is None and a.get('paused_after_second_click') is True for a in report['audio']),
        'links_checked': len(report['links']),
        'errors': report['errors'],
    }, indent=2))


asyncio.run(main())
