from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b=p.chromium.launch(channel="chrome", headless=True)
    pg=b.new_page()
    pg.goto("https://opsroom.live/pro", wait_until="networkidle", timeout=60000)
    pg.wait_for_timeout(900)
    print("H1:", pg.locator("h1").all_inner_texts(), "| path:", pg.url)
    t=pg.inner_text("body")
    print("notfound:", "not found" in t.lower(), "| hasBuy:", "Buy" in t[:3000])
    b.close()
