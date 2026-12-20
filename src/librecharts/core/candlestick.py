"""Candlestick charts: the open, high, low and close value of every category (M35, ADR 0049).

The first four data rows are read by position: open, high, low, close. A category in which one of
them is missing or out of order (low <= open and close <= high) is a gap, like an empty cell
elsewhere: the user sees which category is wrong, and the rest of the chart is still drawn.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from librecharts.core.datasheet import ChartData, Series, parse
from librecharts.core.messages import text
from librecharts.core.model import ChartState, Format

ROWS = 4
RISING, FALLING = 0, 1  # the series index of a candle's body: its colour


@dataclass(frozen=True, slots=True)
class Candle:
    """One category: ``low`` and ``high`` bound ``open`` and ``close``."""

    open: float
    high: float
    low: float
    close: float

    @property
    def series(self) -> int:
        return RISING if self.close >= self.open else FALLING


def candles(state: ChartState) -> tuple[ChartData, tuple[Candle | None, ...]]:
    """What annotations measure (one series, the close values) and the candle of every category."""
    if len(state.values) <= ROWS:
        return ChartData((), ()), ()
    # An empty row is dropped by ``parse``: only the categories come from there.
    categories = parse(state).categories
    found = tuple(
        _candle([row[c] for row in state.values[1 : ROWS + 1]])
        for c in range(1, len(categories) + 1)
    )
    closes = tuple(None if candle is None else candle.close for candle in found)
    name = state.cells[ROWS][0].strip() or "Close"
    return ChartData(categories, (Series(name, closes),)), found


def possible(state: ChartState) -> bool:
    """Whether the data sheet has at least one category that can be drawn as a candle."""
    return any(candle is not None for candle in candles(state)[1])


def names(locale: str) -> tuple[str, str]:
    """The names of the two colours, for the legend and the menus."""
    return text("candle_rising", locale), text("candle_falling", locale)


def shown_format(fmt: Format) -> Format:
    """The format a candlestick chart is drawn with.

    It always has its axis, as its values carry no labels. The two colours are no series with a
    last value to write a name beside, so they are always named in the legend.
    """
    mode = "none" if fmt.series_names == "none" else "legend"
    return replace(fmt, axis=True, series_names=mode)


def _candle(values: list[float | None]) -> Candle | None:
    start, high, low, close = values
    if start is None or high is None or low is None or close is None:
        return None
    if not (low <= min(start, close) and max(start, close) <= high):
        return None
    return Candle(start, high, low, close)
