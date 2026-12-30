import sys, json, asyncio
from pathlib import Path
from playwright.async_api import async_playwright
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
BASE = sys.argv[2] if len(sys.argv) > 2 else 'https://opsroom.live'
PAGES = sys.argv[3].split(',') if len(sys.argv) > 3 else ['/', '/pro']
WIDTHS = [(1440, 900), (1024, 768), (390, 844)]
report = {}
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(channel='chrome')
        for path in PAGES:
            for w, h in WIDTHS:
                ctx = await b.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1, user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36')
                page = await ctx.new_page()
                errs = []
                page.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
                page.on('pageerror', lambda e: errs.append(str(e)))
                resp = await page.goto(BASE + path, wait_until='networkidle', timeout=60000)
                await page.wait_for_timeout(800)
                await page.evaluate("""async () => {
                    const step = Math.max(400, Math.floor(innerHeight * 0.75));
                    for (let y = 0; y < document.documentElement.scrollHeight; y += step) {
                        window.scrollTo(0, y);
                        await new Promise(r => setTimeout(r, 140));
                    }
                    window.scrollTo(0, 0);
                    await new Promise(r => setTimeout(r, 350));
                }""")
                overflow = await page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                h1 = await page.evaluate("(document.querySelector('h1')||{}).innerText||''")
                title = await page.title()
                name = (path.strip('/') or 'home') + f'-{w}.png'
                await page.screenshot(path=str(out / name), full_page=True)
                report[f'{path}@{w}'] = {'status': resp.status if resp else None, 'overflow': overflow, 'console_errors': errs, 'h1': h1, 'title': title, 'screenshot': str(out / name)}
                await ctx.close()
        await b.close()
    (out / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps({k: {'status': v['status'], 'overflow': v['overflow'], 'console_errors': len(v['console_errors'])} for k, v in report.items()}, indent=2))
asyncio.run(main())
