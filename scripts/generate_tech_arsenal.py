#!/usr/bin/env python3
"""
Generate assets/tech-arsenal.svg — the animated "Tech Arsenal" card used in README.md.

Why this exists: the README used to hot-link icons from third-party image hosts, and
those hosts go down (broken-image icons on the profile). This script bakes every logo
into ONE self-contained SVG that lives in the repo, so nothing can break remotely.

  * Logos come from Simple Icons (https://simpleicons.org, CC0 licensed). Only the raw
    path data is kept — it is validated to contain nothing but path commands.
  * Animation is pure CSS/SMIL (no JavaScript), which GitHub renders inside <img> tags.
  * `prefers-reduced-motion` turns all motion off.

Usage:   python scripts/generate_tech_arsenal.py
Edit the STACK table below to add/remove technologies, then re-run.
"""
from __future__ import annotations

import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

# --------------------------------------------------------------------------- #
# Content: (label, simple-icons slug(s), icon colour or (colour, colour2), accent)
# `accent` colours the tile border + glow; icon colour is the logo fill.
# --------------------------------------------------------------------------- #
WHITE = "#F0F6FC"
SOFT = "#9DB2D6"  # accent for logos that are white

STACK = [
    ("Languages", "5 languages", "#00D4FF", [
        ("C",          ["c"],          "#6FA8DC", None),
        ("C++",        ["cplusplus"],  "#4F9BDB", None),
        ("Python",     ["python"],     ("#4B8BBE", "#FFD43B"), "#5FA0D6"),
        ("JavaScript", ["javascript"], "#F7DF1E", None),
        ("TypeScript", ["typescript"], "#3A8DDE", None),
    ]),
    ("Frontend", "5 tools", "#A78BFA", [
        ("React",        ["react"],       "#61DAFB", None),
        ("Tailwind CSS", ["tailwindcss"], "#38BDF8", None),
        ("CSS3",         ["css", "css3"], "#33A9DC", None),
        ("HTML5",        ["html5"],       "#E34F26", None),
        ("Next.js",      ["nextdotjs"],   WHITE, SOFT),
    ]),
    ("Backend", "4 frameworks", "#34D399", [
        ("Flask",   ["flask"],     WHITE, SOFT),
        ("Django",  ["django"],    "#44B78B", None),
        ("FastAPI", ["fastapi"],   "#05A89A", None),
        ("Node.js", ["nodedotjs"], "#68A063", None),
    ]),
    ("Databases", "4 engines", "#FBBF24", [
        ("MongoDB",    ["mongodb"],    "#47A248", None),
        ("MySQL",      ["mysql"],      "#4A9FC9", None),
        ("PostgreSQL", ["postgresql"], "#5B84F0", None),
        ("Redis",      ["redis"],      "#FF4438", None),
    ]),
    ("DevOps", "7 tools", "#FB7185", [
        ("AWS",            ["amazonaws"],    "#FF9900", None),
        ("Docker",         ["docker"],       "#2496ED", None),
        ("Git",            ["git"],          "#F05032", None),
        ("Kubernetes",     ["kubernetes"],   "#4B83F5", None),
        ("Nginx",          ["nginx"],        "#1FB35A", None),
        ("GitHub Actions", ["githubactions"], "#2088FF", None),
        ("Kafka",          ["apachekafka"],  WHITE, SOFT),
    ]),
    ("BaaS", "backend as a service", "#60A5FA", [
        ("Firebase", ["firebase"], "#FFCA28", None),
        ("Netlify",  ["netlify"],  "#00C7B7", None),
        ("Supabase", ["supabase"], "#3ECF8E", None),
        ("Vercel",   ["vercel"],   WHITE, SOFT),
    ]),
]

# --------------------------------------------------------------------------- #
# Layout
# --------------------------------------------------------------------------- #
W = 980
HEADER_H = 46
ROW_TOP0 = 62
ROW_PITCH = 100
TILE_W, TILE_H, TILE_GAP = 100, 86, 8
AREA_X, AREA_W = 206, 748           # horizontal band the tiles are centred in
CARD_BG, TILE_BG = "#0B1120", "#0F1729"
FONT_UI = "'Segoe UI', system-ui, -apple-system, Roboto, Helvetica, Arial, sans-serif"
FONT_MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace"

PATH_OK = re.compile(r"^[0-9a-zA-Z.,\s\-+]+$")

# Each logo gets its own looping "personality" on top of the shared draw-in + glint.
# Keys are tile labels; anything missing falls back to a gentle "pulse".
MOTION = {
    "React": "m-spin",       "Kubernetes": "m-spinslow", "Kafka": "m-spinslow",
    "Docker": "m-rock",      "AWS": "m-rock",            "MongoDB": "m-rock",
    "Git": "m-wobble",       "HTML5": "m-wobble",        "CSS3": "m-wobble",   "MySQL": "m-wobble",
    "JavaScript": "m-hop",   "Supabase": "m-hop",        "TypeScript": "m-hop", "Vercel": "m-hop",
    "Redis": "m-pop",        "C": "m-pop",               "C++": "m-pop",
    "Flask": "m-pour",
    "Firebase": "m-flicker", "FastAPI": "m-flicker",
    "Tailwind CSS": "m-wave", "Netlify": "m-wave",
}


def fetch_icon(slugs: list[str]) -> str:
    """Return validated SVG path data for the first slug that resolves."""
    last = "no slug tried"
    for slug in slugs:
        url = f"https://cdn.jsdelivr.net/npm/simple-icons@latest/icons/{slug}.svg"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            text = urllib.request.urlopen(req, timeout=20).read().decode("utf-8")
            root = ET.fromstring(text)
            paths = [e.attrib["d"] for e in root.iter() if e.tag.endswith("path")]
            if root.attrib.get("viewBox") != "0 0 24 24":
                raise ValueError("unexpected viewBox")
            if not paths or not all(PATH_OK.match(p) for p in paths):
                raise ValueError("path data failed validation")
            return " ".join(paths)
        except Exception as exc:  # try the next slug
            last = f"{slug}: {exc}"
    raise SystemExit(f"Could not fetch icon ({last})")


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def build() -> str:
    total = sum(len(row[3]) for row in STACK)
    height = ROW_TOP0 + (len(STACK) - 1) * ROW_PITCH + TILE_H + 22

    defs: list[str] = []
    body: list[str] = []
    gradients: dict[str, tuple[str, str]] = {}

    # ---- header (terminal bar) ------------------------------------------- #
    cmd_x = 92
    prompt_w = 13 * 7.8
    cmd_w = 15 * 7.8
    typed_w = prompt_w + 7.8 + cmd_w
    steps = 28
    vals = ";".join(f"{typed_w * i / steps:.1f}" for i in range(steps + 1))
    status_w = 17 * 7.2
    dot_x = W - 28 - status_w - 12

    header = f"""
  <path d="M0 20 A20 20 0 0 1 20 0 H{W-20} A20 20 0 0 1 {W} 20 V{HEADER_H} H0 Z" fill="#111B30"/>
  <rect y="{HEADER_H-1}" width="{W}" height="1" fill="#1F2A44"/>
  <circle class="dot" cx="28" cy="23" r="6" fill="#FF5F57"/>
  <circle class="dot" cx="48" cy="23" r="6" fill="#FEBC2E" style="animation-delay:.25s"/>
  <circle class="dot" cx="68" cy="23" r="6" fill="#28C840" style="animation-delay:.5s"/>
  <clipPath id="typed"><rect x="{cmd_x}" y="10" width="0" height="26">
    <animate attributeName="width" values="{vals}" dur="1.7s" begin="0.4s" calcMode="discrete" fill="freeze"/>
  </rect></clipPath>
  <g clip-path="url(#typed)" font-family="{FONT_MONO}" font-size="13">
    <text x="{cmd_x}" y="28" fill="#3FB950" textLength="{prompt_w:.1f}" lengthAdjust="spacing">raunak@dev:~$</text>
    <text x="{cmd_x + prompt_w + 7.8:.1f}" y="28" fill="#C9D1D9" textLength="{cmd_w:.1f}" lengthAdjust="spacing">./load --stack</text>
  </g>
  <rect x="{cmd_x + typed_w + 5:.1f}" y="15" width="8" height="16" fill="#00D4FF" class="cursor"/>
  <circle class="live" cx="{dot_x:.1f}" cy="23" r="3.5" fill="#3FB950"/>
  <text x="{W-28}" y="27" text-anchor="end" font-family="{FONT_MONO}" font-size="12" fill="#8B949E" textLength="{status_w:.1f}" lengthAdjust="spacing">{total} modules loaded</text>"""

    # ---- rows ------------------------------------------------------------- #
    tile_index = 0
    for r, (title, sub, accent_row, techs) in enumerate(STACK):
        row_top = ROW_TOP0 + r * ROW_PITCH
        mid = row_top + TILE_H / 2

        if r:  # separator between rows
            sy = row_top - 7
            body.append(
                f'<line class="dash" x1="28" y1="{sy}" x2="{W-28}" y2="{sy}" stroke="#1F2A44" '
                f'stroke-width="1" stroke-dasharray="3 7"/>'
            )

        body.append(
            f'<rect class="bar" x="24" y="{mid-22:.1f}" width="3" height="44" rx="1.5" '
            f'fill="{accent_row}" style="animation-delay:{r*0.3:.2f}s"/>'
        )
        body.append(
            f'<text x="40" y="{mid-3:.1f}" font-family="{FONT_UI}" font-size="13" font-weight="700" '
            f'letter-spacing="1.6" fill="#E6EDF3">{esc(title.upper() if title != "BaaS" else "BaaS")}</text>'
        )
        body.append(
            f'<text x="40" y="{mid+15:.1f}" font-family="{FONT_MONO}" font-size="11" '
            f'fill="{accent_row}" fill-opacity=".85">{esc(sub)}</text>'
        )

        n = len(techs)
        row_w = n * TILE_W + (n - 1) * TILE_GAP
        x0 = AREA_X + (AREA_W - row_w) / 2

        for c, (label, slugs, fill, accent) in enumerate(techs):
            d = fetch_icon(slugs)
            accent = accent or (fill[0] if isinstance(fill, tuple) else fill)
            if isinstance(fill, tuple):
                gid = f"g{tile_index}"
                gradients[gid] = fill
                fill_ref = f"url(#{gid})"
            else:
                fill_ref = fill

            x = x0 + c * (TILE_W + TILE_GAP)
            enter_delay = 0.55 + tile_index * 0.055
            bob_delay = -((tile_index * 0.47) % 3.8)
            pulse_delay = -((tile_index * 0.61) % 3.4)
            icon_scale = 32 / 24
            ix = (TILE_W - 32) / 2
            motion = MOTION.get(label, "m-pulse")
            # The animated wrapper's origin is moved to this point (icon-box units), so every
            # rotate/scale pivots exactly there in all browsers — no transform-origin quirks.
            pivot = {"m-pour": 21, "m-flicker": 23}.get(motion, 12)
            draw_delay = enter_delay + 0.35
            glint_delay = enter_delay + 2.2 + (tile_index * 0.83) % 5.0
            motion_delay = enter_delay + 1.9 + (tile_index % 5) * 0.35
            # path is defined once; the visible icon and its glint-mask both <use> it
            defs.append(f'<path id="ic{tile_index}" pathLength="1" d="{d}"/>')
            defs.append(
                f'<mask id="m{tile_index}" maskUnits="userSpaceOnUse" x="0" y="0" width="24" height="24">'
                f'<use xlink:href="#ic{tile_index}" fill="#fff"/></mask>'
            )
            body.append(f"""
<g transform="translate({x:.1f},{row_top})"><g class="enter" style="animation-delay:{enter_delay:.2f}s"><g class="float" style="animation-delay:{bob_delay:.2f}s">
  <rect class="halo" x="6" y="10" width="{TILE_W-12}" height="{TILE_H-18}" rx="14" fill="{accent}" filter="url(#blur)" style="animation-delay:{pulse_delay:.2f}s"/>
  <rect width="{TILE_W}" height="{TILE_H}" rx="14" fill="{TILE_BG}" stroke="{accent}" stroke-opacity=".42" stroke-width="1.2"/>
  <rect width="{TILE_W}" height="{TILE_H}" rx="14" fill="url(#gloss)"/>
  <g transform="translate({ix:.1f},13) scale({icon_scale:.4f})"><g transform="translate(12,{pivot})"><g class="ic {motion}" style="animation-delay:{motion_delay:.2f}s"><g transform="translate(-12,-{pivot})">
    <use xlink:href="#ic{tile_index}" class="draw" fill="{fill_ref}" stroke="{accent}" stroke-width=".7" stroke-linejoin="round" style="animation-delay:{draw_delay:.2f}s"/>
    <g mask="url(#m{tile_index})"><rect class="glint" x="0" y="-6" width="7" height="36" fill="url(#glintG)" style="animation-delay:{glint_delay:.2f}s"/></g>
  </g></g></g></g>
  <text x="{TILE_W/2}" y="70" text-anchor="middle" font-family="{FONT_UI}" font-size="11.5" font-weight="600" fill="#C9D1D9">{esc(label)}</text>
</g></g></g>""")
            tile_index += 1

    for gid, (c1, c2) in gradients.items():
        defs.append(
            f'<linearGradient id="{gid}" x1="0" y1="0" x2="1" y2="1">'
            f'<stop offset="0.15" stop-color="{c1}"/><stop offset="0.9" stop-color="{c2}"/></linearGradient>'
        )

    css = """
    .enter{animation:rise .75s cubic-bezier(.2,.8,.2,1) both;transform-box:fill-box;transform-origin:center}
    .float{animation:bob 3.8s ease-in-out infinite;transform-box:fill-box;transform-origin:center}
    .halo{animation:pulse 3.4s ease-in-out infinite;opacity:.1}
    .bar{animation:barpulse 2.8s ease-in-out infinite}
    .dash{animation:march 2.2s linear infinite}
    .sheen{animation:sweep 8s ease-in-out 2.4s infinite}
    .draw{stroke-dasharray:1;stroke-dashoffset:0;stroke-opacity:0;fill-opacity:1;animation:draw 1.6s ease-in-out both}
    .glint{animation:glint 5s ease-in-out infinite}
    .m-spin{animation:spin 14s linear infinite}
    .m-spinslow{animation:spin 24s linear infinite}
    .m-pulse{animation:breathe 2.8s ease-in-out infinite}
    .m-hop{animation:hop 2.6s ease-in-out infinite}
    .m-rock{animation:rock 3.2s ease-in-out infinite}
    .m-wobble{animation:wobble 4.6s ease-in-out infinite}
    .m-pop{animation:pop 3.4s ease-in-out infinite}
    .m-pour{animation:pour 3.8s ease-in-out infinite}
    .m-flicker{animation:flicker 1.7s ease-in-out infinite}
    .m-wave{animation:wave 3s ease-in-out infinite}
    .cursor{animation:blink 1.05s steps(1) infinite}
    .live{animation:live 1.8s ease-in-out infinite}
    .dot{animation:live 3.2s ease-in-out infinite}
    @keyframes rise{from{opacity:0;transform:translateY(16px) scale(.9)}to{opacity:1;transform:translateY(0) scale(1)}}
    @keyframes bob{0%,100%{transform:translateY(0)}50%{transform:translateY(-3.5px)}}
    @keyframes pulse{0%,100%{opacity:.07}50%{opacity:.34}}
    @keyframes barpulse{0%,100%{opacity:.45}50%{opacity:1}}
    @keyframes march{to{stroke-dashoffset:-20}}
    @keyframes sweep{0%{transform:translateX(-260px) skewX(-18deg)}45%,100%{transform:translateX(1300px) skewX(-18deg)}}
    @keyframes blink{0%,49%{opacity:1}50%,100%{opacity:0}}
    @keyframes live{0%,100%{opacity:1}50%{opacity:.35}}
    @keyframes draw{0%{stroke-dashoffset:1;stroke-opacity:1;fill-opacity:0}55%{stroke-dashoffset:0;stroke-opacity:1;fill-opacity:0}80%{stroke-dashoffset:0;stroke-opacity:.9;fill-opacity:1}100%{stroke-dashoffset:0;stroke-opacity:0;fill-opacity:1}}
    @keyframes glint{0%{transform:translateX(-12px) skewX(-20deg)}28%,100%{transform:translateX(34px) skewX(-20deg)}}
    @keyframes spin{to{transform:rotate(360deg)}}
    @keyframes breathe{0%,100%{transform:scale(1)}50%{transform:scale(1.13)}}
    @keyframes hop{0%,55%,100%{transform:translateY(0) scale(1,1)}22%{transform:translateY(-3px) scale(.96,1.06)}38%{transform:translateY(0) scale(1.06,.94)}}
    @keyframes rock{0%,100%{transform:rotate(-6deg)}50%{transform:rotate(6deg)}}
    @keyframes wobble{0%,50%,100%{transform:rotate(0)}12%{transform:rotate(-13deg)}24%{transform:rotate(10deg)}36%{transform:rotate(-6deg)}44%{transform:rotate(3deg)}}
    @keyframes pop{0%,62%,100%{transform:scale(1,1)}72%{transform:scale(1.22,.82)}84%{transform:scale(.9,1.16)}93%{transform:scale(1.05,.97)}}
    @keyframes pour{0%,45%,100%{transform:rotate(0)}18%,32%{transform:rotate(-17deg)}}
    @keyframes flicker{0%,100%{transform:scale(1,1) rotate(0)}25%{transform:scale(.94,1.12) rotate(-3deg)}55%{transform:scale(1.04,.93) rotate(2.5deg)}80%{transform:scale(.98,1.07) rotate(-1.5deg)}}
    @keyframes wave{0%,100%{transform:translateX(-1.6px) skewX(-6deg)}50%{transform:translateX(1.6px) skewX(6deg)}}
    @media (prefers-reduced-motion:reduce){
      .enter,.float,.halo,.bar,.dash,.sheen,.cursor,.live,.dot,.draw,.glint,.ic{animation:none!important}
      .halo{opacity:.12}
      .glint{display:none}
    }"""

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{W}" height="{height}" viewBox="0 0 {W} {height}" role="img" aria-labelledby="t d">
  <title id="t">Tech Arsenal</title>
  <desc id="d">Raunak's tech stack: languages, frontend, backend, databases, DevOps and backend-as-a-service tools.</desc>
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#0C1226"/><stop offset="1" stop-color="{CARD_BG}"/></linearGradient>
    <linearGradient id="gloss" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#FFFFFF" stop-opacity=".07"/><stop offset=".55" stop-color="#FFFFFF" stop-opacity="0"/></linearGradient>
    <linearGradient id="sheenG" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#FFFFFF" stop-opacity="0"/><stop offset=".5" stop-color="#9FD8FF" stop-opacity=".09"/><stop offset="1" stop-color="#FFFFFF" stop-opacity="0"/></linearGradient>
    <linearGradient id="glintG" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#FFFFFF" stop-opacity="0"/><stop offset=".5" stop-color="#FFFFFF" stop-opacity=".95"/><stop offset="1" stop-color="#FFFFFF" stop-opacity="0"/></linearGradient>
    <linearGradient id="edge" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#00D4FF"/><stop offset=".5" stop-color="#8A2BE2"/><stop offset="1" stop-color="#00D4FF"/></linearGradient>
    <pattern id="dots" width="22" height="22" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1" fill="#2A3558" fill-opacity=".55"/></pattern>
    <filter id="blur" x="-40%" y="-40%" width="180%" height="180%"><feGaussianBlur stdDeviation="7"/></filter>
    <clipPath id="card"><rect width="{W}" height="{height}" rx="20"/></clipPath>
    {' '.join(defs)}
  </defs>
  <style>{css}
  </style>

  <g clip-path="url(#card)">
    <rect width="{W}" height="{height}" fill="url(#bg)"/>
    <rect width="{W}" height="{height}" fill="url(#dots)"/>
    {header}
    {''.join(body)}
    <rect class="sheen" x="0" y="0" width="200" height="{height}" fill="url(#sheenG)"/>
    <rect width="{W}" height="2" fill="url(#edge)" opacity=".9"/>
  </g>
  <rect x=".5" y=".5" width="{W-1}" height="{height-1}" rx="19.5" fill="none" stroke="#243052"/>
</svg>
"""
    return svg


def main() -> None:
    out = Path(__file__).resolve().parent.parent / "assets" / "tech-arsenal.svg"
    out.parent.mkdir(parents=True, exist_ok=True)
    svg = build()
    ET.fromstring(svg)  # fail loudly if the SVG is not well-formed XML
    out.write_text(svg, encoding="utf-8")
    print(f"wrote {out}  ({len(svg)/1024:.1f} KB)")


if __name__ == "__main__":
    sys.exit(main())
