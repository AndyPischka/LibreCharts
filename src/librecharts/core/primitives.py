"""Drawing primitives produced by layout: plain geometry, no styling and no UNO.

Units are 1/100 mm (Draw's native unit), origin at the top-left of the chart, y grows downwards.
Colours, fonts and line widths are decided by the renderer from the ``series`` and ``role`` fields.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from typing import Literal

from librecharts.core.model import LabelKey

TextRole = Literal["value", "total", "category", "series", "annotation", "axis", "heading", "note"]
LineRole = Literal["baseline", "connector", "annotation", "helper", "axis", "grid"]
Align = Literal["left", "center", "right"]
PartKind = Literal[
    "axis_break",
    "value_line",
    "group_bracket",
    "trend",
    "source",
    "note",
    "region",
    "legend",
    "secondary_axis",
]


@dataclass(frozen=True, slots=True)
class Part:
    """The editable element of a chart a primitive belongs to (``core/parts.py``).

    ``index`` is the position of the annotation, note or region in the stored state, or the series
    of a trendline. Value labels and totals need no part: they have their label key, and axes
    their role.
    """

    kind: PartKind
    index: int = 0


@dataclass(frozen=True, slots=True)
class MarkKey:
    """The bar, milestone or phase of a Gantt chart a primitive draws (``core/ganttdrag.py``)."""

    line: int  # data sheet row
    column: int  # start column of its date pair


@dataclass(frozen=True, slots=True)
class Rect:
    x: float
    y: float
    width: float
    height: float
    series: int  # index into ChartData.series, selects the fill colour; or BACKGROUND, SHADE
    category: int | None = None  # data sheet category, for focus muting (M22)
    muted: bool = False  # outside the chart's focus: draw the colour towards the background
    tint: bool = False  # a region: ``series`` is a palette entry, drawn light and never muted
    round: bool = False  # drawn as an ellipse: the round symbol of a legend
    part: Part | None = field(default=None, compare=False)
    mark: MarkKey | None = field(default=None, compare=False)


BACKGROUND = -1  # Rect.series of gaps cut into other shapes (axis breaks): slide background
SHADE = -2  # Rect.series of a light band behind the data (Gantt time units)
POSITIVE = -3  # Polyline.series of a check mark's tick: a fixed "good" colour (slide elements)
NEGATIVE = -4  # Polyline.series of a check mark's cross: a fixed "bad" colour
NEUTRAL = -5  # Rect.series/Text.fill of an "Other" segment (M34): the scheme's neutral colour
INK = -6  # Rect.series in the scheme's line colour: the legend symbol of a target tick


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
    series: int | None = None  # whose whisker it is, for focus muting; never its colour
    part: Part | None = field(default=None, compare=False)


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
    rotation: int = 0  # 90: the text reads bottom to top, as on a value-axis title (M23)
    part: Part | None = field(default=None, compare=False)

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
    part: Part | None = field(default=None, compare=False)


@dataclass(frozen=True, slots=True)
class Polygon:
    """A closed, filled area through ``points``, in the series colour (stacked area charts).

    ``outline`` draws it as an outline instead: filled with the slide background, edged in the
    series colour (the circle of a Harvey ball). ``transparency`` is the fill transparency in
    percent, 0 by default so every existing layout stays opaque; translucent ribbons let crossing
    flows stay visible (Sankey, ADR 0052). ``part`` tags an editable element (ADR 0048), like on
    the other primitives.
    """

    points: tuple[tuple[float, float], ...]
    series: int
    outline: bool = False
    category: int | None = None
    muted: bool = False
    transparency: int = 0
    part: Part | None = field(default=None, compare=False)
    mark: MarkKey | None = field(default=None, compare=False)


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


def tagged(primitives: Iterable[Primitive], part: Part) -> list[Primitive]:
    """``primitives`` marked as ``part``; rects, lines, texts, polylines and polygons can be."""
    return [
        replace(p, part=part) if isinstance(p, (Rect, Line, Text, Polyline, Polygon)) else p
        for p in primitives
    ]


def moved(p: Primitive, dx: float, dy: float) -> Primitive:
    """``p`` shifted by (``dx``, ``dy``)."""
    if not dx and not dy:
        return p
    if isinstance(p, Line):
        return replace(p, x1=p.x1 + dx, y1=p.y1 + dy, x2=p.x2 + dx, y2=p.y2 + dy)
    if isinstance(p, (Polyline, Polygon)):
        return replace(p, points=tuple((x + dx, y + dy) for x, y in p.points))
    return replace(p, x=p.x + dx, y=p.y + dy)


def tag_from(out: list[Primitive], start: int, part: Part) -> None:
    """Mark what was appended to ``out`` since ``start`` as ``part``."""
    out[start:] = tagged(out[start:], part)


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
