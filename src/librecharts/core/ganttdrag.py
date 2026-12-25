"""What dragging the marks of a Gantt chart with the mouse means for its dates. Pure.

``drag`` compares the boxes of the chart's shapes with the layout of its state. A mark moved
sideways moves both its dates, a bar with one edge dragged changes that date only. Dates snap to
whole days; a working-day calendar counts working days only, so a moved bar keeps their number.
Vertical movement, height changes and every shape that draws no mark mean nothing: the caller puts
them back.

A bar of the first date pair keeps at least two days, because start equal to end makes it a
milestone. A phase changes its own dates only, not those of the activities below it.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Literal, cast

from librecharts.core.calendar import add_working_days, working_between, working_day
from librecharts.core.gantt import START, Row, pairs, parse_gantt, serial, to_date
from librecharts.core.labels import Box
from librecharts.core.layout.chart import gantt_time_axis
from librecharts.core.model import Calendar, ChartState
from librecharts.core.primitives import MarkKey, Polygon, Primitive, Rect, bounds

# LibreOffice rounds position and size separately, so an untouched edge can be off by this much.
TOLERANCE = 2.0  # 1/100 mm

Refusal = Literal["linked", "formula"]


@dataclass(frozen=True, slots=True)
class DateChange:
    """The new dates of one dragged mark, for telling the user."""

    label: str
    start: date
    end: date


@dataclass(frozen=True, slots=True)
class Dragged:
    state: ChartState
    changes: tuple[DateChange, ...]


@dataclass(frozen=True, slots=True)
class Refused:
    reason: Refusal


def refusal(state: ChartState) -> Refusal | None:
    """Why the dates of the chart cannot be written, if they cannot: they belong to a linked
    source, or formulas would keep their old results without Calc."""
    if state.link is not None:
        return "linked"
    if any(cell.startswith("=") for row in state.cells for cell in row):
        return "formula"
    return None


def drag(
    state: ChartState,
    primitives: tuple[Primitive, ...],
    boxes: Sequence[Box],
    width: float,
    height: float,
) -> Dragged | Refused | None:
    """The new dates after the user dragged marks of the Gantt chart ``state``.

    ``primitives`` are its layout in a ``width`` x ``height`` box and ``boxes`` the box of every
    child shape (frame excluded) in chart coordinates. ``None`` if no date changes; ``Refused`` if
    one would, but the chart's dates cannot be written.
    """
    if state.kind != "gantt" or len(boxes) != len(primitives):
        return None
    axis = gantt_time_axis(state, width, height)
    if axis is None:
        return None
    calendar = state.calendar
    if not working_between(calendar, axis.scale.start, axis.scale.end):
        calendar = Calendar()  # the layout falls back to calendar days then
    day_width = axis.width / working_between(calendar, axis.scale.start, axis.scale.end)
    rows = {row.line: row for row in parse_gantt(state).rows}
    values = [list(row) for row in state.values]
    changes: list[DateChange] = []
    for primitive, box in zip(primitives, boxes, strict=True):
        if not isinstance(primitive, (Rect, Polygon)) or primitive.mark is None:
            continue
        row = rows[primitive.mark.line]
        x, _, size, _ = bounds(primitive)
        left = box[0] - x
        right = box[0] + box[2] - (x + size)
        key, diamond = primitive.mark, isinstance(primitive, Polygon)
        change = _changed(row, key, diamond, values[row.line], left, right, day_width, calendar)
        if change is not None:
            changes.append(change)
    if not changes:
        return None
    reason = refusal(state)
    if reason is not None:
        return Refused(reason)
    cells = tuple(
        tuple(
            cell if new is None or new == old else _number(new)
            for cell, old, new in zip(cell_row, old_row, new_row, strict=True)
        )
        for cell_row, old_row, new_row in zip(state.cells, state.values, values, strict=True)
    )
    new_values = tuple(tuple(row) for row in values)
    return Dragged(replace(state, cells=cells, values=new_values), tuple(changes))


def _changed(
    row: Row,
    key: MarkKey,
    milestone: bool,
    values: list[float | None],
    left: float,
    right: float,
    day_width: float,
    calendar: Calendar,
) -> DateChange | None:
    """Write the new dates of one mark into ``values`` (its data sheet row); ``None`` if its
    dates stay. ``left`` and ``right`` say how far its edges were dragged."""
    before = tuple(values)
    start, end = _dates(row, key)
    if abs(right - left) <= TOLERANCE:
        count = _days(left, day_width)
        if count:
            start, end = _move(row, key, values, count, calendar)
    elif not milestone:  # a milestone has no length to change
        new_start, new_end = _resized(row, key, start, end, left, right, day_width, calendar)
        _resize(row, key, values, (start, end), (new_start, new_end))
        start, end = new_start, new_end
    if tuple(values) == before:
        return None
    return DateChange(row.label, start, end)


def _move(
    row: Row, key: MarkKey, values: list[float | None], count: int, calendar: Calendar
) -> tuple[date, date]:
    """Move every date pair of the mark's shape ``count`` days; the new first and last day.

    A phase bar stands for all pairs of its row, each of which keeps its own length.
    """
    moved: list[date] = []
    for pair in _pairs(row, key, len(values)):
        columns = [column for column in pair if values[column] is not None]
        if not columns:
            continue
        columns.sort(key=lambda column: cast("float", values[column]))  # swapped dates stay put
        old = [_day(values[column]) for column in (columns[0], columns[-1])]
        new = _moved(row, pair[0], old[0], old[1], count, calendar)
        for column, day in zip((columns[0], columns[-1]), new, strict=False):
            values[column] = _serial(day, values[column])
        moved.extend(new)
    return min(moved), max(moved)


def _resize(
    row: Row,
    key: MarkKey,
    values: list[float | None],
    old: tuple[date, date],
    new: tuple[date, date],
) -> None:
    """Write a dragged edge into the cells that hold its date."""
    for first, second in _pairs(row, key, len(values)):
        if first == START:  # a single date (a phase) gets its other cell
            if values[first] is None:
                values[first] = values[second]
            elif values[second] is None:
                values[second] = values[first]
        low, high = values[first], values[second]
        if low is None or high is None:
            continue
        if high < low:
            first, second = second, first
        lowest, highest = _day(values[first]), _day(values[second])
        if new[0] != old[0] and lowest == old[0]:
            values[first] = _serial(min(new[0], highest), values[first])
        if new[1] != old[1] and highest == old[1]:
            values[second] = _serial(max(new[1], lowest), values[second])


def _pairs(row: Row, key: MarkKey, width: int) -> tuple[tuple[int, int], ...]:
    """The date column pairs the shape of ``key`` stands for."""
    return tuple(pair for pair in pairs(width) if row.kind == "phase" or pair[0] == key.column)


def _day(value: float | None) -> date:
    """The day of a date cell that is known to hold one."""
    return cast("date", to_date(cast("float", value)))


def _serial(day: date, old: float | None) -> float:
    """The serial number of ``day``, keeping the time of day of ``old``."""
    return serial(day) + (cast("float", old) - math.floor(cast("float", old)))


def _dates(row: Row, key: MarkKey) -> tuple[date, date]:
    """The dates the shape of ``key`` spans: a phase bar covers all of its row's marks."""
    if row.kind != "phase":
        for mark in row.marks:
            if mark.column == key.column:
                return mark.start, mark.end
    return cast("date", row.start), cast("date", row.end)


def _days(distance: float, day_width: float) -> int:
    """``distance`` in whole (working) days, half a day rounding away from zero."""
    if abs(distance) <= TOLERANCE:
        return 0
    return int(math.copysign(math.floor(abs(distance) / day_width + 0.5), distance))


def _first_pair_bar(row: Row, column: int) -> bool:
    return row.kind == "bar" and column == START


def _moved(
    row: Row, column: int, start: date, end: date, count: int, calendar: Calendar
) -> tuple[date, date]:
    """Both dates ``count`` working days later, keeping the number of working days."""
    new_start = add_working_days(calendar, working_day(calendar, start, 1), count)
    length = working_between(calendar, start, end + timedelta(days=1))
    if length < (2 if _first_pair_bar(row, column) else 1):
        return new_start, new_start + (end - start)
    return new_start, add_working_days(calendar, new_start, length - 1)


def _resized(
    row: Row,
    key: MarkKey,
    start: date,
    end: date,
    left: float,
    right: float,
    day_width: float,
    calendar: Calendar,
) -> tuple[date, date]:
    """The dates after the edges of a bar were dragged; only a dragged edge changes its date."""
    new_start, new_end = start, end
    first = _days(left, day_width) if abs(left) > TOLERANCE else 0
    last = _days(right, day_width) if abs(right) > TOLERANCE else 0
    if first:
        new_start = add_working_days(calendar, working_day(calendar, start, 1), first)
    if last:
        new_end = add_working_days(calendar, working_day(calendar, end, -1), last)
    shortest = 1 if _first_pair_bar(row, key.column) else 0  # working days from start to end
    if first and not last:
        limit = add_working_days(calendar, new_end, -shortest)
        new_start = min(new_start, working_day(calendar, limit, -1))
    elif last:
        limit = add_working_days(calendar, new_start, shortest)
        new_end = max(new_end, working_day(calendar, limit, 1))
    return new_start, new_end


def _number(value: float) -> str:
    """A date serial as the data sheet holds it."""
    return str(int(value)) if value == int(value) else repr(value)
