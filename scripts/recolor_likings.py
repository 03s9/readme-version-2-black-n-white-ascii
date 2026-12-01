"""Fetch the AniList / Last.fm cards from the main profile repo and recolour them to black & white.

Run: python3 scripts/recolor_likings.py     (stdlib only)
Out: assets/likings-{anilist,music}.svg
shortcut: static copies; rerun to refresh the data (the main profile's workflow keeps the pink originals fresh).
"""
import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = "https://raw.githubusercontent.com/03s9/03s9/main/assets/generated/"
MAP = {"#FC3B7F": "#000000", "#0032A8": "#e8e8e8", "#FEF1CF": "#0d0d0d", "#333": "#555"}   # frame bg, ink/shadow, card, grooves
BW = '<filter id="bw"><feColorMatrix type="saturate" values="0"/></filter>'                # cover art -> grey

for name in ("anilist", "music"):
    s = urllib.request.urlopen(BASE + f"{name}.svg").read().decode()
    for a, b in MAP.items():
        s = re.sub(re.escape(a), b, s, flags=re.I)
    s = s.replace("<image ", '<image filter="url(#bw)" ')
    s = re.sub(r"(<svg[^>]*>)", r"\1" + BW, s, count=1)
    dst = ROOT / f"assets/likings-{name}.svg"
    dst.write_text(s, encoding="utf-8")
    print(dst.name, len(s) // 1024, "KB")
