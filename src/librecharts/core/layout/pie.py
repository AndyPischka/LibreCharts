"""Layout of pie and doughnut charts: one pie per category, one segment per series.

Pies sit side by side in category slots, the category name below each. Segments run clockwise from
12 o'clock in series order and show their share of the pie; negative and empty values count as
empty, like in 100 % charts. A share goes inside its segment when the segment spans at least
``MIN_INSIDE_ANGLE``, else just outside it. Which side a label is on follows from the data, never
from the size, so the primitive structure stays the same on resize (ADR 0007). A doughnut shows
the sum of its category in the hole.

Variants (M35, ADR 0049): a gauge is a half doughnut whose segments run from left to right; the
middle shows the value of its first series, or the sum if there are more than two. Concentric
rings draw one ring per category around one centre, the first category inside; a share that does
not fit into its ring is hidden. Segments of the series in ``exploded`` are moved outwards; their
labels and arrows follow.

Annotations (M14): difference and CAGR arrows between two segments (of one pie or of two), labelled
with the segments' shares, so an absolute difference reads as percentage points. Bracket arrows run
in lanes above the pies and meet the arcs of the segments they measure at their mid-angle; level
arrows run in lanes right of the pies.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from librecharts.core import annotations as notes
from librecharts.core.datasheet import ChartData
from librecharts.core.geometry import polar, sector
from librecharts.core.layout.column import LANE_HEIGHT, LANE_LINE_GAP
from librecharts.core.layout.common import (
    LABEL_HEIGHT,
    LEVEL_ARROW_INSET,
    LEVEL_LANE_WIDTH,
    SWATCH,
    SWATCH_GAP,
    bracket,
    format_value,
    legend,
    legend_insets,
    level_arrow,
    spread,
)
from librecharts.core.messages import text
from librecharts.core.model import Annotation, Format, LabelKey, SortOrder
from librecharts.core.percent import column_total, share, shares
from librecharts.core.primitives import Polygon, Primitive, Rect, Text
from librecharts.core.rounding import consistent_shares
from librecharts.core.sorting import pie_order

CATEGORY_BAND = 1000.0  # room below the pies for category names
LABEL_WIDTH = 1300.0  # width of a share or total label box
MIN_INSIDE_ANGLE = 20.0  # degrees; narrower segments get their label outside
OUTSIDE_RADIUS = 1.15  # outside labels are centred at this multiple of the radius
INSIDE_RADIUS_PIE = 0.65  # inside labels of a pie, as a share of the radius
DOUGHNUT_HOLE = 0.5  # inner radius of a doughnut, as a share of the radius
BREAK_OUT = 0.12  # how far a broken out segment moves, as a share of the radius
RING_HOLE = 0.3  # inner radius of the innermost concentric ring, as a share of the radius
RING_GAP = 60.0  # between two concentric rings
RING_MARGIN = 100.0  # around concentric rings, which have no labels outside
MIN_RING = 200.0  # thinner rings are not drawable
RING_LABEL = 400.0, 900.0  # a ring segment at least this thick and long shows its share
SERIES_BAND = 2600.0  # room right of the last pie for the series names ("labels")


@dataclass(frozen=True, slots=True)
class _Plot:
    """Where the pies are; shared by the layout and the hit test."""

    brackets: list[Annotation]
    levels: list[Annotation]
    legend_band: float
    left: float
    top: float
    width: float
    height: float
    slot: float
    cy: float
    radius: float
    inner: float  # radius of the hole
    start: float  # angle of the first segment
    turn: float  # angle all segments share
    concentric: bool
    exploded: frozenset[int]
    rings: int

    def cx(self, category: int) -> float:
        return self.left + (0.5 if self.concentric else category + 0.5) * self.slot

    def ring(self, category: int) -> tuple[float, float]:
        """The inner and the outer radius of the segments of ``category``."""
        if not self.concentric:
            return self.inner, self.radius
        thickness = (self.radius - self.inner) / self.rings
        inner = self.inner + category * thickness
        return inner, inner + thickness - RING_GAP


@dataclass(frozen=True, slots=True)
class _Segment:
    series: int
    start: float
    sweep: float
    cx: float  # of its own centre, which is moved if the segment is broken out
    cy: float
    inner: float
    outer: float

    def at(self, radius: float) -> tuple[float, float]:
        """The point at ``radius`` in the middle of the segment."""
        return polar(self.cx, self.cy, radius, self.start + self.sweep / 2)

    def covers(self, x: float, y: float) -> bool:
        dx, dy = x - self.cx, y - self.cy
        if not self.inner <= math.hypot(dx, dy) <= self.outer:
            return False
        # clockwise from 12 o'clock; ``-dy if dy else 0.0`` keeps the centre out of -0.0, where
        # atan2 would put it at 180 degrees
        angle = math.degrees(math.atan2(dx, -dy if dy else 0.0))
        return (angle - self.start) % 360 < self.sweep


def _plot(
    data: ChartData,
    doughnut: bool,
    width: float,
    height: float,
    fmt: Format,
    annotations: tuple[Annotation, ...],
    *,
    gauge: bool,
    concentric: bool,
    exploded: Sequence[int],
) -> _Plot:
    """Raises ``ValueError`` if the box leaves no room for the pies."""
    brackets, levels = notes.arrows(annotations, shares(data), "pie")
    inset_left, legend_band, inset_right, inset_bottom = legend_insets(fmt)
    top = legend_band + len(brackets) * LANE_HEIGHT
    band = SERIES_BAND if fmt.series_names == "labels" else 0.0
    plot_width = width - inset_left - inset_right - band - len(levels) * LEVEL_LANE_WIDTH
    plot_height = height - top - inset_bottom - CATEGORY_BAND
    count = max(len(data.categories), 1)
    slot = plot_width if concentric else plot_width / count
    moved = frozenset(i for i in exploded if i < len(data.series) and not concentric)
    # The outside labels must fit into the slot: they reach 1.15 r plus half a label box.
    reach = OUTSIDE_RADIUS + (BREAK_OUT if moved else 0.0)
    cy = top + plot_height / 2
    if concentric:
        radius = min(slot, plot_height) / 2 - RING_MARGIN
        if radius * (1 - RING_HOLE) / count < MIN_RING:
            raise ValueError("chart area too small")
    elif gauge:  # half as high: the labels reach above the arc and below its ends
        radius = min(slot / 2 - LABEL_WIDTH / 2, plot_height - LABEL_HEIGHT) / reach
        cy += radius * reach / 2
    else:
        radius = (min(slot, plot_height) / 2 - LABEL_WIDTH / 2) / reach
    if radius <= 0:
        raise ValueError("chart area too small")
    hole = RING_HOLE if concentric else DOUGHNUT_HOLE if doughnut or gauge else 0.0
    return _Plot(
        brackets=brackets,
        levels=levels,
        legend_band=legend_band,
        left=inset_left,
        top=top,
        width=plot_width,
        height=plot_height,
        slot=slot,
        cy=cy,
        radius=radius,
        inner=radius * hole,
        start=-90.0 if gauge else 0.0,
        turn=180.0 if gauge else 360.0,
        concentric=concentric,
        exploded=moved,
        rings=count,
    )


def _segments(data: ChartData, plot: _Plot, category: int, order: Sequence[int]) -> list[_Segment]:
    """The segments of one pie in drawing order; empty and negative values have none."""
    total = column_total(data, category)
    inner, outer = plot.ring(category)
    angle = plot.start
    out: list[_Segment] = []
    for index in order:
        value = data.series[index].values[category]
        if value is None or share(value, total) is None:
            continue
        sweep = value / total * plot.turn
        away = plot.radius * BREAK_OUT if index in plot.exploded else 0.0
        cx, cy = polar(plot.cx(category), plot.cy, away, angle + sweep / 2)
        out.append(_Segment(index, angle, sweep, cx, cy, inner, outer))
        angle += sweep
    return out


def layout_pie(
    data: ChartData,
    doughnut: bool,
    width: float,
    height: float,
    fmt: Format | None = None,
    annotations: tuple[Annotation, ...] = (),
    sort: SortOrder = "none",
    *,
    gauge: bool = False,
    concentric: bool = False,
    exploded: Sequence[int] = (),
) -> tuple[Primitive, ...]:
    """Lay out ``data`` into a ``width`` x ``height`` box.

    With ``sort`` the segments of each pie run in that order (largest first for ``descending``);
    it is a display order only, labels and arrows keep their data sheet series indices.

    Raises ``ValueError`` if the box leaves no room for the pies.
    """
    fmt = fmt or Format()
    plot = _plot(
        data,
        doughnut,
        width,
        height,
        fmt,
        annotations,
        gauge=gauge,
        concentric=concentric,
        exploded=exploded,
    )
    if not data.categories or not data.series:
        return ()

    out: list[Primitive] = []
    if fmt.series_names == "legend":
        out.extend(legend([s.name for s in data.series], width, fmt.legend, height))
    hollow = doughnut or gauge
    inside = plot.radius * ((1 + DOUGHNUT_HOLE) / 2 if hollow else INSIDE_RADIUS_PIE)
    arcs: dict[tuple[int, int], tuple[float, float]] = {}  # (category, series) -> arc midpoint
    orders = pie_order(data, sort)
    for c, category in enumerate(data.categories):
        total = column_total(data, c)
        percentages = consistent_shares([series.values[c] for series in data.series], total, fmt)
        outside: list[tuple[float, float, int]] = []  # (y, x, series) of the labels outside
        for segment in _segments(data, plot, c, orders[c]):
            index = segment.series
            arcs[(c, index)] = segment.at(segment.outer)
            out.append(
                Polygon(
                    sector(
                        segment.cx,
                        segment.cy,
                        segment.outer,
                        segment.inner,
                        segment.start,
                        segment.start + segment.sweep,
                    ),
                    index,
                    category=c,
                )
            )
            if segment.sweep < MIN_INSIDE_ANGLE and not concentric:
                # Labels outside their segment are collected and moved apart per side of the
                # pie after the loop, so that the labels of tiny segments do not overlap
                # (M16 decluttering).
                label_x, label_y = segment.at(plot.radius * OUTSIDE_RADIUS)
                outside.append((label_y, label_x, index))
                continue
            middle = (segment.inner + segment.outer) / 2
            label_x, label_y = segment.at(middle if concentric else inside)
            out.append(
                Text(
                    label_x - LABEL_WIDTH / 2,
                    label_y - LABEL_HEIGHT / 2,
                    LABEL_WIDTH,
                    LABEL_HEIGHT,
                    percentages[index] or "",
                    "center",
                    "value",
                    fill=index,
                    key=LabelKey("value", c, index),
                    hidden=concentric and not _fits_ring(segment, middle),
                )
            )
        for is_left in (True, False):
            entries = sorted(
                (entry for entry in outside if (entry[1] < plot.cx(c)) == is_left),
                key=lambda entry: -entry[0],
            )
            tops = spread([entry[0] - LABEL_HEIGHT / 2 for entry in entries], LABEL_HEIGHT)
            for (_, label_x, index), label_top in zip(entries, tops, strict=True):
                out.append(
                    Text(
                        label_x - LABEL_WIDTH / 2,
                        label_top,
                        LABEL_WIDTH,
                        LABEL_HEIGHT,
                        percentages[index] or "",
                        "center",
                        "value",
                        key=LabelKey("value", c, index),
                    )
                )
        if hollow and total > 0:
            out.append(_middle(data, plot, c, total, fmt, gauge=gauge))
        if not concentric:
            out.append(_name(plot, c * plot.slot, category))
    if concentric:
        names = ", ".join(data.categories)
        several = len(data.categories) > 1
        out.append(
            _name(plot, 0.0, text("rings_from_inside", fmt.language, names=names))
            if several
            else _name(plot, 0.0, names)
        )

    def end_series(arrow: Annotation) -> int | None:
        """The series the arrow's end measures: its own, or the start's when it has none."""
        return arrow.series_end if arrow.series_end is not None else arrow.series

    def anchor(category: int, series: int | None) -> tuple[float, float]:
        """Where an arrow meets what it measures: a segment's arc, or the top of the pie."""
        if series is None:
            return plot.cx(category), plot.cy - plot.ring(category)[1]
        return arcs.get((category, series), (plot.cx(category), plot.cy))

    arrow_data = shares(data)
    for lane, arrow in enumerate(plot.brackets):
        line_y = plot.top - lane * LANE_HEIGHT - LANE_LINE_GAP
        out.extend(
            bracket(
                anchor(arrow.start, arrow.series),
                anchor(arrow.end, end_series(arrow)),
                line_y,
                notes.label(arrow, arrow_data),
            )
        )
    right = plot.left + plot.width
    for lane, arrow in enumerate(plot.levels):
        out.extend(
            level_arrow(
                anchor(arrow.start, arrow.series),
                anchor(arrow.end, end_series(arrow)),
                right + lane * LEVEL_LANE_WIDTH + LEVEL_ARROW_INSET,
                notes.label(arrow, arrow_data),
            )
        )
    if fmt.series_names == "labels":
        lanes = len(plot.levels) * LEVEL_LANE_WIDTH
        out.extend(_series_names(data, right + lanes, plot.top, plot.height))
    return tuple(out)


def _fits_ring(segment: _Segment, middle: float) -> bool:
    """Whether a share is readable inside a ring segment whose middle has the radius ``middle``."""
    thickness, length = RING_LABEL
    return (
        segment.outer - segment.inner >= thickness
        and middle * math.radians(segment.sweep) >= length
    )


def _middle(
    data: ChartData, plot: _Plot, category: int, total: float, fmt: Format, *, gauge: bool
) -> Text:
    """The number in the hole: the sum, or the value a gauge of at most two series shows."""
    value = total
    if gauge and len(data.series) <= 2:
        value = next(iter(data.series)).values[category] or 0.0
    return Text(
        plot.cx(category) - plot.inner,
        plot.cy - (LABEL_HEIGHT if gauge else LABEL_HEIGHT / 2),
        2 * plot.inner,
        LABEL_HEIGHT,
        format_value(value, fmt),
        "center",
        "total",
        key=LabelKey("total", category),
    )


def _name(plot: _Plot, x: float, name: str) -> Text:
    """A category name below its pie, which starts ``x`` right of the plot's left edge."""
    gauge = plot.turn < 360.0  # the name follows the arc up, past the labels at its ends
    y = plot.cy + LABEL_HEIGHT / 2 if gauge else plot.top + plot.height
    return Text(plot.left + x, y, plot.slot, CATEGORY_BAND, name, "center", "category")


def _series_names(data: ChartData, left: float, top: float, plot_height: float) -> list[Primitive]:
    """A legend column right of the last pie, centred vertically."""
    first = top + (plot_height - len(data.series) * LABEL_HEIGHT) / 2
    out: list[Primitive] = []
    for index, series in enumerate(data.series):
        y = first + index * LABEL_HEIGHT
        out.append(Rect(left, y + (LABEL_HEIGHT - SWATCH) / 2, SWATCH, SWATCH, index))
        out.append(
            Text(
                left + SWATCH + SWATCH_GAP,
                y,
                SERIES_BAND - SWATCH - SWATCH_GAP,
                LABEL_HEIGHT,
                series.name,
                "left",
                "series",
            )
        )
    return out


def pie_at(
    data: ChartData,
    doughnut: bool,
    width: float,
    height: float,
    x: float,
    y: float,
    annotations: tuple[Annotation, ...] = (),
    fmt: Format | None = None,
    sort: SortOrder = "none",
    *,
    gauge: bool = False,
    concentric: bool = False,
    exploded: Sequence[int] = (),
) -> tuple[int, int | None] | None:
    """The segment at chart point (x, y): (category, series), or ``None``.

    Uses the geometry of :func:`layout_pie`; a click between the pies, outside them, in the hole
    of a doughnut or in the annotation lanes hits nothing.
    """
    try:
        plot = _plot(
            data,
            doughnut,
            width,
            height,
            fmt or Format(),
            annotations,
            gauge=gauge,
            concentric=concentric,
            exploded=exploded,
        )
    except ValueError:
        return None
    for category, order in enumerate(pie_order(data, sort)):
        for segment in _segments(data, plot, category, order):
            if segment.covers(x, y):
                return category, segment.series
    return None
