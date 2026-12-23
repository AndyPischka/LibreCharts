"""What the rows and columns of a data sheet mean, for the person who fills it (M38, ADR 0045).

The parsers (``core/datasheet.py``, ``gantt.py``, ``waterfall.py``, ...) decide what a cell means;
this module only says it. The guide depends on the state, not on the kind alone: floating bars read
their rows differently from stacked ones.
"""

from __future__ import annotations

from dataclasses import dataclass

from librecharts.core.model import ChartKind, ChartState, TableSpec

_NAMES = 4000  # a column of names, in 1/100 mm; Calc's default is 2258
_WIDTHS: dict[ChartKind, tuple[int, ...]] = {
    "gantt": (5000, 2500, 2500, 4000),
    "table": (_NAMES, 3500, 3500, 5000),
    "sankey": (_NAMES, 2500),  # node names, then the flow columns
}


@dataclass(frozen=True, slots=True)
class Guide:
    """How to show a data sheet: whether the first row and the first column are headings, the
    message key of the ``hint``, and ``widths`` in 1/100 mm from column A on."""

    header_row: bool
    header_column: bool
    hint: str
    widths: tuple[int, ...]


def guide(state: ChartState) -> Guide:
    """The guide for the data sheet of ``state``."""
    table = state.table or TableSpec()
    is_table = state.kind == "table"
    return Guide(
        header_row=table.header if is_table else True,
        header_column=table.first_column if is_table else True,
        hint=_hint(state),
        widths=_WIDTHS.get(state.kind, (_NAMES,)),
    )


def _hint(state: ChartState) -> str:
    if state.kind in ("column", "bar", "line"):
        if state.candlestick:
            return "guide_candlestick"
        if state.range:
            return "guide_range"
        if state.errors:
            return "guide_errors"
        return "guide_interpolate" if state.interpolate else "guide_series"
    if state.kind == "waterfall" and state.stacked:
        return "guide_waterfall_stacked"
    if state.gauge:
        return "guide_gauge"
    return f"guide_{state.kind}"
