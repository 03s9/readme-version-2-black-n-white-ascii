"""Cell-grid PNGs (1 pixel = 1 ASCII cell, cell aspect 1.9) for the knights Pages site.

Run: python3 scripts/gen_knights_site_data.py   (pillow + numpy)
Out: docs/knights/k-{stream,sword,portrait}.png  (low-res colour per cell, shadows lifted so dark sources reach the ramp)
"""
import numpy as np
from PIL import Image

from gen_ascii_knight import ASSETS, ROOT, SOURCES

COLS = {"stream": 340, "sword": 320, "portrait": 210}
OUT = ROOT / "docs/knights"

for name, f in SOURCES.items():
    im = Image.open(ASSETS / f).convert("RGB")
    cols = COLS[name]
    rows = round(cols * im.height / im.width / 1.9)
    a = np.asarray(im.resize((cols, rows), Image.BOX), np.float32) / 255
    g = a @ np.array([.299, .587, .114], np.float32)
    gain = float(np.clip(0.85 / max(np.percentile(g, 97), 1e-3), 1, 4))
    out = (np.clip(a * gain, 0, 1) ** 0.6 * 255 + .5).astype(np.uint8)
    Image.fromarray(out).save(OUT / f"k-{name}.png", optimize=True)
    print(name, f"{cols}x{rows}", f"gain {gain:.2f}", (OUT / f"k-{name}.png").stat().st_size // 1024, "KB")
