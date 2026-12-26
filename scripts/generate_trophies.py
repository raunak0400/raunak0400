#!/usr/bin/env python3
"""
Generate assets/trophies.svg — the GitHub "trophy" cards for the profile README.

The cards use the ORIGINAL artwork and layout of the popular github-profile-trophy widget
(ryo-ma, MIT): the same trophy cup with a rank-letter badge, the same laurel wreath on S and A
ranks, extra small cups for double / triple ranks, the secret-trophy colours, the rank name and
"pt" score, and the animated progress bar towards the next rank. The artwork is stored in
scripts/_trophy_art.py (with the MIT licence) so nothing is fetched at run time.

Why this exists: the public trophy widgets share one GitHub API quota, so they regularly return
errors and the README shows broken images. This script computes the cards from your PUBLIC
GitHub data and writes a plain SVG into the repo (refreshed daily by .github/workflows/
trophies.yml), so nothing can break remotely.

Standard library only. Set GITHUB_TOKEN to raise the API rate limit (the workflow does).
If any API call fails the existing SVG is left untouched and the script exits non-zero.

Usage:   python scripts/generate_trophies.py                       # user defaults to raunak0400
         GH_USER=someone python scripts/generate_trophies.py
         python scripts/generate_trophies.py --save-json stats.json  # also keep the fetched stats
         python scripts/generate_trophies.py --from-json stats.json  # re-render without API calls
         python scripts/generate_trophies.py --from-json s.json --out preview.svg  # write elsewhere
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _trophy_art import CUP_PATHS, LAUREL_PATHS, LAUREL_TRANSFORM  # noqa: E402

USER = os.environ.get("GH_USER", "raunak0400")
TOKEN = os.environ.get("GITHUB_TOKEN")
API = "https://api.github.com"

RANKS = ["C", "B", "A", "AA", "AAA", "S", "SS", "SSS"]
S_INDEX = RANKS.index("S")

# metric key -> (thresholds C..SSS, rank names C..SSS)
METRICS = {
    "followers": ([1, 10, 20, 50, 100, 200, 400, 1000],
                  ["First Friend", "Many Friends", "Dynamic User", "Active User",
                   "Famous User", "Hyper Celebrity", "Ultra Celebrity", "Super Celebrity"]),
    "prs": ([1, 10, 20, 50, 100, 200, 500, 1000],
            ["First Pull", "Middle PR User", "High PR User", "Hyper PR User",
             "Ultra PR User", "Super PR User", "Deep PR User", "God PR User"]),
    "stars": ([1, 10, 30, 50, 100, 200, 700, 2000],
              ["First Star", "Middle Star", "You are a Star", "High Star",
               "Super Star", "Stargazer", "High Stargazer", "Super Stargazer"]),
    "repos": ([1, 10, 20, 30, 50, 80, 90, 100],
              ["First Repository", "Middle Repo Creator", "High Repo Creator", "Hyper Repo Creator",
               "Ultra Repo Creator", "Super Repo Creator", "Deep Repo Creator", "God Repo Creator"]),
    "commits": ([10, 50, 100, 200, 500, 1000, 2000, 4000],
                ["First Commit", "Middle Committer", "High Committer", "Hyper Committer",
                 "Ultra Committer", "Super Committer", "Deep Committer", "God Committer"]),
    "issues": ([1, 10, 20, 50, 100, 200, 500, 1000],
               ["First Issue", "Middle Issuer", "High Issuer", "Hyper Issuer",
                "Ultra Issuer", "Super Issuer", "Deep Issuer", "God Issuer"]),
    "langs": ([1, 2, 3, 4, 5, 6, 7, 8],
              ["Lang User", "Duo Lang User", "Trio Lang User", "Quad Lang User",
               "Penta Lang User", "Hexa Lang User", "Hepta Lang User", "Octa Lang User"]),
}
RAINBOW_LANGS = 10          # MultiLanguage becomes the secret "Rainbow Lang User" at this many languages
LONG_TIME_YEARS = 10        # LongTimeUser ("Village Elder") unlocks after this many years on GitHub

# Dracula theme, exactly as in the original project.
T = dict(
    BACKGROUND="#282a36", TITLE="#ff79c6", ICON_CIRCLE="#f8f8f2", TEXT="#f8f8f2", LAUREL="#50fa7b",
    SECRET_1="#ff5555", SECRET_2="#ff79c6", SECRET_3="#bd93f9", SECRET_TEXT="#bd93f9",
    NEXT_RANK_BAR="#ff79c6",
    S_BASE="#ffb86c", S_SHADOW="#ffb86c", S_TEXT="#6272a4",
    A_BASE="#8be9fd", A_SHADOW="#8be9fd", A_TEXT="#6272a4",
    B_BASE="#ff5555", B_SHADOW="#ff5555", B_TEXT="#6272a4",
    DEF_BASE="#6272a4", DEF_SHADOW="#6272a4", DEF_TEXT="#6272a4",
)
FONT = "Segoe UI,Helvetica,Arial,sans-serif,Apple Color Emoji,Segoe UI Emoji"
PANEL, MARGIN = 110, 4


# --------------------------------------------------------------------------- #
# Data
# --------------------------------------------------------------------------- #
def get(path: str):
    headers = {"User-Agent": "profile-trophies", "Accept": "application/vnd.github+json"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(API + path, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"GitHub API error {exc.code} for {path}: {exc.read()[:200]!r}")
    except Exception as exc:
        raise SystemExit(f"GitHub API request failed for {path}: {exc}")


def collect() -> dict:
    user = get(f"/users/{USER}")
    repos, page = [], 1
    while True:
        chunk = get(f"/users/{USER}/repos?per_page=100&type=owner&page={page}")
        repos += chunk
        if len(chunk) < 100:
            break
        page += 1
    langs: set[str] = set()
    for r in repos:
        if not r["fork"]:
            langs.update(get(f"/repos/{USER}/{r['name']}/languages").keys())
    return {
        "followers": user["followers"],
        "prs": get(f"/search/issues?q=author:{USER}+type:pr&per_page=1")["total_count"],
        "stars": sum(r["stargazers_count"] for r in repos),
        "repos": user["public_repos"],
        "commits": get(f"/search/commits?q=author:{USER}&per_page=1")["total_count"],
        "issues": get(f"/search/issues?q=author:{USER}+type:issue&per_page=1")["total_count"],
        "langs": len(langs),
        "lang_names": sorted(langs),
        "created_at": user["created_at"],
    }


# --------------------------------------------------------------------------- #
# Ranking -> card descriptions. `rank` follows the original widget: SSS..C, SECRET or "?" (locked).
# --------------------------------------------------------------------------- #
def abridge(score: int) -> str:
    """Same formatting as the original widget (1055 -> '1.1kpt')."""
    return f"{score / 1000:.1f}kpt" if abs(score) > 999 else f"{score}pt"


def rank_index(key: str, value: int) -> int:
    idx = -1
    for i, lim in enumerate(METRICS[key][0]):
        if value >= lim:
            idx = i
    return idx


def progress(key: str, value: int, idx: int) -> float:
    limits = METRICS[key][0]
    if idx < 0:
        return 0.0
    if idx + 1 >= len(limits):
        return 1.0
    lo, hi = limits[idx], limits[idx + 1]
    return max(0.0, min((value - lo) / (hi - lo), 1.0))


def secret(title: str, name: str, sub: str) -> dict:
    return dict(title=title, name=name, sub=sub, bar=1.0, rank="SECRET")


def locked(title: str, sub: str, bar: float = 0.0) -> dict:
    return dict(title=title, name="Unknown", sub=sub, bar=bar, rank="?")


def ranked_card(title: str, key: str, value: int) -> dict:
    idx = rank_index(key, value)
    if key == "langs" and value >= RAINBOW_LANGS:
        return secret(title, "Rainbow Lang User", abridge(value))
    if idx < 0:
        return locked(title, abridge(value))
    return dict(title=title, name=METRICS[key][1][idx], sub=abridge(value),
                bar=progress(key, value, idx), rank=RANKS[idx], idx=idx)


def build_cards(stats: dict) -> list[dict]:
    created = datetime.fromisoformat(stats["created_at"].replace("Z", "+00:00"))
    years = (datetime.now(timezone.utc) - created).days / 365.25

    primary = [
        ranked_card("Followers", "followers", stats["followers"]),
        ranked_card("PullRequest", "prs", stats["prs"]),
        ranked_card("Stars", "stars", stats["stars"]),
        ranked_card("Repositories", "repos", stats["repos"]),
        ranked_card("Commit", "commits", stats["commits"]),
        ranked_card("Issues", "issues", stats["issues"]),
    ]
    all_super = all(c.get("idx", -1) >= S_INDEX for c in primary)
    first = (secret("AllSuperRank", "S Rank Hacker", "All S Rank") if all_super
             else locked("AllSuperRank", "All S Rank"))
    longtime = (secret("LongTimeUser", "Village Elder", f"{int(years)}pt") if years >= LONG_TIME_YEARS
                else locked("LongTimeUser", f"{int(years)}pt", min(years / LONG_TIME_YEARS, 1.0)))
    ancient = (secret("AncientUser", "Ancient User", "Before 2010") if created.year <= 2010
               else locked("AncientUser", "Before 2010"))
    joined = (secret("Joined2020", "Everything started...", "Joined 2020") if created.year == 2020
              else locked("Joined2020", "Joined 2020"))

    return [first, ranked_card("MultiLanguage", "langs", stats["langs"]), *primary, longtime, ancient, joined]


# --------------------------------------------------------------------------- #
# Drawing — a faithful port of the original widget's getTrophyIcon() / Trophy.render()
# --------------------------------------------------------------------------- #
def fit(text: str, size: float, max_w: float, factor: float = 0.6) -> float:
    """Shrink the font size so `text` fits in max_w (rough width model, fine for sans fonts)."""
    est = len(text) * size * factor
    return size if est <= max_w else max(6.5, size * max_w / est)


def cup_markup(letter: str, letter_color: str) -> str:
    paths = ""
    for evenodd, d in CUP_PATHS:
        flag = ' fill-rule="evenodd"' if evenodd else ""
        paths += f'<path{flag} d="{d}"/>'
    return (f'{paths}<circle cx="8" cy="6" r="4" fill="{T["ICON_CIRCLE"]}"/>'
            f'<text x="6" y="8" font-family="Courier, Monospace" font-size="7" '
            f'fill="{letter_color}">{escape(letter)}</text>')


def laurel_markup() -> str:
    paths = "".join(f'<path d="{d}"/>' for d in LAUREL_PATHS)
    return (f'<svg x="0" y="0" width="120" height="120" viewBox="0 0 100 100" preserveAspectRatio="xMidYMid meet">'
            f'<g transform="{LAUREL_TRANSFORM}" fill="{T["LAUREL"]}" stroke="none">{paths}</g></svg>')


def trophy_icon(rank: str, uid: str) -> str:
    color, rank_color, background, stops = T["DEF_BASE"], T["DEF_TEXT"], "", (
        f'<stop offset="0%" stop-color="{T["DEF_BASE"]}"/><stop offset="50%" stop-color="{T["DEF_BASE"]}"/>'
        f'<stop offset="100%" stop-color="{T["DEF_SHADOW"]}"/>')
    if rank == "SECRET":
        rank_color = T["SECRET_TEXT"]
        stops = (f'<stop offset="0%" stop-color="{T["SECRET_1"]}"/><stop offset="50%" stop-color="{T["SECRET_2"]}"/>'
                 f'<stop offset="100%" stop-color="{T["SECRET_3"]}"/>')
    elif rank[:1] in ("S", "A"):
        fam = rank[:1]
        color, rank_color, background = T[fam + "_BASE"], T[fam + "_TEXT"], laurel_markup()
        shadow = T[fam + "_SHADOW"]
        stops = (f'<stop offset="0%" stop-color="{color}"/><stop offset="70%" stop-color="{color}"/>'
                 f'<stop offset="100%" stop-color="{shadow}"/>')
    elif rank == "B":
        color, rank_color = T["B_BASE"], T["B_TEXT"]
        stops = (f'<stop offset="0%" stop-color="{color}"/><stop offset="70%" stop-color="{color}"/>'
                 f'<stop offset="100%" stop-color="{T["B_SHADOW"]}"/>')

    letter = rank[:1]
    glyph = cup_markup(letter, rank_color)
    small_count = len(rank) - 1                              # SS/AA -> 1 extra cup, SSS/AAA -> 2
    small = ""
    if small_count in (1, 2):
        def small_cup(x: int) -> str:
            return (f'<svg x="{x}" y="35" width="65" height="65" viewBox="0 0 30 30" fill="{color}" '
                    f'xmlns="http://www.w3.org/2000/svg">{glyph}</svg>')
        small = (small_cup(68) if small_count == 1 else small_cup(7) + small_cup(68))
    return (f'{background}{small}'
            f'<defs><linearGradient id="{uid}" gradientTransform="rotate(45)">{stops}</linearGradient></defs>'
            f'<svg x="28" y="20" width="100" height="100" viewBox="0 0 30 30" fill="url(#{uid})" '
            f'xmlns="http://www.w3.org/2000/svg">{glyph}</svg>')


def card_svg(i: int, c: dict) -> str:
    x = i * (PANEL + MARGIN)
    uid = f"r{i}"
    ts = fit(c["title"], 13, PANEL - 8, 0.62)
    ns = fit(c["name"], 10.5, PANEL - 8, 0.6)
    ss = fit(c["sub"], 10, PANEL - 8, 0.6)
    bar_w = 80 * max(0.0, min(c["bar"], 1.0))
    bar = ""
    if bar_w >= 0.5:
        bar = (f'<rect id="{uid}-bar" x="15" y="101" rx="1" width="{bar_w:.2f}" height="3.2" '
               f'fill="{T["NEXT_RANK_BAR"]}"/>')
    return f"""
  <svg x="{x}" y="0" width="{PANEL}" height="{PANEL}" viewBox="0 0 {PANEL} {PANEL}" fill="none" xmlns="http://www.w3.org/2000/svg">
    <rect x="0.5" y="0.5" rx="4.5" width="{PANEL - 1}" height="{PANEL - 1}" stroke="#e1e4e8" fill="{T["BACKGROUND"]}"/>
    {trophy_icon(c["rank"], uid)}
    <text x="50%" y="18" text-anchor="middle" font-family="{FONT}" font-weight="bold" font-size="{ts:.2f}" fill="{T["TITLE"]}">{escape(c["title"])}</text>
    <text x="50%" y="85" text-anchor="middle" font-family="{FONT}" font-weight="bold" font-size="{ns:.2f}" fill="{T["TEXT"]}">{escape(c["name"])}</text>
    <text x="50%" y="97" text-anchor="middle" font-family="{FONT}" font-weight="bold" font-size="{ss:.2f}" fill="{T["TEXT"]}">{escape(c["sub"])}</text>
    <rect x="15" y="101" rx="1" width="80" height="3.2" opacity="0.3" fill="{T["NEXT_RANK_BAR"]}"/>
    {bar}
  </svg>"""


def build(cards: list[dict]) -> str:
    n = len(cards)
    width = n * PANEL + (n - 1) * MARGIN
    # The progress bars grow from 0 to their value when the image loads (same as the original widget).
    css = "".join(
        f"@keyframes r{i}g{{from{{width:0}}to{{width:{80 * max(0.0, min(c['bar'], 1.0)):.2f}px}}}}"
        f"#r{i}-bar{{animation:r{i}g 1s forwards ease-in-out}}"
        for i, c in enumerate(cards) if c["bar"] * 80 >= 0.5)
    desc = "; ".join(f"{c['title']}: {c['name']} ({c['sub']})" for c in cards)
    body = "".join(card_svg(i, c) for i, c in enumerate(cards))
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{PANEL}" viewBox="0 0 {width} {PANEL}" fill="none" role="img" aria-labelledby="t d">
  <title id="t">GitHub trophies for {escape(USER)}</title>
  <desc id="d">{escape(desc)}</desc>
  <style>{css}@media (prefers-reduced-motion:reduce){{rect[id$="-bar"]{{animation:none!important}}}}</style>{body}
</svg>
"""


# --------------------------------------------------------------------------- #
def main() -> None:
    args = sys.argv[1:]
    if "--from-json" in args:
        stats = json.loads(Path(args[args.index("--from-json") + 1]).read_text(encoding="utf-8"))
    else:
        stats = collect()
    if "--save-json" in args:
        Path(args[args.index("--save-json") + 1]).write_text(json.dumps(stats, indent=1), encoding="utf-8")

    cards = build_cards(stats)
    svg = build(cards)
    ET.fromstring(svg)  # fail loudly (before touching the file) if it is not well-formed XML
    out = (Path(args[args.index("--out") + 1]) if "--out" in args
           else Path(__file__).resolve().parent.parent / "assets" / "trophies.svg")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(svg, encoding="utf-8")
    print(f"wrote {out} ({len(svg) / 1024:.1f} KB) for @{USER}")
    for c in cards:
        print(f"  {c['title']:14} {c['name']:22} {c['sub']:12} {c['rank']:>7}  bar {c['bar']:.0%}")
    if stats.get("lang_names"):
        print("  languages:", ", ".join(stats["lang_names"]))


if __name__ == "__main__":
    sys.exit(main())
