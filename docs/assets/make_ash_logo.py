#!/usr/bin/env python3
"""Generate the ASH logo: the EMBER flame resting in a crumbling heap of ash.

The heap is cut into chunks by arches concentric with the flame and by spokes
placed independently on each tier. Chunks start small near the flame and grow
toward the bottom. The shoulders crumble into flecks. A grain filter gives the
ash a powdery surface. The EMBER flame is not redrawn. The official PNG
(frontend/public/ember-logo.png in aplbrain/bbqs-ember-web) is embedded, so
the output is one self-contained SVG.

Usage:
    python make_ash_logo.py ember-logo.png                    # writes ash-logo.svg
    python make_ash_logo.py ember-logo.png -o ash-dark.svg --background "#17171A"
    python make_ash_logo.py ember-logo.png --seed 23 --tier 5.5 --growth 1.25
    python make_ash_logo.py ember-logo.png --padding 1        # square frame

Defaults reproduce the chosen design (seed 58, first tier 4.5, growth 1.30).
Standard library only. The same arguments always give the same file.
"""

import argparse
import base64
import math
import pathlib
import random
import struct

Point = tuple[float, float]

# The mark is drawn on a 120-unit grid, inside the square that starts at VIEW_Y.
CANVAS = 120
VIEW_Y = 21.2
OUTLINE = [
    (8, 114),
    (16, 102),
    (28, 92),
    (40, 88),
    (48, 94),
    (54, 99),
    (66, 99),
    (72, 94),
    (80, 88),
    (92, 92),
    (104, 102),
    (112, 114),
]
SHOULDERS = [[(16, 102), (28, 92), (38, 88.7)], [(82, 88.7), (92, 92), (104, 102)]]
CENTRE = (60, 74)  # centre of the flame's round body
FLAME_HEIGHT = 76 * 0.6
FLAME_BOTTOM = 94

MAX_SPOKE = 52  # degrees from straight down; beyond this cuts run along the shoulders
SEED = 58
FIRST_TIER = 4.5  # thickness of the tier nearest the flame
GROWTH = 1.30  # each tier is about this much thicker than the one inside it

GRAIN_FILTER = (
    '<filter id="ashy" filterUnits="userSpaceOnUse" x="0" y="70" width="120" height="56">'
    '<feTurbulence type="fractalNoise" baseFrequency="0.09" numOctaves="2" seed="4" result="w"/>'
    '<feDisplacementMap in="SourceGraphic" in2="w" scale="2.5" xChannelSelector="R" yChannelSelector="G" result="s"/>'
    '<feTurbulence type="fractalNoise" baseFrequency="1.1" numOctaves="2" seed="9" result="n"/>'
    '<feColorMatrix in="n" type="matrix" '
    'values="0 0 0 0 0.22  0 0 0 0 0.21  0 0 0 0 0.2  1.76 0 0 0 -0.84" result="g"/>'
    '<feComposite in="g" in2="s" operator="in" result="gs"/>'
    '<feMerge><feMergeNode in="s"/><feMergeNode in="gs"/></feMerge></filter>'
)


def png_size(data: bytes, /) -> tuple[int, int]:
    """Read width and height from a PNG header."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("The flame image must be a PNG file.")
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def points_attr(points: list[Point], /) -> str:
    attr = " ".join(f"{x:.2f},{y:.2f}" for x, y in points)
    return attr


def polar(*, radius: float, offset: float) -> Point:
    """Point at the given radius, `offset` degrees from straight down (positive = right)."""
    angle = math.radians(offset)
    point = (CENTRE[0] + radius * math.sin(angle), CENTRE[1] + radius * math.cos(angle))
    return point


def growing_tiers(*, rng: random.Random, first_tier: float, growth: float) -> list[float]:
    """Arch radii: thin tiers under the flame, thicker ones toward the bottom."""
    radii = [25 + rng.uniform(0, 1.5)]
    thickness = first_tier
    while radii[-1] < 62:
        radii.append(radii[-1] + thickness * rng.uniform(0.85, 1.15))
        thickness *= growth
    return radii


def tier_spokes(*, rng: random.Random, inner: float, outer: float) -> list[float]:
    """Spokes for one tier, spaced so chunks are roughly as wide as the tier is thick."""
    arc = math.radians(2 * MAX_SPOKE) * (inner + outer) / 2
    count = max(3, round(arc / ((outer - inner) * rng.uniform(1.0, 1.5))))
    spokes = [-MAX_SPOKE + (i + rng.uniform(0.33, 0.67)) * 2 * MAX_SPOKE / count for i in range(count)]
    return spokes


def arch_cells(*, rng: random.Random, first_tier: float, growth: float) -> list[tuple[list[Point], int, float]]:
    """Annular sectors, tier by tier, each as (polygon, tier index, gap width)."""
    radii = growing_tiers(rng=rng, first_tier=first_tier, growth=growth)
    rings = [radii[0] - first_tier] + radii
    cells = [([polar(radius=rings[0], offset=a) for a in range(-90, 91, 6)] + [CENTRE], 0, 1.1)]
    last = len(rings) - 2
    for tier, (inner, outer) in enumerate(zip(rings, rings[1:])):
        gap = 1.1 + 0.9 * tier / max(1, last)  # finer cuts between finer chunks
        offsets = [-90] + tier_spokes(rng=rng, inner=inner, outer=outer) + [90]
        if tier == last:
            outer = 95  # last tier runs off the heap
        for start, end in zip(offsets, offsets[1:]):
            steps = max(2, int((end - start) / 3))
            arc = [start + (end - start) * i / steps for i in range(steps + 1)]
            polygon = [polar(radius=outer, offset=a) for a in arc]
            polygon += [polar(radius=inner, offset=a) for a in reversed(arc)]
            cells.append((polygon, tier, gap))
    return cells


def near_flame(*, x: float, y: float, margin: float) -> bool:
    inside = ((x - 60) / (21 + margin)) ** 2 + ((y - 73) / (28 + margin)) ** 2 < 1
    return inside


def fleck(*, rng: random.Random, cx: float, cy: float, radius: float) -> list[Point]:
    start = rng.uniform(0, math.pi)
    corners = []
    for i in range(4):
        angle = start + i * math.pi / 2 + rng.uniform(-0.35, 0.35)
        reach = radius * rng.uniform(0.6, 1.15)
        corners.append((cx + reach * math.cos(angle), cy + reach * math.sin(angle)))
    return corners


def along(*, rng: random.Random, lines: list[list[Point]]) -> Point:
    segments = [(a, b) for line in lines for a, b in zip(line, line[1:])]
    (ax, ay), (bx, by) = rng.choices(segments, weights=[math.dist(a, b) for a, b in segments])[0]
    t = rng.random()
    point = (ax + (bx - ax) * t, ay + (by - ay) * t)
    return point


def heap(
    *,
    seed: int,
    first_tier: float,
    growth: float,
    flecks: int = 56,
    rise: float = 40,
    bites: int = 14,
) -> tuple[str, str, list[Point]]:
    """Build the heap as (defs, markup, corners of the flecks that rise off it)."""
    rng = random.Random(seed)
    cells = arch_cells(rng=rng, first_tier=first_tier, growth=growth)
    tiers = max(tier for _, tier, _ in cells) or 1
    fills = []
    for _, tier, _ in cells:  # paler near the flame, each chunk its own shade
        lum = max(104, min(232, 222 - 62 * tier / tiers + rng.uniform(-18, 18)))
        fills.append(f"#{int(lum):02X}{int(lum * 0.985):02X}{int(lum * 0.955):02X}")

    holes = []
    for _ in range(bites):
        x, y = along(rng=rng, lines=SHOULDERS)
        cy = y + rng.uniform(0, 2)
        radius = rng.uniform(1.2, 2.8)
        bite = fleck(rng=rng, cx=x, cy=cy, radius=radius)
        holes.append(f'<polygon points="{points_attr(bite)}" fill="#000"/>')
    mask_cells = "".join(
        f'<polygon points="{points_attr(polygon)}" stroke-width="{gap:.2f}"/>' for polygon, _, gap in cells
    )
    defs = (
        f'<clipPath id="heap"><polygon points="{points_attr(OUTLINE)}"/></clipPath>'
        f'<mask id="cuts" maskUnits="userSpaceOnUse" x="0" y="70" width="120" height="56">'
        f'<g fill="#fff" stroke="#000" stroke-linejoin="round">{mask_cells}</g>'
        f'{"".join(holes)}</mask>' + GRAIN_FILTER
    )
    body = "".join(
        f'<polygon points="{points_attr(polygon)}" fill="{fill}"/>' for (polygon, _, _), fill in zip(cells, fills)
    )
    ash = f'<g filter="url(#ashy)"><g clip-path="url(#heap)"><g mask="url(#cuts)">{body}</g></g></g>'

    flakes = []
    flake_corners = []
    tries = 0
    while len(flakes) < flecks and tries < 20000:
        tries += 1
        x0, y0 = along(rng=rng, lines=SHOULDERS)
        height = rng.random() ** 1.6 * rise
        x = x0 + math.copysign(0.3 * height, x0 - 60) + rng.uniform(-2.5, 2.5)
        y = y0 - 1.5 - height
        if near_flame(x=x, y=y, margin=7) or y < VIEW_Y + 3 or not 3 < x < 117:
            continue
        fade = 1 - height / (rise + 6)
        radius = rng.uniform(0.6, 2.3) * (0.4 + 0.6 * fade)
        corners = fleck(rng=rng, cx=x, cy=y, radius=radius)
        fill = rng.choice(fills)
        flakes.append(f'<polygon points="{points_attr(corners)}" fill="{fill}" opacity="{0.35 + 0.65 * fade:.2f}"/>')
        flake_corners += corners
    markup = ash + "".join(flakes)
    return defs, markup, flake_corners


def build_svg(
    *,
    flame_png: bytes,
    seed: int = SEED,
    first_tier: float = FIRST_TIER,
    growth: float = GROWTH,
    padding_scale: float = 0.5,
    background: str | None = None,
    size: int = 512,
) -> str:
    px_w, px_h = png_size(flame_png)
    flame_w = FLAME_HEIGHT * px_w / px_h
    flame_x = 60 - flame_w / 2
    flame_y = FLAME_BOTTOM - FLAME_HEIGHT
    href = "data:image/png;base64," + base64.b64encode(flame_png).decode("ascii")
    defs, ash, flake_corners = heap(seed=seed, first_tier=first_tier, growth=growth)

    # Frame: the square the mark is drawn in, with the empty space between
    # it and the mark scaled by padding_scale on every side.
    xs, ys = zip(*OUTLINE, *flake_corners, (flame_x, flame_y), (flame_x + flame_w, FLAME_BOTTOM))
    left, right, top, bottom = min(xs), max(xs), min(ys), max(ys)
    view_x = left - left * padding_scale
    view_y = top - (top - VIEW_Y) * padding_scale
    view_w = right + (CANVAS - right) * padding_scale - view_x
    view_h = bottom + (VIEW_Y + CANVAS - bottom) * padding_scale - view_y
    height = size * view_h / view_w

    bg = ""
    if background:
        bg = f'<rect x="{view_x:g}" y="{view_y:g}" width="{view_w:g}" height="{view_h:g}" fill="{background}"/>'
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'viewBox="{view_x:g} {view_y:g} {view_w:g} {view_h:g}" width="{size}" height="{height:g}" '
        f'role="img" aria-label="ASH logo">'
        f"<defs>{defs}</defs>{bg}{ash}"
        f'<image x="{flame_x:.2f}" y="{flame_y:.2f}" width="{flame_w:.2f}" height="{FLAME_HEIGHT:.2f}" '
        f'href="{href}" xlink:href="{href}"/></svg>\n'
    )
    return svg


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("flame", type=pathlib.Path, help="path to the EMBER logo PNG")
    parser.add_argument("-o", "--output", type=pathlib.Path, default=pathlib.Path("ash-logo.svg"))
    parser.add_argument("--seed", type=int, default=SEED, help="layout of cuts and flecks")
    parser.add_argument(
        "--tier",
        dest="first_tier",
        type=float,
        default=FIRST_TIER,
        help="thickness of the tier nearest the flame (smaller = finer chunks on top)",
    )
    parser.add_argument(
        "--growth",
        type=float,
        default=GROWTH,
        help="how much thicker each tier is than the one inside it",
    )
    parser.add_argument(
        "--padding",
        dest="padding_scale",
        type=float,
        default=0.5,
        help="empty space around the mark relative to the square frame (default 0.5)",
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

    # A tier that is not thicker than the last may never reach the edge of the heap.
    if args.first_tier <= 0:
        parser.error("--tier must be above 0")
    if args.growth < 1:
        parser.error("--growth must be at least 1")
    if args.padding_scale < 0:
        parser.error("--padding must not be negative")

    svg = build_svg(
        flame_png=args.flame.read_bytes(),
        seed=args.seed,
        first_tier=args.first_tier,
        growth=args.growth,
        padding_scale=args.padding_scale,
        background=args.background,
        size=args.size,
    )
    args.output.write_text(svg, encoding="utf-8")
    print(f"Wrote {args.output} ({len(svg) / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
