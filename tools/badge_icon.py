#!/usr/bin/env python3
"""Rewrites the version strip of pantau's launcher icon.

The picture above the strip is kept as it is; only the bottom strip (76%..100%
of the height, same as the other com.vanipy.* apps) is redrawn with the given
version. Run it with the release version BEFORE every release:
    pip install pillow==12.3.0
    python3 tools/badge_icon.py 0.1.3
Deterministic and pinned (Pillow 12.3.0, DejaVu Sans Bold in tools/fonts).
"""
import hashlib
import os
import re
import sys

import PIL
from PIL import Image, ImageDraw, ImageFont

PILLOW_PIN = "12.3.0"
HERE = os.path.dirname(os.path.abspath(__file__))
FONT_PATH = os.path.join(HERE, "fonts", "DejaVuSans-Bold.ttf")
FONT_SHA256 = "d1c3ff99f1e1ce1827a33efd4dad81f40babda06bff9e43bd7591c86662a287b"
ICON = os.path.join(HERE, "..", "mobile", "src", "main", "res", "drawable", "ic_launcher.png")
S = 768          # draw the text large, then scale down
STRIP_TOP = 0.76
TEXT_SIZE = 0.115
STRIP = (255, 255, 255, 255)
TEXT = (30, 40, 90, 255)   # the navy of the picture's background

if PIL.__version__ != PILLOW_PIN:
    sys.exit("Pillow %s required, found %s" % (PILLOW_PIN, PIL.__version__))
if len(sys.argv) != 2 or not re.fullmatch(r"\d+\.\d+\.\d+", sys.argv[1]):
    sys.exit("usage: badge_icon.py X.Y.Z")
if hashlib.sha256(open(FONT_PATH, "rb").read()).hexdigest() != FONT_SHA256:
    sys.exit("unexpected font file")

icon = Image.open(ICON).convert("RGBA")
w, h = icon.size
assert (w, h) == (192, 192), icon.size
y0 = int(h * STRIP_TOP)
# strip background: keep the icon's own rounded-corner alpha
alpha = icon.getchannel("A")
strip = Image.new("RGBA", (w, h - y0), STRIP)
strip.putalpha(alpha.crop((0, y0, w, h)))
icon.paste(strip, (0, y0))
# text, drawn large and scaled down
layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
f = ImageFont.truetype(FONT_PATH, int(S * TEXT_SIZE))
ImageDraw.Draw(layer).text((S / 2, S * (STRIP_TOP + 1) / 2), sys.argv[1], font=f, fill=TEXT, anchor="mm")
icon.alpha_composite(layer.resize((w, h), Image.LANCZOS))
icon.save(ICON, optimize=True)
print("wrote launcher strip for", sys.argv[1])
