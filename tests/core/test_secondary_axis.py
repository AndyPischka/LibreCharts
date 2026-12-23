"""Limits, title and number format of the secondary axis."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import replace
from typing import Any

import pytest

from librecharts.core import format as formats
from librecharts.core import panel
from librecharts.core.alttext import description
from librecharts.core.datasheet import ChartData, Series, sample_state
from librecharts.core.layout.column import column_at, layout_column
from librecharts.core.menu import MenuItem, chart_menu
from librecharts.core.model import ChartState, Format, Trend
from librecharts.core.parts import command_for
from librecharts.core.primitives import Line, Part, Polyline, Primitive, Text
from librecharts.core.state_io import from_json, to_json

CHART = ChartData(("X", "Y"), (Series("A", (10.0, 20.0)), Series("B", (100.0, 200.0))))
AXIS_PART = Part("secondary_axis")


def _draw(fmt: Format | None = None, width: float = 3000, **more: Any) -> Sequence[Primitive]:
    return layout_column(
        CHART, "clustered", width, 10000, lines=(1,), secondary=(1,), fmt=fmt or Format(), **more
    )


def _right_texts(primitives: Sequence[Primitive]) -> list[str]:
    return [p.text for p in primitives if isinstance(p, Text) and p.part == AXIS_PART]


def _line(primitives: Sequence[Primitive]) -> Polyline:
    return next(p for p in primitives if isinstance(p, Polyline))


def _with_secondary(**fmt: Any) -> ChartState:
    state = replace(sample_state(), lines=(1,), secondary=(1,))
    return replace(state, format=replace(state.format, **fmt))


def test_the_right_axis_is_one_editable_element() -> None:
    primitives = _draw()
    axis = next(p for p in primitives if isinstance(p, Line) and p.role == "axis")
    assert axis.part == AXIS_PART
    assert _right_texts(primitives) == ["0", "50", "100", "150", "200"]


def test_manual_limits_and_step_set_the_right_axis() -> None:
    primitives = _draw(Format(secondary_min=50, secondary_max=250, secondary_step=100))
    assert _right_texts(primitives) == ["50", "150", "250"]
    # plot from y=800 to y=9000: 100 is a quarter up, 200 three quarters
    assert _line(primitives).points == ((350, 6950), (1050, 2850))


def test_one_limit_alone_is_enough() -> None:
    assert _right_texts(_draw(Format(secondary_max=400)))[-1] == "400"
    assert _right_texts(_draw(Format(secondary_min=-100)))[0] == "-100"


def test_primary_limits_and_secondary_limits_are_independent() -> None:
    plain = _draw(Format(axis=True), width=8000)
    primary = _draw(Format(axis=True, axis_max=40), width=8000)
    assert _line(primary).points[1][1] == _line(plain).points[1][1]
    assert _right_texts(primary) == _right_texts(plain)


def test_values_beyond_the_limits_stay_on_the_edge_of_the_plot() -> None:
    primitives = _draw(Format(secondary_min=120, secondary_max=160))
    assert [y for _, y in _line(primitives).points] == [9000, 800]


def test_a_click_finds_a_line_point_held_at_the_edge() -> None:
    fmt = Format(secondary_min=120, secondary_max=160)
    assert column_at(
        CHART, "clustered", 3000, (), 1050, 800, fmt, height=10000, lines=(1,), secondary=(1,)
    ) == (1, 1)


def test_the_title_stands_upright_right_of_the_axis_numbers() -> None:
    primitives = _draw(Format(secondary_title="Margin"), width=8000)
    title = next(p for p in primitives if isinstance(p, Text) and p.text == "Margin")
    assert (title.rotation, title.part) == (90, AXIS_PART)
    ticks = [p for p in primitives if isinstance(p, Text) and p.part == AXIS_PART and p != title]
    assert all(p.x + p.width <= title.x for p in ticks)
    assert title.x + title.width <= 8000


def test_the_title_takes_its_room_from_the_plot() -> None:
    def axis_x(fmt: Format) -> float:
        lines = [p for p in _draw(fmt, width=8000) if isinstance(p, Line) and p.role == "axis"]
        return lines[0].x1

    assert axis_x(Format(secondary_title="Margin")) == axis_x(Format()) - 700


def test_series_names_start_behind_the_title() -> None:
    fmt = Format(secondary_title="Margin", series_names="labels")
    primitives = _draw(fmt, width=8000)
    title = next(p for p in primitives if isinstance(p, Text) and p.text == "Margin")
    names = [p for p in primitives if isinstance(p, Text) and p.role == "series"]
    assert names
    assert all(p.x >= title.x + title.width for p in names)


def test_clicking_a_column_agrees_with_the_narrower_plot() -> None:
    # 8000 wide: the plot is 8000 - 1600 - 700 = 5700, two slots of 2850
    fmt = Format(secondary_title="Margin")
    at = column_at(CHART, "clustered", 8000, (), 2900, 5000, fmt, lines=(1,), secondary=(1,))
    assert at is not None
    assert at[0] == 1


def test_an_own_number_format_applies_to_the_right_side_only() -> None:
    fmt = Format(axis=True, unit="EUR", secondary_own_format=True, secondary_unit="%")
    primitives = _draw(fmt, width=8000)
    assert _right_texts(primitives) == ["0 %", "50 %", "100 %", "150 %", "200 %"]
    values = [p.text for p in primitives if isinstance(p, Text) and p.role == "value"]
    assert values == ["10 EUR", "20 EUR", "100 %", "200 %"]


def test_without_an_own_format_the_right_side_follows_the_chart() -> None:
    fmt = Format(unit="EUR", secondary_unit="%", secondary_decimals=2)
    assert _right_texts(_draw(fmt))[0] == "0 EUR"


def test_the_own_format_keeps_the_decimal_separator() -> None:
    fmt = Format(separator=",", secondary_own_format=True, secondary_decimals=1)
    assert _right_texts(_draw(fmt))[1] == "50,0"


def test_a_trendline_of_a_secondary_series_follows_its_scale() -> None:
    primitives = _draw(trends=(Trend(1),))
    series_line, trend_line = (p for p in primitives if isinstance(p, Polyline))
    for drawn, data_point in zip(trend_line.points, series_line.points, strict=True):
        assert drawn == pytest.approx(data_point)


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"secondary_min": 2.0, "secondary_max": 1.0}, "below its maximum"),
        ({"secondary_step": 0.0}, "must be positive"),
        ({"secondary_min": float("nan")}, "finite"),
        ({"secondary_decimals": 5}, "between 0 and 4"),
        ({"secondary_magnitude": 2}, "0, 3, 6 or 9"),
        ({"secondary_unit": "x" * 11}, "at most 10"),
        ({"secondary_title": "x" * 81}, "at most 80"),
        ({"secondary_own_format": "yes"}, "true or false"),
    ],
)
def test_invalid_secondary_fields_are_rejected(fields: dict[str, Any], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        Format(**fields)


def test_the_dialog_fields_become_the_format() -> None:
    fmt = formats.axes(
        Format(),
        {
            "secondary_min": "1,5",
            "secondary_max": "",
            "secondary_step": "auto",
            "secondary_title": "Margin",
            "secondary_own_format": "true",
            "secondary_decimals": "1",
            "secondary_magnitude": "3",
            "secondary_unit": "%",
        },
    )
    assert fmt == Format(
        secondary_min=1.5,
        secondary_title="Margin",
        secondary_own_format=True,
        secondary_decimals=1,
        secondary_magnitude=3,
        secondary_unit="%",
    )


def test_fields_not_given_keep_their_value() -> None:
    current = Format(secondary_decimals=2, secondary_unit="%", secondary_magnitude=6)
    assert formats.axes(current, {"secondary_unit": "pp"}) == replace(current, secondary_unit="pp")


@pytest.mark.parametrize(
    ("values", "key"),
    [
        ({"secondary_decimals": "many"}, "format_decimals_invalid"),
        ({"secondary_magnitude": "4"}, "format_magnitude_invalid"),
        ({"secondary_unit": "x" * 11}, "format_unit_too_long"),
    ],
)
def test_a_bad_number_format_says_which_field(values: dict[str, str], key: str) -> None:
    with pytest.raises(formats.SecondaryFormatError) as error:
        formats.axes(Format(), values)
    assert error.value.key == key


def test_a_bad_own_format_flag_is_rejected() -> None:
    with pytest.raises(ValueError, match="true or false"):
        formats.axes(Format(), {"secondary_own_format": "maybe"})


@pytest.mark.parametrize(
    ("query", "field", "value"),
    [
        ("secondary_min=5", "secondary_min", 5.0),
        ("secondary_title=Margin", "secondary_title", "Margin"),
        ("secondary_own_format=true", "secondary_own_format", True),
        ("secondary_decimals=2", "secondary_decimals", 2),
        ("secondary_magnitude=3", "secondary_magnitude", 3),
        ("secondary_unit=%25", "secondary_unit", "%"),
    ],
)
def test_a_format_command_sets_one_secondary_option(query: str, field: str, value: object) -> None:
    state = _with_secondary()
    assert getattr(formats.settled(state, state.format, query), field) == value


def test_only_a_chart_with_a_secondary_series_has_these_options() -> None:
    assert formats.supports(_with_secondary(), "secondary_min")
    assert not formats.supports(sample_state(), "secondary_min")


def test_menu_and_sidebar_offer_the_dialog_only_with_a_secondary_axis() -> None:
    def commands(item: MenuItem) -> list[str]:
        own = [item.command] if item.command else []
        return own + [c for child in item.children for c in commands(child)]

    def offered(state: ChartState) -> tuple[bool, bool]:
        in_menu = any(c.endswith(":SecondaryAxis") for c in commands(chart_menu(state, "en-US")))
        section = panel.content(state, True, "en").section("axes")
        assert section is not None
        in_panel = any(
            isinstance(c, panel.Button) and c.command.endswith(":SecondaryAxis")
            for c in section.controls
        )
        return in_menu, in_panel

    assert offered(_with_secondary()) == (True, True)
    assert offered(sample_state()) == (False, False)


def test_a_double_click_on_the_right_axis_opens_its_dialog() -> None:
    state = _with_secondary()
    axis = next(p for p in _draw() if isinstance(p, Line) and p.role == "axis")
    assert command_for(state, axis) == "SecondaryAxis"


def test_the_secondary_fields_survive_saving() -> None:
    state = _with_secondary(
        secondary_min=1.0,
        secondary_max=9.0,
        secondary_step=2.0,
        secondary_title="Margin",
        secondary_own_format=True,
        secondary_decimals=1,
        secondary_magnitude=3,
        secondary_unit="%",
    )
    assert from_json(to_json(state)) == state


def test_a_chart_saved_before_has_an_automatic_secondary_axis() -> None:
    state = _with_secondary()
    raw = json.loads(to_json(state))
    raw["v"] = 29
    raw["format"] = {k: v for k, v in raw["format"].items() if not k.startswith("secondary_")}
    assert from_json(json.dumps(raw)).format == state.format


def test_the_description_names_the_title_and_uses_the_secondary_format() -> None:
    state = _with_secondary(secondary_title="Margin", secondary_own_format=True, secondary_unit="%")
    spoken = description(state)
    assert "Secondary axis title: Margin." in spoken
    first, second = spoken.split("Product B:")
    assert "%" not in first.split("Product A:")[1]
    assert "%" in second.split("Product C:")[0]
