#!/usr/bin/env python3
"""Generate the README epigraph as an SVG of traced text.

GitHub strips CSS from READMEs, so text there cannot be set in a chosen
typeface or right-aligned under another line. This script lays the quote out
with HarfBuzz and writes the glyph outlines as paths. The result needs no
font and looks the same on every system.

The committed epigraph is set in EB Garamond (SIL Open Font License).

Usage:
    python make_epigraph.py EBGaramond-Italic.ttf EBGaramond-Regular.ttf   # writes epigraph.svg
    python make_epigraph.py italic.ttf regular.ttf --quote "..." --attribution "..."
    python make_epigraph.py italic.ttf regular.ttf --size 28

Requires fonttools and uharfbuzz.
"""

import argparse
import io
import pathlib
import typing

import fontTools.pens.basePen
import fontTools.pens.boundsPen
import fontTools.pens.svgPathPen
import fontTools.pens.transformPen
import fontTools.ttLib
import uharfbuzz

QUOTE = "“And so it is, that ash seeketh embers...”"
ATTRIBUTION = "\u2014Nameless Firekeeper"

ATTRIBUTION_SCALE = 0.85  # attribution size relative to the quote
LEADING = 1.25  # baseline-to-baseline distance relative to the quote size
MARGIN = 0.1  # empty space around the ink relative to the quote size

# GitHub's muted text colours for its light and dark themes. Both are mid-greys,
# so the text stays legible if the page theme and the system theme disagree.
LIGHT_FILL, DARK_FILL = "#59636e", "#9198a1"


class Line(typing.NamedTuple):
    """One line of shaped text, with glyph origins in px relative to the start of its baseline."""

    font: uharfbuzz.Font
    scale: float
    glyphs: list[tuple[int, float, float]]


def set_line(*, text: str, font_path: pathlib.Path, size: float) -> Line:
    """Shape the text with HarfBuzz, so kerning and ligatures follow the font's design."""
    # HarfBuzz reads bare TrueType or OpenType data, so WOFF files are unwrapped first.
    unwrapped = io.BytesIO()
    ttfont = fontTools.ttLib.TTFont(font_path)
    ttfont.flavor = None
    ttfont.save(unwrapped)
    face = uharfbuzz.Face(unwrapped.getvalue())
    font = uharfbuzz.Font(face)

    buffer = uharfbuzz.Buffer()
    buffer.add_str(text)
    buffer.guess_segment_properties()
    uharfbuzz.shape(font, buffer)

    scale = size / face.upem
    glyphs = []
    cursor = 0.0
    for info, position in zip(buffer.glyph_infos, buffer.glyph_positions):
        if info.codepoint == 0:
            raise ValueError(f"{font_path.name} has no glyph for {text[info.cluster]!r}.")
        glyphs.append((info.codepoint, (cursor + position.x_offset) * scale, position.y_offset * scale))
        cursor += position.x_advance
    line = Line(font=font, scale=scale, glyphs=glyphs)
    return line


def draw_line(*, line: Line, pen: fontTools.pens.basePen.AbstractPen, x: float = 0.0, y: float = 0.0) -> None:
    """Draw the line's outlines with its baseline starting at (x, y), in SVG's y-down coordinates."""
    for glyph_id, glyph_x, glyph_y in line.glyphs:
        flip_and_place = (line.scale, 0, 0, -line.scale, x + glyph_x, y - glyph_y)
        line.font.draw_glyph_with_pen(glyph_id, fontTools.pens.transformPen.TransformPen(pen, flip_and_place))


def ink_bounds(*, line: Line, x: float = 0.0, y: float = 0.0) -> tuple[float, float, float, float]:
    pen = fontTools.pens.boundsPen.BoundsPen(None)
    draw_line(line=line, pen=pen, x=x, y=y)
    bounds = pen.bounds
    return bounds


def path_data(*, line: Line, x: float, y: float) -> str:
    pen = fontTools.pens.svgPathPen.SVGPathPen(None, ntos=lambda value: f"{value:.2f}".rstrip("0").rstrip("."))
    draw_line(line=line, pen=pen, x=x, y=y)
    data = pen.getCommands()
    return data


def build_svg(
    *,
    quote_font: pathlib.Path,
    attribution_font: pathlib.Path,
    quote: str = QUOTE,
    attribution: str = ATTRIBUTION,
    size: float = 22.0,
) -> str:
    quote_line = set_line(text=quote, font_path=quote_font, size=size)
    attribution_line = set_line(text=attribution, font_path=attribution_font, size=size * ATTRIBUTION_SCALE)

    # The attribution sits one line below, its ink flush with the right edge of the quote's ink.
    quote_left, quote_top, quote_right, _ = ink_bounds(line=quote_line)
    attribution_y = size * LEADING
    _, _, unplaced_right, attribution_bottom = ink_bounds(line=attribution_line, y=attribution_y)
    attribution_x = quote_right - unplaced_right
    attribution_left = ink_bounds(line=attribution_line, x=attribution_x)[0]

    margin = size * MARGIN
    view_x = min(quote_left, attribution_left) - margin
    view_y = quote_top - margin
    view_w = quote_right + margin - view_x
    view_h = attribution_bottom + margin - view_y

    title = f"{quote} {attribution}"
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg"
     viewBox="{view_x:.2f} {view_y:.2f} {view_w:.2f} {view_h:.2f}" width="{view_w:.0f}" height="{view_h:.0f}"
     role="img" aria-labelledby="epigraph-title">
  <title id="epigraph-title">{title}</title>
  <style>
    @media (prefers-color-scheme: dark) {{ g {{ fill: {DARK_FILL}; }} }}
  </style>
  <g fill="{LIGHT_FILL}">
    <path d="{path_data(line=quote_line, x=0.0, y=0.0)}"/>
    <path d="{path_data(line=attribution_line, x=attribution_x, y=attribution_y)}"/>
  </g>
</svg>
"""
    return svg


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("quote_font", type=pathlib.Path, help="font file for the quote, e.g. EB Garamond Italic")
    parser.add_argument(
        "attribution_font", type=pathlib.Path, help="font file for the attribution, e.g. EB Garamond Regular"
    )
    parser.add_argument("-o", "--output", type=pathlib.Path, default=pathlib.Path("epigraph.svg"))
    parser.add_argument("--quote", default=QUOTE, help="the quoted text, with its quotation marks")
    parser.add_argument("--attribution", default=ATTRIBUTION, help="who said it, with its leading dash")
    parser.add_argument("--size", type=float, default=22.0, help="font size of the quote in px (default 22)")
    args = parser.parse_args()

    if args.size <= 0:
        parser.error("--size must be above 0")

    svg = build_svg(
        quote_font=args.quote_font,
        attribution_font=args.attribution_font,
        quote=args.quote,
        attribution=args.attribution,
        size=args.size,
    )
    args.output.write_text(svg, encoding="utf-8")
    print(f"Wrote {args.output} ({len(svg) / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
