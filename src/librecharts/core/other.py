"""Combining small series into one *Other* series for display (M34).

A Mekko chart can hide its smallest series in a single *Other* segment per column, like
think-cell does. The combining is a display option (ADR 0013): the data sheet and the stored
state keep every series, and a pure function transforms the data the layout draws from.

A series is combined when its share of its column is below the threshold in **every** column
(a series stays where it matters), so the threshold is evaluated on shares of the column, in
percent, for the percent and the units variant alike. The *Other* series is appended last and
sums the combined series per column. Nothing qualifies below an empty threshold, and a series
exactly at the threshold stays.

The function is chart-kind-agnostic; only the Mekko layout wires it up so far (a pie chart can
follow later). Annotations store data sheet indices, so an arrow anchored to a combined series
becomes unresolvable and is left out of the displayed annotations (like a category gap that
sorting separates); it reappears when the threshold drops again. An arrow to *Other* itself is
stored with the synthetic index ``raw_count`` (one past the last data sheet row), which the
remap moves to the displayed *Other* series or drops when there is none.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass, replace

from librecharts.core.datasheet import ChartData, Series
from librecharts.core.model import Annotation


@dataclass(frozen=True, slots=True)
class Combined:
    """The result of combining small series into an *Other* series.

    ``data`` holds the displayed series: the survivors in data sheet order and *Other* last.
    ``series_map`` names the data sheet index of every displayed series, ``None`` for *Other*.
    ``other`` is the displayed index of *Other*, ``None`` when nothing was combined. ``raw_count``
    is the number of series of the uncombined data; it doubles as the synthetic data sheet index
    under which an annotation to *Other* is stored.
    """

    data: ChartData
    series_map: tuple[int | None, ...]
    other: int | None
    raw_count: int


def with_other(data: ChartData, threshold: float | None, other_name: str) -> Combined:
    """``data`` with the series below ``threshold`` percent of their column combined into *Other*.

    ``threshold`` is a percentage of the column sum; ``None`` or a value below 0 turns the
    combining off and returns ``data`` unchanged. A series is combined when it has at least one
    value and its share is below the threshold in every column (a missing value counts as a
    share of 0). *Other* sums the combined values per column and is ``None`` where they all are.
    """
    raw_count = len(data.series)
    identity = tuple(range(raw_count))
    if threshold is None or threshold <= 0 or raw_count == 0:
        return Combined(data, identity, None, raw_count)
    sums = [
        sum(v for s in data.series if (v := s.values[c]) is not None)
        for c in range(len(data.categories))
    ]
    combined = tuple(
        any(v is not None for v in s.values)
        and all(_share(s.values[c], sums[c]) < threshold for c in range(len(data.categories)))
        for s in data.series
    )
    if not any(combined):
        return Combined(data, identity, None, raw_count)
    survivors = tuple(s for s, flag in zip(data.series, combined, strict=True) if not flag)
    other_values = tuple(
        _sum_present(s.values[c] for s, flag in zip(data.series, combined, strict=True) if flag)
        for c in range(len(data.categories))
    )
    series_map = (*(i for i, flag in enumerate(combined) if not flag), None)
    shown = ChartData(data.categories, (*survivors, Series(other_name, other_values)))
    return Combined(shown, series_map, len(survivors), raw_count)


def _share(value: float | None, column_sum: float) -> float:
    """The share of ``value`` in its column, in percent; a missing value counts as 0."""
    if value is None or column_sum <= 0:
        return 0.0
    return value / column_sum * 100


def _sum_present(values: Iterable[float | None]) -> float | None:
    """The sum of the present values, ``None`` if there are none."""
    found = [v for v in values if v is not None]
    return sum(found) if found else None


def identity_index(combined: Combined, shown: int) -> int:
    """The stored index of displayed series ``shown``: its data sheet row, or the synthetic
    ``raw_count`` for *Other*."""
    raw = combined.series_map[shown]
    return combined.raw_count if raw is None else raw


def fill_index(combined: Combined, shown: int) -> int | None:
    """The data sheet index whose colour displayed series ``shown`` takes, ``None`` for *Other*
    (it draws in the scheme's neutral colour, not a palette slot)."""
    return combined.series_map[shown]


def remap_annotations(
    annotations: tuple[Annotation, ...], combined: Combined
) -> tuple[Annotation, ...]:
    """``annotations`` with their series indices moved to the displayed series.

    An arrow anchored to a combined series is left out (unresolvable, like a category gap that
    sorting separates); the stored annotation is untouched, so lowering the threshold draws it
    again. An arrow to *Other* (stored with the synthetic index ``raw_count``) moves to the
    displayed *Other* series, or is left out when there is none. Dangling indices past the data
    stay untouched, and annotations without a series pass through.
    """
    if combined.other is None and combined.series_map == tuple(range(combined.raw_count)):
        return annotations
    inverse = {raw: shown for shown, raw in enumerate(combined.series_map) if raw is not None}
    out: list[Annotation] = []
    for annotation in annotations:
        series, ok_start = _remap_series(annotation.series, combined, inverse)
        series_end, ok_end = _remap_series(annotation.series_end, combined, inverse)
        if not (ok_start and ok_end):
            continue
        if (series, series_end) == (annotation.series, annotation.series_end):
            out.append(annotation)
        else:
            out.append(replace(annotation, series=series, series_end=series_end))
    return tuple(out)


def _remap_series(
    index: int | None, combined: Combined, inverse: dict[int, int]
) -> tuple[int | None, bool]:
    """The displayed index of a stored series index, and whether it resolves."""
    if index is None:
        return None, True
    if index == combined.raw_count:  # the synthetic index of an arrow to *Other*
        return combined.other, combined.other is not None
    if index in inverse:
        return inverse[index], True
    if index > combined.raw_count:  # dangling past the data, like after a data sheet edit
        return index, True
    return None, False  # combined into *Other*: unresolvable


def parse_threshold(text: str) -> float | None:
    """The threshold of a dialog field or command query; ``None`` for 0 (off).

    Raises ``ValueError`` for anything that is not a finite number from 0 to 100.
    """
    try:
        value = float(text.strip().replace(",", "."))
    except ValueError:
        raise ValueError(f"not a number: {text!r}") from None
    if not math.isfinite(value) or not 0 <= value <= 100:
        raise ValueError(f"out of range: {text!r}")
    return None if value == 0 else value
