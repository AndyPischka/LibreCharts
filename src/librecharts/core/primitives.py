"""Drawing primitives produced by layout: plain geometry, no styling and no UNO.

Units are 1/100 mm (Draw's native unit), origin at the top-left of the chart, y grows downwards.
Colours, fonts and line widths are decided by the renderer from the ``series`` and ``role`` fields.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from librecharts.core.model import LabelKey

TextRole = Literal["value", "total", "category", "series", "annotation", "axis", "heading", "note"]
LineRole = Literal["baseline", "connector", "annotation", "helper", "axis", "grid"]
Align = Literal["left", "center", "right"]


@dataclass(frozen=True, slots=True)
class Rect:
    x: float
    y: float
    width: float
    height: float
    series: int  # index into ChartData.series, selects the fill colour; or BACKGROUND, SHADE
    category: int | None = None  # data sheet category, for focus muting (M22)
    muted: bool = False  # outside the chart's focus: draw the colour towards the background


BACKGROUND = -1  # Rect.series of gaps cut into other shapes (axis breaks): slide background
SHADE = -2  # Rect.series of a light band behind the data (Gantt time units)
POSITIVE = -3  # Polyline.series of a check mark's tick: a fixed "good" colour (slide elements)
NEGATIVE = -4  # Polyline.series of a check mark's cross: a fixed "bad" colour
NEUTRAL = -5  # Rect.series/Text.fill of an "Other" segment (M34): the scheme's neutral colour


@dataclass(frozen=True, slots=True)
class Line:
    """A line from (x1, y1) to (x2, y2).

    Lines are horizontal, vertical, or run from top-left to bottom-right: the renderer draws them
    by their bounding box. ``helper`` lines are dashed.
    """

    x1: float
    y1: float
    x2: float
    y2: float
    role: LineRole
    arrow: bool = False  # arrowhead at (x2, y2)
    category: int | None = None  # data sheet category, for focus muting (M22)
    muted: bool = False


@dataclass(frozen=True, slots=True)
class Text:
    """A text box; the renderer centres the text vertically inside it. ``heading`` text is bold.

    ``fill`` is the series index of the rectangle behind the text, if any. The renderer then picks
    black or white text for contrast (``core/style.py``).

    ``key`` names a movable label (value labels and totals, ``core/labels.py``). A label too large
    for its segment keeps its text and sets ``hidden``: the renderer shows it as empty, and moving
    it by hand reveals it.
    """

    x: float
    y: float
    width: float
    height: float
    text: str
    align: Align
    role: TextRole
    fill: int | None = None
    key: LabelKey | None = None
    hidden: bool = False
    muted: bool = False
    name: str = ""  # shape name in the chart group (a note's index, for a drag session)
    rotation: int = 0  # degrees clockwise; 90 for a rotated value-axis title (M23)

    @property
    def shown(self) -> str:
        """The text the renderer draws: empty for a hidden label."""
        return "" if self.hidden else self.text


@dataclass(frozen=True, slots=True)
class Polyline:
    """A connected line through ``points`` (diagonal segments allowed).

    One primitive per run of consecutive values, so a series stays one selectable shape. The
    renderer draws it in the series colour.
    """

    points: tuple[tuple[float, float], ...]
    series: int
    category: int | None = None
    muted: bool = False
    dashed: bool = False  # a trendline or forecast is dashed (M23)


@dataclass(frozen=True, slots=True)
class Polygon:
    """A closed, filled area through ``points``, in the series colour (stacked area charts).

    ``outline`` draws it as an outline instead: filled with the slide background, edged in the
    series colour (the circle of a Harvey ball).
    """

    points: tuple[tuple[float, float], ...]
    series: int
    outline: bool = False
    category: int | None = None
    muted: bool = False


@dataclass(frozen=True, slots=True)
class Marker:
    """A small filled circle at (``x``, ``y``) in the series colour (line points)."""

    x: float
    y: float
    series: int
    category: int | None = None
    muted: bool = False


MARKER_SIZE = 250.0  # diameter of a point marker, 1/100 mm; the renderer keeps it fixed on resize


@dataclass(frozen=True, slots=True)
class Bubble:
    """A translucent circle of ``diameter`` centred at (``x``, ``y``) in the series colour.

    Unlike a :class:`Marker`, whose size stays fixed, a bubble's size is layout output: it follows
    the chart on resize (bubble charts).
    """

    x: float
    y: float
    diameter: float
    series: int
    category: int | None = None
    muted: bool = False


Primitive = Rect | Line | Text | Polyline | Polygon | Marker | Bubble


def bounds(p: Primitive) -> tuple[float, float, float, float]:
    """The bounding box (x, y, width, height) of a primitive; lines and polygons by their extent."""
    if isinstance(p, (Rect, Text)):
        return p.x, p.y, p.width, p.height
    if isinstance(p, Line):
        return min(p.x1, p.x2), min(p.y1, p.y2), abs(p.x2 - p.x1), abs(p.y2 - p.y1)
    if isinstance(p, (Polyline, Polygon)):
        xs, ys = [x for x, _ in p.points], [y for _, y in p.points]
        return min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)
    if isinstance(p, Marker):
        return p.x - MARKER_SIZE / 2, p.y - MARKER_SIZE / 2, MARKER_SIZE, MARKER_SIZE
    return p.x - p.diameter / 2, p.y - p.diameter / 2, p.diameter, p.diameter
