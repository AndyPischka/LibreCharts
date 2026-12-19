"""Layout of stacked and clustered bar charts (horizontal columns).

Categories run top to bottom in data order, values left to right. As in the column layout no value
axis is drawn by default; the kinds and order of the primitives depend only on the data and the
format, never on the size. Category names sit in a band on the left, outside labels (totals,
clustered values) on the right of the bars. Negative values grow to the left and their outside
labels get extra room next to the names.

Annotations are the column layout turned by 90 degrees: bracket arrows (difference, CAGR) run in
lanes right of the outside labels, one lane per arrow, the first one closest to the plot; level
arrows and value lines run in lanes below the plot. A category gap (M14) widens the empty space
between two adjacent categories; a group bracket runs in a bracket lane right of the outside
labels and spans the centres of its categories, with its label beside the line. An axis break
removes a value range from the scale (core/axis_break.py): bars reaching beyond it get a vertical
break mark, ticks inside the range are left out and the axis line gets a break mark.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from librecharts.core import annotations as notes
from librecharts.core import value_line
from librecharts.core.axis_break import Break, column_tops, resolve
from librecharts.core.axis_break import axis as shortened_axis
from librecharts.core.datasheet import ChartData, with_error_margins, with_from_levels
from librecharts.core.layout.column import (
    BREAK_GAP,
    BREAK_OVERHANG,
    BREAK_SLANT,
)
from librecharts.core.layout.common import (
    AXIS_TITLE_BAND,
    BRACKET_TICK,
    GAP_RATIO,
    GAP_WIDTH,
    MIN_ARROW_LABEL_WIDTH,
    TICK_GAP,
    TICK_HEIGHT,
    axis_title,
    baseline_cut,
    category_title,
    column_top,
    format_value,
    legend,
    legend_insets,
    slot_at,
    slot_start,
    spread,
    spread_back,
    value_axis,
    visible_ticks,
)
from librecharts.core.model import Annotation, Format, Grouping, LabelKey
from librecharts.core.percent import column_total, negative_total
from librecharts.core.primitives import (
    BACKGROUND,
    Align,
    Line,
    Part,
    Primitive,
    Rect,
    Text,
    TextRole,
    tag_from,
    tagged,
)
from librecharts.core.rounding import consistent, consistent_shares
from librecharts.core.scale import Axis

PERCENT_AXIS = Axis(0.0, 100.0, 20.0)  # the fixed scale of a 100 % chart

LEFT_BAND = 3000.0  # room left of the plot for category names
RIGHT_BAND = 1200.0  # room right of the plot for outside labels of positive values and totals
LABEL_WIDTH = 1200.0  # width of an outside value or total label box (incl. LABEL_GAP)
LABEL_HEIGHT = 600.0
LABEL_GAP = 150.0  # between a bar end and its outside label, and before the category names
MIN_SEGMENT_FOR_LABEL = 800.0  # segments narrower than this get no inside label
ANCHOR_GAP = 100.0  # between a bar's outside label and the line of a bracket arrow
BRACKET_LANE_WIDTH = 2200.0  # room right of the plot for one bracket arrow and its label
BRACKET_INSET = 300.0  # from a bracket lane's left edge to its vertical line
BRACKET_LABEL_GAP = 150.0  # between a bracket arrow's vertical line and its label
LEVEL_LANE_HEIGHT = 1100.0  # room below the plot for one level arrow and its label
LEVEL_ARROW_INSET = 200.0  # from a level lane's top edge to its arrow
LEVEL_LABEL_GAP = 100.0  # between a level arrow and its label
SERIES_BAND = 2600.0  # room right of the lanes for series names
SERIES_LABEL_GAP = 150.0
AXIS_BAND_HEIGHT = 700.0  # room below the plot for tick labels
TICK_WIDTH = 1600.0  # width of one tick label box
ERROR_CAP = 150.0  # half the height of an error bar's cap, 1/100 mm

_XScale = Callable[[float], float]


def layout_bar(
    data: ChartData,
    grouping: Grouping,
    width: float,
    height: float,
    annotations: tuple[Annotation, ...] = (),
    percent: bool = False,
    fmt: Format | None = None,
    length_per_unit: float | None = None,
    bases: tuple[tuple[float | None, ...], ...] | None = None,
    errors: tuple[tuple[float | None, ...], ...] | None = None,
) -> tuple[Primitive, ...]:
    """Lay out ``data`` into a ``width`` x ``height`` box.

    With ``percent`` the bars are 100 % long and the segments show their share; such a chart has
    no annotations (they stay stored but are neither drawn nor offered).

    With ``bases`` the chart shows floating bars: each series is drawn between its from level
    (``bases[i][c]``, baseline when empty) and its to level (the series value), clustered, and
    labelled with the to value outside the floating end.

    With ``errors`` every bar gets a whisker with caps at value ± ``errors[i][c]``; the scale
    covers value ± error as well.

    ``length_per_unit`` (same-scale group, ADR 0017) draws one value unit as that many 1/100 mm and
    anchors the scale at the plot's left edge, so a shallower chart leaves empty space on the right.
    Such a chart ignores an axis break.

    Raises ``ValueError`` if the box leaves no room for the plot.
    """
    fmt = fmt or Format()
    if percent:
        brackets, levels, lines, gaps, groups = [], [], [], [], []
    else:
        brackets, levels = notes.arrows(annotations, data, "bar")
        lines = notes.value_lines(annotations, data, "bar")
        gaps = notes.category_gaps(annotations, data, "bar")
        groups = notes.group_brackets(annotations, data, "bar")
    # Floating bars: the scale covers the from levels as well, and the bars measure clustered.
    if bases is not None:
        scale_data = with_from_levels(data, bases)
        scale_grouping: Grouping = "clustered"
    elif errors is not None:  # the scale covers value ± error as well
        scale_data = with_error_margins(data, errors)
        scale_grouping = grouping
    else:
        scale_data = data
        scale_grouping = grouping
    gap_starts = tuple(sorted({gap.start for gap in gaps}))
    plot_left, plot_top, plot_width, plot_height = _plot(
        scale_data,
        width,
        height,
        len(brackets) + len(groups),
        len(levels) + len(lines),
        fmt,
        percent,
    )
    if plot_height <= 0 or plot_width <= 0:
        raise ValueError("chart area too small")
    if not data.categories or not data.series:
        return ()

    cut = (
        None
        if percent or length_per_unit is not None
        else resolve(annotations, scale_data, scale_grouping)
    )
    axis = (
        PERCENT_AXIS
        if percent
        else (
            shortened_axis(scale_data, scale_grouping, cut)
            if cut
            else value_axis(scale_data, scale_grouping, fmt)
        )
    )
    span = axis.maximum - axis.minimum
    fold = cut.fold if cut else _same

    def x(value: float) -> float:
        value = max(value, axis.minimum)
        if length_per_unit is not None:
            return plot_left + (value - axis.minimum) * length_per_unit
        return plot_left + (fold(value) - axis.minimum) / span * plot_width

    count = len(data.categories)
    slot = (plot_height - GAP_WIDTH * len(gap_starts)) / count
    if slot <= 0:
        raise ValueError("chart area too small")
    thickness = slot * (1 - GAP_RATIO)

    def slot_y(category: int) -> float:
        """The top edge of ``category``'s slot, shifted by the category gaps before it."""
        return slot_start(plot_top, category, slot, gap_starts)

    def centre(category: int) -> float:
        """The centre of ``category``'s slot."""
        return slot_y(category) + slot / 2

    plot_bottom = plot_top + plot_height
    out: list[Primitive] = []
    if fmt.series_names == "legend":
        out.extend(legend([s.name for s in data.series], width, fmt.legend, height))
    out.append(Line(x(0), plot_top, x(0), plot_bottom, "baseline"))
    if fmt.axis:
        if fmt.gridlines:
            out.extend(_grid(axis, cut, x, plot_top, plot_bottom))
        out.extend(_axis(axis, cut, x, plot_bottom, fmt))
    if fmt.axis_title:
        out.extend(axis_title(fmt, plot_left, 0.0, plot_width, AXIS_TITLE_BAND, rotated=False))
    if fmt.category_axis_title:
        out.extend(
            category_title(
                fmt,
                plot_left,
                plot_bottom + (1500.0 if fmt.axis else 0.0),
                plot_width,
            )
        )
    if axis.minimum > 0:
        out.extend(baseline_cut(plot_left, plot_bottom, vertical=False))

    for c, category in enumerate(data.categories):
        slot_top = slot_y(c)
        bar_y = slot_top + (slot - thickness) / 2
        if bases is not None:
            out.extend(_range_bar(data, bases, c, bar_y, thickness, x, cut, fmt))
        elif grouping == "stacked":
            out.extend(
                _stacked_bar(
                    data, c, bar_y, thickness, x, cut, percent=percent, fmt=fmt, width=width
                )
            )
        else:
            out.extend(_clustered_bar(data, c, bar_y, thickness, x, cut, fmt))
        if errors is not None:
            out.extend(_bar_error_bars(data, errors, c, bar_y, thickness, x, cut, grouping))
        out.append(
            Text(0, slot_top, LEFT_BAND - LABEL_GAP, slot, category, "right", "category"),
        )

    def edges(category: int, series: int | None) -> tuple[float, float]:
        """Top and bottom edge of the measured bar, or of one bar of a clustered chart."""
        bar_y = slot_y(category) + (slot - thickness) / 2
        clustered = grouping == "clustered" or bases is not None  # floating bars are clustered
        if series is not None and clustered:
            bar_height = thickness / len(data.series)
            return bar_y + series * bar_height, bar_y + (series + 1) * bar_height
        return bar_y, bar_y + thickness

    def anchor(category: int, series: int | None) -> tuple[float, float]:
        """Where a bracket arrow meets a bar: right of its outside label, at mid-height."""
        top, bottom = edges(category, series)
        measured_grouping = "clustered" if bases is not None else grouping
        end = x(column_top(data, measured_grouping, category, series))
        return end + LABEL_WIDTH + ANCHOR_GAP, (top + bottom) / 2

    def level(category: int, series: int | None) -> tuple[float, float]:
        """Where a level arrow's helper line starts: bottom edge, at the measured value."""
        value = notes.measured_value(data, category, series) or 0.0
        return x(value), edges(category, series)[1]

    def end_series(arrow: Annotation) -> int | None:
        """The series the arrow's end measures: its own, or the start's when it has none."""
        return arrow.series_end if arrow.series_end is not None else arrow.series

    lane_start = plot_left + plot_width + RIGHT_BAND
    for lane, arrow in enumerate(brackets):
        out.extend(
            bracket_lane(
                anchor(arrow.start, arrow.series),
                anchor(arrow.end, end_series(arrow)),
                lane_start + lane * BRACKET_LANE_WIDTH + BRACKET_INSET,
                notes.label(arrow, data),
            )
        )
    for lane, group in enumerate(groups):
        drawn = _group_bracket(
            centre(group.start),
            centre(group.end),
            lane_start + (len(brackets) + lane) * BRACKET_LANE_WIDTH + BRACKET_INSET,
            group.text,
        )
        out.extend(tagged(drawn, Part("group_bracket", notes.position(annotations, group))))
    lane_top = plot_bottom + (AXIS_BAND_HEIGHT if fmt.axis else 0.0)
    for lane, arrow in enumerate(levels):
        out.extend(
            level_lane(
                level(arrow.start, arrow.series),
                level(arrow.end, end_series(arrow)),
                lane_top + lane * LEVEL_LANE_HEIGHT + LEVEL_ARROW_INSET,
                notes.label(arrow, data),
            )
        )
    for lane, annotation in enumerate(lines):
        start = len(out)
        out.extend(
            _value_line(
                annotation,
                data,
                x,
                fold,
                plot_top,
                plot_height,
                lane_top,
                len(levels) + lane,
                fmt,
            )
        )
        tag_from(out, start, Part("value_line", notes.position(annotations, annotation)))
    if fmt.series_names == "labels":
        out.extend(
            _series_names(
                data,
                grouping,
                thickness,
                slot_y,
                slot,
                lane_start + (len(brackets) + len(groups)) * BRACKET_LANE_WIDTH,
            )
        )
    return tuple(out)


def natural_length_per_unit(
    data: ChartData,
    grouping: Grouping,
    width: float,
    height: float,
    annotations: tuple[Annotation, ...] = (),
    percent: bool = False,
    fmt: Format | None = None,
    bases: tuple[tuple[float | None, ...], ...] | None = None,
    errors: tuple[tuple[float | None, ...], ...] | None = None,
) -> float | None:
    """How many 1/100 mm one value unit gets when the chart is drawn alone at this size."""
    if percent:
        return None
    fmt = fmt or Format()
    brackets, levels = notes.arrows(annotations, data, "bar")
    lines = notes.value_lines(annotations, data, "bar")
    groups = notes.group_brackets(annotations, data, "bar")
    if bases is not None:  # floating bars: the scale covers the from levels as well
        scale_data = with_from_levels(data, bases)
        scale_grouping: Grouping = "clustered"
    elif errors is not None:  # error bars: the scale covers value ± error as well
        scale_data = with_error_margins(data, errors)
        scale_grouping = grouping
    else:
        scale_data = data
        scale_grouping = grouping
    _, _, plot_width, plot_height = _plot(
        scale_data, width, height, len(brackets) + len(groups), len(levels) + len(lines), fmt, False
    )
    if plot_width <= 0 or plot_height <= 0 or not data.categories or not data.series:
        return None
    cut = resolve(annotations, scale_data, scale_grouping)
    axis = (
        shortened_axis(scale_data, scale_grouping, cut)
        if cut
        else value_axis(scale_data, scale_grouping, fmt)
    )
    span = axis.maximum - axis.minimum
    if span <= 0:
        return None
    return plot_width / span


def _same(value: float) -> float:
    return value


def _plot(
    data: ChartData,
    width: float,
    height: float,
    brackets: int,
    lanes: int,
    fmt: Format,
    percent: bool = False,
) -> tuple[float, float, float, float]:
    """Left edge, top edge, width and height of the plot area."""
    has_negative = not percent and any(
        v is not None and v < 0 for s in data.series for v in s.values
    )
    # Labels of negative bars hang to the left of them and must not run into the category names.
    inset_left, plot_top, inset_right, inset_bottom = legend_insets(fmt)
    if fmt.axis_title:
        plot_top += AXIS_TITLE_BAND
    if fmt.category_axis_title:
        inset_bottom += AXIS_TITLE_BAND
    plot_left = inset_left + LEFT_BAND + (LABEL_WIDTH if has_negative else 0.0)
    series_band = SERIES_BAND if fmt.series_names == "labels" else 0.0
    plot_width = (
        width - plot_left - inset_right - RIGHT_BAND - brackets * BRACKET_LANE_WIDTH - series_band
    )
    axis_band = AXIS_BAND_HEIGHT if fmt.axis else 0.0
    plot_height = height - plot_top - inset_bottom - axis_band - lanes * LEVEL_LANE_HEIGHT
    return plot_left, plot_top, plot_width, plot_height


def _axis(
    axis: Axis, cut: Break | None, x: _XScale, plot_bottom: float, fmt: Format
) -> list[Primitive]:
    """The horizontal axis line and tick labels below the plot."""
    out: list[Primitive] = [
        Line(x(axis.minimum), plot_bottom, x(axis.maximum), plot_bottom, "axis"),
    ]
    for tick in visible_ticks(axis, cut):
        left = x(cut.fold(tick) if cut else tick) - TICK_WIDTH / 2
        out.append(
            Text(
                left,
                plot_bottom + TICK_GAP,
                TICK_WIDTH,
                TICK_HEIGHT,
                format_value(tick, fmt),
                "center",
                "axis",
            )
        )
    if cut:
        out.extend(_axis_break_mark(x(cut.lower), plot_bottom))
    return out


def _grid(
    axis: Axis, cut: Break | None, x: _XScale, plot_top: float, plot_bottom: float
) -> list[Primitive]:
    """Light vertical lines behind the bars, one per tick except zero (the baseline covers it)."""
    return [
        Line(
            x(cut.fold(tick) if cut else tick),
            plot_top,
            x(cut.fold(tick) if cut else tick),
            plot_bottom,
            "grid",
        )
        for tick in visible_ticks(axis, cut)
        if tick != 0
    ]


def _axis_break_mark(x_break: float, y: float) -> list[Primitive]:
    """A white gap and two slanted lines across the horizontal axis line."""
    left = x_break - BREAK_GAP / 2
    mark: list[Primitive] = [
        Rect(left, y - BREAK_GAP / 2, BREAK_GAP, BREAK_GAP, BACKGROUND),
        Line(left, y - BREAK_GAP / 2, left + BREAK_SLANT, y + BREAK_GAP / 2, "axis"),
        Line(
            left + BREAK_GAP - BREAK_SLANT,
            y - BREAK_GAP / 2,
            left + BREAK_GAP,
            y + BREAK_GAP / 2,
            "axis",
        ),
    ]
    return tagged(mark, Part("axis_break"))


def _value_line(
    annotation: Annotation,
    data: ChartData,
    x: _XScale,
    fold: _XScale,
    plot_top: float,
    plot_height: float,
    lane_top: float,
    lane: int,
    fmt: Format,
) -> list[Primitive]:
    level = value_line.resolved(annotation, data)
    if level is None:
        return []
    line_x = x(fold(level))
    label_top = lane_top + lane * LEVEL_LANE_HEIGHT + LEVEL_LABEL_GAP
    return [
        Line(line_x, plot_top, line_x, plot_top + plot_height, "helper"),
        Text(
            line_x - TICK_WIDTH / 2,
            label_top,
            TICK_WIDTH,
            LABEL_HEIGHT,
            format_value(level, fmt),
            "center",
            "annotation",
        ),
    ]


def _series_names(
    data: ChartData,
    grouping: Grouping,
    thickness: float,
    slot_y: Callable[[int], float],
    slot: float,
    band_x: float,
) -> list[Primitive]:
    """One series name per series, level with the last category's segments or bars."""
    last = len(data.categories) - 1
    labelled: list[tuple[float, str]] = []
    if grouping == "stacked":
        bar_y = slot_y(last) + (slot - thickness) / 2
        for series in data.series:
            labelled.append((bar_y + thickness / 2 - LABEL_HEIGHT / 2, series.name))
    else:
        bar_height = thickness / len(data.series)
        for i, series in enumerate(data.series):
            centre = slot_y(last) + (slot - thickness) / 2 + (i + 0.5) * bar_height
            labelled.append((centre - LABEL_HEIGHT / 2, series.name))
    labelled.sort(key=lambda item: item[0], reverse=True)
    tops = spread([top for top, _ in labelled], LABEL_HEIGHT)
    return [
        Text(
            band_x + SERIES_LABEL_GAP,
            top,
            SERIES_BAND - SERIES_LABEL_GAP,
            LABEL_HEIGHT,
            name,
            "left",
            "series",
        )
        for top, (_, name) in zip(tops, labelled, strict=True)
    ]


def bar_at(
    data: ChartData,
    grouping: Grouping,
    width: float,
    height: float,
    annotations: tuple[Annotation, ...],
    x: float,
    y: float,
    fmt: Format | None = None,
) -> tuple[int, int | None] | None:
    """The category (and, for a bar of a clustered chart, the series) at chart point (x, y).

    Uses the geometry of :func:`layout_bar`. Points in the arrow lanes or outside the box hit
    nothing; between the bars of a clustered category the series is ``None``.
    """
    fmt = fmt or Format()
    brackets, levels = notes.arrows(annotations, data, "bar")
    lines = notes.value_lines(annotations, data, "bar")
    gaps = notes.category_gaps(annotations, data, "bar")
    groups = notes.group_brackets(annotations, data, "bar")
    gap_starts = tuple(sorted({gap.start for gap in gaps}))
    plot_left, plot_top, plot_width, plot_height = _plot(
        data, width, height, len(brackets) + len(groups), len(levels) + len(lines), fmt
    )
    count = len(data.categories)
    slot = (
        (plot_height - GAP_WIDTH * len(gap_starts)) / count
        if count and plot_height > GAP_WIDTH * len(gap_starts)
        else 0.0
    )
    if not data.categories or plot_width <= 0 or plot_height <= 0 or slot <= 0:
        return None
    if not 0 <= x < plot_left + plot_width + RIGHT_BAND:
        return None
    if not plot_top <= y < plot_top + plot_height:
        return None
    category = slot_at(plot_top, y, slot, count, gap_starts)
    if category is None:
        return None
    if grouping == "stacked" or not data.series:
        return category, None
    thickness = slot * (1 - GAP_RATIO)
    offset = y - slot_start(plot_top, category, slot, gap_starts) - (slot - thickness) / 2
    if not 0 <= offset < thickness:
        return category, None
    return category, int(offset // (thickness / len(data.series)))


def bracket_lane(
    start: tuple[float, float], end: tuple[float, float], lane_x: float, label: str
) -> list[Primitive]:
    """Out from ``start`` to ``lane_x``, along it, back onto ``end`` with an arrowhead."""
    (x1, y1), (x2, y2) = start, end
    return [
        Line(x1, y1, lane_x, y1, "annotation"),
        Line(lane_x, y1, lane_x, y2, "annotation"),
        Line(lane_x, y2, x2, y2, "annotation", arrow=True),
        Text(
            lane_x + BRACKET_LABEL_GAP,
            (y1 + y2 - LABEL_HEIGHT) / 2,
            BRACKET_LANE_WIDTH - BRACKET_INSET - BRACKET_LABEL_GAP,
            LABEL_HEIGHT,
            label,
            "left",
            "annotation",
        ),
    ]


def _group_bracket(top: float, bottom: float, lane_x: float, label: str) -> list[Primitive]:
    """A bracket over the categories from ``top`` to ``bottom``, its label beside the line."""
    out: list[Primitive] = [
        Line(lane_x, top, lane_x + BRACKET_TICK, top, "annotation"),
        Line(lane_x, top, lane_x, bottom, "annotation"),
        Line(lane_x, bottom, lane_x + BRACKET_TICK, bottom, "annotation"),
    ]
    if label:
        out.append(
            Text(
                lane_x + BRACKET_LABEL_GAP,
                (top + bottom - LABEL_HEIGHT) / 2,
                BRACKET_LANE_WIDTH - BRACKET_INSET - BRACKET_LABEL_GAP,
                LABEL_HEIGHT,
                label,
                "left",
                "annotation",
            )
        )
    return out


def level_lane(
    start: tuple[float, float], end: tuple[float, float], arrow_y: float, label: str
) -> list[Primitive]:
    """Dashed lines from both levels down to ``arrow_y``, an arrow from one level to the other."""
    (x1, y1), (x2, y2) = start, end
    label_width = max(abs(x2 - x1), MIN_ARROW_LABEL_WIDTH)
    return [
        Line(x1, y1, x1, arrow_y, "helper"),
        Line(x2, y2, x2, arrow_y, "helper"),
        Line(x1, arrow_y, x2, arrow_y, "annotation", arrow=True),
        Text(
            (x1 + x2 - label_width) / 2,
            arrow_y + LEVEL_LABEL_GAP,
            label_width,
            LABEL_HEIGHT,
            label,
            "center",
            "annotation",
        ),
    ]


def _break_mark(x: float, y: float, thickness: float, overhang: float) -> list[Primitive]:
    """A white vertical gap across a bar at ``x`` with two parallel slanted lines."""
    left, top, bottom = x - BREAK_GAP / 2, y - overhang, y + thickness + overhang
    mark: list[Primitive] = [
        Rect(left, top, BREAK_GAP, bottom - top, BACKGROUND),
        Line(left, top, left + BREAK_SLANT, bottom, "annotation"),
        Line(left + BREAK_GAP - BREAK_SLANT, top, left + BREAK_GAP, bottom, "annotation"),
    ]
    return tagged(mark, Part("axis_break"))


def _stacked_bar(
    data: ChartData,
    c: int,
    y: float,
    thickness: float,
    x: _XScale,
    cut: Break | None,
    *,
    percent: bool = False,
    fmt: Format,
    width: float,
) -> list[Primitive]:
    if percent:
        return _percent_bar(data, c, y, thickness, x, fmt, width)
    out: list[Primitive] = []
    texts = consistent(
        [series.values[c] for series in data.series],
        sum(v for s in data.series if (v := s.values[c]) is not None),
        fmt,
    )
    positive = negative = 0.0
    segments = 0
    # The lanes of the labels that do not fit into their segment (M16): right of the bar's right
    # end and left of its left end, one label width per slot. The total joins the lane of the
    # positive end unless the bar has no positive segment.
    right_edge = x(column_total(data, c))
    left_edge = x(negative_total(data, c))
    right_lane: list[tuple[int, Text]] = []  # (index into ``out``, label), one entry per slot
    left_lane: list[tuple[int, Text]] = []

    def outside(
        text: str,
        role: TextRole,
        key: LabelKey,
        left: float,
        align: Align,
        lane: list[tuple[int, Text]],
    ) -> None:
        """Append a lane label (plain text, no segment fill) and book its slot."""
        label = Text(
            left,
            y + (thickness - LABEL_HEIGHT) / 2,
            LABEL_WIDTH - LABEL_GAP,
            LABEL_HEIGHT,
            text,
            align,
            role,
            key=key,
        )
        out.append(label)
        lane.append((len(out) - 1, label))

    for i, series in enumerate(data.series):
        value = series.values[c]
        if value is None or value == 0:
            continue
        segments += 1
        if value > 0:
            left, right = x(positive), x(positive + value)
            positive += value
        else:
            left, right = x(negative + value), x(negative)
            negative += value
        out.append(Rect(left, y, right - left, thickness, i, category=c))
        # Always emit the label right after its segment: the structure must not depend on the
        # size, so a resized chart can be re-laid out in place (lo/render.py). A segment too
        # narrow to hold its label gets a slot in the lane at its outer end instead (M16
        # decluttering).
        if right - left >= MIN_SEGMENT_FOR_LABEL:
            out.append(
                Text(
                    left,
                    y,
                    right - left,
                    thickness,
                    texts[i] or "",
                    "center",
                    "value",
                    fill=i,
                    key=LabelKey("value", c, i),
                )
            )
        elif value > 0:
            outside(
                texts[i] or "",
                "value",
                LabelKey("value", c, i),
                right_edge + LABEL_GAP + len(right_lane) * (LABEL_WIDTH - LABEL_GAP),
                "left",
                right_lane,
            )
        else:
            outside(
                texts[i] or "",
                "value",
                LabelKey("value", c, i),
                left_edge - LABEL_GAP - (len(left_lane) + 1) * (LABEL_WIDTH - LABEL_GAP),
                "right",
                left_lane,
            )
    if segments >= 2:  # a single segment's total would just repeat its own label
        total = format_value(positive + negative, fmt)
        if positive > 0.0:
            outside(
                total,
                "total",
                LabelKey("total", c),
                right_edge + LABEL_GAP + len(right_lane) * (LABEL_WIDTH - LABEL_GAP),
                "left",
                right_lane,
            )
        else:
            outside(
                total,
                "total",
                LabelKey("total", c),
                left_edge - LABEL_GAP - (len(left_lane) + 1) * (LABEL_WIDTH - LABEL_GAP),
                "right",
                left_lane,
            )
    # A lane grows past the chart box with every label; it moves back as a whole instead — a
    # shape outside the box would grow the chart group on every redraw (test_layout_chart) —
    # and then covers the bar it labels.
    lefts = spread_back([label.x for _, label in right_lane], LABEL_WIDTH - LABEL_GAP, width)
    for (index, label), left in zip(right_lane, lefts, strict=True):
        out[index] = replace(label, x=left)
    lefts = spread([label.x for _, label in left_lane], LABEL_WIDTH - LABEL_GAP)
    for (index, label), left in zip(left_lane, lefts, strict=True):
        out[index] = replace(label, x=left)
    if cut and cut.cuts(column_tops(data, "stacked")[c]):
        out.extend(_break_mark(x(cut.lower), y, thickness, BREAK_OVERHANG))
    return out


def _percent_bar(
    data: ChartData, c: int, y: float, thickness: float, x: _XScale, fmt: Format, width: float
) -> list[Primitive]:
    """A 100 % long bar: shares inside, the absolute column sum right of it."""
    total = column_total(data, c)
    if total <= 0:
        return []
    out: list[Primitive] = []
    level = 0.0
    percentages = consistent_shares([series.values[c] for series in data.series], total, fmt)
    right_lane: list[tuple[int, Text]] = []  # (index into ``out``, label), one entry per slot

    def outside(text: str, role: TextRole, key: LabelKey, left: float) -> None:
        """Append a lane label (plain text, no segment fill) and book its slot."""
        label = Text(
            left,
            y + (thickness - LABEL_HEIGHT) / 2,
            LABEL_WIDTH - LABEL_GAP,
            LABEL_HEIGHT,
            text,
            "left",
            role,
            key=key,
        )
        out.append(label)
        right_lane.append((len(out) - 1, label))

    for i, series in enumerate(data.series):
        value = series.values[c]
        percentage = percentages[i]
        if not percentage:
            continue
        length = (value or 0.0) / total * 100
        left, right = x(level), x(level + length)
        level += length
        out.append(Rect(left, y, right - left, thickness, i, category=c))
        # Always emit the label right after its segment: the structure must not depend on the
        # size. A segment too narrow to hold its label gets a slot in the lane right of the bar
        # instead (M16 decluttering), as plain text without a fill.
        if right - left >= MIN_SEGMENT_FOR_LABEL:
            out.append(
                Text(
                    left,
                    y,
                    right - left,
                    thickness,
                    percentage,
                    "center",
                    "value",
                    fill=i,
                    key=LabelKey("value", c, i),
                )
            )
        else:
            outside(
                percentage,
                "value",
                LabelKey("value", c, i),
                x(100.0) + LABEL_GAP + len(right_lane) * (LABEL_WIDTH - LABEL_GAP),
            )
    outside(
        format_value(total, fmt),
        "total",
        LabelKey("total", c),
        x(100.0) + LABEL_GAP + len(right_lane) * (LABEL_WIDTH - LABEL_GAP),
    )
    # A lane grows past the chart box with every label; it moves back as a whole instead — a
    # shape outside the box would grow the chart group on every redraw (test_layout_chart).
    lefts = spread_back([label.x for _, label in right_lane], LABEL_WIDTH - LABEL_GAP, width)
    for (index, label), left in zip(right_lane, lefts, strict=True):
        out[index] = replace(label, x=left)
    return out


def _clustered_bar(
    data: ChartData,
    c: int,
    y: float,
    thickness: float,
    x: _XScale,
    cut: Break | None,
    fmt: Format,
) -> list[Primitive]:
    out: list[Primitive] = []
    bar_height = thickness / len(data.series)
    for i, series in enumerate(data.series):
        value = series.values[c]
        if value is None:
            continue
        bar_y = y + i * bar_height
        label_y = bar_y + (bar_height - LABEL_HEIGHT) / 2
        text = format_value(value, fmt)
        key = LabelKey("value", c, i)
        if value >= 0:
            left, right = x(0), x(value)
            label = Text(
                right + LABEL_GAP,
                label_y,
                LABEL_WIDTH - LABEL_GAP,
                LABEL_HEIGHT,
                text,
                "left",
                "value",
                key=key,
            )
        else:
            left, right = x(value), x(0)
            label = Text(
                left - LABEL_WIDTH,
                label_y,
                LABEL_WIDTH - LABEL_GAP,
                LABEL_HEIGHT,
                text,
                "right",
                "value",
                key=key,
            )
        out.append(Rect(left, bar_y, right - left, bar_height, i, category=c))
        out.append(label)
        if cut and cut.cuts(value):  # bars sit one below the other: the mark stays on its bar
            out.extend(_break_mark(x(cut.lower), bar_y, bar_height, 0.0))
    return out


def _bar_error_bars(
    data: ChartData,
    errors: tuple[tuple[float | None, ...], ...],
    c: int,
    y: float,
    thickness: float,
    x: _XScale,
    cut: Break | None,
    grouping: Grouping,
) -> list[Primitive]:
    """Whiskers with caps at value ± error over the bars of category ``c``.

    On a stacked bar the whisker sits at the segment's outer (cumulative) level; on a clustered
    one at the end of its bar. An empty error cell draws no whisker for that point.
    """
    fold = cut.fold if cut else _same
    out: list[Primitive] = []
    if grouping == "stacked":
        positive = negative = 0.0
        for i, series in enumerate(data.series):
            value = series.values[c]
            if value is None or value == 0:
                continue
            level = positive + value if value > 0 else negative + value
            if value > 0:
                positive += value
            else:
                negative += value
            err = errors[i][c] if i < len(errors) else None
            if err:
                out.extend(_hwhisker(y + thickness / 2, level, err, x, fold))
    else:
        bar_height = thickness / len(data.series)
        for i, series in enumerate(data.series):
            value = series.values[c]
            if value is None:
                continue
            err = errors[i][c] if i < len(errors) else None
            if err:
                out.extend(_hwhisker(y + i * bar_height + bar_height / 2, value, err, x, fold))
    return out


def _hwhisker(cy: float, value: float, err: float, x: _XScale, fold: _XScale) -> list[Primitive]:
    """A horizontal whisker with caps from ``value - err`` to ``value + err`` at ``cy``."""
    left, right = x(fold(value - err)), x(fold(value + err))
    return [
        Line(left, cy, right, cy, "annotation"),
        Line(left, cy - ERROR_CAP, left, cy + ERROR_CAP, "annotation"),
        Line(right, cy - ERROR_CAP, right, cy + ERROR_CAP, "annotation"),
    ]


def _range_bar(
    data: ChartData,
    bases: tuple[tuple[float | None, ...], ...],
    c: int,
    y: float,
    thickness: float,
    x: _XScale,
    cut: Break | None,
    fmt: Format,
) -> list[Primitive]:
    """One category of floating bars: each series pair as a rect from its from to its to level.

    The bars sit one below the other like a clustered bar chart. The label shows the to value
    outside the floating end (right of a widening bar, left of a narrowing one).
    """
    out: list[Primitive] = []
    bar_height = thickness / len(data.series)
    fold = cut.fold if cut else _same
    for i, series in enumerate(data.series):
        to = series.values[c]
        if to is None:
            continue
        base = bases[i][c] if i < len(bases) else None
        base = 0.0 if base is None else base  # an empty from cell means the baseline
        bar_y = y + i * bar_height
        label_y = bar_y + (bar_height - LABEL_HEIGHT) / 2
        left, right = x(fold(min(to, base))), x(fold(max(to, base)))
        out.append(Rect(left, bar_y, right - left, bar_height, i, category=c))
        if to >= base:
            label = Text(
                right + LABEL_GAP,
                label_y,
                LABEL_WIDTH - LABEL_GAP,
                LABEL_HEIGHT,
                format_value(to, fmt),
                "left",
                "value",
                key=LabelKey("value", c, i),
            )
        else:
            label = Text(
                left - LABEL_WIDTH,
                label_y,
                LABEL_WIDTH - LABEL_GAP,
                LABEL_HEIGHT,
                format_value(to, fmt),
                "right",
                "value",
                key=LabelKey("value", c, i),
            )
        out.append(label)
        if cut and (cut.cuts(to) or cut.cuts(base)):
            out.extend(_break_mark(x(cut.lower), bar_y, bar_height, 0.0))
    return out
