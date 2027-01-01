#!/usr/bin/env python3
"""Human-score slop detector for OPS ROOM marketing pages.

Stdlib only. Reads a URL or a local HTML file, extracts visible marketing copy
(script/style/nav/footer/header are dropped), applies explicit deductions and
prints a 0 to 100 human score. Exit code 1 when the score is under the minimum
(90 by default).

Usage:
  python tools/slop_check.py https://opsroom.live/
  python tools/slop_check.py dist/index.html --checkout-off
  python tools/slop_check.py http://127.0.0.1:5175/pro --json
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import urllib.request
from html.parser import HTMLParser

SKIP_TAGS = {"script", "style", "noscript", "svg", "nav", "footer", "header", "template"}

BANNED = [
    (r"\bseamless(ly)?\b", "seamless"),
    (r"\beffortless(ly)?\b", "effortless"),
    (r"\belevate\b", "elevate"),
    (r"\bunleash(es|ed|ing)?\b", "unleash"),
    (r"\brevolutioni[sz]e\b", "revolutionise"),
    (r"\bgame[- ]chang(er|ing)\b", "game-changing"),
    (r"\bleverage\b", "leverage"),
    (r"\bunlock the power\b", "unlock the power"),
    (r"\bdive in\b", "dive in"),
    (r"\bin today'?s world\b", "in today's world"),
    (r"\bwhether you'?re\b", "whether you're"),
    (r"\btake it to the next level\b", "next level"),
    (r"\bnext[- ]level\b", "next level"),
    (r"\bcutting[- ]edge\b", "cutting-edge"),
    (r"\bstate[- ]of[- ]the[- ]art\b", "state-of-the-art"),
    (r"\bempower(s|ed|ing)?\b", "empower"),
    (r"\bstreamline(s|d)?\b", "streamline"),
    (r"\bsupercharg(e|ed|ing)\b", "supercharge"),
    (r"\btransform(s|ed|ing|ative)?\b", "transform"),
    (r"\bimmersive\b", "immersive"),
    (r"\binnovative\b", "innovative"),
    (r"\bredefine(s|d)?\b", "redefine"),
    (r"\bend[- ]to[- ]end\b", "end-to-end"),
    (r"\bthe future of\b", "the future of"),
    (r"\bdesigned for the modern\b", "for the modern"),
    (r"\band more\b", "and more"),
    (r"\band much more\b", "and much more"),
    (r"\btruly\b", "truly"),
    (r"\bpassion(ate)?\b", "passion"),
    (r"\bworld[- ]class\b", "world-class"),
]

FILLER = [
    "everything you need",
    "all you need",
    "take your",
    "built for the",
    "designed to",
    "the complete",
    "one place for everything",
    "at your fingertips",
    "with ease",
    "like never before",
    "ready for takeoff",
    "the ultimate",
    "a new era",
    "where the",
    "experience the",
    "real app screens",
    "sample data is marked",
    "meet the four",
    "every part of the flight in one place",
    "every module on one screen",
    "see every module",
    "all of them share one flight",
    "real clips from the app",
    "your crew for every flight",
]

TECH_TERMS = [
    "first officer", "cabin", "career", "checklist", "efb", "msfs", "x-plane",
    "vatsim", "logbook", "charts", "gsx", "dispatch", "flight watch",
]

ALLOWED_UPPER = {
    "OPS", "ROOM", "EFB", "IFR", "VFR", "ATC", "PA", "MSFS", "VATSIM", "GSX",
    "OFP", "METAR", "TAF", "NOTAM", "NOTAMS", "OBS", "PDF", "PC", "PCS", "UI",
    "A320", "B737", "ATR", "PRO", "FAQ", "STT", "AI", "USB", "ICAO",
    "ATIS", "DEP", "ARR", "ACFT", "ETD", "CTRL", "APT", "FL", "ALT", "SPD",
    "TYP", "PHASE", "STATUS", "SOURCE", "SIMULATION", "USE", "ONLY", "NETWORK",
    "ENTER", "LOAD", "PRESS", "NO", "AIRPORT", "CALLSIGN", "DEST", "GATE", "TERM",
    "LIVE", "DATA", "AGE", "PREFILES", "DEPARTURES", "ARRIVALS",
    "FIDS", "AVAILABLE", "AVAILABLEARR", "AND", "TO", "TYPE", "FETCHING",
}


class TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip_stack: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        if tag in ("br", "hr", "img", "input", "meta", "link", "source"):
            return
        if tag in SKIP_TAGS:
            self.skip_stack.append(tag)
        elif tag in ("p", "div", "section", "article", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "button", "a", "dt", "dd"):
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if self.skip_stack and tag in self.skip_stack:
            # pop back to the matching open tag
            while self.skip_stack:
                top = self.skip_stack.pop()
                if top == tag:
                    break
        elif tag in ("p", "div", "section", "article", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "button", "a", "dt", "dd"):
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.skip_stack:
            self.parts.append(data)

    def text(self) -> str:
        raw = "".join(self.parts)
        lines = [re.sub(r"\s+", " ", ln).strip() for ln in raw.splitlines()]
        return "\n".join(ln for ln in lines if ln)


def extract_text(source: str, is_url: bool) -> tuple[str, str]:
    """Return (visible_text, raw_html)."""
    if is_url:
        req = urllib.request.Request(source, headers={"User-Agent": "OpsRoomSlopCheck/1.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    else:
        raw = open(source, "r", encoding="utf-8", errors="replace").read()
    parser = TextExtractor()
    parser.feed(raw)
    return parser.text(), raw


def analyze(text: str, checkout_off: bool = False) -> dict:
    low = text.lower()
    deductions: list[dict] = []

    def add(points: int, rule: str, detail: str) -> None:
        if points > 0:
            deductions.append({"points": points, "rule": rule, "detail": detail})

    # 1. Banned AI filler words and phrases.
    banned_hits: list[str] = []
    for pattern, label in BANNED:
        n = len(re.findall(pattern, low))
        if n:
            banned_hits.append(f"{label} x{n}")
    if banned_hits:
        add(min(36, 6 * len(banned_hits)), "banned_filler", ", ".join(banned_hits))

    # 2. Dashes used as pauses or ranges in marketing copy (em and en).
    em = text.count("\u2014")
    en = text.count("\u2013")
    if em:
        add(min(18, 4 * em), "em_dash", f"{em} em dash character(s)")
    if en:
        add(min(10, 2 * en), "en_dash", f"{en} en dash character(s)")

    # 3. Exclamation marks in body copy.
    bangs = text.count("!")
    if bangs:
        add(min(12, 3 * bangs), "exclamation", f"{bangs} exclamation mark(s)")

    # 4. ALL CAPS kickers / shouty lines.
    caps_lines: list[str] = []
    for line in text.splitlines():
        s = line.strip()
        if not s or len(s) > 48:
            continue
        words = re.findall(r"[A-Za-z0-9]+", s)
        if len(words) < 2 or not any(c.isalpha() for c in s):
            continue
        if all(w.upper() == w for w in words if any(c.isalpha() for c in w)):
            if any(w.upper() not in ALLOWED_UPPER for w in words):
                caps_lines.append(s)
    if caps_lines:
        add(min(12, 3 * len(caps_lines)), "all_caps", "; ".join(caps_lines[:4]))

    # 5. Repeated long lines and duplicate sentences. CTA labels and lists are excluded.
    cta_lines = {"download for windows", "see what pro adds", "coming soon", "notify me", "email me when pro opens", "download", "pro"}
    lines = [ln.strip() for ln in text.splitlines() if len(ln.strip()) > 24 and ln.strip().lower() not in cta_lines]
    counts: dict[str, int] = {}
    for ln in lines:
        counts[ln] = counts.get(ln, 0) + 1
    dup_lines = [ln for ln, n in counts.items() if n > 1]
    words = re.findall(r"[A-Za-z0-9']+", low)
    sentences = [s.strip() for s in re.split(r"[.!?\n]+", text) if s.strip()]
    sent_counts: dict[str, int] = {}
    for s in sentences:
        key = re.sub(r"\s+", " ", s).strip().lower()
        if len(key.split()) >= 9 and key not in cta_lines:
            sent_counts[key] = sent_counts.get(key, 0) + 1
    dup_sents = [s for s, n in sent_counts.items() if n > 1]
    if dup_lines or dup_sents:
        detail = f"{len(dup_lines)} duplicate line(s), {len(dup_sents)} duplicate sentence(s)"
        add(min(14, 3 * len(dup_lines) + 3 * len(dup_sents)), "repetition", detail)

    # 6. Vague filler subtext.
    filler_hits = [f for f in FILLER if f in low]
    if filler_hits:
        add(min(18, 4 * len(filler_hits)), "vague_filler", ", ".join(filler_hits))

    # 7. Buy wording while checkout is off.
    buy_hits = re.findall(r"\bbuy\b", low)
    coming = "coming soon" in low or "not open" in low
    if buy_hits and (checkout_off or coming):
        add(min(12, 4 * len(buy_hits)), "buy_while_closed", f"'Buy' x{len(buy_hits)} while checkout is off")

    # 8. Price and 6 PC cap repetition.
    price_hits = len(re.findall(r"(?:€|eur\s*)?\b24[.,]99\b", low))
    pc_hits = len(re.findall(r"\b6\s*(?:pcs?|pc|computers?|devices?)\b|\bup to 6\b", low))
    if price_hits > 1:
        add(min(8, 2 * (price_hits - 1)), "price_repetition", f"price shown {price_hits} times")
    if pc_hits > 1:
        add(min(8, 2 * (pc_hits - 1)), "pc_cap_repetition", f"6 PC cap shown {pc_hits} times")

    # 9. Sentence rhythm: flat fragments or long winded lines.
    sentences = [s.strip() for s in re.split(r"[.!?\n]+", text) if s.strip()]
    sentence_words = [len(re.findall(r"[A-Za-z0-9']+", s)) for s in sentences]
    sentence_words = [n for n in sentence_words if n > 0]
    if sentence_words:
        short = sum(1 for n in sentence_words if n <= 3) / len(sentence_words)
        long = sum(1 for n in sentence_words if n >= 26) / len(sentence_words)
        if short > 0.45:
            add(min(8, round((short - 0.45) * 30)), "short_fragments", f"{short:.0%} of sentences are 3 words or less")
        if long > 0.10:
            add(min(8, round((long - 0.10) * 30)), "long_sentences", f"{long:.0%} of sentences are 26 words or more")

    # 10. Concrete product proof.
    terms = [t for t in TECH_TERMS if t in low]
    has_numbers = bool(re.search(r"\b(146|24[.,]99|6\s*pcs?|seven|four|8 profiles|14)\b", low))
    if len(terms) < 3:
        add(12, "no_concrete_proof", f"only {len(terms)} core product term(s) present")
    elif not has_numbers:
        add(6, "no_concrete_numbers", "no specific numbers or counts in copy")

    # 11. Broken characters or mojibake.
    bad_chars = text.count("\ufffd")
    if bad_chars:
        add(min(8, 2 * bad_chars), "broken_characters", f"{bad_chars} replacement character(s)")

    # 12. Wall of text heuristics: too many tiny lines or giant page.
    if len(sentences) > 240:
        add(min(8, (len(sentences) - 240) // 10 + 1), "wall_of_text", f"{len(sentences)} sentences on one page")

    total = sum(d["points"] for d in deductions)
    score = max(0, 100 - total)
    return {
        "score": score,
        "deductions": deductions,
        "word_count": len(words),
        "sentence_count": len(sentences),
        "banned_hits": banned_hits,
        "caps_lines": caps_lines,
        "price_hits": price_hits,
        "pc_hits": pc_hits,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Human score slop detector for OPS ROOM pages")
    ap.add_argument("source", help="URL or local HTML file")
    ap.add_argument("--checkout-off", action="store_true", help="treat checkout as closed for Buy wording")
    ap.add_argument("--min-score", type=int, default=90, help="minimum passing human score (default 90)")
    ap.add_argument("--json", action="store_true", help="print JSON only")
    args = ap.parse_args()

    is_url = args.source.startswith("http://") or args.source.startswith("https://")
    try:
        text, raw = extract_text(args.source, is_url)
    except Exception as exc:  # noqa: BLE001
        print(f"slop_check: cannot read {args.source}: {exc}", file=sys.stderr)
        return 2

    result = analyze(text, checkout_off=args.checkout_off)
    result["source"] = args.source
    result["min_score"] = args.min_score
    result["passed"] = result["score"] >= args.min_score

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"Human score: {result['score']}/100 (minimum {args.min_score})")
        print(f"Words: {result['word_count']}  Sentences: {result['sentence_count']}  Price mentions: {result['price_hits']}  6-PC mentions: {result['pc_hits']}")
        if result["deductions"]:
            print("Deductions:")
            for d in result["deductions"]:
                print(f"  -{d['points']:>2}  {d['rule']}: {d['detail']}")
        else:
            print("Deductions: none")
        if result["banned_hits"]:
            print("Banned filler: " + ", ".join(result["banned_hits"]))
        print("Result: " + ("PASS" if result["passed"] else "FAIL"))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
