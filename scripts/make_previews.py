"""Draw the chart gallery's previews from the product itself (M40, ADR 0047).

Run with ``uv run python scripts/make_previews.py`` after a layout or sample changed; it rewrites
``extension/images/previews/<kind>.png``. Every preview is the layout of the chart that is inserted,
with grey bars for its texts.
"""

from __future__ import annotations

import itertools
import math
import sys
from dataclasses import replace
from pathlib import Path

import raster

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from librecharts.core import style  # noqa: E402
from librecharts.core.datasheet import SAMPLES, VARIANT_SAMPLES  # noqa: E402
from librecharts.core.format import default_format  # noqa: E402
from librecharts.core.layout.chart import layout_chart  # noqa: E402
from librecharts.core.primitives import (  # noqa: E402
    BACKGROUND,
    INK,
    MARKER_SIZE,
    NEGATIVE,
    NEUTRAL,
    POSITIVE,
    SHADE,
    Bubble,
    Line,
    Marker,
    Polygon,
    Polyline,
    Primitive,
    Rect,
    Text,
)

PREVIEWS = ROOT / "extension" / "images" / "previews"
WIDTH, HEIGHT, MARGIN = 240, 150, 8  # pixels
UNIT = 60.0  # 1/100 mm per pixel
SCHEME = style.DEFAULT
TICK, CROSS = 0x2E8B57, 0xC0392B
HAIR, STROKE = 60.0, 130.0  # line widths; thinner ones vanish at this size
LETTER, BAR = 110.0, 130.0  # width of a letter and height of the bar that stands for a text
DASH = 180.0


def _rgb(colour: int) -> raster.Color:
    return colour >> 16, colour >> 8 & 0xFF, colour & 0xFF


def _fill(series: int) -> int:
    special = {
        BACKGROUND: SCHEME.background,
        SHADE: SCHEME.shade(),
        NEUTRAL: SCHEME.neutral,
        INK: SCHEME.line,
        POSITIVE: TICK,
        NEGATIVE: CROSS,
    }
    return special[series] if series in special else SCHEME.color(series)


def _stroke(
    points: tuple[tuple[float, float], ...], width: float, colour: int, dashed: bool = False
) -> list[raster.Shape]:
    shapes: list[raster.Shape] = []
    for (x1, y1), (x2, y2) in itertools.pairwise(points):
        length = math.hypot(x2 - x1, y2 - y1)
        pieces = max(round(length / DASH), 1) if dashed else 1
        for piece in range(0, pieces, 2):
            a, b = piece / pieces, (piece + 1) / pieces
            shapes.append(
                raster.line(
                    x1 + (x2 - x1) * a,
                    y1 + (y2 - y1) * a,
                    x1 + (x2 - x1) * b,
                    y1 + (y2 - y1) * b,
                    width,
                    _rgb(colour),
                )
            )
    if not dashed:
        shapes += [raster.dot(x, y, width / 2, _rgb(colour)) for x, y in points[1:-1]]
    return shapes


def _text(p: Text) -> list[raster.Shape]:
    """One grey bar per line of text, as long as the text."""
    lines = [line for line in p.shown.split("\n") if line.strip()]
    if not lines or p.rotation:
        return []
    behind = SCHEME.background if p.fill is None else _fill(p.fill)
    colour = _rgb(style.mix(behind, SCHEME.text_on(behind), 0.45))
    step = min(p.height / len(lines), BAR * 2.2)
    top = p.y + p.height / 2 - step * len(lines) / 2
    shapes: list[raster.Shape] = []
    for number, line in enumerate(lines):
        width = min(len(line) * LETTER, p.width)
        left = {"left": p.x, "center": p.x + (p.width - width) / 2, "right": p.x + p.width - width}
        y = top + step * (number + 0.5) - BAR / 2
        shapes.append(raster.rect(left[p.align], y, width, BAR, colour))
    return shapes


def shapes_of(p: Primitive) -> list[raster.Shape]:
    if isinstance(p, Rect):
        colour = SCHEME.tint(p.series) if p.tint else _fill(p.series)
        return [raster.rect(p.x, p.y, p.width, p.height, _rgb(colour))]
    if isinstance(p, Text):
        return _text(p)
    if isinstance(p, Line):
        colour = SCHEME.grid() if p.role == "grid" else SCHEME.line
        return _stroke(((p.x1, p.y1), (p.x2, p.y2)), HAIR, colour, p.role == "helper")
    if isinstance(p, Polyline):
        return _stroke(p.points, STROKE, _fill(p.series), p.dashed)
    if isinstance(p, Polygon):
        if p.outline:
            closed = (*p.points, p.points[0])
            return [
                raster.poly(list(p.points), _rgb(SCHEME.background)),
                *_stroke(closed, HAIR, _fill(p.series)),
            ]
        return [raster.poly(list(p.points), _rgb(_fill(p.series)))]
    if isinstance(p, Marker):
        return [raster.dot(p.x, p.y, MARKER_SIZE / 2, _rgb(_fill(p.series)))]
    assert isinstance(p, Bubble)  # noqa: S101 - the last kind of primitive
    light = style.mix(SCHEME.background, _fill(p.series), 0.6)
    return [raster.dot(p.x, p.y, p.diameter / 2, _rgb(light))]


def preview(name: str) -> bytes:
    state = {**SAMPLES, **VARIANT_SAMPLES}[name]()
    state = replace(state, format=default_format(state.kind, state.grouping, "en"))
    width, height = (WIDTH - 2 * MARGIN) * UNIT, (HEIGHT - 2 * MARGIN) * UNIT
    shapes = [s for p in layout_chart(state, width, height) for s in shapes_of(p)]
    moved = [_moved(s, MARGIN * UNIT) for s in shapes]
    return raster.render(moved, WIDTH, HEIGHT, 1 / UNIT, _rgb(SCHEME.background))


def _moved(shape: raster.Shape, by: float) -> raster.Shape:
    kind, values, colour = shape
    if kind == "dot":  # the radius stays
        return kind, (values[0] + by, values[1] + by, values[2]), colour
    return kind, tuple(value + by for value in values), colour


def main() -> None:
    PREVIEWS.mkdir(parents=True, exist_ok=True)
    for name in (*SAMPLES, *VARIANT_SAMPLES):
        (PREVIEWS / f"{name}.png").write_bytes(preview(name))
        print("wrote", f"{name}.png")


if __name__ == "__main__":
    main()
