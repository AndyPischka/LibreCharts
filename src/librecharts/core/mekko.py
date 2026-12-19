"""Data sheet conventions for Marimekko (percent Mekko) charts.

The data sheet looks like a column chart's (category names in the first row, one row per series)
plus an optional width row directly below the names: a row whose name is "Width" or "Breite".

- Every column is drawn 100 % high; a segment's height is its share of the column's sum.
- A column's width is its value in the width row or, if that cell is empty or there is no width
  row, the sum of its segments.
- Negative values make no sense in a percent Mekko and count as empty, like text.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from librecharts.core.datasheet import ChartData, parse
from librecharts.core.messages import text
from librecharts.core.model import Annotation, ChartState
from librecharts.core.other import Combined, remap_annotations, with_other
from librecharts.core.percent import positive_only, shares

WIDTH_ROW_NAMES = frozenset({"width", "breite"})


@dataclass(frozen=True, slots=True)
class MekkoData:
    data: ChartData  # segment values; negatives already replaced by None
    widths: tuple[float, ...]  # one per category, >= 0
    combined: Combined | None = None  # M34: the Other combining behind the displayed series


def has_width_row(state: ChartState) -> bool:
    return len(state.cells) > 1 and state.cells[1][0].strip().lower() in WIDTH_ROW_NAMES


def parse_mekko(state: ChartState) -> MekkoData:
    width_row: tuple[float | None, ...] = ()
    if has_width_row(state):
        width_row = state.values[1]
        state = replace(
            state,
            cells=state.cells[:1] + state.cells[2:],
            values=state.values[:1] + state.values[2:],
        )
    data = parse(state)
    data = positive_only(data)
    widths: list[float] = []
    for c in range(len(data.categories)):
        given = width_row[c + 1] if c + 1 < len(width_row) else None
        column_sum = sum(v for s in data.series if (v := s.values[c]) is not None)
        widths.append(given if given is not None and given > 0 else column_sum)
    return MekkoData(data, tuple(widths))


def levels(mekko: MekkoData, percent: bool) -> ChartData:
    """The data an annotation of a Mekko measures: the segment values (M14).

    On a percent Mekko they are the segments' **shares of their column in percent**
    (``shares``), so an arrow's absolute difference reads as percentage points and a column
    total is always 100. The layout anchors an arrow end at the segment's level — where the
    segment ends, cumulatively — like a stacked column does (``column_top``).
    """
    return shares(mekko.data) if percent else mekko.data


def display(state: ChartState) -> tuple[MekkoData, tuple[Annotation, ...]]:
    """The Mekko as displayed: small series combined into an *Other* series (M34), and the
    annotations remapped to the displayed series.

    The data sheet and the stored state keep every series; only what the layout, the hit test
    and the alternative text draw from is transformed. Without a threshold this is exactly
    :func:`parse_mekko` with the stored annotations.
    """
    raw = parse_mekko(state)
    if state.other_threshold is None:
        return raw, state.annotations
    combined = with_other(
        raw.data, state.other_threshold, text("other_series", state.format.language)
    )
    if combined.other is None:
        return raw, state.annotations
    return (
        MekkoData(combined.data, raw.widths, combined),
        remap_annotations(state.annotations, combined),
    )
