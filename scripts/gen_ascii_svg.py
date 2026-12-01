"""Animated ASCII SVGs (data rain, source-coloured density ASCII on black paper). Pure SVG + CSS: runs inside GitHub's <img>, no JS.

Run: python3 scripts/gen_ascii_svg.py   (needs pillow + numpy)
Out: assets/rain-{stream,sword,portrait}.svg
Layers: static calibrated-glyph knight (rasterised PNG, embedded) + per-column falling streams (CSS translateY).
shortcut: PNG base at 2x, stream every STRIDE columns; raise STRIDE if still janky.
"""
import base64
import io
import random
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from gen_ascii_knight import CHARS, CONTRAST, EXPOSURE, LEVELS, LONG, ROOT, SOURCES, ASSETS, FONT, build_atlas, delin, lin, load_source

CW = 4.0  # SVG units per cell column; row height = CW * 1.9
RAMP = " .:-=+*#%@"
GAIN = 2.2  # ink colour gain on the source colour
STRIDE = 3  # one stream every 3rd column (was every column: ~3x fewer animated nodes)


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
    return ["".join(ramp[v] for v in row) for row in idx], cols, rows, small


def base_png(lines, cols, rows, rgb):
    """Knight layer rasterised once (2x) so the browser does not re-lay-out ~22k glyphs every animation frame."""
    sc, ch = 2, CW * 1.9
    im = Image.new("RGB", (round(cols * CW * sc), round(rows * ch * sc)), 0)
    d, f = ImageDraw.Draw(im), ImageFont.truetype(FONT, round(ch * 0.88 * sc))
    for r, line in enumerate(lines):
        for c, g in enumerate(line):
            if g != " ":
                col = tuple(int(255 * min(1, v * GAIN)) for v in rgb[r, c])  # source colour of the cell, box-reduced
                d.text(((c + .5) * CW * sc, (r + .5) * ch * sc), g, font=f, fill=col, anchor="mm")
    buf = io.BytesIO()
    im.quantize(64, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(buf, "PNG", optimize=True)
    return base64.b64encode(buf.getvalue()).decode()


def build(path, seed):
    rnd = random.Random(seed)
    lines, cols, rows, rgb = knight_rows(path)
    ch = CW * 1.9
    w, h = cols * CW, rows * ch
    fs = ch * 0.88
    bg, ink = "#000", "#fff"  # paper #000000; falling streams stay white
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 {w:g} {h:.1f}" width="{w:g}" height="{h:.0f}" role="img" aria-label="Cavaleiro em ASCII colorido sob chuva de dados">',
           f'<style>text{{font:{fs:.2f}px ui-monospace,Menlo,Consolas,monospace;fill:{ink}}}'
           f'.c{{animation:f linear infinite}}'
           f'@keyframes f{{to{{transform:translateY({h + 14 * ch:.0f}px)}}}}'
           '@media(prefers-reduced-motion:reduce){.c{animation:none}}</style>',
           f'<rect width="100%" height="100%" fill="{bg}"/>',
           f'<image width="{w:g}" height="{h:.1f}" href="data:image/png;base64,{base_png(lines, cols, rows, rgb)}"/>']
    for c in range(1, cols, STRIDE):
        n = rnd.randint(7, 14)
        dur = rnd.uniform(3.5, 8)
        spans = "".join(
            f'<tspan x="{(c + .5) * CW:.1f}" dy="{ch:.1f}"{" fill-opacity=\"1\"" if i >= n - 2 else ""}>{escape(rnd.choice(RAMP[3:]) if i < n - 1 else "@")}</tspan>'
            for i in range(n)
        )
        out.append(f'<g class="c" style="animation-duration:{dur:.1f}s;animation-delay:-{rnd.uniform(0, dur):.1f}s">'
                   f'<text y="{-n * ch:.1f}" text-anchor="middle" fill-opacity=".55">{spans}</text></g>')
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
