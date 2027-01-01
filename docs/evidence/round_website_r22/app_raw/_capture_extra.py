#!/usr/bin/env python3
"""Capture the remaining fresh OPS ROOM 0.99.20 screens for round r22.

Uses the running live app on http://127.0.0.1:8080 (Pro active, real profile).
Only navigates pages; restores Home at the end.
"""
from __future__ import annotations

import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

WS = Path(__file__).resolve().parents[4]
EVID = Path(__file__).resolve().parent
RAW = EVID / "raw_extra"
PUB = WS / "public" / "screenshots"
RAW.mkdir(parents=True, exist_ok=True)
PUB.mkdir(parents=True, exist_ok=True)
BASE = "http://127.0.0.1:8080"
INIT = (
    "window.__OPSROOM_APP_WINDOW__ = true; (function(){ function m(){ "
    "if(!document.documentElement) return false; "
    "document.documentElement.classList.add('opsroom-app-window'); return true;} "
    "if(m()) return; var mo=new MutationObserver(function(){ if(m()){ mo.disconnect(); } }); "
    "mo.observe(document,{childList:true}); })();"
)
NOANIM = "*,*::before,*::after{animation:none!important;transition:none!important;scroll-behavior:auto!important;}"
MANIFEST: dict = {
    "started_utc": datetime.now(timezone.utc).isoformat(),
    "source": "running app http://127.0.0.1:8080",
    "captures": [],
    "errors": [],
}


def dismiss(pg) -> None:
    try:
        pg.evaluate("""() => {
          try { if (typeof onbHide === 'function') onbHide(); } catch (e) {}
          for (const id of ['proIntroOverlay','onboardingOverlay','tourPrompt','opsTour','firstRunOverlay']) {
            const el = document.getElementById(id);
            if (el) { try { el.hidden = true; el.style.display = 'none'; } catch (e) {} }
          }
        }""")
    except Exception:
        pass


def show(pg, pid: str, wait: int = 1800) -> None:
    pg.evaluate("(id) => { if (typeof showPage === 'function') showPage(id); }", pid)
    pg.wait_for_timeout(wait)
    dismiss(pg)


def snap(pg, name: str, note: str) -> None:
    dismiss(pg)
    pg.wait_for_timeout(350)
    raw = RAW / f"{name}.png"
    pg.screenshot(path=str(raw), timeout=15000)
    im = Image.open(raw).convert("RGB")
    if im.size != (1600, 1000):
        im = im.resize((1600, 1000), Image.LANCZOS)
    png = PUB / f"{name}.png"
    webp = PUB / f"{name}.webp"
    im.save(png, "PNG", optimize=True)
    im.save(webp, "WEBP", quality=82, method=6)
    info = pg.evaluate("""() => {
      const a = document.querySelector('.page.active');
      const txt = (document.body.innerText || '').replace(/\\s+/g, ' ').trim();
      return {title: document.title, url: location.pathname + location.hash,
              active: a ? a.id : '', docW: document.documentElement.scrollWidth, innerW: innerWidth,
              docH: document.documentElement.scrollHeight,
              versionText: ((txt.match(/OPS ROOM v[0-9.]+/) || [''])[0]),
              textSample: txt.slice(0, 180)};
    }""")
    MANIFEST["captures"].append({
        "file": f"{name}.webp",
        "png": f"{name}.png",
        "note": note,
        "meta": info,
        "captured_utc": datetime.now(timezone.utc).isoformat(),
    })
    print("CAP", name, info.get("url"), info.get("active"), info.get("versionText"), flush=True)


def scroll_to_text(pg, needles, amount=0) -> str:
    return pg.evaluate("""([needles, amount]) => {
      for (const needle of needles) {
        const all = [...document.querySelectorAll('body *')];
        const el = all.find(e => (e.innerText || '').trim().toUpperCase().includes(needle.toUpperCase())
                                  && e.children.length <= 4 && e.getBoundingClientRect().height > 0);
        if (el) {
          el.scrollIntoView({block: 'start', behavior: 'instant'});
          const roots = [document.querySelector('.workspace'), document.querySelector('main'),
                         document.scrollingElement, document.body];
          if (amount) {
            for (const r of roots) {
              if (r && r.scrollHeight > r.clientHeight) { r.scrollTop += amount; break; }
            }
          }
          return needle + ': ' + (el.innerText || '').slice(0, 60);
        }
      }
      const w = document.querySelector('.workspace') || document.scrollingElement;
      if (w) { w.scrollTop = w.scrollHeight; return 'bottom'; }
      return '';
    }""", [needles, amount])


def main() -> int:
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        ctx = browser.new_context(viewport={"width": 1600, "height": 1000}, device_scale_factor=1)
        ctx.add_init_script(INIT)
        ctx.set_default_timeout(20000)
        pg = ctx.new_page()
        pg.goto(BASE + "/", wait_until="load", timeout=30000)
        pg.wait_for_timeout(2200)
        dismiss(pg)
        pg.add_style_tag(content=NOANIM)
        pg.wait_for_timeout(300)

        # Home
        show(pg, "home", 1200)
        snap(pg, "r22-home", "Home page in the running app.")

        # Live Map
        show(pg, "map", 4500)
        snap(pg, "r22-live-map", "Live Map with VATSIM traffic, airports and layers.")

        # Logbook and debrief
        show(pg, "logbook", 1800)
        snap(pg, "r22-logbook", "Logbook: current flight, totals and flight records.")
        found = scroll_to_text(pg, ["FLEET HANGAR", "FLIGHT DEBRIEF"], 420)
        pg.wait_for_timeout(600)
        snap(pg, "r22-logbook-debrief", f"Logbook scrolled to debrief/fleet ({found}).")
        # reset scroll before the next page
        pg.evaluate("() => { for (const r of [document.querySelector('.workspace'), document.scrollingElement, document.body]) { if (r) r.scrollTop = 0; } }")

        # Black Box
        show(pg, "blackbox", 1600)
        snap(pg, "r22-black-box", "Black Box recorder and replay panel.")

        # OBS Tools
        show(pg, "obs", 1600)
        snap(pg, "r22-obs-tools", "OBS Tools overlay setup and browser source.")

        # Ground Control
        show(pg, "ground", 1800)
        snap(pg, "r22-ground", "Ground Control turnaround and service sequence.")

        # FIDS
        show(pg, "fids", 2200)
        snap(pg, "r22-fids", "FIDS board.")

        # Settings > Audio and voice
        show(pg, "system", 1400)
        pg.evaluate("""() => {
          const b = [...document.querySelectorAll('.settings-navigation button, #unifiedSettings nav button')]
            .find(x => (x.textContent || '').trim() === 'Audio and voice');
          if (b) b.click();
        }""")
        pg.wait_for_timeout(900)
        snap(pg, "r22-audio", "Settings > Audio and voice: outputs, radio character, cabin PA character, callout volume.")

        # Restore Home page and scroll top
        show(pg, "home", 1200)
        pg.evaluate("() => { for (const r of [document.querySelector('.workspace'), document.scrollingElement, document.body]) { if (r) r.scrollTop = 0; } }")
        pg.wait_for_timeout(500)
        MANIFEST["final"] = pg.evaluate("""() => {
          const a = document.querySelector('.page.active');
          return {active: a ? a.id : '', url: location.pathname + location.hash};
        }""")
        ctx.close()
        browser.close()

    MANIFEST["finished_utc"] = datetime.now(timezone.utc).isoformat()
    out = EVID / "capture_manifest_extra.json"
    out.write_text(json.dumps(MANIFEST, indent=2), encoding="utf-8")
    print("DONE captures", len(MANIFEST["captures"]), "errors", MANIFEST["errors"], "final", MANIFEST["final"], flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
