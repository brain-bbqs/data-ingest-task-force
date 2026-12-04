#!/usr/bin/env python3
"""Generate the ASH logo (option C): the EMBER flame resting in a bed of ash shards.

The EMBER flame is not redrawn. The script embeds the official PNG
(frontend/public/ember-logo.png in aplbrain/bbqs-ember-web) in the SVG,
so the output is one self-contained file.

Usage:
    python make_ash_logo.py ember-logo.png                 # writes ash-logo.svg
    python make_ash_logo.py ember-logo.png -o ash-dark.svg --background "#17171A"
    python make_ash_logo.py ember-logo.png --scale 0.45
    python make_ash_logo.py ember-logo.png --padding 1     # square frame

Standard library only.
"""

import argparse
import base64
import pathlib
import struct

# The mark is drawn on a 120-unit grid.
# Ash base: five faceted shards, left to right, as (points, fill).
SHARDS = [
    ([(10, 96), (30, 78), (38, 90), (26, 114), (16, 114)], "#A19E98"),
    ([(38, 90), (50, 100), (46, 114), (26, 114)], "#77746F"),
    ([(50, 100), (70, 100), (74, 114), (46, 114)], "#5E5C5C"),
    ([(70, 100), (82, 90), (94, 114), (74, 114)], "#8E8B86"),
    ([(82, 90), (90, 78), (110, 96), (104, 114), (94, 114)], "#B9B5AE"),
]
GAP = 3.5  # width of the channel between shards
BASE_LEFT, BASE_RIGHT = 10, 110
BASE_TOP, BASE_BOTTOM = 78, 114
FULL_FLAME_HEIGHT = 76  # flame height at --scale 1.0
CANVAS = 120


def png_size(data: bytes, /) -> tuple[int, int]:
    """Read width and height from a PNG header."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("The flame image must be a PNG file.")
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def points_attr(points: list[tuple[int, int]], /) -> str:
    attr = " ".join(f"{x},{y}" for x, y in points)
    return attr


def build_svg(
    *,
    flame_png: bytes,
    flame_scale: float = 0.6,
    padding_scale: float = 0.8,
    background: str | None = None,
    size: int = 512,
) -> str:
    px_w, px_h = png_size(flame_png)

    # Flame: centred, sinking lower into the hollow as it shrinks.
    flame_h = FULL_FLAME_HEIGHT * flame_scale
    flame_w = flame_h * px_w / px_h
    flame_bottom = 90 + (1 - flame_scale) * 10
    flame_x = CANVAS / 2 - flame_w / 2
    flame_y = flame_bottom - flame_h

    # Frame: the square centred vertically on the whole mark, with the empty
    # space between it and the visible mark scaled by padding_scale on every
    # side. The mask trims GAP / 2 off the outer edge of the shards.
    square_y = (min(flame_y, BASE_TOP) + BASE_BOTTOM) / 2 - CANVAS / 2
    left, right = BASE_LEFT + GAP / 2, BASE_RIGHT - GAP / 2
    top, bottom = min(flame_y, BASE_TOP + GAP / 2), BASE_BOTTOM - GAP / 2
    view_x = left - left * padding_scale
    view_y = top - (top - square_y) * padding_scale
    view_w = right + (CANVAS - right) * padding_scale - view_x
    view_h = bottom + (square_y + CANVAS - bottom) * padding_scale - view_y
    height = size * view_h / view_w

    polygons = "\n".join(f'      <polygon points="{points_attr(pts)}" fill="{fill}"/>' for pts, fill in SHARDS)
    mask_polygons = "\n".join(f'        <polygon points="{points_attr(pts)}"/>' for pts, _ in SHARDS)
    bg = ""
    if background:
        bg = (
            f'  <rect x="{view_x:g}" y="{view_y:.2f}" width="{view_w:g}" height="{view_h:g}" '
            f'fill="{background}"/>\n'
        )
    href = "data:image/png;base64," + base64.b64encode(flame_png).decode("ascii")

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"
     viewBox="{view_x:g} {view_y:.2f} {view_w:g} {view_h:g}" width="{size}" height="{height:g}"
     role="img" aria-labelledby="ash-title">
  <title id="ash-title">ASH: the EMBER flame resting in a bed of ash</title>
  <defs>
    <!-- Cuts real, transparent gaps between the shards, so the mark works on any ground. -->
    <mask id="ash-gaps" maskUnits="userSpaceOnUse" x="0" y="0" width="{CANVAS}" height="{CANVAS + 20}">
      <g fill="#fff" stroke="#000" stroke-width="{GAP}" stroke-linejoin="round">
{mask_polygons}
      </g>
    </mask>
  </defs>
{bg}  <g mask="url(#ash-gaps)">
{polygons}
  </g>
  <image x="{flame_x:.2f}" y="{flame_y:.2f}" width="{flame_w:.2f}" height="{flame_h:.2f}"
         href="{href}" xlink:href="{href}"/>
</svg>
"""
    return svg


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("flame", type=pathlib.Path, help="path to the EMBER logo PNG")
    parser.add_argument("-o", "--output", type=pathlib.Path, default=pathlib.Path("ash-logo.svg"))
    parser.add_argument(
        "--scale",
        dest="flame_scale",
        type=float,
        default=0.6,
        help="flame size relative to full (default 0.6, option C)",
    )
    parser.add_argument(
        "--padding",
        dest="padding_scale",
        type=float,
        default=0.8,
        help="empty space around the mark relative to the square frame (default 0.8)",
    )
    parser.add_argument(
        "--background",
        default=None,
        help='optional fill behind the mark, e.g. "#17171A"; default transparent',
    )
    parser.add_argument(
        "--size",
        type=int,
        default=512,
        help="width in px written on the <svg> (default 512). The height follows the frame",
    )
    args = parser.parse_args()

    if not 0 < args.flame_scale <= 1:
        parser.error("--scale must be above 0 and at most 1")
    if args.padding_scale < 0:
        parser.error("--padding must not be negative")

    svg = build_svg(
        flame_png=args.flame.read_bytes(),
        flame_scale=args.flame_scale,
        padding_scale=args.padding_scale,
        background=args.background,
        size=args.size,
    )
    args.output.write_text(svg, encoding="utf-8")
    print(f"Wrote {args.output} ({len(svg) / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
