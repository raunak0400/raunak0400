#!/usr/bin/env python3
"""
Generate assets/trophies.svg — a row of GitHub "trophy" cards for the profile README.

Why this exists: the public trophy widgets (github-profile-trophy and its mirrors) share one
GitHub API quota, so they regularly return errors and the README shows broken images. This
script computes the same kind of cards from your PUBLIC GitHub data and writes a plain SVG into
the repo (refreshed daily by .github/workflows/trophies.yml), so nothing can break remotely.

Ranks (C < B < A < AA < AAA < S < SS < SSS) use thresholds modelled on the trophy project's;
they are listed in TROPHIES below and are easy to change.

Standard library only. Set GITHUB_TOKEN to raise the API rate limit (the workflow does).
If any API call fails the existing SVG is left untouched and the script exits non-zero.

Usage:   python scripts/generate_trophies.py            # user defaults to raunak0400
         GH_USER=someone python scripts/generate_trophies.py
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape

USER = os.environ.get("GH_USER", "raunak0400")
TOKEN = os.environ.get("GITHUB_TOKEN")
API = "https://api.github.com"

# --------------------------------------------------------------------------- #
# Ranks, thresholds and names. Each metric: (label, unit, thresholds C..SSS, names C..SSS)
# --------------------------------------------------------------------------- #
RANKS = ["C", "B", "A", "AA", "AAA", "S", "SS", "SSS"]

TROPHIES = {
    "stars": ("Stars", "stars",
              [1, 10, 30, 50, 100, 200, 700, 2000],
              ["First Star", "Middle Star", "You are a Star", "High Star", "Super Star",
               "Stargazer", "High Stargazer", "Super Stargazer"]),
    "commits": ("Commits", "commits",
                [10, 50, 100, 200, 500, 1000, 2000, 4000],
                ["First Commit", "Middle Committer", "High Committer", "Hyper Committer",
                 "Ultra Committer", "Super Committer", "Deep Committer", "God Committer"]),
    "followers": ("Followers", "followers",
                  [1, 10, 20, 50, 100, 200, 400, 1000],
                  ["First Friend", "Many Friends", "Dynamic User", "Active User",
                   "Famous User", "Hyper Celebrity", "Ultra Celebrity", "Super Celebrity"]),
    "prs": ("Pull Requests", "PRs",
            [1, 10, 20, 50, 100, 200, 500, 1000],
            ["First Pull", "Middle Puller", "High Puller", "Hyper Puller",
             "Ultra Puller", "Super Puller", "Deep Puller", "God Puller"]),
    "repos": ("Repositories", "repos",
              [1, 10, 20, 30, 50, 80, 90, 100],
              ["First Repo", "Middle Creator", "High Creator", "Hyper Creator",
               "Ultra Creator", "Super Creator", "Deep Creator", "God Creator"]),
    "orgs": ("Organizations", "orgs",
             [1, 3, 5, 8, 12, 16, 20, 30],
             ["First Org", "Team Player", "Community Member", "Joiner",
              "Connector", "Networker", "Social Butterfly", "Community Legend"]),
    "langs": ("Languages", "languages",
              [1, 3, 4, 5, 6, 8, 10, 15],
              ["First Language", "Bilingual", "Polyglot", "Hyper Polyglot",
               "Ultra Polyglot", "Super Polyglot", "Deep Polyglot", "God Polyglot"]),
    "years": ("Experience", "years",
              [1, 2, 3, 4, 5, 7, 10, 15],
              ["Newcomer", "Learner", "Regular", "Experienced",
               "Veteran", "Seasoned", "Expert", "Legend"]),
}
ORDER = ["stars", "commits", "followers", "prs", "repos", "orgs", "langs", "years"]

# Trophy colours by tier: (light, dark) gradient stops.
TIER = {
    "SSS": ("#FFE27A", "#E0A100"), "SS": ("#FFD95E", "#D99A00"), "S": ("#FFCF45", "#CF8D00"),
    "AAA": ("#EEF3FB", "#A9B8D2"), "AA": ("#E2E9F5", "#9AAAC6"), "A": ("#D3DCEC", "#8A9BBA"),
    "B": ("#E3A66B", "#A2622F"), "C": ("#C98B58", "#7F4D28"),
}

# Card theme ("radical"-style dark, readable on both GitHub themes because it paints its own bg).
BG, SEP, LABEL, TEXT, VALUE = "#141321", "#2B2A45", "#FE428E", "#A9FEF7", "#FFFFFF"
FONT = "'Segoe UI', system-ui, -apple-system, Roboto, Helvetica, Arial, sans-serif"
CARD_W, CARD_H = 104, 140
CUP_SCALE = 1.3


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


def collect() -> dict[str, int]:
    user = get(f"/users/{USER}")
    repos = []
    page = 1
    while True:
        chunk = get(f"/users/{USER}/repos?per_page=100&type=owner&page={page}")
        repos += chunk
        if len(chunk) < 100:
            break
        page += 1
    created = datetime.fromisoformat(user["created_at"].replace("Z", "+00:00"))
    years = int((datetime.now(timezone.utc) - created).days // 365.25)
    return {
        "stars": sum(r["stargazers_count"] for r in repos),
        "commits": get(f"/search/commits?q=author:{USER}&per_page=1")["total_count"],
        "followers": user["followers"],
        "prs": get(f"/search/issues?q=author:{USER}+type:pr&per_page=1")["total_count"],
        "repos": user["public_repos"],
        "orgs": len(get(f"/users/{USER}/orgs?per_page=100")),
        "langs": len({r["language"] for r in repos if r["language"]}),
        "years": years,
    }


def rank_for(key: str, value: int) -> tuple[str, str, int | None]:
    """-> (rank letters, rank name, next threshold or None)"""
    _, _, limits, names = TROPHIES[key]
    idx = -1
    for i, lim in enumerate(limits):
        if value >= lim:
            idx = i
    if idx < 0:
        return "-", "Not yet", limits[0]
    return RANKS[idx], names[idx], (limits[idx + 1] if idx + 1 < len(limits) else None)


def cup(x: float, y: float, rank: str, idx: int) -> str:
    """A small trophy cup (48x48 grid) coloured by tier, with the rank letters on the bowl."""
    if rank == "-":
        light, dark = "#4A4866", "#34324F"
    else:
        light, dark = TIER[rank]
    gid = f"cup{idx}"   # unique per card
    size = 11 if len(rank) <= 2 else 9.5
    return f"""
  <g transform="translate({x:.1f},{y:.1f}) scale({CUP_SCALE})">
    <linearGradient id="{gid}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{light}"/><stop offset="1" stop-color="{dark}"/></linearGradient>
    <path d="M13 12H7.5c-1.4 0-2.5 1.1-2.5 2.5C5 20 9 24 14.5 24.6" fill="none" stroke="{dark}" stroke-width="2.6" stroke-linecap="round"/>
    <path d="M35 12h5.5c1.4 0 2.5 1.1 2.5 2.5C43 20 39 24 33.5 24.6" fill="none" stroke="{dark}" stroke-width="2.6" stroke-linecap="round"/>
    <path d="M11 6h26v13c0 7.2-5.8 13-13 13S11 26.200 11 19z" fill="url(#{gid})"/>
    <path d="M13.500 8.500h5c-1 9-.5 15 3.500 19.200C16.500 26 13.500 22 13.500 17z" fill="#fff" opacity=".22"/>
    <rect x="21.500" y="31" width="5" height="6.500" fill="{dark}"/>
    <rect x="15" y="37" width="18" height="5.500" rx="2" fill="url(#{gid})"/>
    <text x="24" y="{19.800 if len(rank) <= 2 else 19.400}" text-anchor="middle" font-family="{FONT}" font-size="{size}" font-weight="800" fill="{BG}">{escape(rank)}</text>
  </g>"""


def build(stats: dict[str, int]) -> str:
    n = len(ORDER)
    width, height = n * CARD_W, CARD_H
    parts, desc = [], []
    for i, key in enumerate(ORDER):
        label, unit, _, _ = TROPHIES[key]
        value = stats[key]
        rank, name, _next = rank_for(key, value)
        x0 = i * CARD_W
        cx = x0 + CARD_W / 2
        desc.append(f"{label}: {value} {unit} ({rank})")
        if i:
            parts.append(f'<rect x="{x0}" y="14" width="1" height="{height - 28}" fill="{SEP}"/>')
        parts.append(
            f'<text x="{cx}" y="24" text-anchor="middle" font-family="{FONT}" font-size="9.6" '
            f'font-weight="700" letter-spacing=".55" fill="{LABEL}">{escape(label.upper())}</text>'
        )
        parts.append(cup(cx - 24 * CUP_SCALE, 33, rank, i))
        parts.append(
            f'<text x="{cx}" y="109" text-anchor="middle" font-family="{FONT}" font-size="9.5" '
            f'fill="{TEXT}" opacity=".9">{escape(name)}</text>'
        )
        parts.append(
            f'<text x="{cx}" y="127" text-anchor="middle" font-family="{FONT}" font-size="12.5" '
            f'font-weight="700" fill="{VALUE}">{value:,} <tspan font-size="10" font-weight="500" '
            f'fill="{TEXT}" opacity=".8">{escape(unit)}</tspan></text>'
        )
    body = "\n  ".join(parts)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="t d">
  <title id="t">GitHub trophies for {escape(USER)}</title>
  <desc id="d">{escape("; ".join(desc))}</desc>
  <clipPath id="c"><rect width="{width}" height="{height}" rx="12"/></clipPath>
  <g clip-path="url(#c)">
  <rect width="{width}" height="{height}" fill="{BG}"/>
  {body}
  </g>
  <rect x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="11.5" fill="none" stroke="{SEP}"/>
</svg>
"""


def main() -> None:
    stats = collect()
    svg = build(stats)
    import xml.etree.ElementTree as ET
    ET.fromstring(svg)  # fail loudly (before touching the file) if it is not well-formed XML
    out = Path(__file__).resolve().parent.parent / "assets" / "trophies.svg"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(svg, encoding="utf-8")
    print(f"wrote {out} ({len(svg) / 1024:.1f} KB) for @{USER}")
    for key in ORDER:
        label, unit, _, _ = TROPHIES[key]
        rank, name, nxt = rank_for(key, stats[key])
        more = f"  (next rank at {nxt})" if nxt else "  (max rank)"
        print(f"  {label:14} {stats[key]:>6,} {unit:10} -> {rank:>3}  {name}{more}")


if __name__ == "__main__":
    sys.exit(main())
