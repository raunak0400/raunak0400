#!/usr/bin/env python3
"""
Generate assets/dashboard.svg — a self-hosted GitHub dashboard card for the profile README.

It replaces the OSSInsight dashboard (that service has shut down). Same idea, same layout: a stat
list (starred repos, stars earned, contributed-to, pull requests, lines changed, issues, code
reviews), a language bar, and a monthly activity chart — all computed from your PUBLIC GitHub data
and written into the repo as a plain SVG, refreshed daily by .github/workflows/dashboard.yml, so no
third-party service can shut it down.

Icons are GitHub Octicons (MIT, see scripts/_octicons.py). Standard library only.
Set GITHUB_TOKEN to raise the API rate limit (the workflow does). API calls that fail are retried,
then fall back to the numbers cached in assets/dashboard-data.json. In GitHub Actions the script
never fails the run: the worst case is that the existing SVG stays and the run shows a warning.

Usage:   python scripts/generate_dashboard.py                        # user defaults to raunak0400
         GH_USER=someone python scripts/generate_dashboard.py
         python scripts/generate_dashboard.py --save-json stats.json  # also keep the fetched data
         python scripts/generate_dashboard.py --from-json stats.json  # re-render with no API calls
         python scripts/generate_dashboard.py --from-json s.json --out preview.svg
         python scripts/generate_dashboard.py --cache other.json    # use another cache file
"""
from __future__ import annotations

import json
import math
import os
import sys
import traceback
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _octicons import ICONS  # noqa: E402
from github_api import warn  # noqa: E402

USER = os.environ.get("GH_USER", "raunak0400")

W, H = 940, 420
CARD, BORDER = "#252631", "#34364a"
TITLE, LABEL, MUTED, GRID = "#b6b9c9", "#f2f3f8", "#8b8fa3", "#3a3c52"
FONT = "-apple-system,'Segoe UI',Helvetica,Arial,sans-serif"
GREEN, RED = "#6cc070", "#e5685c"

# GitHub linguist colours for the languages that usually appear; anything else gets a neutral grey.
LANG_COLORS = {
    "JavaScript": "#f1e05a", "TypeScript": "#3178c6", "Python": "#3572A5", "HTML": "#e34c26",
    "CSS": "#563d7c", "Liquid": "#67b8de", "C++": "#f34b7d", "C": "#555555", "Go": "#00ADD8",
    "Shell": "#89e051", "Dockerfile": "#384d54", "Jinja": "#a52a22", "Nix": "#7e7eff",
    "Makefile": "#427819", "PowerShell": "#012456", "Batchfile": "#C1F12E", "Java": "#b07219",
    "Rust": "#dea584", "PHP": "#4F5D95", "Ruby": "#701516", "Vue": "#41b883", "SCSS": "#c6538c",
}

# series: (key, legend name, colour, draw filled area?)
SERIES = [
    ("commits", "commits", "#f3e38d", True),
    ("pull_requests", "pull_requests", "#e0506a", False),
    ("issues", "issues", "#3fae5a", False),
    ("reviews", "reviews", "#ff9f1a", False),
]

STAT_COLORS = {"star": "#e5813f", "repo": "#7c5cf5", "pull_request": "#d6475b",
               "diff": "#d6475b", "issue": "#d9b44a", "review": "#4a8af4"}


def icon(name: str, x: float, y: float, size: float, color: str) -> str:
    scale = size / 16
    paths = ""
    for rule, d in ICONS[name]:
        flag = f' fill-rule="{rule}"' if rule else ""
        paths += f'<path{flag} d="{d}"/>'
    return f'<g transform="translate({x},{y}) scale({scale:.4f})" fill="{color}">{paths}</g>'


# --------------------------------------------------------------------------- #
# Language bar
# --------------------------------------------------------------------------- #
def language_bar(langs: dict[str, int], x: float, y: float, width: float) -> str:
    total = sum(langs.values()) or 1
    top = [(n, b) for n, b in sorted(langs.items(), key=lambda kv: -kv[1]) if b / total >= 0.02][:4]
    covered = sum(b for _, b in top)
    segs = [(n, b / covered) for n, b in top]            # shares of what is shown, so the bar is full
    out = [f'<clipPath id="langclip"><rect x="{x}" y="{y}" width="{width}" height="8" rx="4"/></clipPath><g clip-path="url(#langclip)">']
    cx = x
    for n, share in segs:
        w = width * share
        out.append(f'<rect x="{cx:.2f}" y="{y}" width="{w + 0.5:.2f}" height="8" fill="{LANG_COLORS.get(n, MUTED)}"/>')
        cx += w
    out.append("</g>")
    lx = x
    for n, b in top:
        pct = b / total * 100
        label = f"{n} {pct:.0f}%" if pct >= 1 else n
        out.append(f'<circle cx="{lx + 5}" cy="{y + 33}" r="5" fill="{LANG_COLORS.get(n, MUTED)}"/>'
                   f'<text x="{lx + 16}" y="{y + 38}" font-family="{FONT}" font-size="13" fill="{LABEL}">{escape(label)}</text>')
        lx += 26 + len(label) * 7.2
    return "".join(out)


# --------------------------------------------------------------------------- #
# Activity chart
# --------------------------------------------------------------------------- #
def month_label(iso: str, first: bool) -> str:
    y, m, _ = map(int, iso.split("-"))
    name = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][m - 1]
    return f"{name} {y}" if first or m == 1 else name


def chart(data: dict, x0: float, y0: float, w: float, h: float) -> str:
    months = data["months"]
    n = len(months)
    shown = [(k, name, col, area) for k, name, col, area in SERIES if any(data["series"].get(k, []))]
    peak = max((max(data["series"][k]) for k, *_ in shown), default=1) or 1
    log = peak > 40                                       # very uneven series -> log scale, else linear

    def f(v: float) -> float:
        return math.log10(1 + v) if log else v

    if log:
        top = peak * 1.15                                   # headroom above the highest point
        ticks = [t for t in (0, 10, 100, 1000, 10000, 100000) if t <= peak]
    else:
        step = max(1, math.ceil(peak / 3 / 5) * 5) if peak > 3 else 1
        top = step * math.ceil(peak / step)
        ticks = list(range(0, top + 1, step))
    ftop = f(top)

    def px(i: int) -> float:
        return x0 + w * (i / (n - 1))

    def py(v: float) -> float:
        return y0 + h - h * (f(v) / ftop)

    out = []
    # legend
    lx = x0
    for k, name, col, _ in shown:
        out.append(f'<circle cx="{lx + 5}" cy="{y0 - 38}" r="5" fill="{col}"/>'
                   f'<text x="{lx + 16}" y="{y0 - 33}" font-family="{FONT}" font-size="13" fill="{MUTED}">{name}</text>')
        lx += 30 + len(name) * 7.4
    # grid + y labels
    for t in ticks:
        y = py(t)
        label = f"{t // 1000}k" if t >= 1000 else str(t)
        out.append(f'<line x1="{x0}" y1="{y:.1f}" x2="{x0 + w}" y2="{y:.1f}" stroke="{GRID}" stroke-width="1" stroke-dasharray="4 4"/>'
                   f'<text x="{x0 - 8}" y="{y + 4:.1f}" text-anchor="end" font-family="{FONT}" font-size="11" fill="{MUTED}">{label}</text>')
    if log:
        out.append(f'<text x="{x0 + w}" y="{y0 - 38 + 5}" text-anchor="end" font-family="{FONT}" font-size="10.5" fill="{MUTED}" opacity=".8">log scale</text>')
    # x labels (every third month, plus the first)
    for i, m in enumerate(months):
        if i % 3 == 0:
            out.append(f'<text x="{px(i):.1f}" y="{y0 + h + 22}" text-anchor="middle" font-family="{FONT}" font-size="11.5" fill="{MUTED}">{month_label(m, i == 0)}</text>')
    # series
    for k, name, col, area in shown:
        vals = data["series"][k]
        pts = [(px(i), py(v)) for i, v in enumerate(vals)]
        line = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        if area:
            out.append(f'<path d="{line} L{pts[-1][0]:.1f},{y0 + h:.1f} L{pts[0][0]:.1f},{y0 + h:.1f} Z" fill="{col}" opacity=".16"/>')
        out.append(f'<path d="{line}" fill="none" stroke="{col}" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"/>')
    return "".join(out)


# --------------------------------------------------------------------------- #
def build(data: dict) -> str:
    rows = [
        ("star", "Starred Repos", f'{data["starred"]}'),
        ("star", "Stars Earned", f'{data["stars_earned"]}'),
        ("repo", "Contributed to", f'{data["contributed_to"]}'),
        ("pull_request", "Pull Requests", f'{data["pull_requests"]}'),
        ("diff", "PR Code Changes", None),
        ("issue", "Issues", f'{data["issues"]}'),
        ("review", "Code Reviews", f'{data["code_reviews"]}'),
    ]
    color = {"star": "star", "repo": "repo", "pull_request": "pull_request", "diff": "diff",
             "issue": "issue", "review": "review"}
    parts = []
    y = 104
    for name, label, value in rows:
        parts.append(icon(name, 34, y - 17, 22, STAT_COLORS[color[name]]))
        parts.append(f'<text x="74" y="{y}" font-family="{FONT}" font-size="16" fill="{LABEL}">{escape(label)}</text>')
        if value is None:
            parts.append(f'<text x="250" y="{y}" font-family="{FONT}" font-size="16"><tspan fill="{GREEN}">+{data["lines_added"]}</tspan>'
                         f'<tspan fill="{MUTED}"> / </tspan><tspan fill="{RED}">-{data["lines_removed"]}</tspan></text>')
        else:
            parts.append(f'<text x="250" y="{y}" font-family="{FONT}" font-size="16" fill="{LABEL}">{escape(value)}</text>')
        y += 36

    desc = (f'{data["starred"]} starred repos, {data["stars_earned"]} stars earned, contributed to '
            f'{data["contributed_to"]} repositories, {data["pull_requests"]} pull requests '
            f'(+{data["lines_added"]} / -{data["lines_removed"]} lines), {data["issues"]} issues, '
            f'{data["code_reviews"]} code reviews')
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="t d">
  <title id="t">{escape(data["login"])}'s GitHub Dashboard</title>
  <desc id="d">{escape(desc)}</desc>
  <rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="14" fill="{CARD}" stroke="{BORDER}"/>
  <text x="34" y="52" font-family="{FONT}" font-size="19" font-weight="700" fill="{TITLE}">{escape(data["login"])}'s GitHub Dashboard</text>
  {"".join(parts)}
  {language_bar(data["languages"], 34, 372 - 8, 400)}
  {chart(data, 528, 126, 380, 206)}
</svg>
"""


def load_cache(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and data.get("login") == USER else None


def main() -> None:
    args = sys.argv[1:]
    assets = Path(__file__).resolve().parent.parent / "assets"
    if "--from-json" in args:
        data = json.loads(Path(args[args.index("--from-json") + 1]).read_text(encoding="utf-8"))
    else:
        from dashboard_data import collect
        cache = Path(args[args.index("--cache") + 1]) if "--cache" in args else assets / "dashboard-data.json"
        data, missing = collect(USER, load_cache(cache))
        cache.parent.mkdir(parents=True, exist_ok=True)     # saved even if partial: the next run continues
        cache.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        if missing:
            warn(f"Dashboard kept as it is, no value yet for: {', '.join(missing)}")
            return
    if "--save-json" in args:
        Path(args[args.index("--save-json") + 1]).write_text(json.dumps(data, indent=1), encoding="utf-8")

    svg = build(data)
    ET.fromstring(svg)  # fail loudly (before touching the file) if it is not well-formed XML
    out = Path(args[args.index("--out") + 1]) if "--out" in args else assets / "dashboard.svg"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(svg, encoding="utf-8")
    print(f"wrote {out} ({len(svg) / 1024:.1f} KB) for @{data['login']}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        if os.environ.get("GITHUB_ACTIONS") != "true":
            raise
        traceback.print_exc()
        warn(f"Dashboard not refreshed, the last good one stays: {exc}")
