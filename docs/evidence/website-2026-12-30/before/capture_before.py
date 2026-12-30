"""Capture the BEFORE state of the live opsroom.live site."""
import json
import time
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent
SITE = "https://opsroom.live"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36")


def fetch_json(path):
    req = urllib.request.Request(SITE + path, headers={"User-Agent": UA, "Cache-Control": "no-store"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            body = r.read().decode("utf-8", "replace")
            try:
                return {"status": r.status, "json": json.loads(body)}
            except Exception:
                return {"status": r.status, "text": body[:500]}
    except Exception as exc:
        return {"error": str(exc)[:300]}


state = {
    "captured_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    "api": {
        "/api/pro-page.json": fetch_json("/api/pro-page.json"),
        "/api/stripe/status": fetch_json("/api/stripe/status"),
        "/api/update.json": fetch_json("/api/update.json"),
    },
    "pages": {},
}

PAGES = [
    ("home-desktop", "/", {"width": 1440, "height": 900}, 1),
    ("home-mobile", "/", {"width": 390, "height": 844}, 1),
    ("pro-desktop", "/pro", {"width": 1440, "height": 900}, 1),
]


def scroll_through(page):
    page.evaluate("""async () => {
        const step = Math.max(400, Math.floor(innerHeight * 0.8));
        for (let y = 0; y < document.documentElement.scrollHeight; y += step) {
            window.scrollTo(0, y);
            await new Promise(r => setTimeout(r, 250));
        }
        window.scrollTo(0, 0);
    }""")
    page.wait_for_timeout(900)
    try:
        page.wait_for_load_state("networkidle", timeout=8000)
    except Exception:
        pass


with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", headless=True)
    for name, path, viewport, dpr in PAGES:
        ctx = browser.new_context(viewport=viewport, device_scale_factor=dpr, user_agent=UA,
                                  is_mobile=(name.endswith("mobile")), has_touch=(name.endswith("mobile")))
        page = ctx.new_page()
        console_errors, page_errors, failed = [], [], []
        responses = {}
        page.on("console", lambda m, ce=console_errors: ce.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e, pe=page_errors: pe.append(str(e)))
        page.on("requestfailed", lambda r, f=failed: f.append({"url": r.url, "failure": r.failure}))
        page.on("response", lambda r, rs=responses: rs.__setitem__(r.url, r.status) if (r.url.startswith(SITE + "/api/") or r.url.rstrip("/") == SITE) else None)
        status = None
        try:
            resp = page.goto(SITE + path, wait_until="domcontentloaded", timeout=45000)
            status = resp.status if resp else None
            page.wait_for_timeout(3500)
            try:
                page.wait_for_load_state("networkidle", timeout=10000)
            except Exception:
                pass
            scroll_through(page)
        except Exception as exc:
            page_errors.append("goto: " + str(exc)[:300])
        info = page.evaluate("""() => {
            const de = document.documentElement;
            const h1 = [...document.querySelectorAll('h1')].map(e => (e.innerText || '').trim());
            const imgs = [...document.querySelectorAll('img')];
            const broken = imgs.filter(i => i.complete && i.naturalWidth === 0).map(i => i.currentSrc || i.src);
            return {
                title: document.title,
                h1,
                lang: de.lang,
                viewport: {w: innerWidth, h: innerHeight, dpr: devicePixelRatio},
                doc: {scrollWidth: de.scrollWidth, clientWidth: de.clientWidth, scrollHeight: de.scrollHeight},
                overflowX: Math.max(0, de.scrollWidth - de.clientWidth),
                imageCount: imgs.length,
                imagesPending: imgs.filter(i => !i.complete).length,
                imagesBroken: broken,
                bodyTextLength: (document.body.innerText || '').length,
                metaDescription: (document.querySelector('meta[name=description]') || {}).content || '',
                canonical: (document.querySelector('link[rel=canonical]') || {}).href || '',
            };
        }""")
        shot = OUT / f"{name}.png"
        try:
            page.screenshot(path=str(shot), full_page=True, timeout=30000)
            shot_ok = shot.exists() and shot.stat().st_size > 10000
        except Exception as exc:
            shot_ok = False
            page_errors.append("screenshot: " + str(exc)[:300])
        info.update({
            "url": SITE + path,
            "http_status": status,
            "screenshot": shot.name if shot_ok else None,
            "screenshot_bytes": shot.stat().st_size if shot.exists() else 0,
            "console_errors": console_errors,
            "page_errors": page_errors,
            "failed_requests": failed,
            "api_statuses": responses,
        })
        state["pages"][name] = info
        ctx.close()
    browser.close()

(OUT / "live_state.json").write_text(json.dumps(state, indent=2), encoding="utf-8")
print(json.dumps(state, indent=2)[:6000])
