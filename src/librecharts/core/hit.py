"""Which primitive is at a point of a chart (double-click, ADR 0048). Pure geometry.

The renderer draws one shape per primitive, but the layout is searched instead of the shapes: it
knows what each primitive means, and texts are only as large as their letters (estimated), not as
their boxes, which are often as wide as a column.
"""

from __future__ import annotations

from collections.abc import Sequence
from math import hypot

from librecharts.core.primitives import (
    MARKER_SIZE,
    Bubble,
    Line,
    Marker,
    Polyline,
    Primitive,
    Rect,
    Text,
)

PT = 35.28  # 1/100 mm per point
CHAR_WIDTH = 0.6  # estimated width of a letter, per point of font size
LINE_HEIGHT = 1.25  # per point of font size
AXIS_FONT = 0.8  # axis numbers and titles are drawn smaller (lo/render.py)

_TEXT, _LINE, _AREA = 0, 1, 2  # what wins where primitives overlap

Point = tuple[float, float]


def at(
    primitives: Sequence[Primitive], x: float, y: float, tolerance: float, font_size: float
) -> int | None:
    """The index of the primitive at chart point (x, y), ``None`` if there is none.

    Texts win over lines, lines over areas; among equals the topmost, drawn last, wins.
    ``tolerance`` widens texts, lines and points.
    """
    best: tuple[int, int] | None = None
    for index, primitive in enumerate(primitives):
        rank = _rank(primitive, (x, y), tolerance, font_size)
        if rank is not None and (best is None or (rank, -index) < best):
            best = (rank, -index)
    return None if best is None else -best[1]


def view_scale(
    window: tuple[float, float], area: tuple[float, float], nominal: float, zoom: float
) -> float:
    """Pixels per 1/100 mm of a view showing ``area`` (1/100 mm) in a ``window`` (pixels).

    LibreOffice keeps the old ``area`` after an info bar or a panel resized the window, so each axis
    is only trusted if it agrees with ``nominal``, the scale computed from ``zoom``. That one is
    less exact, because ``zoom`` is a rounded percentage (ADR 0010).
    """
    scales = [pixels / length for pixels, length in zip(window, area, strict=True) if length > 0]
    if scales:
        best = min(scales, key=lambda value: abs(value / nominal - 1))
        if abs(best / nominal - 1) <= 0.5 / zoom + 0.002:
            return best
    return nominal


def _rank(p: Primitive, at_point: Point, tolerance: float, font_size: float) -> int | None:
    x, y = at_point
    if isinstance(p, Text):
        if not p.shown:
            return None
        left, top, width, height = text_box(p, font_size)
        inside = left - tolerance <= x <= left + width + tolerance and top <= y <= top + height
        return _TEXT if inside else None
    if isinstance(p, Line):
        near = _distance(at_point, (p.x1, p.y1), (p.x2, p.y2)) <= tolerance
        return _LINE if near else None
    if isinstance(p, Polyline):
        segments = zip(p.points, p.points[1:], strict=False)
        near = any(_distance(at_point, a, b) <= tolerance for a, b in segments)
        return _LINE if near else None
    if isinstance(p, Rect):
        return _AREA if p.x <= x <= p.x + p.width and p.y <= y <= p.y + p.height else None
    if isinstance(p, Marker):
        return _LINE if hypot(x - p.x, y - p.y) <= MARKER_SIZE / 2 + tolerance else None
    if isinstance(p, Bubble):
        return _AREA if hypot(x - p.x, y - p.y) <= p.diameter / 2 else None
    return _AREA if _inside(at_point, p.points) else None


def text_box(p: Text, font_size: float) -> tuple[float, float, float, float]:
    """The part (x, y, width, height) of the box of ``p`` that its letters cover, estimated."""
    lines = p.shown.split("\n")
    size = font_size * PT * (AXIS_FONT if p.role == "axis" else 1.0)
    width = max(len(line) for line in lines) * size * CHAR_WIDTH
    height = len(lines) * size * LINE_HEIGHT
    if p.rotation:
        width, height = height, width
    width, height = min(width, p.width), min(height, p.height)
    free = p.width - width
    left = p.x + {"left": 0.0, "center": free / 2, "right": free}[p.align]
    return left, p.y + (p.height - height) / 2, width, height


def _distance(at_point: Point, start: Point, end: Point) -> float:
    """From ``at_point`` to the segment ``start``-``end``."""
    (x, y), (x1, y1) = at_point, start
    dx, dy = end[0] - x1, end[1] - y1
    length = dx * dx + dy * dy
    t = 0.0 if length == 0 else max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / length))
    return hypot(x - x1 - t * dx, y - y1 - t * dy)


def _inside(at_point: Point, points: tuple[Point, ...]) -> bool:
    x, y = at_point
    odd = False
    for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1], strict=True):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            odd = not odd
    return odd
