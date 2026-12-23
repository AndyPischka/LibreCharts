"""Which cell of the data sheet belongs to what was double-clicked on a chart.

A double-click that opens the data sheet selects that cell, so the number behind a bar is one
keystroke away. The indices of label keys, pick targets and primitives are data sheet indices
(sorting and *Other* segments are already undone), so only the layout of each kind's sheet is
left to apply. ``None`` means: leave the selection alone.
"""

from __future__ import annotations

from librecharts.core.candlestick import ROWS
from librecharts.core.datasheet import paired_rows
from librecharts.core.model import ChartState
from librecharts.core.picking import Target
from librecharts.core.primitives import Polygon, Polyline, Primitive, Text

SheetCell = tuple[int, int]  # column, row; 0-based

# Kinds whose rows are series and whose columns are categories.
_GRID = frozenset({"column", "bar", "line", "area", "mekko", "pie", "butterfly", "funnel"})
# Kinds with one row per point, and the column of the value to select.
_PER_ROW = {"scatter": 2, "matrix": 2, "bullet": 1, "boxplot": 3}


def cell_of(
    state: ChartState, primitive: Primitive | None, target: Target | None
) -> SheetCell | None:
    """The cell for a click on ``primitive``; ``target`` is what ``picking.target_at`` found there.

    A label says best what it shows, then a segment what it draws, then the pick target (which
    names no series in a stacked chart).
    """
    if state.link is not None:  # the sheet of a linked chart is a view of another layout
        return None
    found = _indices(state, primitive, target)
    if found is None:
        return None
    column, row = found
    if 0 <= row < len(state.cells) and 0 <= column < len(state.cells[row]):
        return column, row
    return None


def _indices(
    state: ChartState, primitive: Primitive | None, target: Target | None
) -> SheetCell | None:
    if isinstance(primitive, Text) and primitive.key is not None:
        key = primitive.key
        if state.kind == "sankey" and key.series is not None:  # (target, source)
            return key.category + 1, key.series + 1
        return _cell(state, key.category, key.series)
    category = getattr(primitive, "category", None)
    series = getattr(primitive, "series", None)
    if category is not None and series is not None and series >= 0 and state.kind in _GRID:
        return _cell(state, category, series)
    if target is not None:
        if state.kind == "sankey":  # a node: its name
            return 0, target[0] + 1
        return _cell(state, *target)
    if primitive is None:
        return None
    if category is not None:
        return _cell(state, category, series)
    # An area or a line runs through every category: its name.
    runs = isinstance(primitive, (Polygon, Polyline)) and state.kind in ("area", "line")
    if runs and series is not None and series >= 0:
        return _cell(state, -1, series)
    return None


def _cell(state: ChartState, category: int, series: int | None) -> SheetCell | None:
    """The cell of ``category`` (-1: the series names) and ``series`` (``None``: the whole
    category)."""
    column = category + 1
    if state.kind in _PER_ROW:
        rows = _point_rows(state)
        if not 0 <= category < len(rows):
            return None
        return _PER_ROW[state.kind], rows[category]
    if state.kind == "waterfall":
        return column, _waterfall_row(state, series)
    if state.candlestick:  # the close value
        return column, ROWS
    if state.range or state.errors:
        paired = paired_rows(state)
        if paired is None or series is None or not 0 <= series < len(paired[1]):
            return column, 0
        _name, upper, lower = paired[1][series]
        return column, lower if state.range else upper
    if state.kind not in _GRID:
        return None
    if state.kind == "funnel":
        return column, 1
    if series is None or not 0 <= series < len(state.cells) - 1:
        return column, 0  # the category as a whole, also a Mekko's combined *Other* segment
    return column, series + 1


def _waterfall_row(state: ChartState, series: int | None) -> int:
    """The value row of a step; a stacked waterfall has one per series, row 2 marks totals."""
    if not state.stacked or series is None:
        return 1
    rows = [1] + [
        row
        for row in range(3, len(state.cells))
        if state.cells[row][0].strip() or any(v is not None for v in state.values[row][1:])
    ]
    return rows[series] if 0 <= series < len(rows) else 1


def _point_rows(state: ChartState) -> list[int]:
    """The rows that are drawn, in the order of the points (or bars, or boxes) of the chart."""
    found: list[int] = []
    for row in range(1, len(state.cells)):
        cells, values = state.cells[row], state.values[row]
        if state.kind == "scatter":
            drawn = len(values) > 2 and values[1] is not None and values[2] is not None
        elif state.kind == "matrix":
            drawn = bool(cells[0].strip()) and len(values) > 2 and None not in values[1:3]
        else:  # bullet and box plot
            drawn = bool(cells and cells[0].strip()) and len(values) > 1 and values[1] is not None
        if drawn:
            found.append(row)
    return found
