"""Animated ASCII SVGs (data rain, black & white). Pure SVG + CSS: runs inside GitHub's <img>, no JS.

Run: python3 scripts/gen_ascii_svg.py   (needs pillow + numpy)
Out: assets/rain-{stream,sword,portrait}.svg
Layers: static calibrated-glyph knight (one <text> per row) + per-column falling streams (CSS translateY).
shortcut: every column rains; tail <=16 glyphs, <=130KB/file; reduce COLS_RAIN density if GitHub chokes.
"""
import random
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np
from PIL import Image

from gen_ascii_knight import CHARS, CONTRAST, EXPOSURE, LEVELS, LONG, ROOT, SOURCES, ASSETS, build_atlas, delin, lin, load_source

CW = 4.0  # SVG units per cell column; row height = CW * 1.9
RAMP = " .:-=+*#%@"


def knight_rows(path):
    glyphs, pick = build_atlas()
    sw, sh = Image.open(path).size
    k = LONG / max(sw, sh)
    W, H = round(sw * k), round(sh * k)
    cols, rows = int(W // 7), int(H // (7 * 1.9))
    src = load_source(path, W, H)
    small = np.asarray(Image.fromarray((src * 255).astype(np.uint8)).resize((cols, rows), Image.BOX), np.float32) / 255
    lum = lin(small) @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    lum = np.clip(np.clip((delin(lum) - 0.5) * CONTRAST + 0.5, 0, 1) * EXPOSURE, 0, 1)
    idx = np.clip((lum * (LEVELS - 1) + 0.5).astype(int), 0, LEVELS - 1)
    ramp = [CHARS[i] for i in pick]
    return ["".join(ramp[v] for v in row) for row in idx], cols, rows


def build(path, seed):
    rnd = random.Random(seed)
    lines, cols, rows = knight_rows(path)
    ch = CW * 1.9
    w, h = cols * CW, rows * ch
    fs = ch * 0.88
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:g} {h:.1f}" width="{w:g}" height="{h:.0f}" role="img" aria-label="Cavaleiro em ASCII preto e branco sob chuva de dados">',
           f'<style>text{{font:{fs:.2f}px ui-monospace,Menlo,Consolas,monospace;fill:#fff;white-space:pre}}'
           f'.k{{opacity:.5}}.c{{animation:f linear infinite}}'
           f'@keyframes f{{to{{transform:translateY({h + 16 * ch:.0f}px)}}}}'
           '@media(prefers-reduced-motion:reduce){.c{animation:none}}</style>',
           f'<rect width="100%" height="100%" fill="#000"/><g class="k" xml:space="preserve">']
    for r, line in enumerate(lines):
        out.append(f'<text y="{(r + 1) * ch:.1f}" textLength="{w:g}" lengthAdjust="spacing">{escape(line)}</text>')
    out.append("</g>")
    for c in range(cols):
        n = rnd.randint(7, 16)
        dur = rnd.uniform(3.5, 8)
        spans = "".join(
            f'<tspan x="{(c + .5) * CW:.1f}" dy="{ch:.1f}"{" fill-opacity=\"1\"" if i >= n - 2 else ""}>{escape(rnd.choice(RAMP[3:]) if i < n - 1 else "@")}</tspan>'
            for i in range(n)
        )
        out.append(f'<g class="c" style="animation-duration:{dur:.1f}s;animation-delay:-{rnd.uniform(0, dur):.1f}s">'
                   f'<text y="{-n * ch:.1f}" text-anchor="middle" fill-opacity=".45">{spans}</text></g>')
    out.append("</svg>")
    return "".join(out)


def main():
    dst = ROOT / "assets"
    for i, (name, f) in enumerate(SOURCES.items()):
        svg = build(ASSETS / f, i)
        (dst / f"rain-{name}.svg").write_text(svg, encoding="utf-8")
        print(name, len(svg) // 1024, "KB")


if __name__ == "__main__":
    main()
