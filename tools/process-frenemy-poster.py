#!/usr/bin/env python3
"""Turn the typographic Frenemy poster into a transparent book-ink plate.

Usage:
    tools/process-frenemy-poster.py SOURCE OUTPUT

This is a special path, separate from the normal line-art cut-out:

* the figure is made of solid lettering, so the mask comes from luminance
  rather than the local-paper subtraction used for the drawings;
* a convex hull around the dark figure keeps the source's paper vignette from
  becoming a visible frame;
* the orange face and hand get a light tonal pass so they do not disappear
  into the page;
* a small paper-only stain at the lower right is painted out before masking.

The geometry constants below are tied to the 600x900 source. Replace the
source with a different-size poster only after updating them and rechecking the
crop.
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

INK = (44, 24, 16)            # #2c1810, the book ink
PAPER_FILL = (238, 228, 210)  # cleanup tone; the mask removes it
LO, HI = 0.45, 0.62           # luminance -> alpha ramp
SKIN_FLOOR, SKIN_SLOPE = 0.10, 0.90


def convex_hull(points):
    """Andrew's monotone chain."""
    points = sorted(set(points))

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower = []
    for p in points:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)

    upper = []
    for p in reversed(points):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)

    return lower[:-1] + upper[:-1]


def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: tools/process-frenemy-poster.py SOURCE OUTPUT")

    src = Path(sys.argv[1])
    out = Path(sys.argv[2])

    im = Image.open(src).convert("RGB")
    width, height = im.size
    if (width, height) != (600, 900):
        raise SystemExit(
            f"{src} is {width}x{height}; the poster cleanup/hull coordinates "
            "are written for the 600x900 source"
        )

    # Remove the paper-only stain on the lower right. It sits outside the boot
    # and never covers lettering.
    draw = ImageDraw.Draw(im)
    draw.rectangle((552, 565, width - 1, height - 1), fill=PAPER_FILL)

    # Convex hull of the dark figure, ignoring the vignetted outer border.
    pixels = im.load()
    dark = []
    for y in range(20, 870):
        for x in range(20, 580):
            r, g, b = pixels[x, y]
            if 0.299 * r + 0.587 * g + 0.114 * b < 75:
                dark.append((x, y))

    hull_mask = Image.new("L", (width, height), 0)
    ImageDraw.Draw(hull_mask).polygon(convex_hull(dark), fill=255)
    hull_mask = hull_mask.filter(ImageFilter.MaxFilter(17))  # grow about 8px
    hull = hull_mask.load()

    # Luminance alpha, then a separate low-tone pass for the orange face and
    # hand. The skin pass uses a steeper curve than the body lettering so the
    # face keeps a little modelling instead of becoming a flat silhouette.
    alpha = Image.new("L", (width, height), 0)
    a_pixels = alpha.load()
    for y in range(height):
        for x in range(width):
            r, g, b = pixels[x, y]
            lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0

            a = max(0.0, min(1.0, (HI - lum) / (HI - LO)))

            mx, mn = max(r, g, b), min(r, g, b)
            sat = (mx - mn) / mx if mx else 0.0
            if r > g > b and sat > 0.24 and lum > 0.40:
                skin = SKIN_FLOOR + SKIN_SLOPE * max(
                    0.0, min(1.0, (0.78 - lum) / 0.38)
                )
                a = max(a, min(1.0, skin))

            a_pixels[x, y] = int(round(a * (hull[x, y] / 255.0) * 255))

    plate = Image.new("RGBA", (width, height), INK + (0,))
    plate.putalpha(alpha)

    # Match the normal plates: crop to the ink and add a 16px transparent
    # margin. The source is under the 1400px cap, so there is no upscaling.
    bbox = alpha.getbbox()
    if bbox:
        plate = plate.crop(bbox)

    framed = Image.new(
        "RGBA", (plate.width + 32, plate.height + 32), (0, 0, 0, 0)
    )
    framed.alpha_composite(plate, (16, 16))

    out.parent.mkdir(parents=True, exist_ok=True)
    framed.save(out, "WEBP", lossless=True, method=6)
    print(f"{out} {framed.width}x{framed.height}")


if __name__ == "__main__":
    main()
