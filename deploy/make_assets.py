#!/usr/bin/env python3
"""Regenerate the static images: social preview (og.png) and favicons. Needs Pillow (dev-only dependency).

  python3 deploy/make_assets.py
"""
import math
import os

from PIL import Image, ImageDraw, ImageFont

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "flightnoise", "static")
BG, FG, MUTED, RED, BLUE = (11, 18, 32), (230, 237, 247), (159, 176, 200), (229, 72, 77), (125, 211, 252)


def font(size, bold=False):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans%s.ttf" % ("-Bold" if bold else ""),
              "/usr/share/fonts/truetype/liberation/LiberationSans-%s.ttf" % ("Bold" if bold else "Regular")):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def radar(d, cx, cy, r):
    for k in (1, 2, 3):
        d.ellipse([cx - r * k // 3, cy - r * k // 3, cx + r * k // 3, cy + r * k // 3], outline=(43, 58, 82), width=3)
    d.line([cx - r, cy, cx + r, cy], fill=(43, 58, 82), width=2)
    d.line([cx, cy - r, cx, cy + r], fill=(43, 58, 82), width=2)
    d.rectangle([cx - 16, cy - 16, cx + 16, cy + 16], fill=(255, 255, 255))     # the hospital
    d.rectangle([cx - 4, cy - 12, cx + 4, cy + 12], fill=RED)
    d.rectangle([cx - 12, cy - 4, cx + 12, cy + 4], fill=RED)
    for ang, dist, col in ((35, .62, RED), (150, .8, (245, 166, 35)), (250, .45, BLUE)):
        x, y = cx + r * dist * math.cos(math.radians(ang)), cy - r * dist * math.sin(math.radians(ang))
        d.ellipse([x - 11, y - 11, x + 11, y + 11], fill=col)


def og():
    im = Image.new("RGB", (1200, 630), BG)
    d = ImageDraw.Draw(im)
    radar(d, 985, 315, 215)
    d.text((70, 110), "Ruído de aeronaves", font=font(30, True), fill=BLUE)
    for i, line in enumerate(("Hospital", "Florianópolis")):
        d.text((70, 170 + i * 90), line, font=font(78, True), fill=FG)
    d.text((70, 370), "Monitor em tempo real:", font=font(34), fill=MUTED)
    d.text((70, 420), "voos, dBA estimado e horas de incômodo", font=font(34), fill=MUTED)
    d.text((70, 540), "flight-noise-flp.tik.rocks", font=font(28, True), fill=FG)
    im.save(os.path.join(OUT, "og.png"), optimize=True)


def icons():
    im = Image.new("RGBA", (192, 192), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, 191, 191], 36, fill=BG)
    radar(d, 96, 96, 80)
    im.resize((48, 48), Image.LANCZOS).save(os.path.join(OUT, "favicon.ico"), sizes=[(48, 48)])
    im.save(os.path.join(OUT, "icon-192.png"), optimize=True)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    og()
    icons()
    print("wrote", sorted(os.listdir(OUT)))
