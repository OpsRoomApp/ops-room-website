#!/usr/bin/env python3
"""Audit OPS ROOM website CSS for pill radii and gradients.

Pill radius = border-radius value of 99px or more (the old 99px / 999px pills).
50% radii are reported separately as circles (dots, avatars, slider thumbs).
"""
from __future__ import annotations
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BLOCK_RE = re.compile(r"([^{}]+)\{([^{}]*)\}", re.S)
RADIUS_RE = re.compile(r"border-radius\s*:\s*([^;]+)")
GRADIENT_RE = re.compile(r"(?:linear|radial|conic)-gradient\([^)]*\)")


def line_of(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


def selector_of(raw: str) -> str:
    raw = raw.split("}")[-1]
    return " ".join(raw.split())[-140:]


def scan_css(files: list[Path]) -> dict:
    pills, gradients, circles = [], [], []
    radius_values = Counter()
    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        rel = path.relative_to(ROOT).as_posix()
        for block in BLOCK_RE.finditer(text):
            selector = selector_of(block.group(1))
            decls = block.group(2)
            for match in RADIUS_RE.finditer(decls):
                value = " ".join(match.group(1).split())
                radius_values[value] += 1
                item = {"file": rel, "line": line_of(text, block.start(2)), "selector": selector, "value": value}
                if re.fullmatch(r"50%", value):
                    circles.append(item)
                nums = [float(n) for n in re.findall(r"(\d+(?:\.\d+)?)px", value)]
                if any(n >= 99 for n in nums):
                    pills.append(item)
        for match in GRADIENT_RE.finditer(text):
            gradients.append({
                "file": rel,
                "line": line_of(text, match.start()),
                "value": " ".join(match.group(0).split()),
            })
    return {
        "files": [p.relative_to(ROOT).as_posix() for p in files],
        "pill_radii": len(pills),
        "pill_items": pills,
        "gradients": len(gradients),
        "gradient_items": gradients,
        "circle_radii_50pct": len(circles),
        "circle_items": circles,
        "radius_values": dict(radius_values.most_common()),
    }


def main() -> int:
    src_files = sorted((ROOT / "src").rglob("*.css"))
    dist_files = sorted((ROOT / "dist" / "assets").glob("*.css"))
    audit = {
        "pill_definition": "border-radius with any px value >= 99px (old 99px / 999px pills)",
        "source": scan_css(src_files),
    }
    if dist_files:
        audit["dist"] = scan_css(dist_files)
    out = json.dumps(audit, indent=2)
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(out + "\n", encoding="utf-8")
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
