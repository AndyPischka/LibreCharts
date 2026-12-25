from dataclasses import replace
from datetime import date

import pytest

from librecharts.core.datasheet import Cell, sample_gantt_state, state_from_table
from librecharts.core.gantt import START, parse_gantt, serial
from librecharts.core.ganttdrag import Dragged, Refused, drag
from librecharts.core.labels import Box
from librecharts.core.layout.chart import gantt_time_axis, layout_chart
from librecharts.core.model import Annotation, Calendar, ChartState, Format, Link
from librecharts.core.primitives import MarkKey, Polygon, Primitive, Rect, bounds

WIDTH, HEIGHT = 24000.0, 12000.0
WEEKDAYS = Calendar((0, 1, 2, 3, 4))

# data sheet rows of the sample chart
CONCEPT, REQUIREMENTS, APPROVED, TESTING = 1, 2, 4, 7
SECOND_BAR = 5  # the start column of a second pair


def day(month: int, number: int) -> int:
    return serial(date(2026, month, number))


# a long second row, so that the scale does not change under the dragged one
REST: list[Cell] = ["Rest", day(1, 5), day(3, 27)]


def table(*rows: list[Cell], calendar: Calendar | None = None) -> ChartState:
    header: list[Cell] = ["Activity", "Start", "End", "Remark", "Phase", "Start", "End"]
    padded = [list(row) + [None] * (len(header) - len(row)) for row in rows]
    state = state_from_table("gantt", "stacked", [header, *padded])
    return replace(state, calendar=calendar or Calendar())


def layout(state: ChartState) -> tuple[Primitive, ...]:
    return layout_chart(state, WIDTH, HEIGHT)


def boxes(primitives: tuple[Primitive, ...]) -> list[Box]:
    """The boxes of the shapes as LibreOffice reports them: in whole 1/100 mm."""
    return [(round(x), round(y), round(w), round(h)) for x, y, w, h in map(bounds, primitives)]


def day_width(state: ChartState) -> float:
    """The width of one (working) day on the chart."""
    axis = gantt_time_axis(state, WIDTH, HEIGHT)
    assert axis is not None
    return axis.width / axis.scale.working_days


def mark_index(primitives: tuple[Primitive, ...], key: MarkKey) -> int:
    return next(
        i for i, p in enumerate(primitives) if isinstance(p, (Rect, Polygon)) and p.mark == key
    )


def dragged(
    state: ChartState,
    line: int,
    left: float,
    right: float | None = None,
    column: int = START,
) -> Dragged | Refused | None:
    """Drag the edges of one mark by ``left`` and ``right`` days; both edges alike by default."""
    primitives = layout(state)
    current = boxes(primitives)
    index = mark_index(primitives, MarkKey(line, column))
    x, y, width, height = current[index]
    dx = round(left * day_width(state))
    end = round((left if right is None else right) * day_width(state))
    current[index] = (x + dx, y, width + end - dx, height)
    return drag(state, primitives, current, WIDTH, HEIGHT)


def dates(result: Dragged | Refused | None, line: int, column: int = START) -> tuple[object, ...]:
    assert isinstance(result, Dragged)
    return result.state.values[line][column], result.state.values[line][column + 1]


def test_an_untouched_chart_changes_nothing() -> None:
    state = sample_gantt_state()
    primitives = layout(state)
    assert drag(state, primitives, boxes(primitives), WIDTH, HEIGHT) is None


def test_moving_a_bar_moves_both_dates_and_writes_the_cells() -> None:
    result = dragged(sample_gantt_state(), REQUIREMENTS, 10)
    assert dates(result, REQUIREMENTS) == (day(1, 15), day(2, 9))
    assert isinstance(result, Dragged)
    assert result.state.cells[REQUIREMENTS][1:3] == (str(day(1, 15)), str(day(2, 9)))
    assert [(c.label, c.start, c.end) for c in result.changes] == [
        ("Requirements", date(2026, 1, 15), date(2026, 2, 9))
    ]


def test_moving_a_bar_earlier() -> None:
    result = dragged(sample_gantt_state(), 3, -3)
    assert dates(result, 3) == (day(1, 30), day(2, 24))


def test_the_new_layout_shows_the_bar_where_it_was_dropped() -> None:
    state = sample_gantt_state()
    result = dragged(state, REQUIREMENTS, 7)
    assert isinstance(result, Dragged)
    key = MarkKey(REQUIREMENTS, START)
    before, after = layout(state), layout(result.state)
    shift = bounds(after[mark_index(after, key)])[0] - bounds(before[mark_index(before, key)])[0]
    assert shift == pytest.approx(7 * day_width(state))


@pytest.mark.parametrize(("days", "moved"), [(0.4, 0), (0.6, 1), (-0.6, -1), (-0.4, 0)])
def test_dates_snap_to_the_nearest_day(days: float, moved: int) -> None:
    result = dragged(sample_gantt_state(), REQUIREMENTS, days)
    if moved:
        assert dates(result, REQUIREMENTS)[0] == day(1, 5) + moved
    else:
        assert result is None


def test_the_right_edge_changes_the_end_only() -> None:
    result = dragged(sample_gantt_state(), REQUIREMENTS, 0, 5)
    assert dates(result, REQUIREMENTS) == (day(1, 5), day(2, 4))


def test_the_left_edge_changes_the_start_only() -> None:
    result = dragged(sample_gantt_state(), REQUIREMENTS, 5, 0)
    assert dates(result, REQUIREMENTS) == (day(1, 10), day(1, 30))


def test_both_edges_dragged_apart_change_both_dates() -> None:
    result = dragged(sample_gantt_state(), REQUIREMENTS, -2, 3)
    assert dates(result, REQUIREMENTS) == (day(1, 3), day(2, 2))


@pytest.mark.parametrize(
    ("left", "right", "expected"),
    [(0, -100, (day(1, 5), day(1, 6))), (100, 0, (day(1, 29), day(1, 30)))],
)
def test_a_first_pair_bar_keeps_two_days(left: int, right: int, expected: tuple[int, int]) -> None:
    result = dragged(sample_gantt_state(), REQUIREMENTS, left, right)
    assert dates(result, REQUIREMENTS) == expected


def test_a_further_bar_may_shrink_to_one_day_and_leaves_the_first_alone() -> None:
    result = dragged(sample_gantt_state(), TESTING, 0, -100, SECOND_BAR)
    assert dates(result, TESTING, SECOND_BAR) == (day(5, 25), day(5, 25))
    assert dates(result, TESTING) == (day(4, 13), day(5, 15))


def test_moving_a_phase_leaves_its_activities() -> None:
    state = sample_gantt_state()
    result = dragged(state, CONCEPT, 7)
    assert dates(result, CONCEPT) == (day(1, 12), day(3, 6))
    assert isinstance(result, Dragged)
    assert result.state.values[REQUIREMENTS] == state.values[REQUIREMENTS]


def test_a_phase_with_several_pairs_moves_all_and_resizes_the_outer_one() -> None:
    state = table(
        ["Phase", day(3, 2), day(3, 13), None, "x", day(3, 23), day(3, 31)],
        ["Work", day(3, 2), day(4, 30)],
    )
    moved = dragged(state, 1, 7)
    assert dates(moved, 1) == (day(3, 9), day(3, 20))
    assert dates(moved, 1, SECOND_BAR) == (day(3, 30), day(4, 7))
    resized = dragged(state, 1, 0, 2)
    assert dates(resized, 1) == (day(3, 2), day(3, 13))
    assert dates(resized, 1, SECOND_BAR) == (day(3, 23), day(4, 2))


@pytest.mark.parametrize("cells", [(day(2, 2), None), (None, day(2, 2))])
def test_moving_a_milestone_changes_its_only_cell(cells: tuple[int | None, int | None]) -> None:
    state = table(["Work", day(1, 5), day(3, 27)], ["Done", *cells])
    result = dragged(state, 2, 3)
    expected = tuple(None if value is None else value + 3 for value in cells)
    assert dates(result, 2) == expected
    assert isinstance(result, Dragged)
    assert [cell == "" for cell in result.state.cells[2][1:3]] == [v is None for v in cells]


def test_a_milestone_cannot_be_resized() -> None:
    assert dragged(sample_gantt_state(), APPROVED, 0, 5) is None


def test_swapped_dates_stay_in_their_cells() -> None:
    state = table(["Work", day(2, 13), day(2, 2)])
    assert dates(dragged(state, 1, 2), 1) == (day(2, 15), day(2, 4))
    assert dates(dragged(state, 1, 0, 3), 1) == (day(2, 16), day(2, 2))


def test_the_time_of_day_is_kept() -> None:
    state = table(["Work", day(2, 2) + 0.5, day(2, 13)])
    result = dragged(state, 1, 2)
    assert dates(result, 1) == (day(2, 4) + 0.5, day(2, 15))
    assert isinstance(result, Dragged)
    assert result.state.cells[1][1] == str(day(2, 4) + 0.5)


def test_a_sorted_chart_changes_the_row_of_the_dragged_bar() -> None:
    state = table(["Late", day(3, 2), day(3, 20)], ["Early", day(2, 2), day(2, 20)])
    state = replace(state, sort="ascending")
    result = dragged(state, 1, 4)
    assert dates(result, 1) == (day(3, 6), day(3, 24))
    assert dates(result, 2) == (day(2, 2), day(2, 20))


def test_a_moved_bar_keeps_its_working_days() -> None:
    # Monday to Friday of one week, then dragged by three working days
    state = table(["Work", day(2, 2), day(2, 6)], REST, calendar=WEEKDAYS)
    assert dates(dragged(state, 1, 3), 1) == (day(2, 5), day(2, 11))


def test_holidays_are_skipped() -> None:
    calendar = Calendar(WEEKDAYS.working_days, (date(2026, 2, 9),))
    state = table(["Work", day(2, 2), day(2, 6)], REST, calendar=calendar)
    assert dates(dragged(state, 1, 5), 1) == (day(2, 10), day(2, 16))


def test_an_end_on_a_weekend_moves_from_the_drawn_edge() -> None:
    # ends on Sunday, drawn up to Friday evening: one day less is Thursday
    state = table(["Work", day(2, 2), day(2, 8)], REST, calendar=WEEKDAYS)
    assert dates(dragged(state, 1, 0, -1), 1) == (day(2, 2), day(2, 5))


def test_a_first_pair_bar_keeps_two_working_days() -> None:
    state = table(["Work", day(2, 6), day(2, 12)], REST, calendar=WEEKDAYS)
    assert dates(dragged(state, 1, 0, -20), 1) == (day(2, 6), day(2, 9))


@pytest.mark.parametrize(
    "dates_of_bar",
    [(day(2, 7), day(2, 8)), (day(2, 6), day(2, 7))],  # a weekend; one working day
)
def test_a_bar_with_hardly_a_working_day_keeps_its_calendar_length(
    dates_of_bar: tuple[int, int],
) -> None:
    state = table(["Work", *dates_of_bar], REST, calendar=WEEKDAYS)
    start, end = dates(dragged(state, 1, 1), 1)
    assert isinstance(start, float)
    assert isinstance(end, float)
    assert end - start == 1


def test_without_any_working_day_calendar_days_count() -> None:
    state = table(["Work", day(2, 7), day(2, 8)], calendar=WEEKDAYS)
    primitives = layout(state)
    current = boxes(primitives)
    index = mark_index(primitives, MarkKey(1, START))
    axis = gantt_time_axis(state, WIDTH, HEIGHT)
    assert axis is not None
    x, y, width, height = current[index]
    current[index] = (x + round(axis.width / axis.scale.days), y, width, height)
    assert dates(drag(state, primitives, current, WIDTH, HEIGHT), 1) == (day(2, 8), day(2, 9))


def test_date_lines_and_a_side_legend_are_taken_into_account() -> None:
    state = replace(
        sample_gantt_state(),
        annotations=(Annotation("value_line", 0, 0, value=float(day(12, 1))),),
        format=Format(series_names="legend", legend="right"),
    )
    assert dates(dragged(state, REQUIREMENTS, 14), REQUIREMENTS) == (day(1, 19), day(2, 13))


def test_vertical_movement_and_a_new_height_mean_nothing() -> None:
    state = sample_gantt_state()
    primitives = layout(state)
    current = boxes(primitives)
    index = mark_index(primitives, MarkKey(REQUIREMENTS, START))
    x, y, width, height = current[index]
    current[index] = (x, y + 900, width, height + 400)
    assert drag(state, primitives, current, WIDTH, HEIGHT) is None


def test_other_shapes_mean_nothing() -> None:
    state = sample_gantt_state()
    primitives = layout(state)
    shifted = [
        box if getattr(p, "mark", None) else (box[0] + 900, *box[1:])
        for p, box in zip(primitives, boxes(primitives), strict=True)
    ]
    assert drag(state, primitives, shifted, WIDTH, HEIGHT) is None


@pytest.mark.parametrize(
    ("changed", "reason"),
    [
        (lambda s: replace(s, link=Link("file:///plan.ods", "Sheet1", "A1:G10")), "linked"),
        (lambda s: replace(s, cells=(*s.cells[:-1], ("=A2", *s.cells[-1][1:]))), "formula"),
    ],
)
def test_dates_that_cannot_be_written_refuse_the_drag(changed, reason: str) -> None:
    state = changed(sample_gantt_state())
    assert dragged(state, REQUIREMENTS, 5) == Refused(reason)  # pyright: ignore[reportArgumentType]
    primitives = layout(state)
    assert drag(state, primitives, boxes(primitives), WIDTH, HEIGHT) is None


def test_only_gantt_charts_with_dates_and_all_their_shapes_are_read() -> None:
    state = sample_gantt_state()
    primitives = layout(state)
    current = boxes(primitives)
    assert drag(state, primitives, current[:-1], WIDTH, HEIGHT) is None
    assert drag(replace(state, kind="column"), primitives, current, WIDTH, HEIGHT) is None
    empty = table(["Heading"])
    drawn = layout(empty)
    assert drag(empty, drawn, boxes(drawn), WIDTH, HEIGHT) is None


def test_marks_carry_their_data_sheet_row_and_column() -> None:
    state = sample_gantt_state()
    keys = [p.mark for p in layout(state) if isinstance(p, (Rect, Polygon)) and p.mark]
    expected = [
        MarkKey(row.line, START if row.kind == "phase" else mark.column)
        for row in parse_gantt(state).rows
        for mark in (row.marks[:1] if row.kind == "phase" else row.marks)
    ]
    assert keys == expected


def test_a_one_day_bar_grows_instead_of_moving() -> None:
    state = table(["Work", day(2, 2), day(2, 6), None, None, day(3, 2), day(3, 2)], REST)
    assert dates(dragged(state, 1, 0, 3, SECOND_BAR), 1, SECOND_BAR) == (day(3, 2), day(3, 5))
    assert dates(dragged(state, 1, -3, 0, SECOND_BAR), 1, SECOND_BAR) == (day(2, 27), day(3, 2))


def test_a_moved_phase_keeps_its_working_days() -> None:
    # Monday 2 February to Friday 27 February: 20 working days
    state = table(["Phase", day(2, 2), day(2, 27), None, "x"], REST, calendar=WEEKDAYS)
    assert dates(dragged(state, 1, 3), 1) == (day(2, 5), day(3, 4))


@pytest.mark.parametrize("cells", [(day(2, 2), None), (None, day(2, 2))])
def test_resizing_a_phase_with_one_date_fills_the_other_cell(
    cells: tuple[int | None, int | None],
) -> None:
    state = table(["Phase", *cells, None, "x"], REST)
    assert dates(dragged(state, 1, 0, 3), 1) == (day(2, 2), day(2, 5))
    assert dates(dragged(state, 1, -3, 0), 1) == (day(1, 30), day(2, 2))


def test_an_outer_edge_of_a_phase_stops_at_its_pair() -> None:
    state = table(["Phase", day(3, 2), day(3, 13), None, "x", day(3, 23), day(3, 31)], REST)
    result = dragged(state, 1, 0, -20)
    assert dates(result, 1, SECOND_BAR) == (day(3, 23), day(3, 23))
