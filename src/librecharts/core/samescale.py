"""Same-scale groups: several charts draw the same value with the same length (ADR 0017).

A group is a document-wide id stored in ``ChartState.scale_group``. Charts in one group share a
length per value unit: the smallest natural scale of the group, so the tightest chart still fits.
Pure Python, no UNO: the adapter passes the current size of every chart.

Only charts with a comparable value axis can join: vertical charts (column, line, area, waterfall
and a units Mekko) with each other, bar and butterfly charts (horizontal) with each other.
Percent charts have a fixed 0..100 scale of their own and never join.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from librecharts.core.layout import area, bar, butterfly, column, legend, line, mekko, waterfall
from librecharts.core.layout.chart import body_height, display_data, display_errored, display_range
from librecharts.core.mekko import display as display_mekko
from librecharts.core.model import ChartState
from librecharts.core.waterfall import parse_waterfall

Orientation = Literal["vertical", "horizontal"]

VERTICAL_KINDS = frozenset({"column", "line", "area", "waterfall"})

ChartSize = tuple[ChartState, float, float]


def orientation(state: ChartState) -> Orientation | None:
    """How the chart grows values, or ``None`` if it has no comparable value scale."""
    if state.percent or state.candlestick:  # a candlestick's scale does not start at zero
        return None
    if state.kind == "mekko":
        return "vertical"
    if state.kind in ("bar", "butterfly"):
        return "horizontal"
    if state.kind == "waterfall":
        return "horizontal" if state.horizontal else "vertical"
    if state.kind in VERTICAL_KINDS:
        return "vertical"
    return None


def joinable(state: ChartState) -> bool:
    """Whether the chart has a value scale that a same-scale group can share."""
    return orientation(state) is not None


def can_join(charts: Sequence[ChartState]) -> bool:
    """Whether all ``charts`` could go into one group (at least one, all the same orientation)."""
    if not charts:
        return False
    first = orientation(charts[0])
    return first is not None and all(orientation(state) == first for state in charts)


def natural_length_per_unit(state: ChartState, width: float, height: float) -> float | None:
    """How many 1/100 mm one value unit gets when ``state`` is drawn alone in the box."""
    if orientation(state) is None:
        return None
    plot = legend.box(state, width, body_height(state, height))
    width, height = plot.width, plot.height
    if state.kind == "waterfall":
        return waterfall.natural_length_per_unit(
            parse_waterfall(state),
            width,
            height,
            state.annotations,
            state.format,
            state.horizontal,
        )
    if state.kind == "mekko":
        data, annotations = display_mekko(state)
        return mekko.natural_length_per_unit(
            data, width, height, state.percent, state.format, annotations
        )
    data, annotations = display_data(state)
    bases: tuple[tuple[float | None, ...], ...] | None = None
    errors: tuple[tuple[float | None, ...], ...] | None = None
    if state.range:  # floating bars: the scale covers the from levels as well
        data, bases, annotations = display_range(state)
    elif state.errors:  # error bars: the scale covers value ± error as well
        data, errors, annotations = display_errored(state)
    if not data.categories or not data.series:
        return None
    if state.kind == "butterfly":
        return butterfly.natural_length_per_unit(data, width, height, state.format)
    if state.kind == "line":
        return line.natural_length_per_unit(
            data, width, height, annotations, state.format, errors=errors
        )
    if state.kind == "area":
        return area.natural_length_per_unit(
            data, width, height, annotations, state.percent, state.format
        )
    if state.kind == "bar":
        return bar.natural_length_per_unit(
            data,
            state.grouping,
            width,
            height,
            annotations,
            state.percent,
            state.format,
            bases,
            errors,
        )
    return column.natural_length_per_unit(
        data,
        state.grouping,
        width,
        height,
        annotations,
        state.percent,
        state.format,
        state.lines,
        state.secondary,
        bases,
        errors,
    )


def common_length_per_unit(charts: Sequence[ChartSize]) -> float | None:
    """The group's length per unit: the smallest natural scale of its charts.

    ``None`` if there is nothing to scale: an empty group, a percent chart, or charts of different
    orientations. ``charts`` holds every chart of the group with its current width and height.
    """
    if not charts or not can_join([state for state, _, _ in charts]):
        return None
    lengths = [
        length
        for state, width, height in charts
        if (length := natural_length_per_unit(state, width, height)) is not None
    ]
    return min(lengths) if lengths else None


__all__ = [
    "ChartSize",
    "Orientation",
    "can_join",
    "common_length_per_unit",
    "joinable",
    "natural_length_per_unit",
    "orientation",
]
