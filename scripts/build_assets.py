#!/usr/bin/env python3
"""Builds the SVGs used by the profile README.

    python scripts/build_assets.py

Each image is written twice, -light and -dark, and the README picks one with
<picture> so it follows the visitor's GitHub theme. Backgrounds are transparent
so the type sits on the page. Fonts are subset and embedded (SIL OFL 1.1, see
fonts/). Cover art lives in covers/.

Style rule: no letter-spaced all-caps monospace labels. Every label is set in
the body sans, in normal case.
"""
import base64
import html
import io
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from PIL import Image

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "assets"

FONT_FILES = {
    "sans": HERE / "fonts/InstrumentSans-Regular.ttf",
    "bold": HERE / "fonts/InstrumentSans-Bold.ttf",
    "serif": HERE / "fonts/InstrumentSerif-Italic.ttf",
}
STACK = {
    "sans": "'p-sans','Instrument Sans',-apple-system,'Segoe UI',sans-serif",
    "bold": "'p-bold','Instrument Sans',-apple-system,'Segoe UI',sans-serif",
    "serif": "'p-serif','Instrument Serif',Georgia,serif",
}

# GitHub's own foreground / muted / border colours, plus one accent.
THEMES = {
    "dark": dict(fg="#e6edf3", muted="#8b949e", line="#30363d", accent="#ff7a45"),
    "light": dict(fg="#1f2328", muted="#59636e", line="#d1d9e0", accent="#cf4a12"),
}

_fonts = {}


def font(key):
    if key not in _fonts:
        _fonts[key] = TTFont(FONT_FILES[key])
    return _fonts[key]


def width(text, key, size, tracking=0.0):
    f = font(key)
    cmap, hmtx, upm = f.getBestCmap(), f["hmtx"], f["head"].unitsPerEm
    return sum(hmtx[cmap.get(ord(c), ".notdef")][0] for c in text) * size / upm + tracking * max(len(text) - 1, 0)


def wrap(text, key, size, max_w):
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if cur and width(trial, key, size) > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    return lines + ([cur] if cur else [])


class Svg:
    def __init__(self, w, h, label):
        self.w, self.h, self.label = w, h, label
        self.body = []
        self.used = {k: set() for k in FONT_FILES}

    def text(self, x, y, s, key, size, fill, anchor="start", tracking=0):
        self.used[key].update(s)
        ls = f' letter-spacing="{tracking}"' if tracking else ""
        self.body.append(f'<text x="{x:.1f}" y="{y:.1f}" font-family="{STACK[key]}" font-size="{size}" '
                         f'fill="{fill}" text-anchor="{anchor}"{ls}>{html.escape(s, quote=False)}</text>')

    def line(self, x1, y1, x2, y2, color):
        self.body.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="1"/>')

    def faces(self):
        out = []
        for key, chars in self.used.items():
            if not chars:
                continue
            f = TTFont(FONT_FILES[key])
            missing = sorted(c for c in chars if not c.isspace() and ord(c) not in f.getBestCmap())
            if missing:
                print(f"  ! {FONT_FILES[key].name} lacks {missing}")
            opts = subset.Options()
            opts.flavor = "woff"
            sub = subset.Subsetter(opts)
            sub.populate(text="".join(chars) + " ")
            sub.subset(f)
            buf = io.BytesIO()
            f.flavor = "woff"
            f.save(buf)
            data = base64.b64encode(buf.getvalue()).decode()
            out.append(f"@font-face{{font-family:'p-{key}';src:url(data:font/woff;base64,{data}) format('woff')}}")
        return out

    def save(self, name):
        css = "\n".join(self.faces())
        doc = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" '
               f'height="{self.h}" role="img" aria-label="{html.escape(self.label)}">\n'
               f'<title>{html.escape(self.label, quote=False)}</title>\n<style>\n{css}\n</style>\n'
               + "\n".join(self.body) + "\n</svg>\n")
        OUT.mkdir(exist_ok=True)
        (OUT / name).write_text(doc, encoding="utf-8")
        print(f"  {name:<34} {len(doc.encode()) / 1024:5.1f} KB")


# --------------------------------------------------------------------- header

def build_header(theme):
    t = THEMES[theme]
    W, H = 1200, 330
    s = Svg(W, H, "Kemal Yılmaz. Games, systems, interfaces.")

    size = 160
    while width("Kemal Yılmaz", "bold", size, -5) > W - 10:
        size -= 2
    s.text(-6, 128, "Kemal Yılmaz", "bold", size, t["fg"], tracking=-5)
    s.text(0, 198, "Games, systems, interfaces.", "serif", 54, t["muted"])

    s.line(0, 240.5, W, 240.5, t["line"])
    cols = [("Now", "Game developer, CNS Games"),
            ("Also", "Founder, Poppanda Interactive"),
            ("Studying", "MIS, Bandırma Onyedi Eylül")]
    vsize = 28
    while max(width(v, "sans", vsize) for _, v in cols) > 372:
        vsize -= 1
    for i, (label, value) in enumerate(cols):
        x = i * 400
        if i:
            s.line(x - 16.5, 240, x - 16.5, H, t["line"])
        s.text(x, 280, label, "sans", 21, t["muted"])
        s.text(x, 316, value, "sans", vsize, t["fg"])
    s.save(f"header-{theme}.svg")


# --------------------------------------------------------------------- work

def art(name, box_w, box_h, crop=None):
    """Cover image fitted to box_w x box_h (cropped to that ratio), as a data URI."""
    im = Image.open(HERE / "covers" / name).convert("RGB")
    if crop:
        im = im.crop(crop)
    w, h = im.size
    ratio = box_w / box_h
    if w / h > ratio:
        nw = round(h * ratio)
        im = im.crop(((w - nw) // 2, 0, (w + nw) // 2, h))
    else:
        nh = round(w / ratio)
        im = im.crop((0, (h - nh) // 2, w, (h + nh) // 2))
    scale = min(2, im.size[0] / box_w)  # never upscale past the source
    im = im.resize((round(box_w * max(scale, 1)), round(box_h * max(scale, 1))), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "WEBP", quality=84, method=6)
    return "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode()


# Material Icons "volunteer_activism" (round), Apache License 2.0
HEART_HAND = ("M3 11c-1.1 0-2 .9-2 2v7c0 1.1.9 2 2 2s2-.9 2-2v-7c0-1.1-.9-2-2-2zm7-5.7C10 3.45 11.45 2 13.3 2c1.04 0 "
              "2.05.49 2.7 1.25.65-.76 1.66-1.25 2.7-1.25C20.55 2 22 3.45 22 5.3c0 2.1-2.5 4.51-5.33 7.09a1 1 0 0 1-1.35 "
              "0C12.5 9.81 10 7.4 10 5.3M19.99 17h-6.83a.96.96 0 0 1-.33-.06l-1.47-.51a.49.49 0 0 1-.3-.63c.09-.26.38-.4"
              ".64-.3l1.12.43c.11.04.24.07.36.07h2.63c.65 0 1.18-.53 1.18-1.18 0-.49-.31-.93-.77-1.11L9.3 11.13c-.22-.09"
              "-.46-.13-.7-.13H7v9.02l6.37 1.81c.41.12.85.1 1.25-.05L22 19c0-1.11-.9-2-2.01-2z")


def yanindayim_logo(x, y, a):
    """The app's onboarding logo, redrawn from lib/features/onboarding/mode_selection_screen.dart."""
    k = a / 260  # the app draws it in a 340pt stack; the outer rings run off the tile like on the phone
    cx, cy = x + a / 2, y + a / 2
    icon = 108 * 0.85 * k
    return (
        f'<defs><linearGradient id="ybg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7DD896"/>'
        f'<stop offset=".5" stop-color="#5DCB7E"/><stop offset="1" stop-color="#42B468"/></linearGradient>'
        f'<linearGradient id="ydisc" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#0F5944"/>'
        f'<stop offset="1" stop-color="#063226"/></linearGradient></defs>'
        f'<clipPath id="ytile"><rect x="{x}" y="{y}" width="{a}" height="{a}"/></clipPath>'
        f'<g clip-path="url(#ytile)"><rect x="{x}" y="{y}" width="{a}" height="{a}" fill="url(#ybg)"/>'
        f'<circle cx="{cx}" cy="{cy}" r="{170 * k:.1f}" fill="#fff" fill-opacity=".18"/>'
        f'<circle cx="{cx}" cy="{cy}" r="{135 * k:.1f}" fill="#fff" fill-opacity=".32"/>'
        f'<circle cx="{cx}" cy="{cy + 7 * k:.1f}" r="{105 * k:.1f}" fill="#063226" fill-opacity=".25"/>'
        f'<circle cx="{cx}" cy="{cy}" r="{105 * k:.1f}" fill="url(#ydisc)" stroke="#fff" stroke-opacity=".25" stroke-width="{2.5 * k:.2f}"/>'
        f'<circle cx="{cx}" cy="{cy}" r="{108 * 1.18 / 2 * k:.1f}" fill="#fff" fill-opacity=".15"/>'
        f'<g transform="translate({cx - icon / 2:.2f},{cy - icon / 2:.2f}) scale({icon / 24:.4f})">'
        f'<path fill="#fff" d="{HEART_HAND}"/></g></g>'
    )


# "wide" cards show the full store art across the top; the others use a square tile.
WORK = [
    dict(slug="xenfonia", title="Xen'Fonia: Path of Fortune", wide=True,
         text="A trading and deckbuilding roguelite across nine kingdoms. I work on it at CNS Games.",
         meta="CNS Games · Unity, C#", cta="Wishlist on Steam →", art="xenfonia-header.jpg"),
    dict(slug="candy-a-holic-steam", title="Candy-a-Holic", wide=True,
         text="Survivors-style expeditions feed a cozy candy shop. My own PC game, demo in February 2027.",
         meta="Poppanda · Unity, C#", cta="Wishlist on Steam →", art="candy-cover.webp"),
    dict(slug="yanindayim", title="Yanındayım",
         text="An earthquake-response app that keeps working with no network: BLE beacons and on-device AI triage.",
         meta="AppJam 2026 · Flutter", cta="Source →", art=yanindayim_logo),
    dict(slug="pattern-rescue", title="Pattern Rescue",
         text="Wash a path through the dust and walk it once. Every level is solver-checked for one or two routes.",
         meta="Poppanda · Unity, C#", cta="Play →", art="pattern-rescue-icon-v2.webp"),
    dict(slug="wash-and-roll", title="Wash & Roll",
         text="Scrub a rug until the pattern shows, then dry it, roll it and hand it over.",
         meta="Poppanda · Three.js", cta="Play →", art="wash-and-roll-icon-v2.webp"),
    dict(slug="minibus-match", title="Minibus Match",
         text="Read the seat order and park whoever doesn't fit. Bots play every level before it ships.",
         meta="Poppanda · Unity, C#", cta="Play →", art="minibus-match-icon.webp"),
]

W, P = 600, 24
TITLE, BODY, LEAD = 34, 21, 28


def place_art(s, c, x, y, w, h):
    if callable(c["art"]):
        s.body.append(c["art"](x, y, w))
    else:
        s.body.append(f'<image x="{x}" y="{y}" width="{w}" height="{h}" preserveAspectRatio="xMidYMid slice" '
                      f'href="{art(c["art"], w, h)}"/>')


def footer(s, c, t, rule):
    s.line(P, rule + .5, W - P, rule + .5, t["line"])
    s.text(P, rule + 38, c["meta"], "sans", 19, t["muted"])
    s.text(W - P, rule + 38, c["cta"], "sans", 19, t["accent"], "end")


def build_wide(c, theme, body_lines):
    t = THEMES[theme]
    iw = W - 2 * P
    ih = round(iw * 215 / 460)  # Steam header ratio; both covers use it
    y_title = P + ih + 26 + TITLE
    rule = y_title + 14 + body_lines * LEAD
    H = rule + 58
    s = Svg(W, H, f'{c["title"]}. {c["text"]}')
    s.body.append(f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" fill="none" stroke="{t["line"]}"/>')
    place_art(s, c, P, P, iw, ih)
    s.text(P, y_title, c["title"], "bold", TITLE, t["fg"], tracking=-0.5)
    y = y_title + 8 + LEAD
    for ln in wrap(c["text"], "sans", BODY, iw):
        s.text(P, y, ln, "sans", BODY, t["muted"])
        y += LEAD
    footer(s, c, t, rule)
    s.save(f"card-{c['slug']}-{theme}.svg")


def build_square(c, theme):
    t = THEMES[theme]
    A = 168
    rule = P + A + P
    H = rule + 58
    s = Svg(W, H, f'{c["title"]}. {c["text"]}')
    s.body.append(f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" fill="none" stroke="{t["line"]}"/>')
    place_art(s, c, P, P, A, A)
    tx = P + A + 24
    maxw = W - P - tx
    y = P + 30
    for ln in wrap(c["title"], "bold", TITLE, maxw):
        s.text(tx, y, ln, "bold", TITLE, t["fg"], tracking=-0.5)
        y += TITLE + 4
    y += 8
    for ln in wrap(c["text"], "sans", BODY, maxw):
        s.text(tx, y, ln, "sans", BODY, t["muted"])
        y += LEAD
    if y - 20 > P + A:
        print(f"  ! text runs past the image on {c['slug']}")
    footer(s, c, t, rule)
    s.save(f"card-{c['slug']}-{theme}.svg")


if __name__ == "__main__":
    print("Building profile assets:")
    wide_lines = max(len(wrap(c["text"], "sans", BODY, W - 2 * P)) for c in WORK if c.get("wide"))
    for theme in THEMES:
        build_header(theme)
        for c in WORK:
            if c.get("wide"):
                build_wide(c, theme, wide_lines)
            else:
                build_square(c, theme)
