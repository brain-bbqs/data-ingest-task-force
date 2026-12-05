#!/usr/bin/env python3
"""Generate the ASH logo: the EMBER flame resting in a crumbling heap of ash.

The heap is laid out as chunks (arches concentric with the flame, spokes placed
independently on each tier), each given a random grey that is then blended with
its neighbours. By default the chunks touch with no lines and are melted into
each other, so the layout only shows as soft mottling. The shoulders are torn
and crumble into flecks, and a grain filter gives the ash a powdery surface.
The pile's outline is worked out here and written as a path, so it stays sharp
at any zoom. SVG filters are used only for the texture inside it.
The EMBER flame is not redrawn. The official PNG
(frontend/public/ember-logo.png in aplbrain/bbqs-ember-web) is embedded, so
the output is one self-contained SVG.

Usage:
    python make_ash_logo.py ember-logo.png                    # writes ash-logo.svg
    python make_ash_logo.py ember-logo.png -o ash-dark.svg --background "#17171A"
    python make_ash_logo.py ember-logo.png --gap 0.35 --melt 0 --shade varied   # visible chunks
    python make_ash_logo.py ember-logo.png --padding 1        # square frame

Defaults reproduce the chosen design (seed 58, no lines, fully melted, blended
shading). Standard library only. The same arguments always give the same file.
"""

import argparse
import base64
import dataclasses
import math
import pathlib
import random
import struct

Point = tuple[float, float]
Cell = tuple[list[Point], int, float]

# The mark is drawn on a 120-unit grid, inside the square that starts at VIEW_Y.
CANVAS = 120
VIEW_Y = 21.2
CENTRE = (60, 74)  # centre of the flame's round body
FLAME_HEIGHT = 76 * 0.6
FLAME_BOTTOM = 94

MAX_SPOKE = 52  # degrees from straight down; beyond this cuts run along the shoulders
SEED = 58

WARP = {"frequency": 0.09, "octaves": 2, "seed": 4, "scale": 2.5}  # the slow wobble of the edge
GRID = 10  # grid cells per logo unit used to shape the silhouette
GRID_BOX = (2, 80, 118, 119)  # x0, y0, x1, y1 of the area the pile can occupy

SHADES = ["blended", "varied", "gradient"]
EDGES = ["vector", "filter"]
FLECK_STYLES = ["poly", "blocky", "flakes", "motes", "wisps"]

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
SOFT_FILTER = (
    '<filter id="soft" x="-100%" y="-100%" width="300%" height="300%"><feGaussianBlur stdDeviation="0.3"/></filter>'
)


@dataclasses.dataclass(frozen=True)
class Pile:
    """The heap of ash."""

    first_tier: float = 4.5  # thickness of the tier nearest the flame
    growth: float = 1.30  # each tier is about this much thicker than the one inside it
    gap_scale: float = 0.0  # width of the cuts between chunks, relative to the original
    cut_color: str | None = None  # None leaves the cuts see-through, a colour such as "#2B2B30" fills them
    # "varied" gives each chunk its own grey, "blended" averages the same random pattern
    # across neighbours, and "gradient" is one even fade.
    shade: str = "blended"
    edge: str = "vector"  # "vector" traces the pile's edge as a path, "filter" shapes it with SVG filters
    blend: float = 7.0  # how far the blending reaches, in logo units (bigger = broader patches)
    contrast: float = 1.7  # strength of the light and dark patches (0.85 = the earlier, subtler look)
    melt: float = 3.0  # blur between chunks, in logo units, 0 for crisp chunk edges
    soften: float = 0.32  # rounds off sharp points on the pile's edge, in logo units, 0 for off


@dataclasses.dataclass(frozen=True)
class PolyShape:
    """Outline of the "poly" flecks."""

    sides: int = 20  # fewest corners; each fleck gets up to 3 more
    jagged: float = 0.3  # how uneven the corners are, from 0 to 0.8
    concave: float = 0.45  # how far the outline dents inward, from 0 to 1
    lobes: str = "few"  # "few" broad dents, or "many" with finer ones added
    notches: float = 0.0  # how often a sharp notch is cut in, 0 for never
    # Length-to-width follows a power law, 1 + long * (Pareto(long_alpha) - 1), never
    # above long_max. Long flecks are rare and none turns into a sliver.
    long: float = 0.5
    long_alpha: float = 2.5
    long_max: float = 1.7


@dataclasses.dataclass(frozen=True)
class Flecks:
    """The ash rising in the air."""

    style: str = "poly"
    seed: int | None = None  # None continues the heap's random stream
    size: float = 1.0  # size multiplier
    count: int = 32
    spacing: float = 2.0  # clear space each fleck keeps from its neighbours, 0 lets them overlap
    low_size: float = 0.7  # size of the flecks nearest the heap, 0.4 matches the highest ones
    max_size: float = 1.05  # upper limit on any one fleck's size
    poly: PolyShape = PolyShape()


def hollow() -> list[Point]:
    """The dip under the flame.

    A curve that follows the flame's round body, with a slow uneven wobble so it
    reads as scooped-out ash and not a cut shape. The wobble has its average and
    its left-right tilt removed, so the dip stays centred.
    """
    cx, cy, radius = 60, 76.5, 22.5
    angles = [math.radians(deg) for deg in range(-58, 59, 4)]
    wobble = [0.75 * math.sin(2.3 * t + 0.9) + 0.4 * math.sin(5.1 * t + 2.2) for t in angles]
    mean = sum(wobble) / len(wobble)
    tilt = sum(w * t for w, t in zip(wobble, angles)) / sum(t * t for t in angles)
    curve = [
        (cx + (radius + w - mean - tilt * t) * math.sin(t), cy + (radius + w - mean - tilt * t) * math.cos(t))
        for w, t in zip(wobble, angles)
    ]
    return curve


def toward(*, start: Point, end: Point, reach: float) -> Point:
    """Point `reach` along the way from start to end, and never past halfway."""
    t = min(0.5, reach / math.dist(start, end))
    point = (start[0] + (end[0] - start[0]) * t, start[1] + (end[1] - start[1]) * t)
    return point


def rounded(*, before: Point, corner: Point, after: Point, reach: float, steps: int = 6) -> list[Point]:
    """Replace a sharp corner with a short curve that starts `reach` back along each side."""
    start = toward(start=corner, end=before, reach=reach)
    end = toward(start=corner, end=after, reach=reach)
    curve = []
    for i in range(steps + 1):
        t = i / steps
        x = (1 - t) ** 2 * start[0] + 2 * t * (1 - t) * corner[0] + t * t * end[0]
        y = (1 - t) ** 2 * start[1] + 2 * t * (1 - t) * corner[1] + t * t * end[1]
        curve.append((x, y))
    return curve


def outline() -> list[Point]:
    """The pile's silhouette: two slopes up to rounded tops, with the dip between them."""
    dip = hollow()
    left = [(8, 114), (16, 102), (28, 92)]
    right = [(92, 92), (104, 102), (112, 114)]
    left_top, right_top = (40, 87.5), (80, 87.5)
    silhouette = (
        left[:1]
        + rounded(before=left[0], corner=left[1], after=left[2], reach=3.0)
        + rounded(before=left[1], corner=left[2], after=left_top, reach=3.5)
        + rounded(before=left[2], corner=left_top, after=dip[2], reach=5.0)
        + dip[2:-2]
        + rounded(before=dip[-3], corner=right_top, after=right[0], reach=5.0)
        + rounded(before=right_top, corner=right[0], after=right[1], reach=3.5)
        + rounded(before=right[0], corner=right[1], after=right[2], reach=3.0)
        + right[2:]
    )
    return silhouette


OUTLINE = outline()
SHOULDERS = [[(16, 102), (28, 92), (38, 88.7)], [(82, 88.7), (92, 92), (104, 102)]]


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


def arch_cells(*, rng: random.Random, first_tier: float, growth: float) -> list[Cell]:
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


def neighbour_average(*, values: list[float], spots: list[Point], reach: float) -> list[float]:
    """Average each chunk's value with its neighbours', weighted by distance."""
    averaged = []
    for ax, ay in spots:
        weights = [math.exp(-((ax - bx) ** 2 + (ay - by) ** 2) / (2 * reach**2)) for bx, by in spots]
        averaged.append(sum(weight * value for weight, value in zip(weights, values)) / sum(weights))
    return averaged


def spread(values: list[float], /) -> float:
    deviation = (sum(x * x for x in values) / len(values) - (sum(values) / len(values)) ** 2) ** 0.5
    return deviation


def chunk_fills(*, rng: random.Random, cells: list[Cell], pile: Pile) -> list[str]:
    """One grey per chunk: paler near the flame, plus a random offset for each chunk."""
    tiers = max(tier for _, tier, _ in cells) or 1
    spots = []
    trend = []
    offset = []
    for polygon, tier, _ in cells:
        cx = sum(point[0] for point in polygon) / len(polygon) - CENTRE[0]
        cy = sum(point[1] for point in polygon) / len(polygon) - CENTRE[1]
        distance = math.hypot(cx, cy) or 1.0
        reach = min(56.0, distance)  # outer chunks run off the heap, so pull them in
        spots.append((cx * reach / distance, cy * reach / distance))
        offset.append(rng.uniform(-18, 18))
        if pile.shade == "gradient":  # one even fade, no chunk-to-chunk variation
            angle = math.atan2(cx, cy)
            fade = 226 - 1.75 * max(0.0, reach - 24) + 9 * math.sin(1.7 * angle + 1.0)
            trend.append(fade + 6 * math.sin(0.21 * reach + 2.0))
            offset[-1] *= 0.15
        else:
            trend.append(222 - 62 * tier / tiers)
    if pile.shade == "blended":
        # Keep the random pattern, but average each chunk with its neighbours so the greys
        # drift in soft patches instead of changing at every cut.
        soft = neighbour_average(values=offset, spots=spots, reach=pile.blend)
        boost = pile.contrast * spread(offset) / (spread(soft) or 1.0)  # keep the patches visible
        trend = neighbour_average(values=trend, spots=spots, reach=pile.blend)
        offset = [value * boost for value in soft]
    fills = []
    for base, shift in zip(trend, offset):
        lum = max(92, min(240, base + shift))
        fills.append(f"#{int(lum):02X}{int(lum * 0.985):02X}{int(lum * 0.955):02X}")
    return fills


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


def midpoint(*, start: Point, end: Point) -> Point:
    middle = ((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)
    return middle


def smooth(points: list[Point], /) -> str:
    """Closed path that rounds every corner of a polygon."""
    count = len(points)
    first = midpoint(start=points[-1], end=points[0])
    data = f"M{first[0]:.2f} {first[1]:.2f}"
    for i in range(count):
        middle = midpoint(start=points[i], end=points[(i + 1) % count])
        data += f" Q{points[i][0]:.2f} {points[i][1]:.2f} {middle[0]:.2f} {middle[1]:.2f}"
    data += "Z"
    return data


def poly_ring(*, rng: random.Random, flecks: Flecks, x: float, y: float, radius: float) -> list[Point]:
    """A jagged many-cornered chip. Most are compact and a few are long."""
    poly = flecks.poly
    count = rng.randint(poly.sides, poly.sides + 3)
    stretch = min(poly.long_max, 1 + poly.long * (rng.paretovariate(poly.long_alpha) - 1))
    radius = min(radius, flecks.max_size / stretch**0.5)  # long flecks get no extra bulk
    turn = rng.uniform(0, math.pi)
    cos_turn, sin_turn = math.cos(turn), math.sin(turn)
    dent = poly.concave
    if dent:  # broad lobes around the outline, so parts of it dent inward
        broad, fine = rng.randint(2, 3), rng.randint(4, 6)
        broad_phase, fine_phase = rng.uniform(0, 2 * math.pi), rng.uniform(0, 2 * math.pi)
        fine_weight = 0.3 if poly.lobes == "many" else 0.0  # "few" drops the finer set of lobes
    ring = []
    for i in range(count):
        angle = (i + rng.uniform(-0.3, 0.3)) * 2 * math.pi / count
        reach = radius * rng.uniform(1 - poly.jagged, 1 + 0.25 * poly.jagged)
        if dent:
            lobes = 0.45 * math.cos(broad * angle + broad_phase) + fine_weight * math.cos(fine * angle + fine_phase)
            reach *= (1 + 0.25 * dent) * (1 + dent * lobes)
            if rng.random() < 0.18 * dent * poly.notches:  # sharp notch, which reads as a seam
                reach *= rng.uniform(0.35, 0.6)
            reach = max(reach, 0.15 * radius)
        u, v = stretch * reach * math.cos(angle), reach * math.sin(angle) / stretch**0.5
        ring.append((x + u * cos_turn - v * sin_turn, y + u * sin_turn + v * cos_turn))
    return ring


def rising_fleck(
    *,
    rng: random.Random,
    flecks: Flecks,
    x: float,
    y: float,
    radius: float,
    fill: str,
    opacity: float,
) -> tuple[str, list[Point]]:
    """One piece of ash in the air, drawn in the chosen style, as (markup, points that bound it)."""
    if flecks.style == "poly":
        ring = poly_ring(rng=rng, flecks=flecks, x=x, y=y, radius=radius)
        markup = f'<polygon points="{points_attr(ring)}" fill="{fill}" opacity="{opacity:.2f}"/>'
        return markup, ring
    if flecks.style == "blocky":  # the original: small hard-edged quads
        corners = fleck(rng=rng, cx=x, cy=y, radius=radius)
        markup = f'<polygon points="{points_attr(corners)}" fill="{fill}" opacity="{opacity:.2f}"/>'
        return markup, corners
    turn = rng.uniform(0, math.pi)
    cos_turn, sin_turn = math.cos(turn), math.sin(turn)
    if flecks.style == "flakes":  # rounded, slightly elongated flakes
        ring = []
        for i in range(6):
            angle = i * math.pi / 3 + rng.uniform(-0.3, 0.3)
            reach = rng.uniform(0.7, 1.15)
            u, v = 1.45 * radius * reach * math.cos(angle), 0.7 * radius * reach * math.sin(angle)
            ring.append((x + u * cos_turn - v * sin_turn, y + u * sin_turn + v * cos_turn))
        markup = f'<path d="{smooth(ring)}" fill="{fill}" opacity="{opacity:.2f}"/>'
        return markup, ring
    if flecks.style == "motes":  # soft round specks, the far ones blurred
        soft = ' filter="url(#soft)"' if opacity < 0.7 else ""
        mote = 0.75 * radius
        markup = f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{mote:.2f}" fill="{fill}" opacity="{opacity:.2f}"{soft}/>'
        return markup, [(x - mote, y - mote), (x + mote, y + mote)]
    # wisps: short curved slivers
    half, bend = 1.7 * radius, rng.uniform(-0.9, 0.9) * radius
    x0, y0, x1, y1 = x - half * cos_turn, y - half * sin_turn, x + half * cos_turn, y + half * sin_turn
    control = (x - bend * sin_turn, y + bend * cos_turn)
    markup = (
        f'<path d="M{x0:.2f} {y0:.2f} Q{control[0]:.2f} {control[1]:.2f} {x1:.2f} {y1:.2f}" fill="none" '
        f'stroke="{fill}" stroke-width="{0.55 * radius:.2f}" stroke-linecap="round" opacity="{opacity:.2f}"/>'
    )
    return markup, [(x0, y0), control, (x1, y1)]


def torn(*, rng: random.Random, x: float, y: float, radius: float) -> list[Point]:
    """An irregular many-cornered outline, for a ragged bite out of an edge."""
    count = rng.randint(11, 15)
    stretch, turn = rng.uniform(1.0, 1.6), rng.uniform(0, math.pi)
    lobes, phase = rng.randint(2, 3), rng.uniform(0, 2 * math.pi)
    cos_turn, sin_turn = math.cos(turn), math.sin(turn)
    ring = []
    for i in range(count):
        angle = (i + rng.uniform(-0.3, 0.3)) * 2 * math.pi / count
        reach = radius * rng.uniform(0.6, 1.1) * (1 + 0.3 * math.cos(lobes * angle + phase))
        u, v = stretch * reach * math.cos(angle), reach * math.sin(angle) / stretch**0.5
        ring.append((x + u * cos_turn - v * sin_turn, y + u * sin_turn + v * cos_turn))
    return ring


def along(*, rng: random.Random, lines: list[list[Point]]) -> Point:
    segments = [(a, b) for line in lines for a, b in zip(line, line[1:])]
    (ax, ay), (bx, by) = rng.choices(segments, weights=[math.dist(a, b) for a, b in segments])[0]
    t = rng.random()
    point = (ax + (bx - ax) * t, ay + (by - ay) * t)
    return point


# The pile's outline used to be shaped by SVG filters, which a viewer rasterises, so at
# high zoom the edge showed pixel steps. The same steps are done below on a fine grid and
# the result is traced into a path, so the edge is true vector.


class Turbulence:
    """feTurbulence's fractal noise, as defined in the SVG specification."""

    def __init__(self, seed: int, /) -> None:
        modulus, multiplier, quotient, remainder = 2147483647, 16807, 127773, 2836
        if seed <= 0:
            seed = -(seed % (modulus - 1)) + 1
        seed = min(seed, modulus - 1)

        def rand() -> int:
            nonlocal seed
            seed = multiplier * (seed % quotient) - remainder * (seed // quotient)
            if seed <= 0:
                seed += modulus
            return seed

        lattice = list(range(256))
        grad = [[(0.0, 0.0)] * 256 for _ in range(4)]
        for k in range(4):
            for i in range(256):
                gx = ((rand() % 512) - 256) / 256
                gy = ((rand() % 512) - 256) / 256
                norm = math.hypot(gx, gy)
                grad[k][i] = (gx / norm, gy / norm)
        for i in range(255, 0, -1):
            j = rand() % 256
            lattice[i], lattice[j] = lattice[j], lattice[i]
        self.lattice = lattice + lattice + lattice[:2]
        self.grad = [g + g + g[:2] for g in grad]

    def noise(self, *, channel: int, x: float, y: float) -> float:
        lat, grad = self.lattice, self.grad[channel]
        t = x + 4096
        bx0 = int(t) & 255
        bx1 = (bx0 + 1) & 255
        rx0 = t - int(t)
        rx1 = rx0 - 1
        t = y + 4096
        by0 = int(t) & 255
        by1 = (by0 + 1) & 255
        ry0 = t - int(t)
        ry1 = ry0 - 1
        i, j = lat[bx0], lat[bx1]
        sx = rx0 * rx0 * (3 - 2 * rx0)
        sy = ry0 * ry0 * (3 - 2 * ry0)
        q = grad[lat[i + by0]]
        u = rx0 * q[0] + ry0 * q[1]
        q = grad[lat[j + by0]]
        v = rx1 * q[0] + ry0 * q[1]
        top = u + sx * (v - u)
        q = grad[lat[i + by1]]
        u = rx0 * q[0] + ry1 * q[1]
        q = grad[lat[j + by1]]
        v = rx1 * q[0] + ry1 * q[1]
        value = top + sy * (u + sx * (v - u) - top)
        return value

    def fractal(self, *, channel: int, x: float, y: float, frequency: float, octaves: int) -> float:
        """Value in 0..1, as the filter would write it into a colour channel."""
        total, scale = 0.0, 1.0
        x, y = x * frequency, y * frequency
        for _ in range(octaves):
            total += self.noise(channel=channel, x=x, y=y) / scale
            x, y, scale = x * 2, y * 2, scale * 2
        value = min(1.0, max(0.0, (total + 1) / 2))
        return value


def fill_rows(*, rows: list[list[int]], polygon: list[Point], value: int, x0: float, y0: float) -> None:
    """Scan-convert a polygon (non-zero winding) into the grid, setting covered cells."""
    height, width = len(rows), len(rows[0])
    edges = list(zip(polygon, polygon[1:] + polygon[:1]))
    lo = max(0, int((min(p[1] for p in polygon) - y0) * GRID) - 1)
    hi = min(height, int((max(p[1] for p in polygon) - y0) * GRID) + 2)
    for j in range(lo, hi):
        y = y0 + (j + 0.5) / GRID
        hits = []
        for (ax, ay), (bx, by) in edges:
            if (ay <= y < by) or (by <= y < ay):
                hits.append((ax + (y - ay) * (bx - ax) / (by - ay), 1 if by > ay else -1))
        hits.sort()
        winding = 0
        for (xa, direction), (xb, _) in zip(hits, hits[1:]):
            winding += direction
            if winding:
                i0 = max(0, math.ceil((xa - x0) * GRID - 0.5))
                i1 = min(width, math.ceil((xb - x0) * GRID - 0.5))
                if i1 > i0:
                    rows[j][i0:i1] = [value] * (i1 - i0)


def open_shape(*, rows: list[list[int]], radius: int) -> list[list[int]]:
    """Remove everything a disc of this radius (in grid cells) cannot fit inside.

    Thin spikes and slivers go. The shape is shrunk by the disc, then grown back.
    Each row is packed into one integer so the work is done with whole-row bit
    operations.
    """
    width = len(rows[0])
    full = (1 << width) - 1
    bits = [sum(1 << i for i, cell in enumerate(row) if cell) for row in rows]
    reach = [int(math.sqrt(radius * radius - dy * dy)) for dy in range(-radius, radius + 1)]

    def sweep(*, source: list[int], grow: bool) -> list[int]:
        # horizontal step for every half-width needed, then combine neighbouring rows
        by_reach = {}
        for half_width in set(reach):
            swept = []
            for row in source:
                acc = row
                for k in range(1, half_width + 1):
                    if grow:
                        acc |= (row << k) | (row >> k)
                    else:
                        acc &= (row << k) & (row >> k)
                swept.append(acc & full)
            by_reach[half_width] = swept
        result = []
        for j in range(len(source)):
            acc = 0 if grow else full
            for dy, half_width in zip(range(-radius, radius + 1), reach):
                jj = j + dy
                row = by_reach[half_width][jj] if 0 <= jj < len(source) else 0
                acc = (acc | row) if grow else (acc & row)
            result.append(acc)
        return result

    bits = sweep(source=sweep(source=bits, grow=False), grow=True)
    opened = [[(row >> i) & 1 for i in range(width)] for row in bits]
    return opened


def flip(rows: list[list[float]], /) -> list[list[float]]:
    flipped = [list(column) for column in zip(*rows)]
    return flipped


def box_blur(*, rows: list[list[float]], width: int) -> list[list[float]]:
    """Running-mean blur along each row. Cells beyond the grid count as empty."""
    half = width // 2
    blurred = []
    for row in rows:
        count = len(row)
        padded = [0.0] * (half + 1) + row + [0.0] * half
        total = sum(padded[:width])
        new = [0.0] * count
        for i in range(count):
            total += padded[i + width] - padded[i]
            new[i] = total / width
        blurred.append(new)
    return blurred


def trace(*, field: list[list[float]], x0: float, y0: float, level: float = 0.5) -> list[list[Point]]:
    """Marching squares: closed outlines where the field crosses `level`."""
    height, width = len(field), len(field[0])
    points = {}
    links = {}

    def crossing(key: tuple[int, int, int], /) -> tuple[int, int, int]:
        if key not in points:
            i, j, vertical = key
            a = field[j][i]
            b = field[j + 1][i] if vertical else field[j][i + 1]
            t = (level - a) / (b - a)
            points[key] = (
                x0 + (i + 0.5 + (0 if vertical else t)) / GRID,
                y0 + (j + 0.5 + (t if vertical else 0)) / GRID,
            )
        return key

    table = {1: "lt", 2: "tr", 3: "lr", 4: "rb", 5: "ltrb", 6: "tb", 7: "lb", 8: "bl"}
    table |= {9: "tb", 10: "trbl", 11: "rb", 12: "rl", 13: "tr", 14: "lt"}
    for j in range(height - 1):
        upper, lower = field[j], field[j + 1]
        for i in range(width - 1):
            case = (
                (upper[i] >= level)
                | (upper[i + 1] >= level) << 1
                | (lower[i + 1] >= level) << 2
                | (lower[i] >= level) << 3
            )
            if case in (0, 15):
                continue
            sides = {"t": (i, j, 0), "b": (i, j + 1, 0), "l": (i, j, 1), "r": (i + 1, j, 1)}
            code = table[case]
            for a, b in zip(code[0::2], code[1::2]):
                ka = crossing(sides[a])
                kb = crossing(sides[b])
                links.setdefault(ka, []).append(kb)
                links.setdefault(kb, []).append(ka)
    loops = []
    seen = set()
    for start in links:
        if start in seen or len(links[start]) != 2:
            continue
        loop, prev, key = [], None, start
        while key not in seen:
            seen.add(key)
            loop.append(points[key])
            onward = [k for k in links[key] if k != prev]
            prev, key = key, (onward[0] if onward else start)
        loops.append(loop)
    return loops


def reduce_run(*, run: list[Point], tolerance: float) -> list[Point]:
    """Douglas-Peucker on an open run of points."""
    keep = [0, len(run) - 1]
    stack = [(0, len(run) - 1)]
    while stack:
        first, last = stack.pop()
        (ax, ay), (bx, by) = run[first], run[last]
        length = math.hypot(bx - ax, by - ay) or 1e-9
        worst, index = 0.0, None
        for k in range(first + 1, last):
            distance = abs((run[k][0] - ax) * (by - ay) - (run[k][1] - ay) * (bx - ax)) / length
            if distance > worst:
                worst, index = distance, k
        if index is not None and worst > tolerance:
            keep.append(index)
            stack += [(first, index), (index, last)]
    kept = [run[k] for k in sorted(keep)]
    return kept


def simplify(*, points: list[Point], tolerance: float) -> list[Point]:
    """Douglas-Peucker on a closed loop: drop points that barely change the shape."""
    half = len(points) // 2
    first = reduce_run(run=points[: half + 1], tolerance=tolerance)[:-1]
    second = reduce_run(run=points[half:] + points[:1], tolerance=tolerance)[:-1]
    simplified = first + second
    return simplified


def warp_shift(*, noise: Turbulence, x: float, y: float) -> Point:
    """How far the grain filter's slow wobble moves the point at (x, y)."""
    across = noise.fractal(channel=0, x=x, y=y, frequency=WARP["frequency"], octaves=WARP["octaves"])
    down = noise.fractal(channel=1, x=x, y=y, frequency=WARP["frequency"], octaves=WARP["octaves"])
    shift = (WARP["scale"] * (across - 0.5), WARP["scale"] * (down - 0.5))
    return shift


def silhouette(*, outline: list[Point], bites: list[list[Point]], soften: float) -> list[list[Point]]:
    """The pile's edge as closed loops of points: outline minus bites, tidied and warped."""
    x0, y0, x1, y1 = GRID_BOX
    width, height = int((x1 - x0) * GRID), int((y1 - y0) * GRID)
    rows = [[0] * width for _ in range(height)]
    fill_rows(rows=rows, polygon=outline, value=1, x0=x0, y0=y0)
    for bite in bites:
        fill_rows(rows=rows, polygon=bite, value=0, x0=x0, y0=y0)
    if soften:
        rows = open_shape(rows=rows, radius=max(1, round(2.2 * soften * GRID)))
    # Blur slightly. Tracing the half-way level then rounds off whatever points remain.
    sigma = max(soften * GRID, 0.9)
    box = max(3, int(round(math.sqrt(4 * sigma * sigma + 1))) | 1)  # three passes come close to a Gaussian
    field = [[float(cell) for cell in row] for row in rows]
    for _ in range(3):
        field = box_blur(rows=field, width=box)
    field = flip(field)
    for _ in range(3):
        field = box_blur(rows=field, width=box)
    field = flip(field)
    loops = [loop for loop in trace(field=field, x0=x0, y0=y0) if len(loop) > 40]

    # The slow wobble: a point p of the final edge is where p + shift(p) lands on the edge.
    noise = Turbulence(WARP["seed"])
    warped = []
    for loop in loops:
        moved = []
        for qx, qy in loop:
            px, py = qx, qy
            for _ in range(8):
                dx, dy = warp_shift(noise=noise, x=px, y=py)
                px, py = qx - dx, qy - dy
            moved.append((px, py))
        warped.append(simplify(points=moved, tolerance=0.012))
    return warped


def shoulder_bites(*, rng: random.Random, seed: int, bites: int) -> list[list[Point]]:
    """Outlines of the bites out of the shoulders, where flecks have broken away.

    The positions come from the main random stream, so the layout is stable. The
    torn outlines have their own.
    """
    bite_rng = random.Random(seed * 7919 + 1)
    spots = []
    for _ in range(bites):
        x, y = along(rng=rng, lines=SHOULDERS)
        y += rng.uniform(0, 2)
        size = rng.uniform(1.2, 2.8)
        fleck(rng=rng, cx=x, cy=y, radius=size)  # keeps the main stream in step with earlier versions
        spots.append((x, y, size))
    # Chance usually eats one shoulder more than the other. Top up the lighter side with
    # bites at (roughly) mirrored spots, each with its own outline, so both are as ragged.
    left = [spot for spot in spots if spot[0] < 60]
    right = [spot for spot in spots if spot[0] >= 60]
    more, fewer = (left, right) if len(left) > len(right) else (right, left)
    for x, y, size in bite_rng.sample(more, len(more) - len(fewer)):
        mirrored = (
            120 - x + bite_rng.uniform(-1.5, 1.5),
            y + bite_rng.uniform(-0.8, 0.8),
            size * bite_rng.uniform(0.85, 1.15),
        )
        spots.append(mirrored)
    shapes = [torn(rng=bite_rng, x=x, y=y - 0.6, radius=1.25 * size) for x, y, size in spots]
    return shapes


def pile_markup(
    *,
    cells: list[Cell],
    fills: list[str],
    bites: list[list[Point]],
    pile: Pile,
) -> tuple[str, str, list[Point]]:
    """The heap itself, as (defs, markup, points that bound its edge)."""
    holes = "".join(f'<polygon points="{points_attr(bite)}" fill="#000"/>' for bite in bites)
    if pile.gap_scale == 0:
        # No cuts: one solid mask with only the bites removed. Masking chunk by chunk
        # would leave faint seams where neighbouring edges are anti-aliased.
        mask_body = '<rect x="0" y="70" width="120" height="56" fill="#fff"/>'
    else:
        mask_cells = "".join(
            f'<polygon points="{points_attr(polygon)}" stroke-width="{gap * pile.gap_scale:.2f}"/>'
            for polygon, _, gap in cells
        )
        mask_body = f'<g fill="#fff" stroke="#000" stroke-linejoin="round">{mask_cells}</g>'
    defs = (
        f'<clipPath id="heap"><polygon points="{points_attr(OUTLINE)}"/></clipPath>'
        f'<mask id="cuts" maskUnits="userSpaceOnUse" x="0" y="70" width="120" height="56">'
        f"{mask_body}{holes}</mask>" + GRAIN_FILTER + SOFT_FILTER
    )
    # With no gap at all, give each chunk a thin edge in its own colour so no seams show.
    seal = ' stroke-width="0.35" stroke-linejoin="round"' if pile.gap_scale == 0 else ""
    body = ""
    for (polygon, _, _), fill in zip(cells, fills):
        edge = f' stroke="{fill}"{seal}' if seal else ""
        body += f'<polygon points="{points_attr(polygon)}" fill="{fill}"{edge}/>'
    if pile.melt:  # blur the chunks into each other, so not even a step in colour remains
        defs += (
            f'<filter id="melt" filterUnits="userSpaceOnUse" x="-40" y="60" width="200" height="80">'
            f'<feGaussianBlur stdDeviation="{pile.melt}"/></filter>'
        )
        body = f'<g filter="url(#melt)">{body}</g>'
    backing = ""
    if pile.cut_color:  # fill the cuts instead of leaving them see-through. The bites stay open
        defs += (
            f'<mask id="bites" maskUnits="userSpaceOnUse" x="0" y="70" width="120" height="56">'
            f'<rect x="0" y="70" width="120" height="56" fill="#fff"/>{holes}</mask>'
        )
        backing = f'<rect x="0" y="70" width="120" height="56" fill="{pile.cut_color}" mask="url(#bites)"/>'
    if pile.edge == "vector":
        # The edge is a path worked out by silhouette(). The filter only textures the inside,
        # so the outline stays sharp however far the logo is enlarged.
        loops = silhouette(outline=OUTLINE, bites=bites, soften=pile.soften)
        path = " ".join(smooth(loop) for loop in loops)
        defs += f'<clipPath id="pile"><path clip-rule="evenodd" d="{path}"/></clipPath>'
        inner = f'{backing}<g mask="url(#cuts)">{body}</g>' if (pile.gap_scale or pile.cut_color) else body
        markup = f'<g clip-path="url(#pile)"><g filter="url(#ashy)">{inner}</g></g>'
        edge = [point for loop in loops for point in loop]
        return defs, markup, edge
    shape = f'<g clip-path="url(#heap)">{backing}<g mask="url(#cuts)">{body}</g></g>'
    if pile.soften:
        # Tidy the silhouette: first drop thin spikes and slivers (shrink it, then grow it
        # back), then blur very slightly and re-sharpen so the remaining points round off.
        spike = 2.2 * pile.soften
        defs += (
            f'<filter id="round" filterUnits="userSpaceOnUse" x="0" y="70" width="120" height="56">'
            f'<feMorphology in="SourceAlpha" operator="erode" radius="{spike:.2f}" result="thin"/>'
            f'<feMorphology in="thin" operator="dilate" radius="{spike:.2f}" result="solid"/>'
            '<feComposite in="SourceGraphic" in2="solid" operator="in" result="kept"/>'
            f'<feGaussianBlur in="kept" stdDeviation="{pile.soften}"/>'
            '<feColorMatrix type="matrix" values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 16 -7.5"/></filter>'
        )
        shape = f'<g filter="url(#round)">{shape}</g>'
    markup = f'<g filter="url(#ashy)">{shape}</g>'
    return defs, markup, OUTLINE


def scatter_flecks(
    *,
    rng: random.Random,
    flecks: Flecks,
    fills: list[str],
    rise: float,
) -> tuple[str, list[Point]]:
    """The flecks rising off the shoulders, as (markup, points that bound them)."""
    markup = ""
    bounds = []
    placed = []
    made = 0
    tries = 0
    while made < flecks.count and tries < 20000:
        tries += 1
        x0, y0 = along(rng=rng, lines=SHOULDERS)
        height = rng.random() ** 1.6 * rise
        x = x0 + math.copysign(0.3 * height, x0 - 60) + rng.uniform(-2.5, 2.5)
        y = y0 - 1.5 - height
        if near_flame(x=x, y=y, margin=7) or y < VIEW_Y + 3 or not 3 < x < 117:
            continue
        fade = 1 - height / (rise + 6)
        # Flecks shrink as they rise. low_size sets how big the ones just above the heap are.
        radius = rng.uniform(0.6, 2.3) * (0.4 + (flecks.low_size - 0.4) * fade) * flecks.size
        reach = 1.6 * radius * flecks.spacing  # keep flecks from piling up on each other
        if any(math.hypot(x - px, y - py) < reach + other for px, py, other in placed):
            continue
        placed.append((x, y, reach))
        fill = rng.choice(fills)
        flake, extent = rising_fleck(
            rng=rng,
            flecks=flecks,
            x=x,
            y=y,
            radius=min(radius, flecks.max_size),  # the cap only shrinks the few oversized flecks
            fill=fill,
            opacity=0.35 + 0.65 * fade,
        )
        markup += flake
        bounds += extent
        made += 1
    return markup, bounds


def heap(
    *,
    seed: int,
    pile: Pile,
    flecks: Flecks,
    rise: float = 40,
    bites: int = 14,
) -> tuple[str, str, list[Point]]:
    """Build the heap as (defs, markup, points that bound it and the flecks rising off it)."""
    rng = random.Random(seed)
    cells = arch_cells(rng=rng, first_tier=pile.first_tier, growth=pile.growth)
    fills = chunk_fills(rng=rng, cells=cells, pile=pile)
    bite_shapes = shoulder_bites(rng=rng, seed=seed, bites=bites)
    defs, ash, edge = pile_markup(cells=cells, fills=fills, bites=bite_shapes, pile=pile)

    # By default the flecks continue the heap's random stream. A fleck seed
    # re-rolls them without touching the heap.
    fleck_rng = rng if flecks.seed is None else random.Random(flecks.seed)
    flakes, fleck_bounds = scatter_flecks(rng=fleck_rng, flecks=flecks, fills=fills, rise=rise)
    markup = ash + flakes
    bounds = edge + fleck_bounds
    return defs, markup, bounds


def build_svg(
    *,
    flame_png: bytes,
    seed: int = SEED,
    pile: Pile = Pile(),
    flecks: Flecks = Flecks(),
    padding_scale: float = 0.5,
    background: str | None = None,
    size: int = 512,
) -> str:
    px_w, px_h = png_size(flame_png)
    flame_w = FLAME_HEIGHT * px_w / px_h
    flame_x = 60 - flame_w / 2
    flame_y = FLAME_BOTTOM - FLAME_HEIGHT
    href = "data:image/png;base64," + base64.b64encode(flame_png).decode("ascii")
    defs, ash, bounds = heap(seed=seed, pile=pile, flecks=flecks)

    # Frame: the square the mark is drawn in, with the empty space between
    # it and the mark scaled by padding_scale on every side.
    xs, ys = zip(*bounds, (flame_x, flame_y), (flame_x + flame_w, FLAME_BOTTOM))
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
    pile = Pile()
    poly = PolyShape()
    flecks = Flecks()

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("flame", type=pathlib.Path, help="path to the EMBER logo PNG")
    parser.add_argument("-o", "--output", type=pathlib.Path, default=pathlib.Path("ash-logo.svg"))
    parser.add_argument("--seed", type=int, default=SEED, help="layout of cuts and flecks")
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
        help='optional fill behind the mark, e.g. "#17171A". The default is transparent',
    )
    parser.add_argument(
        "--size",
        type=int,
        default=512,
        help="width in px written on the <svg> (default 512). The height follows the frame",
    )

    heap_group = parser.add_argument_group("heap", "the pile of ash under the flame")
    heap_group.add_argument(
        "--tier",
        dest="first_tier",
        type=float,
        default=pile.first_tier,
        help="thickness of the tier nearest the flame (smaller = finer chunks on top)",
    )
    heap_group.add_argument(
        "--growth",
        type=float,
        default=pile.growth,
        help="how much thicker each tier is than the one inside it",
    )
    heap_group.add_argument(
        "--gap",
        dest="gap_scale",
        type=float,
        default=pile.gap_scale,
        help="width of the cuts between chunks (1 = original, smaller = tighter)",
    )
    heap_group.add_argument(
        "--cuts",
        dest="cut_color",
        default=pile.cut_color,
        help='fill the cuts with a colour, e.g. "#2B2B30". The default leaves them see-through',
    )
    heap_group.add_argument(
        "--shade",
        choices=SHADES,
        default=pile.shade,
        help="blended = random greys averaged across neighbours, varied = each chunk its own grey, "
        "gradient = one even fade",
    )
    heap_group.add_argument(
        "--edge",
        choices=EDGES,
        default=pile.edge,
        help="vector = the pile's outline is a traced path, sharp at any zoom. "
        "filter = the earlier filter-shaped outline",
    )
    heap_group.add_argument(
        "--blend",
        type=float,
        default=pile.blend,
        help="reach of the blending in logo units. Bigger gives broader, softer patches",
    )
    heap_group.add_argument(
        "--contrast",
        type=float,
        default=pile.contrast,
        help="strength of the light and dark patches in blended shading",
    )
    heap_group.add_argument(
        "--melt",
        type=float,
        default=pile.melt,
        help="blur the chunks into each other, in logo units. 0 keeps chunk edges crisp",
    )
    heap_group.add_argument(
        "--soften",
        type=float,
        default=pile.soften,
        help="rounds sharp points on the pile's edge, in logo units. 0 turns it off",
    )

    # The fleck options keep their prefix. Bare names would collide with --seed and --size.
    fleck_group = parser.add_argument_group("flecks", "the ash rising in the air")
    fleck_group.add_argument(
        "--flecks",
        dest="fleck_style",
        choices=FLECK_STYLES,
        default=flecks.style,
        help="shape of the flecks (default: poly)",
    )
    fleck_group.add_argument(
        "--fleck-seed",
        type=int,
        default=flecks.seed,
        help="re-roll the flecks only. The heap keeps its --seed layout",
    )
    fleck_group.add_argument("--fleck-count", type=int, default=flecks.count, help="number of flecks")
    fleck_group.add_argument("--fleck-size", type=float, default=flecks.size, help="fleck size multiplier")
    fleck_group.add_argument(
        "--fleck-low-size",
        type=float,
        default=flecks.low_size,
        help="size of the flecks nearest the heap (1 = original, 0.4 = same as the highest ones)",
    )
    fleck_group.add_argument(
        "--fleck-max-size",
        type=float,
        default=flecks.max_size,
        help="upper limit on any one fleck's size. It shrinks only the biggest",
    )
    fleck_group.add_argument(
        "--fleck-spacing",
        type=float,
        default=flecks.spacing,
        help="clear space between flecks. 0 lets them overlap",
    )
    fleck_group.add_argument(
        "--fleck-sides",
        type=int,
        default=poly.sides,
        help="fewest corners per poly fleck. Each fleck gets this many plus 0-3",
    )
    fleck_group.add_argument(
        "--fleck-jagged",
        type=float,
        default=poly.jagged,
        help="0 = even outline, 0.8 = very uneven",
    )
    fleck_group.add_argument(
        "--fleck-concave",
        type=float,
        default=poly.concave,
        help="0 = mostly convex chips, 1 = deeply lobed and notched",
    )
    fleck_group.add_argument(
        "--fleck-lobes",
        choices=["few", "many"],
        default=poly.lobes,
        help="few = two or three broad dents. many adds finer ones (can look like stacked pieces)",
    )
    fleck_group.add_argument(
        "--fleck-notches",
        type=float,
        default=poly.notches,
        help="0 = no sharp notches, 1 = the occasional deep one",
    )
    fleck_group.add_argument(
        "--fleck-long",
        type=float,
        default=poly.long,
        help="how stretched the rare long flecks get (0 = all compact)",
    )
    fleck_group.add_argument(
        "--fleck-long-alpha",
        type=float,
        default=poly.long_alpha,
        help="power-law exponent. Higher makes long flecks rarer",
    )
    fleck_group.add_argument(
        "--fleck-long-max",
        type=float,
        default=poly.long_max,
        help="hard cap on a fleck's length-to-width",
    )
    args = parser.parse_args()

    # A tier that is not thicker than the last may never reach the edge of the heap.
    if args.first_tier <= 0:
        parser.error("--tier must be above 0")
    if args.growth < 1:
        parser.error("--growth must be at least 1")
    if args.padding_scale < 0:
        parser.error("--padding must not be negative")
    if args.blend <= 0:
        parser.error("--blend must be above 0")
    if args.fleck_long_alpha <= 0:
        parser.error("--fleck-long-alpha must be above 0")
    if args.fleck_long_max <= 0:
        parser.error("--fleck-long-max must be above 0")

    pile = Pile(
        first_tier=args.first_tier,
        growth=args.growth,
        gap_scale=args.gap_scale,
        cut_color=args.cut_color,
        shade=args.shade,
        edge=args.edge,
        blend=args.blend,
        contrast=args.contrast,
        melt=args.melt,
        soften=args.soften,
    )
    poly = PolyShape(
        sides=args.fleck_sides,
        jagged=args.fleck_jagged,
        concave=args.fleck_concave,
        lobes=args.fleck_lobes,
        notches=args.fleck_notches,
        long=args.fleck_long,
        long_alpha=args.fleck_long_alpha,
        long_max=args.fleck_long_max,
    )
    flecks = Flecks(
        style=args.fleck_style,
        seed=args.fleck_seed,
        size=args.fleck_size,
        count=args.fleck_count,
        spacing=args.fleck_spacing,
        low_size=args.fleck_low_size,
        max_size=args.fleck_max_size,
        poly=poly,
    )
    svg = build_svg(
        flame_png=args.flame.read_bytes(),
        seed=args.seed,
        pile=pile,
        flecks=flecks,
        padding_scale=args.padding_scale,
        background=args.background,
        size=args.size,
    )
    args.output.write_text(svg, encoding="utf-8")
    print(f"Wrote {args.output} ({len(svg) / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
