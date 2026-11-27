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

def art(name, crop, box):
    im = Image.open(HERE / "covers" / name).convert("RGBA")
    if crop:
        im = im.crop(crop)
    w, h = im.size
    side = min(w, h)
    im = im.crop(((w - side) // 2, (h - side) // 2, (w + side) // 2, (h + side) // 2)).resize((box * 2, box * 2), Image.LANCZOS)
    base = Image.new("RGBA", im.size, (255, 255, 255, 255))
    base.alpha_composite(im)
    buf = io.BytesIO()
    base.convert("RGB").save(buf, "WEBP", quality=82, method=6)
    return "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode()


WORK = [
    dict(slug="xenfonia", title="Xen'Fonia",
         text="Path of Fortune: a trading and deckbuilding roguelite across nine kingdoms. I work on it at CNS Games.",
         meta="CNS Games · Unity, C#", cta="Wishlist on Steam →", art=("xf-ss2.jpg", (480, 140, 1440, 1080))),
    dict(slug="candy-a-holic", title="Candy-a-Holic",
         text="Survivors-style expeditions feed a cozy candy shop. My own PC game, demo in February 2027.",
         meta="Poppanda · Unity, C#", cta="poppanda.net →", art=("candy-cover.webp", (1140, 20, 1833, 713))),
    dict(slug="yanindayim", title="Yanındayım",
         text="An earthquake-response app that keeps working with no network: BLE beacons and on-device AI triage.",
         meta="AppJam 2026 · Flutter", cta="Source →", art=("yanindayim-icon.png", (380, 300, 1220, 1140))),
    dict(slug="pattern-rescue", title="Pattern Rescue",
         text="Wash a path through the dust and walk it once. Every level is solver-checked for one or two routes.",
         meta="Poppanda · Unity, C#", cta="Play →", art=("pattern-rescue-icon-v2.webp", None)),
    dict(slug="wash-and-roll", title="Wash & Roll",
         text="Scrub a rug until the pattern shows, then dry it, roll it and hand it over.",
         meta="Poppanda · Three.js", cta="Play →", art=("wash-and-roll-icon-v2.webp", None)),
    dict(slug="minibus-match", title="Minibus Match",
         text="Read the seat order and park whoever doesn't fit. Bots play every level before it ships.",
         meta="Poppanda · Unity, C#", cta="Play →", art=("minibus-match-icon.webp", None)),
]


def build_card(c, theme, cache={}):
    t = THEMES[theme]
    W, A, P = 600, 168, 24
    rule = P + A + P
    H = rule + 58
    s = Svg(W, H, f'{c["title"]}. {c["text"]}')
    s.body.append(f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" fill="none" stroke="{t["line"]}"/>')

    key = c["art"][0]
    if key not in cache:
        cache[key] = art(*c["art"], A)
    s.body.append(f'<image x="{P}" y="{P}" width="{A}" height="{A}" href="{cache[key]}"/>')

    tx = P + A + 24
    maxw = W - P - tx
    size = 34
    title = wrap(c["title"], "bold", size, maxw)
    if len(title) > 1:
        size = 30
        title = wrap(c["title"], "bold", size, maxw)
    y = P + 30
    for ln in title:
        s.text(tx, y, ln, "bold", size, t["fg"], tracking=-0.5)
        y += size + 4
    y += 8
    for ln in wrap(c["text"], "sans", 21, maxw):
        s.text(tx, y, ln, "sans", 21, t["muted"])
        y += 28
    if y - 20 > P + A:
        print(f"  ! text runs past the image on {c['slug']}")

    s.line(P, rule + .5, W - P, rule + .5, t["line"])
    s.text(P, rule + 38, c["meta"], "sans", 19, t["muted"])
    s.text(W - P, rule + 38, c["cta"], "sans", 19, t["accent"], "end")
    s.save(f"card-{c['slug']}-{theme}.svg")


if __name__ == "__main__":
    print("Building profile assets:")
    for theme in THEMES:
        build_header(theme)
        for c in WORK:
            build_card(c, theme)
