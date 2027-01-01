#!/usr/bin/env python3
"""Run public AI/slop detectors on the OPS ROOM website copy.

Usage:
  python run_detectors.py --out baseline                 # live opsroom.live
  python run_detectors.py --base http://127.0.0.1:5177 --out after
  python run_detectors.py --out after --providers scribbr,sapling,zerogpt

Collects the visible copy of home, features and pro (header/nav/footer/script
dropped), saves the copy files, submits the combined copy to each detector in a
real browser (Playwright + Edge), saves a screenshot of the result and a JSON
record with the real score/label. Blocked providers are recorded as blocked,
never given a made-up score.

Providers:
  scribbr  https://www.scribbr.com/ai-detector/            (free, no login)
  sapling  https://sapling.ai/ai-content-detector          (3 free checks/day/IP)
  zerogpt  https://www.zerogpt.com/                        (free, no login)
  gptzero  https://gptzero.me/ -> app.gptzero.me           (often bot-checked)

Sapling's free quota is 3 checks per day for one IP, so the default submits ONE
combined text per run. Use --per-page for extra per-page Scribbr/ZeroGPT runs.
"""
from __future__ import annotations

import argparse
import hashlib
import html.parser
import json
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
PAGES = {"home": "/", "features": "/features/", "pro": "/pro/"}
LIVE = "https://opsroom.live"


class VisibleText(html.parser.HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "header", "template"}

    def __init__(self):
        super().__init__()
        self.skip = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip and data.strip():
            self.parts.append(data.strip())


def fetch_copy(base: str, out: Path) -> dict[str, str]:
    """Fetch each page and save its visible copy. base='live' uses opsroom.live."""
    root = LIVE if base in ("live", "https://opsroom.live") else base.rstrip("/")
    texts: dict[str, str] = {}
    for name, path in PAGES.items():
        url = root + path
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=45) as r:
            raw = r.read().decode("utf-8", "replace")
        p = VisibleText()
        p.feed(raw)
        text = "\n".join(p.parts)
        texts[name] = text
        (out / f"copy_{name}.txt").write_text(text, encoding="utf-8")
        print(f"copy {name}: {len(text)} chars from {url}", flush=True)
    combined = "\n\n".join(texts.values())
    (out / "copy_all.txt").write_text(combined, encoding="utf-8")
    return texts


def record(provider: str, name: str, url: str, text: str, score=None, label=None,
           detail="", screenshot=None, blocked=False, error=""):
    return {
        "provider": provider,
        "input": name,
        "url": url,
        "text_chars": len(text),
        "text_words": len(text.split()),
        "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "score": score,
        "label": label,
        "detail": detail[:1200],
        "screenshot": screenshot,
        "blocked": blocked,
        "error": error,
        "checked_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def run_scribbr(page, text: str, out: Path, name: str):
    url = "https://www.scribbr.com/ai-detector/"
    page.goto(url, wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(3500)
    short = " ".join(text.split()[:200])
    page.locator("textarea.ai-detector-widget__textarea").first.fill(short)
    page.wait_for_timeout(500)
    page.get_by_role("button", name="Detect AI").first.click()
    body = ""
    for _ in range(15):
        page.wait_for_timeout(1500)
        body = page.evaluate("() => document.body.innerText.replace(/\\s+/g, ' ')")
        if re.search(r"(\d+)\s*%\s*of text is likely", body):
            break
    m = re.search(r"(\d+)\s*%\s*of text is likely\s*(Human|AI)", body)
    parts = {}
    for key in ("AI-generated", "AI-refined", "Human-written"):
        mm = re.search(re.escape(key) + r"\s*(\d+)\s*%", body)
        if mm:
            parts[key] = int(mm.group(1))
    label = None
    score = None
    if m:
        score = int(m.group(1))
        label = m.group(2)
    shot = out / f"scribbr_{name}.png"
    page.screenshot(path=str(shot), full_page=False)
    detail = body[body.find("words Detect AI"): body.find("words Detect AI") + 320] if "words Detect AI" in body else body[:320]
    return record("scribbr", name + "_first200words", url, short, score, label,
                  detail=json.dumps(parts) + " | " + detail, screenshot=str(shot.relative_to(out.parent)))


def run_sapling(page, text: str, out: Path, name: str):
    url = "https://sapling.ai/ai-content-detector"
    page.goto(url, wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(4000)
    editor = page.locator("#content-editor").first
    editor.wait_for(state="visible", timeout=15000)
    editor.click()
    page.keyboard.press("Control+A")
    page.keyboard.insert_text(text[:90000])
    page.wait_for_timeout(700)
    btn = page.locator("#checkButton")
    if btn.count() and btn.first.is_visible():
        btn.first.click()
    body = ""
    score_txt = ""
    for _ in range(60):
        page.wait_for_timeout(2000)
        body = page.evaluate("() => document.body.innerText.replace(/\\s+/g, ' ')")
        score_txt = page.evaluate("() => { const e = document.querySelector('.detector-donut-value'); const t = e ? (e.innerText||'').trim() : ''; return /%/.test(t) ? t : ''; }")
        if score_txt and "Checking" not in score_txt:
            break
    verdict = page.evaluate("() => { const e = document.querySelector('#detector-verdict'); return e ? (e.innerText||'').replace(/\\s+/g,' ').trim() : ''; }")
    score = None
    try:
        score = float(score_txt.replace("%", "").strip())
    except Exception:
        pass
    shot = out / f"sapling_{name}.png"
    page.screenshot(path=str(shot), full_page=False)
    return record("sapling", name, url, text, score=score, label=verdict or None,
                  detail=(verdict + " | " + body[body.find("AI-detection score"): body.find("AI-detection score") + 260]) if score_txt else body[:400],
                  screenshot=str(shot.relative_to(out.parent)),
                  blocked=score is None,
                  error="" if score is not None else "Sapling live check did not return a score (403 bot-check / checking only; page shows precomputed sample)")


def run_zerogpt(page, text: str, out: Path, name: str):
    url = "https://www.zerogpt.com/"
    page.goto(url, wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(3000)
    page.locator("#textArea").first.fill(text[:14500])
    page.wait_for_timeout(400)
    page.get_by_role("button", name="Detect Text").first.click()
    body = ""
    for _ in range(16):
        page.wait_for_timeout(1500)
        body = page.evaluate("() => document.body.innerText.replace(/\\s+/g, ' ')")
        if re.search(r"\d+(\.\d+)?%\s*AI", body) or "AI/GPT Generated" in body or "Human Written" in body:
            if "Detect Text" in body and ("%" in body):
                break
    m = re.search(r"(\d+(?:\.\d+)?)\s*%\s*AI", body)
    lm = re.search(r"(Most of Your Text is [^.]{0,60}|Likely to be [^.]{0,60}|Your text is [^.]{0,60}|This is [^.]{0,60})", body)
    score = float(m.group(1)) if m else None
    idx = body.find("Most of Your Text")
    if idx < 0:
        idx = body.find("% AI")
        idx = max(0, idx - 120)
    shot = out / f"zerogpt_{name}.png"
    page.screenshot(path=str(shot), full_page=False)
    return record("zerogpt", name, url, text, score=score, label=(lm.group(1).strip() if lm else None),
                  detail=body[idx: idx + 400], screenshot=str(shot.relative_to(out.parent)),
                  error="" if score is not None else "no score found")


def run_gptzero(page, text: str, out: Path, name: str):
    url = "https://gptzero.me/"
    page.goto(url, wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(3000)
    page.locator("textarea").first.fill(text[:9500])
    page.wait_for_timeout(500)
    with page.context.expect_page(timeout=20000) as popup:
        page.get_by_role("button", name="Scan").first.click()
    res = popup.value
    res.wait_for_load_state("domcontentloaded")
    body = ""
    for _ in range(8):
        res.wait_for_timeout(2500)
        body = res.evaluate("() => document.body.innerText.replace(/\\s+/g, ' ')")
        if "verify your browser" not in body.lower():
            break
    shot = out / f"gptzero_{name}.png"
    res.screenshot(path=str(shot), full_page=False)
    if "verify your browser" in body.lower():
        return record("gptzero", name, url, text, blocked=True,
                      detail="app.gptzero.me bot verification page: " + body[:120],
                      screenshot=str(shot.relative_to(out.parent)),
                      error="blocked by browser verification")
    m = re.search(r"(\d+(?:\.\d+)?)\s*%", body)
    score = float(m.group(1)) if m else None
    return record("gptzero", name, url, text, score=score, label=body[:80],
                  detail=body[:500], screenshot=str(shot.relative_to(out.parent)))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="live", help="'live' or a base URL such as http://127.0.0.1:5177")
    ap.add_argument("--out", default="baseline", help="subfolder under this script's folder")
    ap.add_argument("--providers", default="scribbr,sapling,zerogpt,gptzero")
    ap.add_argument("--per-page", action="store_true", help="also run scribbr/zerogpt per page")
    args = ap.parse_args()

    here = Path(__file__).resolve().parent
    out = here / args.out
    out.mkdir(parents=True, exist_ok=True)
    providers = [p.strip() for p in args.providers.split(",") if p.strip()]

    texts = fetch_copy(args.base, out)
    combined = texts["home"] + "\n\n" + texts["features"] + "\n\n" + texts["pro"]
    (out / "copy_all.txt").write_text(combined, encoding="utf-8")

    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        for provider in providers:
            ctx = browser.new_context(user_agent=UA, viewport={"width": 1365, "height": 900})
            page = ctx.new_page()
            fn = {"scribbr": run_scribbr, "sapling": run_sapling, "zerogpt": run_zerogpt, "gptzero": run_gptzero}.get(provider)
            if fn is None:
                print("unknown provider", provider, flush=True)
                ctx.close()
                continue
            try:
                rec = fn(page, combined, out, "combined")
                results.append(rec)
                print(f"{provider}: score={rec['score']} label={rec['label']} blocked={rec['blocked']} err={rec['error']}", flush=True)
            except Exception as exc:  # noqa: BLE001
                rec = record(provider, "combined", "", combined, error=f"{type(exc).__name__}: {str(exc)[:300]}")
                results.append(rec)
                print(f"{provider}: ERROR {rec['error']}", flush=True)
            ctx.close()

        if args.per_page:
            for provider in ("scribbr", "zerogpt"):
                if provider not in providers:
                    continue
                for name in ("home", "features", "pro"):
                    ctx = browser.new_context(user_agent=UA, viewport={"width": 1365, "height": 900})
                    page = ctx.new_page()
                    fn = run_scribbr if provider == "scribbr" else run_zerogpt
                    try:
                        rec = fn(page, texts[name], out, name)
                        rec["input"] = name
                        results.append(rec)
                        print(f"{provider}/{name}: score={rec['score']} label={rec['label']}", flush=True)
                    except Exception as exc:  # noqa: BLE001
                        print(f"{provider}/{name}: ERROR {str(exc)[:200]}", flush=True)
                    ctx.close()
        browser.close()

    payload = {
        "base": args.base,
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "providers_requested": providers,
        "results": results,
    }
    (out / "detector_results.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print("saved", out / "detector_results.json", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
