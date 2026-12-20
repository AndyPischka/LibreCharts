"""Layout of scatter and bubble charts.

Both axes are always drawn: a scatter chart is unreadable without them. They do not have to
include zero. Points are markers, or bubbles when they have a size (the areas are proportional to
the sizes, the largest bubble is ``MAX_BUBBLE`` of the shorter plot side, but never reaches out of
the box). Points of one group share a colour; a legend names the groups. Value lines run in lanes
right of the plot; difference and CAGR arrows (M14) measure the points' y values, in bracket lanes
above the plot or level lanes right of it. A CAGR counts the x distance of its two points.

Regions (M35) are light rectangles behind everything else, clipped to the plot.

The kinds and order of the primitives depend on the data only, never on the size (ADR 0007).
"""

from __future__ import annotations

import math
from collections.abc import Callable

from librecharts.core import annotations as notes
from librecharts.core import trend as trends_module
from librecharts.core import value_line
from librecharts.core.datasheet import ChartData, Series
from librecharts.core.layout.column import LANE_HEIGHT, LANE_LINE_GAP
from librecharts.core.layout.common import (
    AXIS_BAND,
    AXIS_TITLE_BAND,
    LABEL_HEIGHT,
    LEGEND_HEIGHT,
    LEVEL_ARROW_INSET,
    LEVEL_LABEL_GAP,
    LEVEL_LANE_WIDTH,
    TICK_GAP,
    TICK_HEIGHT,
    axis_title,
    bracket,
    category_title,
    format_value,
    legend,
    legend_insets,
    level_arrow,
    value_axis,
)
from librecharts.core.model import Annotation, Format, LabelKey, Region, Trend
from librecharts.core.primitives import (
    MARKER_SIZE,
    Bubble,
    Line,
    Marker,
    Part,
    Polyline,
    Primitive,
    Rect,
    Text,
    tag_from,
)
from librecharts.core.scale import Axis, nice_axis
from librecharts.core.scatter import ScatterData, levels

TOP_BAND = 600.0  # room above the plot so that the topmost marker or bubble is not cut off
X_AXIS_BAND = 1000.0  # room below the plot for the x tick labels
RIGHT_BAND = 1800.0  # room right of the plot for the label of the rightmost point
LABEL_WIDTH = 2400.0  # width of a point label box
LABEL_GAP = 100.0  # between a marker and its label
TICK_WIDTH = 1600.0  # width of an x tick label box
MAX_BUBBLE = 0.12  # diameter of the largest bubble, as a share of the shorter plot side
PICK_TOLERANCE = 900.0  # how far a click may miss a point and still pick it, 1/100 mm

_Scale = Callable[[float], float]


def scatter_axes(
    data: ScatterData,
    fmt: Format,
    annotations: tuple[Annotation, ...] = (),
    trends: tuple[Trend, ...] = (),
) -> tuple[Axis, Axis]:
    """The x and the y axis of a chart with at least one point: they cover the points, forecasts
    and value lines, or what the format says.

    Raises ``ValueError`` for a logarithmic y axis with a value that is not positive.
    """
    measured = levels(data)
    lines = notes.value_lines(annotations, measured, "scatter")
    marked = [value_line.resolved(annotation, measured) for annotation in lines]
    xs = [point.x for point in data.points]
    ys = [point.y for point in data.points] + [level for level in marked if level is not None]
    x_high = max([max(xs), *(max(xs) + item.forecast for item in trends)])
    shown = ChartData((), (Series("", tuple(ys)),))
    return (
        nice_axis(min(xs), x_high, include_zero=False),
        value_axis(shown, "clustered", fmt, include_zero=False),
    )


def layout_scatter(
    data: ScatterData,
    width: float,
    height: float,
    annotations: tuple[Annotation, ...] = (),
    fmt: Format | None = None,
    trends: tuple[Trend, ...] = (),
    regions: tuple[Region, ...] = (),
) -> tuple[Primitive, ...]:
    """Lay out ``data`` into a ``width`` x ``height`` box.

    Raises ``ValueError`` if the box leaves no room for the plot.
    """
    fmt = fmt or Format()
    measured = levels(data)
    lines = notes.value_lines(annotations, measured, "scatter")
    brackets, level_arrows = notes.arrows(annotations, measured, "scatter")
    inset_left, inset_top, inset_right, inset_bottom = legend_insets(fmt)
    top = (
        TOP_BAND
        + inset_top
        + (LEGEND_HEIGHT if any(data.groups) else 0.0)
        + len(brackets) * LANE_HEIGHT
    )
    title_band = AXIS_TITLE_BAND if fmt.axis_title else 0.0
    category_band = AXIS_TITLE_BAND if fmt.category_axis_title else 0.0
    plot_left = inset_left + title_band + AXIS_BAND
    plot_width = (
        width
        - plot_left
        - inset_right
        - RIGHT_BAND
        - (len(lines) + len(level_arrows)) * LEVEL_LANE_WIDTH
    )
    plot_height = height - top - inset_bottom - X_AXIS_BAND - category_band
    if plot_width <= 0 or plot_height <= 0:
        raise ValueError("chart area too small")
    if not data.points:
        return ()

    marked = [value_line.resolved(annotation, measured) for annotation in lines]
    shown = [level for level in marked if level is not None]
    x_axis, y_axis = scatter_axes(data, fmt, annotations, trends)

    def x(value: float) -> float:
        return plot_left + (value - x_axis.minimum) / (x_axis.maximum - x_axis.minimum) * plot_width

    def y(value: float) -> float:
        if y_axis.scale == "log":  # a trendline may fall to zero or below
            value = max(value, y_axis.minimum)
        return top + (1.0 - y_axis.fraction(value)) * plot_height

    plot_bottom = top + plot_height
    out: list[Primitive] = []
    if any(data.groups):
        out.extend(legend(list(data.groups), width))
    out.extend(_regions(regions, x_axis, y_axis, x, y))
    if fmt.gridlines:
        out.extend(_grid(x_axis, y_axis, x, y, plot_left, plot_width, top, plot_bottom))
    out.extend(_axes(x_axis, y_axis, x, y, plot_left, plot_bottom, fmt))
    if fmt.axis_title:
        out.extend(axis_title(fmt, 0.0, top, AXIS_TITLE_BAND, plot_height, rotated=True))
    if fmt.category_axis_title:
        out.extend(category_title(fmt, plot_left, plot_bottom + X_AXIS_BAND, plot_width))

    diameters = _bubble_diameters(data, top, plot_width, plot_height)
    # Big bubbles first, so that small ones stay visible on top of them.
    sized = sorted(
        (
            (number, p, d)
            for number, (p, d) in enumerate(zip(data.points, diameters, strict=True))
            if d > 0.0
        ),
        key=lambda item: -(item[1].size or 0.0),
    )
    out.extend(Bubble(x(p.x), y(p.y), d, p.group, category=number) for number, p, d in sized)
    out.extend(
        Marker(x(p.x), y(p.y), p.group, category=number)
        for number, (p, d) in enumerate(zip(data.points, diameters, strict=True))
        if d == 0.0
    )
    for number, point in enumerate(data.points):
        if not point.label:
            continue
        reach = (MARKER_SIZE if diameters[number] == 0.0 else diameters[number]) / 2
        left = x(point.x) + reach + LABEL_GAP
        out.append(
            Text(
                left,
                y(point.y) - LABEL_HEIGHT / 2,
                min(LABEL_WIDTH, width - left),  # ends at the box, like the bubbles
                LABEL_HEIGHT,
                point.label,
                "left",
                "value",
                key=LabelKey("value", number),
            )
        )
    for lane, level in enumerate(marked):
        if level is None:
            continue
        label_x = plot_left + plot_width + RIGHT_BAND + lane * LEVEL_LANE_WIDTH + LEVEL_ARROW_INSET
        start = len(out)
        out.extend(
            (
                Line(plot_left, y(level), plot_left + plot_width, y(level), "helper"),
                Text(
                    label_x,
                    y(level) - LABEL_HEIGHT / 2,
                    LEVEL_LANE_WIDTH - LEVEL_ARROW_INSET - LEVEL_LABEL_GAP,
                    LABEL_HEIGHT,
                    format_value(level, fmt),
                    "left",
                    "annotation",
                ),
            )
        )
        tag_from(out, start, Part("value_line", notes.position(annotations, lines[lane])))

    def anchor(index: int) -> tuple[float, float]:
        """Where an arrow meets the point: above the marker or the top of the bubble."""
        point = data.points[index]
        reach = (MARKER_SIZE if diameters[index] == 0.0 else diameters[index]) / 2
        return x(point.x), y(point.y) - reach

    for lane, arrow in enumerate(brackets):
        line_y = top - lane * LANE_HEIGHT - LANE_LINE_GAP
        out.extend(
            bracket(
                anchor(arrow.start),
                anchor(arrow.end),
                line_y,
                notes.label(arrow, measured, tuple(point.x for point in data.points)),
            )
        )
    for lane, arrow in enumerate(level_arrows):
        arrow_x = (
            plot_left
            + plot_width
            + RIGHT_BAND
            + (len(shown) + lane) * LEVEL_LANE_WIDTH
            + LEVEL_ARROW_INSET
        )
        out.extend(
            level_arrow(
                anchor(arrow.start),
                anchor(arrow.end),
                arrow_x,
                notes.label(arrow, measured, tuple(point.x for point in data.points)),
            )
        )
    for item in trends:
        points = [(point.x, point.y) for point in data.points if point.group == item.series]
        try:
            fitted = trends_module.fit(points, item.kind)
        except ValueError:
            fitted = None
        if fitted is None:
            continue
        first, last = min(x for x, _ in points), max(x for x, _ in points)
        start = len(out)
        out.append(
            Polyline(
                ((x(first), y(fitted.value(first))), (x(last), y(fitted.value(last)))),
                item.series,
            )
        )
        end = (x(last), y(fitted.value(last)))
        if item.forecast:
            forecast = (x(last + item.forecast), y(fitted.value(last + item.forecast)))
            out.append(Polyline((end, forecast), item.series, dashed=True))
            end = forecast
        if item.show_r2 or item.show_equation:
            out.append(
                Text(
                    end[0] + 150.0,
                    end[1] - LABEL_HEIGHT / 2,
                    3000.0,
                    LABEL_HEIGHT,
                    trends_module.label(fitted, fmt, equation=item.show_equation),
                    "left",
                    "annotation",
                )
            )
        tag_from(out, start, Part("trend", item.series))
    return tuple(out)


def _regions(
    regions: tuple[Region, ...], x_axis: Axis, y_axis: Axis, x: _Scale, y: _Scale
) -> list[Primitive]:
    """The regions, cut off at the axes; one that lies outside them is not drawn."""

    def cut(axis: Axis, low: float | None, high: float | None) -> tuple[float, float]:
        return (
            axis.minimum if low is None else max(low, axis.minimum),
            axis.maximum if high is None else min(high, axis.maximum),
        )

    out: list[Primitive] = []
    for index, region in enumerate(regions):
        x1, x2 = cut(x_axis, region.x1, region.x2)
        y1, y2 = cut(y_axis, region.y1, region.y2)
        if x1 >= x2 or y1 >= y2:
            continue
        left, top, start = x(x1), y(y2), len(out)
        out.append(Rect(left, top, x(x2) - left, y(y1) - top, region.color, tint=True))
        if region.text:
            out.append(
                Text(
                    left + LABEL_GAP,
                    top,
                    max(x(x2) - left - LABEL_GAP, 0.0),
                    LABEL_HEIGHT,
                    region.text,
                    "left",
                    "annotation",
                )
            )
        tag_from(out, start, Part("region", index))
    return out


def _bubble_diameters(
    data: ScatterData, top: float, plot_width: float, plot_height: float
) -> list[float]:
    """The diameter of every point's bubble, 0 for a plain marker (shared with the hit test)."""
    biggest = max((p.size for p in data.points if p.size is not None), default=0.0)
    if biggest <= 0:
        return [0.0] * len(data.points)
    # A bubble on the edge of the plot must not reach out of the box: the group shape would grow,
    # and every redraw at the group's size would widen the chart further.
    edge = min(top, AXIS_BAND, X_AXIS_BAND, RIGHT_BAND)
    largest = min(MAX_BUBBLE * min(plot_width, plot_height), 2 * edge)
    return [largest * math.sqrt((p.size or 0.0) / biggest) for p in data.points]


def scatter_at(
    data: ScatterData,
    width: float,
    height: float,
    x: float,
    y: float,
    annotations: tuple[Annotation, ...] = (),
    fmt: Format | None = None,
    trends: tuple[Trend, ...] = (),
) -> tuple[int, None] | None:
    """The point at chart point (x, y), or ``None``.

    Uses the geometry of :func:`layout_scatter`; a click near a point picks it, inside a bubble
    everywhere, but points in the annotation lanes or outside the plot hit nothing.
    """
    fmt = fmt or Format()
    measured = levels(data)
    lines = notes.value_lines(annotations, measured, "scatter")
    brackets, level_arrows = notes.arrows(annotations, measured, "scatter")
    inset_left, inset_top, inset_right, inset_bottom = legend_insets(fmt)
    top = (
        TOP_BAND
        + inset_top
        + (LEGEND_HEIGHT if any(data.groups) else 0.0)
        + len(brackets) * LANE_HEIGHT
    )
    title_band = AXIS_TITLE_BAND if fmt.axis_title else 0.0
    category_band = AXIS_TITLE_BAND if fmt.category_axis_title else 0.0
    plot_left = inset_left + title_band + AXIS_BAND
    plot_width = (
        width
        - plot_left
        - inset_right
        - RIGHT_BAND
        - (len(lines) + len(level_arrows)) * LEVEL_LANE_WIDTH
    )
    plot_height = height - top - inset_bottom - X_AXIS_BAND - category_band
    if not data.points or plot_width <= 0 or plot_height <= 0:
        return None
    if not plot_left <= x <= plot_left + plot_width or not top <= y <= top + plot_height:
        return None
    x_axis, y_axis = scatter_axes(data, fmt, annotations, trends)

    def px(value: float) -> float:
        return plot_left + (value - x_axis.minimum) / (x_axis.maximum - x_axis.minimum) * plot_width

    def py(value: float) -> float:
        return top + (1.0 - y_axis.fraction(value)) * plot_height

    diameters = _bubble_diameters(data, top, plot_width, plot_height)
    best: tuple[float, int] | None = None
    for index, point in enumerate(data.points):
        distance = math.hypot(x - px(point.x), y - py(point.y))
        reach = (diameters[index] if diameters[index] > 0.0 else MARKER_SIZE) / 2
        if distance - reach > PICK_TOLERANCE:
            continue
        if best is None or distance - reach < best[0]:
            best = (distance - reach, index)
    if best is None:
        return None
    return best[1], None


def _grid(
    x_axis: Axis,
    y_axis: Axis,
    x: _Scale,
    y: _Scale,
    plot_left: float,
    plot_width: float,
    plot_top: float,
    plot_bottom: float,
) -> list[Primitive]:
    """Light lines at every tick except the first one (the axis covers it)."""
    return [
        *(
            Line(plot_left, y(tick), plot_left + plot_width, y(tick), "grid")
            for tick in y_axis.ticks()
            if tick != y_axis.minimum
        ),
        *(
            Line(x(tick), plot_top, x(tick), plot_bottom, "grid")
            for tick in x_axis.ticks()
            if tick != x_axis.minimum
        ),
    ]


def _axes(
    x_axis: Axis,
    y_axis: Axis,
    x: _Scale,
    y: _Scale,
    plot_left: float,
    plot_bottom: float,
    fmt: Format,
) -> list[Primitive]:
    out: list[Primitive] = [
        Line(plot_left, y(y_axis.maximum), plot_left, plot_bottom, "axis"),
        Line(plot_left, plot_bottom, x(x_axis.maximum), plot_bottom, "axis"),
    ]
    out.extend(
        Text(
            0,
            y(tick) - TICK_HEIGHT / 2,
            plot_left - TICK_GAP,
            TICK_HEIGHT,
            format_value(tick, fmt),
            "right",
            "axis",
        )
        for tick in y_axis.ticks()
    )
    out.extend(
        Text(
            x(tick) - TICK_WIDTH / 2,
            plot_bottom + TICK_GAP,
            TICK_WIDTH,
            TICK_HEIGHT,
            format_value(tick, fmt),
            "center",
            "axis",
        )
        for tick in x_axis.ticks()
    )
    return out
