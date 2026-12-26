#!/usr/bin/env python3
"""
Generate one small ANIMATED SVG per technology into assets/icons/<name>.svg.

These are used by the "My Tech Arsenal" tables in README.md (same layout as always,
just self-hosted icons). The old icons were hot-linked from third-party hosts that
went down; these live in the repo, so they can't break remotely.

Each file is ONLY the technology's original, official-colour logo (from the Devicon
project, MIT licensed — https://devicon.dev) on a transparent background, with a motion
that suits it: React spins, Docker rocks, Git wobbles, Redis pops, JS hops, ...
Every logo also pops in on load and floats gently so nothing sits frozen.

Dark mode: a few official logos are black / very dark (Flask, Kafka, Vercel, Next.js,
the "aws" lettering, Django ...). Light mode shows them in their original colours; when
the viewer's system is in dark mode they switch to a light variant so they stay visible
(see DARK / DEFAULT_FILL below).

Safety: fetched logos are re-built from a strict whitelist of shape tags/attributes
(no scripts, styles, images or external references). Pure CSS, no JavaScript, so it
renders inside <img> on GitHub. `prefers-reduced-motion` stops all motion.

Usage:   python scripts/generate_tech_icons.py
Edit ICONS below to add/remove a technology, then re-run.
"""
from __future__ import annotations

import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import quoteattr

LIGHT = "#f0f6fc"  # light logo colour used in dark mode

# (label, file name, devicon folder, devicon variant, motion)
ICONS = [
    # Languages
    ("C",              "c",              "cplusplus",         "original", "m-pop"),   # C++ hexagon minus the "++"
    ("C++",            "cpp",            "cplusplus",         "original", "m-wobble"),
    ("Python",         "python",         "python",            "original", "m-pulse"),
    ("JavaScript",     "javascript",     "javascript",        "original", "m-hop"),
    ("TypeScript",     "typescript",     "typescript",        "original", "m-hop"),
    # Frontend
    ("React",          "react",          "react",             "original", "m-spin"),
    ("Tailwind CSS",   "tailwindcss",    "tailwindcss",       "original", "m-wave"),
    ("CSS3",           "css3",           "css3",              "original", "m-wobble"),
    ("HTML5",          "html5",          "html5",             "original", "m-wobble"),
    ("Next.js",        "nextjs",         "nextjs",            "original", "m-flipx"),
    # Backend
    ("Flask",          "flask",          "flask",             "original", "m-pour"),
    ("Django",         "django",         "django",            "plain",    "m-pulse"),
    ("FastAPI",        "fastapi",        "fastapi",           "original", "m-zap"),
    ("Node.js",        "nodejs",         "nodejs",            "original", "m-turn"),
    # Databases
    ("MongoDB",        "mongodb",        "mongodb",           "original", "m-sway"),
    ("MySQL",          "mysql",          "mysql",             "original", "m-swim"),
    ("PostgreSQL",     "postgresql",     "postgresql",        "original", "m-nod"),
    ("Redis",          "redis",          "redis",             "original", "m-pulse"),
    # DevOps
    ("AWS",            "aws",            "amazonwebservices", "original", "m-pulse"),
    ("Docker",         "docker",         "docker",            "original", "m-bob"),
    ("Git",            "git",            "git",               "original", "m-turn"),
    ("Kubernetes",     "kubernetes",     "kubernetes",        "original", "m-pulse"),
    ("Nginx",          "nginx",          "nginx",             "original", "m-wobble"),
    ("GitHub Actions", "github-actions", "githubactions",     "original", "m-pulse"),
    ("Kafka",          "kafka",          "apachekafka",       "original", "m-spinslow"),
    # BaaS
    ("Firebase",       "firebase",       "firebase",          "original", "m-pulse"),
    ("Netlify",        "netlify",        "netlify",           "original", "m-pulse"),
    ("Supabase",       "supabase",       "supabase",          "original", "m-pulse"),
    ("Vercel",         "vercel",         "vercel",            "original", "m-turn"),
]

# Per-part animation: animate individual layers INSIDE a logo, on top of its whole-logo motion
# (only the Kubernetes wheel turns, Netlify's ticks orbit, the React nucleus beats, ...).
# Key = index path into the original artwork's element tree; value = (css class, pivot x,
# pivot y, animation-delay seconds). Indices are positions among an element's children in
# the Devicon file; gradient <defs> count as children too.
def _many(indexes, spec):
    return {(i,): spec for i in indexes}


PARTS = {
    "C":      {(3,): ("p-beat", 64, 64, 0)},                      # the white "C" inside the hexagon
    "C++":    {(3,): ("p-beat", 64, 64, 0)},
    "Python": {(2,): ("p-orbA", 64, 64, 0), (3,): ("p-orbB", 64, 64, 0), (5,): ("p-beat", 64, 119, 0)},
    "React":  {(0, 0): ("p-beat", 64, 64, 0)},                    # nucleus
    "CSS3":   _many((2, 3, 4, 5), ("p-beat", 64, 64, 0)),         # the "3"
    "HTML5":  _many((2, 3), ("p-beat", 64, 64, 0)),               # the "5"
    "Django": {(0,): ("p-hop", 47, 100, 0), (1,): ("p-hop", 92, 128, -0.6)},   # "d" and "j" take turns jumping
    "Redis":  {**_many((0, 1), ("p-bob", 64, 64, 0)),             # stacked layers flap one after another
               **_many((2, 3), ("p-bob", 64, 64, -0.25)),
               **_many((4, 5, 6, 7, 8, 9), ("p-bob", 64, 64, -0.5))},
    "AWS":    {(1,): ("p-smile", 64, 87, 0)},                     # the orange smile
    "Docker": _many((5, 6, 7, 8, 9, 10, 11), ("p-bob", 64, 64, 0)),   # containers bounce on the whale
    "Kubernetes":     {(1,): ("p-spin", 64, 64, 0)},              # only the helm wheel turns
    "GitHub Actions": {(1,): ("p-blink", 106, 110, 0)},           # the "running" dot
    "Firebase": {(0,): ("p-flameA", 64, 103, 0), (1,): ("p-flameB", 44, 103, -0.4),
                 (2,): ("p-flameC", 64, 128, -0.8)},
    "Netlify": {(1,): ("p-spin", 64, 64, 0), (0,): ("p-beat", 64, 64, 0)},   # ticks orbit, the "n" beats
    "Supabase": {(3,): ("p-splitA", 0, 0, 0), (1,): ("p-splitB", 0, 0, 0), (2,): ("p-splitB", 0, 0, 0)},
}

# Dark-mode-only colour swaps (original colour -> lighter colour), per logo. Applies to
# fill / stroke / stop-color. Light mode always shows the logo's original colours.
DARK = {
    "Flask":      {"#010101": LIGHT},
    "Kafka":      {"#231f20": LIGHT},
    "AWS":        {"#252f3e": "#ffffff"},   # the "aws" lettering; the orange smile is untouched
    "Django":     {"#092e20": "#44b78b"},   # Django's own light green for dark backgrounds
    "Netlify":    {"#014847": LIGHT},       # the "n"
    "MySQL":      {"#00618a": "#2fa4d9"},
    "PostgreSQL": {"#336791": "#6c9bd2"},
    "Next.js":    {"#ffffff": "#000000"},   # gradient stops of the "N" (circle flips to white below)
}
# Shapes that carry no colour of their own render black by default. (light colour, dark colour)
DEFAULT_FILL = {
    "Vercel":  ("#000000", LIGHT),
    "Next.js": ("#000000", LIGHT),          # the circle
}
# C has no hexagon logo in Devicon, but C++ does: keep its hexagon + the big "C" (first
# subpath of the white glyph) and drop the "++" subpaths.
KEEP_FIRST_SUBPATH = {"C": "#ffffff"}
# Devicon only has the "NGINX" wordmark; the recognisable hexagon-N mark comes from
# Simple Icons (CC0) in nginx's official green: label -> (simple-icons slug, colour).
SIMPLE = {"Nginx": ("nginx", "#009639")}

BOX = 128                         # Devicon artwork is drawn on a 128x128 grid
MARGIN = 16                       # room around the logo so motion never gets clipped
VIEW = BOX + 2 * MARGIN
# default whole-logo motion pivot is the centre (64, 64)
PIVOT = {"m-pour": (64, 112), "m-flicker": (64, 120), "m-sway": (64, 118), "m-nod": (64, 110)}

# ---- strict sanitiser ----------------------------------------------------- #
SHAPES = {"path", "circle", "ellipse", "rect", "polygon", "polyline", "line"}
TAGS = SHAPES | {"svg", "g", "defs", "linearGradient", "radialGradient", "stop", "clipPath"}
ATTRS = {
    "d", "fill", "fill-rule", "clip-rule", "fill-opacity", "stroke", "stroke-width", "stroke-linecap",
    "stroke-linejoin", "stroke-miterlimit", "stroke-opacity", "opacity", "transform", "cx", "cy", "r",
    "rx", "ry", "x", "y", "width", "height", "x1", "y1", "x2", "y2", "fx", "fy", "points", "offset",
    "stop-color", "stop-opacity", "gradientUnits", "gradientTransform", "spreadMethod", "id",
    "clip-path", "clipPathUnits", "href",
}
IGNORED = {"xmlns", "version", "viewBox", "enable-background", "preserveAspectRatio", "baseProfile"}
URL_REF = re.compile(r"url\(#([^)\s]+)\)")
PATH_OK = re.compile(r"^[0-9a-zA-Z.,\s\-+]+$")   # path data may contain nothing but path commands
COLOURED = {"fill", "stroke", "stop-color"}


def _local(name: str) -> str:
    return name.rsplit("}", 1)[-1]


def _hex(value: str) -> str:
    """Normalise #abc / #AABBCC to lowercase #aabbcc so colours can be compared."""
    v = value.strip().lower()
    if re.fullmatch(r"#[0-9a-f]{3}", v):
        v = "#" + "".join(c * 2 for c in v[1:])
    return v


class Themer:
    """Collects the dark-mode CSS rules (one tiny class per colour swap)."""

    def __init__(self) -> None:
        self.rules: dict[tuple[str, str], str] = {}

    def cls(self, prop: str, colour: str) -> str:
        key = (prop, colour)
        if key not in self.rules:
            self.rules[key] = f"d{len(self.rules)}"
        return self.rules[key]

    def css(self) -> str:
        if not self.rules:
            return ""
        body = "".join(f".{c}{{{p}:{col}}}" for (p, col), c in self.rules.items())
        return f"\n    @media (prefers-color-scheme:dark){{{body}}}"


def sanitise(svg_text: str, label: str, themer: Themer, keep_first: str | None = None) -> str:
    """Rebuild the logo's inner markup from a strict whitelist; ids are prefixed 'o_'."""
    root = ET.fromstring(svg_text)
    if _local(root.tag) != "svg":
        raise SystemExit(f"{label}: not an <svg>")
    if root.attrib.get("viewBox", "").split() != ["0", "0", str(BOX), str(BOX)]:
        raise SystemExit(f"{label}: unexpected viewBox {root.attrib.get('viewBox')}")
    dark = {_hex(k): v for k, v in DARK.get(label, {}).items()}

    def check(value: str, attr: str) -> str:
        low = value.strip()
        if attr == "href":
            if not low.startswith("#"):
                raise SystemExit(f"{label}: external href {value!r}")
            return "#o_" + low[1:]
        if any(bad in low.lower() for bad in ("javascript:", "http", "data:")):
            raise SystemExit(f"{label}: suspicious value {value!r}")
        if "url(" in low and not URL_REF.search(low):
            raise SystemExit(f"{label}: non-local url() {value!r}")
        return URL_REF.sub(lambda m: f"url(#o_{m.group(1)})", low)

    def dark_class(attr: str, value: str) -> str | None:
        if attr in COLOURED and _hex(value) in dark:
            return themer.cls(attr, dark[_hex(value)])
        return None

    parts = PARTS.get(label, {})

    def emit(el: ET.Element, path: tuple = ()) -> str:
        tag = _local(el.tag)
        if tag not in TAGS:
            raise SystemExit(f"{label}: disallowed element <{tag}>")
        attrs, classes = [], []
        for k, v in el.attrib.items():
            k = _local(k)
            if k in IGNORED or k.startswith("data-"):   # editor metadata, no effect on rendering
                continue
            if k not in ATTRS:
                raise SystemExit(f"{label}: disallowed attribute {k!r} on <{tag}>")
            v = ("o_" + v) if k == "id" else check(v, k)
            if k == "d" and keep_first and tag == "path" and _hex(el.attrib.get("fill", "")) == keep_first:
                v = re.split(r"(?<=[zZ])", v)[0]      # keep only the first subpath
            c = dark_class(k, v)
            if c:
                classes.append(c)
            attrs.append(f"{'xlink:href' if k == 'href' else k}={quoteattr(v)}")
        if classes:
            attrs.append(f'class="{" ".join(classes)}"')
        a = (" " + " ".join(attrs)) if attrs else ""
        inner = "".join(emit(c, path + (i,)) for i, c in enumerate(el))
        out = f"<{tag}{a}>{inner}</{tag}>" if inner else f"<{tag}{a}/>"
        if path in parts:                      # animate this layer on its own
            cls, px, py, delay = parts[path]
            out = around(out, cls, px, py, delay)
        return out

    body = "".join(emit(c, (i,)) for i, c in enumerate(root))
    if not body:
        raise SystemExit(f"{label}: empty logo")

    # Colour for shapes that have none of their own: either a themed default (Vercel,
    # Next.js circle) or a colour the artwork put on the root <svg fill="...">.
    wrap_fill = wrap_dark = None
    if label in DEFAULT_FILL:
        wrap_fill, wrap_dark = DEFAULT_FILL[label]
    elif "fill" in root.attrib:
        wrap_fill = check(root.attrib["fill"], "fill")
        wrap_dark = dark.get(_hex(wrap_fill))
    if wrap_fill:
        cls = f' class="{themer.cls("fill", wrap_dark)}"' if wrap_dark else ""
        return f'<g fill="{wrap_fill}"{cls}>{body}</g>'
    return body


def fetch_logo(folder: str, variant: str) -> str:
    url = f"https://cdn.jsdelivr.net/gh/devicons/devicon@latest/icons/{folder}/{folder}-{variant}.svg"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        return urllib.request.urlopen(req, timeout=20).read().decode("utf-8")
    except Exception as exc:
        raise SystemExit(f"Could not fetch {url}: {exc}")


def simple_logo(slug: str, colour: str, label: str) -> str:
    """Single-colour official mark from Simple Icons, scaled from its 24 grid to our 128 grid."""
    url = f"https://cdn.jsdelivr.net/npm/simple-icons@latest/icons/{slug}.svg"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        root = ET.fromstring(urllib.request.urlopen(req, timeout=20).read().decode("utf-8"))
    except Exception as exc:
        raise SystemExit(f"Could not fetch {url}: {exc}")
    paths = [e.attrib["d"] for e in root.iter() if _local(e.tag) == "path"]
    if root.attrib.get("viewBox") != "0 0 24 24" or not paths or not all(PATH_OK.match(p) for p in paths):
        raise SystemExit(f"{label}: Simple Icons path failed validation")
    return f'<g transform="scale({BOX / 24:.5f})"><path d="{" ".join(paths)}" fill="{colour}"/></g>'


CSS = """
    .enter{animation:enter .75s cubic-bezier(.2,.9,.25,1.15) both}
    .float{animation:float 2.8s ease-in-out infinite}
    /* whole-logo motions */
    .m-spin{animation:spin 9s linear infinite}
    .m-spinslow{animation:spin 14s linear infinite}
    .m-pulse{animation:breathe 1.8s ease-in-out infinite}
    .m-hop{animation:hop 1.3s ease-in-out infinite}
    .m-rock{animation:rock 2.2s ease-in-out infinite}
    .m-wobble{animation:wobble 2.4s ease-in-out infinite}
    .m-pop{animation:pop 1.9s ease-in-out infinite}
    .m-pour{animation:pour 2.4s ease-in-out infinite}
    .m-flicker{animation:flicker 1.1s ease-in-out infinite}
    .m-wave{animation:wave 2s ease-in-out infinite}
    .m-turn{animation:turn 3.2s ease-in-out infinite}
    .m-swim{animation:swim 2.4s ease-in-out infinite}
    .m-nod{animation:nod 2s ease-in-out infinite}
    .m-zap{animation:zap 1.6s ease-in-out infinite}
    .m-sway{animation:sway 2.4s ease-in-out infinite}
    .m-bob{animation:shipbob 2.6s ease-in-out infinite}
    .m-flipx{animation:flipx 3s ease-in-out infinite}
    /* motions of individual layers inside a logo */
    .p-beat{animation:beat 1.3s ease-in-out infinite}
    .p-spin{animation:spin 6s linear infinite}
    .p-orbA{animation:orb 2.6s ease-in-out infinite}
    .p-orbB{animation:orb 2.6s ease-in-out infinite reverse}
    .p-bob{animation:bob 1.5s ease-in-out infinite}
    .p-blink{animation:blink 1.2s ease-in-out infinite}
    .p-flameA{animation:flameA 1.3s ease-in-out infinite}
    .p-flameB{animation:flameB 1.1s ease-in-out infinite}
    .p-flameC{animation:flameC .9s ease-in-out infinite}
    .p-smile{animation:smile 1.8s ease-in-out infinite}
    .p-hop{animation:phop 1.2s ease-in-out infinite}
    .p-splitA{animation:splitA 2s ease-in-out infinite}
    .p-splitB{animation:splitB 2s ease-in-out infinite}
    @keyframes enter{0%{opacity:0;transform:scale(.4)}60%{opacity:1}100%{opacity:1;transform:scale(1)}}
    @keyframes float{0%,100%{transform:translateY(0)}50%{transform:translateY(-3px)}}
    @keyframes spin{to{transform:rotate(360deg)}}
    @keyframes breathe{0%,100%{transform:scale(1)}50%{transform:scale(1.12)}}
    @keyframes hop{0%,100%{transform:translateY(0) scale(1,1)}18%{transform:translateY(-12px) scale(.95,1.07)}34%{transform:translateY(0) scale(1.09,.91)}46%{transform:translateY(0) scale(.98,1.03)}60%{transform:translateY(0) scale(1,1)}}
    @keyframes rock{0%,100%{transform:rotate(-9deg)}50%{transform:rotate(9deg)}}
    @keyframes wobble{0%,100%{transform:rotate(0)}12%{transform:rotate(-13deg)}26%{transform:rotate(11deg)}40%{transform:rotate(-7deg)}54%{transform:rotate(3deg)}68%{transform:rotate(0)}}
    @keyframes pop{0%,100%{transform:scale(1,1)}25%{transform:scale(1.17,.84)}45%{transform:scale(.88,1.14)}65%{transform:scale(1.05,.97)}80%{transform:scale(1,1)}}
    @keyframes pour{0%,100%{transform:rotate(0)}20%,42%{transform:rotate(-19deg)}62%{transform:rotate(0)}}
    @keyframes flicker{0%,100%{transform:scale(1,1) rotate(0)}25%{transform:scale(.94,1.1) rotate(-3deg)}55%{transform:scale(1.04,.94) rotate(2.5deg)}80%{transform:scale(.98,1.06) rotate(-1.5deg)}}
    @keyframes wave{0%,100%{transform:translateX(-8px) skewX(-8deg)}50%{transform:translateX(8px) skewX(8deg)}}
    @keyframes turn{0%{transform:rotate(0)}50%,100%{transform:rotate(360deg)}}
    @keyframes swim{0%,100%{transform:translateY(2px) rotate(-9deg)}50%{transform:translateY(-8px) rotate(9deg)}}
    @keyframes nod{0%,100%{transform:rotate(-8deg) translateY(0)}50%{transform:rotate(8deg) translateY(-5px)}}
    @keyframes zap{0%,40%,100%{transform:scale(1);opacity:1}8%{transform:scale(1.18);opacity:1}16%{transform:scale(.96);opacity:.5}24%{transform:scale(1.13);opacity:1}32%{transform:scale(1);opacity:.75}}
    @keyframes sway{0%,100%{transform:rotate(-13deg)}50%{transform:rotate(13deg)}}
    @keyframes shipbob{0%,100%{transform:translateY(3px) rotate(-5deg)}50%{transform:translateY(-6px) rotate(5deg)}}
    @keyframes flipx{0%,45%,100%{transform:scaleX(1)}72%{transform:scaleX(.08)}}
    @keyframes beat{0%,100%{transform:scale(1)}50%{transform:scale(1.22)}}
    @keyframes orb{0%,100%{transform:rotate(-10deg)}50%{transform:rotate(10deg)}}
    @keyframes bob{0%,100%{transform:translateY(0)}50%{transform:translateY(-7px)}}
    @keyframes blink{0%,100%{opacity:1}50%{opacity:.15}}
    @keyframes flameA{0%,100%{transform:scale(1,1) skewX(0)}50%{transform:scale(1.05,1.09) skewX(-4deg)}}
    @keyframes flameB{0%,100%{transform:scale(1,1.06) skewX(3deg)}50%{transform:scale(.95,.94) skewX(-3deg)}}
    @keyframes flameC{0%,100%{transform:scale(.97,1)}50%{transform:scale(1.04,1.1) skewX(5deg)}}
    @keyframes smile{0%,100%{transform:translateY(0) scaleX(1)}50%{transform:translateY(5px) scaleX(.93)}}
    @keyframes phop{0%,100%{transform:translateY(0)}50%{transform:translateY(-8px)}}
    @keyframes splitA{0%,100%{transform:translate(0,0)}50%{transform:translate(-4px,-4px)}}
    @keyframes splitB{0%,100%{transform:translate(0,0)}50%{transform:translate(4px,4px)}}
    @media (prefers-reduced-motion:reduce){.enter,.float,.ic,[class^="p-"]{animation:none!important}}"""


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def around(inner: str, css_class: str, px: float, py: float, delay: float) -> str:
    """Wrap `inner` so `css_class`'s transform animation pivots exactly at (px, py) in every
    browser (the wrapper moves the origin there and back, so no transform-origin quirks)."""
    return (f'<g transform="translate({px},{py})"><g class="{css_class}" style="animation-delay:{delay:.2f}s">'
            f'<g transform="translate({-px},{-py})">{inner}</g></g></g>')


def build_icon(index: int, label: str, motion: str, logo: str, themer: Themer) -> str:
    px, py = PIVOT.get(motion, (64, 64))
    enter_delay = 0.1 + index * 0.05
    float_delay = -((index * 0.53) % 3.6)
    motion_delay = enter_delay + 0.9 + (index % 5) * 0.3

    art = around(logo, f"ic {motion}", px, py, motion_delay)
    art = around(art, "float", 64, 64, float_delay)
    art = around(art, "enter", 64, 64, enter_delay)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{BOX}" height="{BOX}" viewBox="{-MARGIN} {-MARGIN} {VIEW} {VIEW}" role="img" aria-label="{esc(label)}">
  <title>{esc(label)}</title>
  <style>{CSS}{themer.css()}
  </style>
  {art}
</svg>
"""


def main() -> None:
    out_dir = Path(__file__).resolve().parent.parent / "assets" / "icons"
    out_dir.mkdir(parents=True, exist_ok=True)
    for i, (label, name, folder, variant, motion) in enumerate(ICONS):
        themer = Themer()
        if label in SIMPLE:
            slug, colour = SIMPLE[label]
            logo, variant = simple_logo(slug, colour, label), "simple"
        else:
            logo = sanitise(fetch_logo(folder, variant), label, themer, KEEP_FIRST_SUBPATH.get(label))
        svg = build_icon(i, label, motion, logo, themer)
        ET.fromstring(svg)  # fail loudly if the result is not well-formed XML
        (out_dir / f"{name}.svg").write_text(svg, encoding="utf-8")
        print(f"  {name + '.svg':22} {len(svg)/1024:5.1f} KB  {variant:8} {motion}")
    print(f"wrote {len(ICONS)} icons to {out_dir}")


if __name__ == "__main__":
    sys.exit(main())
