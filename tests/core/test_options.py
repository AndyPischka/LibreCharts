from dataclasses import replace
from datetime import date

import pytest

from librecharts.core.datasheet import (
    sample_gantt_state,
    sample_line_state,
    sample_mekko_state,
    sample_pie_state,
    sample_scatter_state,
    sample_state,
    sample_waterfall_state,
    state_from_table,
)
from librecharts.core.model import Calendar, ChartState, LabelKey, LabelOffset
from librecharts.core.options import (
    Switch,
    calendar_options,
    can_draw_lines,
    changed,
    color_query,
    line_query,
    secondary_query,
    sort_options,
    sort_toggle,
    variants,
)


def test_a_column_offers_all_variants_with_the_current_ones_marked() -> None:
    assert variants(sample_state()) == (
        Switch("menu_stacked", "ChangeChart?grouping=stacked", True),
        Switch("menu_clustered", "ChangeChart?grouping=clustered", False),
        Switch("menu_percent", "ChangeChart?percent=true", False),
        Switch("menu_pareto", "ChangeChart?pareto=true", False),
        Switch("menu_floating", "ChangeChart?range=true", False),
        Switch("menu_baseline", "ChangeChart?range=false", True),
        Switch("menu_error_bars", "ChangeChart?errors=true", False),
        Switch("menu_no_error_bars", "ChangeChart?errors=false", True),
    )


def test_a_clustered_chart_marks_clustered() -> None:
    state = changed(sample_state(), "grouping=clustered")
    assert variants(state)[1].current
    assert not variants(state)[0].current


def test_a_100_percent_chart_marks_the_100_percent_variant() -> None:
    state = changed(sample_state(), "percent=true")
    assert state.grouping == "stacked"
    assert variants(state)[2].current
    assert not variants(state)[0].current


def test_a_percent_mekko_offers_both_variants() -> None:
    assert variants(sample_mekko_state()) == (
        Switch("menu_mekko_percent", "ChangeChart?percent=true", True),
        Switch("menu_mekko_units", "ChangeChart?percent=false", False),
    )


@pytest.mark.parametrize("state", [sample_scatter_state()])
def test_charts_without_options_have_no_switch(state: object) -> None:
    assert variants(state) == ()  # pyright: ignore[reportArgumentType]
    assert sort_options(state) == ()  # pyright: ignore[reportArgumentType]
    assert sort_toggle(state) is None  # pyright: ignore[reportArgumentType]


def test_a_waterfall_offers_horizontal_and_stacked() -> None:
    assert variants(sample_waterfall_state()) == (
        Switch("menu_waterfall_vertical", "ChangeChart?horizontal=false", True),
        Switch("menu_waterfall_horizontal", "ChangeChart?horizontal=true", False),
        Switch("menu_waterfall_single", "ChangeChart?stacked=false", True),
        Switch("menu_waterfall_stacked", "ChangeChart?stacked=true", False),
    )
    horizontal = changed(sample_waterfall_state(), "horizontal=true")
    assert variants(horizontal)[1].current
    stacked = changed(sample_waterfall_state(), "stacked=true")
    assert variants(stacked)[3].current


def test_a_line_chart_offers_error_bars_and_interpolation() -> None:
    assert variants(sample_line_state()) == (
        Switch("menu_error_bars", "ChangeChart?errors=true", False),
        Switch("menu_no_error_bars", "ChangeChart?errors=false", True),
        Switch("menu_interpolate", "ChangeChart?interpolate=true", False),
        Switch("menu_no_interpolate", "ChangeChart?interpolate=false", True),
    )
    assert variants(changed(sample_line_state(), "errors=true"))[0].current
    interpolated = changed(sample_line_state(), "interpolate=true")
    assert interpolated.interpolate
    assert variants(interpolated)[2].current
    assert not variants(interpolated)[3].current


def test_only_a_line_chart_can_interpolate() -> None:
    with pytest.raises(ValueError, match="no interpolate option"):
        changed(sample_state(), "interpolate=true")
    with pytest.raises(ValueError, match="interpolate must be true or false"):
        changed(sample_line_state(), "interpolate=maybe")


def test_interpolation_keeps_the_moved_labels() -> None:
    # bridging gaps adds points to the polyline but never moves a label, like error bars
    moved = replace(
        sample_line_state(), labels=(LabelOffset(LabelKey("value", 0, 0), 100.0, 50.0),)
    )
    assert changed(moved, "interpolate=true").labels == moved.labels


def test_a_100_percent_chart_offers_no_floating_or_error_bars() -> None:
    state = changed(sample_state(), "percent=true")
    assert [s.command for s in variants(state)] == [
        "ChangeChart?grouping=stacked",
        "ChangeChart?grouping=clustered",
        "ChangeChart?percent=true",
        "ChangeChart?pareto=true",
    ]


@pytest.mark.parametrize(
    ("state", "query"),
    [
        (sample_state(), "range=true"),
        (sample_state(), "errors=true"),
        (sample_waterfall_state(), "horizontal=true"),
        (sample_waterfall_state(), "stacked=true"),
    ],
)
def test_the_new_flags_apply(state: ChartState, query: str) -> None:
    after = changed(state, query)
    key, _, value = query.partition("=")
    assert getattr(after, key) == (value == "true")


@pytest.mark.parametrize(
    ("state", "query", "match"),
    [
        (sample_state(), "range=maybe", "range must be true or false"),
        (sample_line_state(), "range=true", "no range option"),
        (sample_pie_state(), "errors=true", "no errors option"),
        (sample_state(), "horizontal=true", "no horizontal option"),
        (sample_state(), "stacked=true", "no stacked option"),
        (sample_state(), "percent=true&range=true", "exactly one chart option"),
    ],
)
def test_bad_flag_queries_are_rejected(state: ChartState, query: str, match: str) -> None:
    with pytest.raises(ValueError, match=match):
        changed(state, query)


def test_invalid_flag_combinations_are_rejected() -> None:
    with pytest.raises(ValueError, match="100 %"):
        changed(changed(sample_state(), "percent=true"), "range=true")
    with pytest.raises(ValueError, match="combined"):
        changed(changed(sample_state(), "range=true"), "errors=true")


def test_switching_to_floating_bars_clears_the_moved_labels() -> None:
    moved = replace(sample_state(), labels=(LabelOffset(LabelKey("value", 0, 0), 100.0, 50.0),))
    assert changed(moved, "range=true").labels == ()
    assert changed(moved, "errors=true").labels == moved.labels


def test_sort_options_and_the_cycle() -> None:
    state = sample_state()
    assert [s.command for s in sort_options(state)] == [
        "ChangeChart?sort=none",
        "ChangeChart?sort=descending",
        "ChangeChart?sort=ascending",
    ]
    assert sort_options(state)[0].current
    assert sort_toggle(state) == Switch("menu_sort_descending", "ChangeChart?sort=descending")
    descending = changed(state, "sort=descending")
    assert sort_toggle(descending) == Switch("menu_sort_ascending", "ChangeChart?sort=ascending")
    ascending = changed(descending, "sort=ascending")
    assert sort_toggle(ascending) == Switch("menu_sort_none", "ChangeChart?sort=none")


def test_changed_applies_the_variants() -> None:
    state = sample_state()
    clustered = changed(state, "grouping=clustered")
    assert clustered.grouping == "clustered"
    assert not clustered.percent
    assert changed(clustered, "grouping=stacked").grouping == "stacked"
    percent = changed(state, "percent=true")
    assert percent.percent
    assert percent.grouping == "stacked"
    assert not changed(percent, "percent=false").percent
    assert changed(clustered, "percent=true").grouping == "stacked"


def test_the_mekko_keeps_its_percent_switch() -> None:
    state = sample_mekko_state()
    assert not changed(state, "percent=false").percent
    assert changed(changed(state, "percent=false"), "percent=true").percent
    assert changed(state, "percent=false").cells == state.cells


def test_the_last_value_wins() -> None:
    assert not changed(sample_mekko_state(), "percent=true&percent=false").percent


@pytest.mark.parametrize(
    "query",
    [
        "",
        "percent",
        "percent=maybe",
        "percent=",
        "colour=red",
        "percent=true&colour=red",
        "grouping=stacked&percent=false",
        "sort=sideways",
        "grouping=diagonal",
    ],
)
def test_invalid_queries_are_rejected(query: str) -> None:
    with pytest.raises(ValueError, match=r"."):
        changed(sample_state(), query)


@pytest.mark.parametrize("kind", ["waterfall", "mekko"])
def test_kinds_without_a_variant_or_sort_reject_it(kind: str) -> None:
    state = sample_waterfall_state() if kind == "waterfall" else sample_mekko_state()
    with pytest.raises(ValueError, match="grouping option"):
        changed(state, "grouping=clustered")
    with pytest.raises(ValueError, match="cannot be sorted"):
        changed(state, "sort=descending")


def test_a_waterfall_rejects_the_percent_option() -> None:
    with pytest.raises(ValueError, match="no percent option"):
        changed(sample_waterfall_state(), "percent=true")


def test_an_area_chart_switches_between_stacked_and_100_percent() -> None:
    area = state_from_table("area", "stacked", [[None, "2024"], ["Sales", 10]])
    assert variants(area) == (
        Switch("menu_stacked", "ChangeChart?grouping=stacked", True),
        Switch("menu_percent", "ChangeChart?percent=true", False),
    )
    percent = changed(area, "percent=true")
    assert percent.percent
    assert variants(percent)[0].current is False
    assert variants(percent)[1].current is True
    assert not changed(percent, "percent=false").percent
    with pytest.raises(ValueError, match="always stacked"):
        changed(area, "grouping=clustered")


def test_only_a_column_that_is_not_100_percent_can_draw_lines() -> None:
    assert can_draw_lines(sample_state())
    assert can_draw_lines(changed(sample_state(), "grouping=clustered"))
    assert not can_draw_lines(changed(sample_state(), "percent=true"))
    assert not can_draw_lines(sample_waterfall_state())


def test_line_and_secondary_queries_carry_the_series_and_the_flag() -> None:
    assert line_query(0, True) == "ChangeChart?line=0&on=true"
    assert line_query(2, False) == "ChangeChart?line=2&on=false"
    assert secondary_query(1, True) == "ChangeChart?secondary=1&on=true"
    assert secondary_query(1, False) == "ChangeChart?secondary=1&on=false"


def test_a_series_can_be_drawn_as_a_line_and_back() -> None:
    state = changed(sample_state(), "line=1&on=true")
    assert state.lines == (1,)
    assert state.secondary == ()
    assert changed(state, "line=1&on=false").lines == ()
    assert changed(sample_state(), "line=0&on=true").lines == (0,)
    assert changed(sample_state(), "line=2&on=true").lines == (2,)


def test_the_secondary_axis_only_carries_lines() -> None:
    state = changed(sample_state(), "secondary=1&on=true")
    assert state.lines == (1,)
    assert state.secondary == (1,)
    assert changed(state, "secondary=1&on=false").secondary == ()
    assert changed(state, "secondary=1&on=false").lines == (1,)


def test_a_series_that_stops_being_a_line_also_leaves_the_secondary_axis() -> None:
    state = changed(changed(sample_state(), "line=1&on=true"), "secondary=1&on=true")
    back = changed(state, "line=1&on=false")
    assert back.lines == ()
    assert back.secondary == ()


def test_line_series_survive_a_variant_switch_but_not_100_percent() -> None:
    state = changed(sample_state(), "line=0&on=true")
    assert changed(state, "grouping=clustered").lines == (0,)
    percent = changed(state, "percent=true")
    assert percent.lines == ()
    assert percent.secondary == ()


@pytest.mark.parametrize(
    "query",
    [
        "line=0&on=maybe",
        "line=x&on=true",
        "line=-1&on=true",
        "line=3&on=true",
        "line=0&on=true&sort=none",
    ],
)
def test_bad_line_queries_are_rejected(query: str) -> None:
    with pytest.raises(ValueError, match=r"."):
        changed(sample_state(), query)


@pytest.mark.parametrize("kind", ["waterfall", "mekko", "area"])
def test_other_kinds_reject_line_series(kind: str) -> None:
    state = {
        "waterfall": sample_waterfall_state,
        "mekko": sample_mekko_state,
        "area": lambda: state_from_table("area", "stacked", [[None, "2024"], ["Sales", 10]]),
    }[kind]()
    with pytest.raises(ValueError, match="cannot draw series as lines"):
        changed(state, "line=0&on=true")


def test_a_100_percent_chart_rejects_line_series() -> None:
    with pytest.raises(ValueError, match="100 %"):
        changed(changed(sample_state(), "percent=true"), "line=0&on=true")


def test_a_chart_with_error_bars_rejects_line_series() -> None:
    with pytest.raises(ValueError, match="lines"):
        changed(changed(sample_state(), "errors=true"), "line=0&on=true")


def test_a_series_colour_is_one_option_with_a_palette_entry_or_default() -> None:
    assert color_query(1, 3) == "ChangeChart?color=1&palette=3"
    assert color_query(1, None) == "ChangeChart?color=1&palette=default"


def test_changing_a_series_colour_extends_the_override_list() -> None:
    state = changed(sample_state(), "color=2&palette=4")
    assert state.colors == (None, None, 4)
    back = changed(state, "color=2&palette=default")
    assert back.colors == (None, None, None)


@pytest.mark.parametrize(
    "query",
    [
        "color=9&palette=1",
        "color=x&palette=1",
        "color=0&palette=-1",
        "color=0&palette=red",
        "color=0",
        "color=0&palette=1&on=true",
    ],
)
def test_invalid_colour_queries_raise(query: str) -> None:
    with pytest.raises(ValueError, match=r"[A-Za-z]"):
        changed(sample_state(), query)


MOVED = (LabelOffset(LabelKey("total", 0), 0.0, -500.0),)


@pytest.mark.parametrize(
    "query", ["grouping=clustered", "percent=true", "line=0&on=true", "secondary=0&on=true"]
)
def test_another_layout_variant_clears_the_moved_labels(query: str) -> None:
    state = replace(sample_state(), labels=MOVED)
    assert changed(state, query).labels == ()


def test_the_doughnut_switch_clears_the_moved_labels() -> None:
    from librecharts.core.datasheet import sample_pie_state

    state = replace(sample_pie_state(), labels=MOVED)
    assert changed(state, "doughnut=true").labels == ()


def test_the_mekko_variant_clears_the_moved_labels() -> None:
    state = replace(sample_mekko_state(), labels=MOVED)
    assert changed(state, "percent=false").labels == ()


@pytest.mark.parametrize("query", ["grouping=stacked", "sort=descending", "color=0&palette=2"])
def test_the_current_variant_sort_and_colours_keep_the_moved_labels(query: str) -> None:
    state = replace(sample_state(), labels=MOVED)
    assert changed(state, query).labels == MOVED


def test_a_floating_bar_chart_offers_only_the_way_back_to_the_baseline() -> None:
    state = changed(sample_state(), "range=true")
    assert variants(state) == (Switch("menu_baseline", "ChangeChart?range=false", True),)


def test_a_gantt_chart_offers_all_days_and_weekdays() -> None:
    state = sample_gantt_state()
    assert calendar_options(state) == (
        Switch("menu_working_all", "ChangeChart?working=all", True),
        Switch("menu_working_weekdays", "ChangeChart?working=weekdays", False),
    )
    weekdays = changed(state, "working=weekdays")
    assert weekdays.calendar == Calendar((0, 1, 2, 3, 4))
    assert calendar_options(weekdays)[1].current


def test_switching_working_days_keeps_the_holidays() -> None:
    state = replace(sample_gantt_state(), calendar=Calendar((0, 1, 2, 3, 4), (date(2026, 12, 25),)))
    assert changed(state, "working=all").calendar == Calendar(
        (0, 1, 2, 3, 4, 5, 6), (date(2026, 12, 25),)
    )


def test_working_days_are_only_for_gantt_charts() -> None:
    assert calendar_options(sample_state()) == ()
    with pytest.raises(ValueError, match="working-days"):
        changed(sample_state(), "working=all")
    with pytest.raises(ValueError, match="all or weekdays"):
        changed(sample_gantt_state(), "working=sometimes")


def test_the_other_threshold_applies_and_zero_turns_it_off() -> None:
    state = changed(sample_mekko_state(), "other_threshold=5")
    assert state.other_threshold == 5.0
    assert changed(state, "other_threshold=0").other_threshold is None
    assert changed(state, "other_threshold=2,5").other_threshold == 2.5


def test_the_other_threshold_is_a_mekko_option_only() -> None:
    with pytest.raises(ValueError, match="cannot combine small segments"):
        changed(sample_state(), "other_threshold=5")


@pytest.mark.parametrize(
    "query",
    ["other_threshold=", "other_threshold=abc", "other_threshold=101", "other_threshold=-1"],
)
def test_bad_other_threshold_queries_are_rejected(query: str) -> None:
    with pytest.raises(ValueError, match=r"other_threshold|not a number|out of range|exactly one"):
        changed(sample_mekko_state(), query)


def test_the_other_threshold_keeps_the_moved_labels() -> None:
    # the label keys name data sheet indices, which the combining never changes
    moved = replace(
        sample_mekko_state(), labels=(LabelOffset(LabelKey("value", 0, 0), 100.0, 50.0),)
    )
    assert changed(moved, "other_threshold=5").labels == moved.labels
