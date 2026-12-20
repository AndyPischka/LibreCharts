"""Candlestick charts: open, high, low and close of every category (M35, ADR 0049)."""

import json
from dataclasses import replace

import pytest

from librecharts.core import alttext, candlestick, deck, deck_export, labels, options, samescale
from librecharts.core import annotations as notes
from librecharts.core import format as formats
from librecharts.core.candlestick import Candle
from librecharts.core.datasheet import sample_candlestick_state, sample_state, state_from_table
from librecharts.core.layout.chart import layout_chart
from librecharts.core.layout.column import LANE_LINE_GAP
from librecharts.core.menu import chart_menu, series_names
from librecharts.core.model import Annotation, ChartState, Focus, Format, Trend
from librecharts.core.panel import Choice, Option, content
from librecharts.core.picking import supports, target_at
from librecharts.core.primitives import Line, Primitive, Rect, Text
from librecharts.core.scale import Axis
from librecharts.core.sheetguide import guide
from librecharts.core.state_io import from_json, to_json

CANDLES = sample_candlestick_state()
SIZE = (16000, 9000)


def _prices(*columns: tuple[float | None, ...]) -> ChartState:
    rows = [list(row) for row in zip(*columns, strict=True)]
    names = ("Open", "High", "Low", "Close")
    table = [["", *(f"Day {c + 1}" for c in range(len(columns)))]]
    table += [[name, *row] for name, row in zip(names, rows, strict=True)]
    return replace(state_from_table("column", "clustered", table), candlestick=True)


def _bodies(primitives: tuple[Primitive, ...]) -> list[Rect]:
    return [p for p in primitives if isinstance(p, Rect) and p.category is not None]


def _whiskers(primitives: tuple[Primitive, ...]) -> list[Line]:
    return [p for p in primitives if isinstance(p, Line) and p.category is not None]


def test_a_candle_has_a_whisker_behind_its_body() -> None:
    primitives = layout_chart(CANDLES, *SIZE)
    bodies, whiskers = _bodies(primitives), _whiskers(primitives)
    assert len(bodies) == len(whiskers) == 8
    for body, whisker in zip(bodies, whiskers, strict=True):
        assert whisker.x1 == whisker.x2 == pytest.approx(body.x + body.width / 2)
        assert whisker.y1 < body.y
        assert body.y + body.height < whisker.y2
        assert primitives.index(whisker) < primitives.index(body)
        assert whisker.series == body.series
    # falling on the third, fourth and last day
    assert [body.series for body in bodies] == [0, 0, 1, 1, 0, 0, 0, 1]


def test_the_axis_is_always_there_and_starts_near_the_lowest_value() -> None:
    primitives = layout_chart(CANDLES, *SIZE)
    ticks = [p.text for p in primitives if isinstance(p, Text) and p.role == "axis"]
    assert ticks == ["50", "55", "60", "65"]
    assert not [p for p in primitives if isinstance(p, Text) and p.role == "value"]
    foot = next(p for p in primitives if isinstance(p, Line) and p.role == "baseline")
    assert foot.y1 == pytest.approx(
        max(p.y2 for p in primitives if isinstance(p, Line) and p.role == "axis")
    )


def test_a_logarithmic_axis_keeps_its_numbers_on_a_short_range() -> None:
    primitives = layout_chart(replace(CANDLES, format=Format(axis_scale="log")), *SIZE)
    ticks = [p.text for p in primitives if isinstance(p, Text) and p.role == "axis"]
    assert ticks == ["55", "60"]
    assert Axis(1, 100, 1, "log").ticks() == [1, 2, 5, 10, 20, 50, 100]


def test_equal_open_and_close_stay_visible() -> None:
    (body,) = _bodies(layout_chart(_prices((5.0, 7.0, 4.0, 5.0)), *SIZE))
    assert (body.height, body.series) == (40.0, 0)


def test_negative_values_are_drawn() -> None:
    (body,) = _bodies(layout_chart(_prices((-5.0, -2.0, -9.0, -4.0)), *SIZE))
    assert body.height > 100


@pytest.mark.parametrize(
    "bad",
    [
        (5.0, None, 4.0, 5.0),
        (5.0, 4.5, 4.0, 4.2),  # opens above the high
        (5.0, 7.0, 4.0, 3.0),  # closes below the low
    ],
)
def test_a_category_with_a_wrong_value_is_a_gap(bad: tuple[float | None, ...]) -> None:
    state = _prices((5.0, 7.0, 4.0, 6.0), bad, (6.0, 8.0, 5.0, 7.0))
    data, found = candlestick.candles(state)
    assert found == (Candle(5, 7, 4, 6), None, Candle(6, 8, 5, 7))
    assert data.series[0].values == (6.0, None, 7.0)
    primitives = layout_chart(state, *SIZE)
    assert [body.category for body in _bodies(primitives)] == [0, 2]
    assert "Day 2" in [p.text for p in primitives if isinstance(p, Text)]


def test_rows_are_read_by_position_and_more_rows_are_ignored() -> None:
    table = [["", "Mon"], ["", 5], ["", 7], ["", 4], ["", 6], ["Volume", 900]]
    state = replace(state_from_table("column", "clustered", table), candlestick=True)
    data, found = candlestick.candles(state)
    assert found == (Candle(5, 7, 4, 6),)
    assert data.series[0].name == "Close"


def test_too_few_rows_draw_nothing() -> None:
    state = replace(CANDLES, cells=CANDLES.cells[:4], values=CANDLES.values[:4])
    assert layout_chart(state, *SIZE) == ()
    assert not candlestick.possible(state)


def test_annotations_measure_the_close_values() -> None:
    arrow = Annotation("difference", 0, 6, 0, label="absolute")
    line = Annotation("value_line", 0, 0, value_line_mode="average")
    state = replace(CANDLES, annotations=(arrow, line))
    primitives = layout_chart(state, *SIZE)
    shown = [p.text for p in primitives if isinstance(p, Text) and p.role == "annotation"]
    assert shown == ["+7", "56.62"]
    top = _whiskers(primitives)[0]
    ends = [p for p in primitives if isinstance(p, Line) and p.x1 == p.x2 == top.x1]
    assert pytest.approx(top.y1 - LANE_LINE_GAP) in [p.y2 for p in ends]
    assert notes.measured(state).series[0].values == CANDLES.values[4][1:]


def test_candles_are_picked_where_they_are_drawn() -> None:
    state = replace(CANDLES, format=Format(series_names="legend", legend="left"))
    for number, body in enumerate(_bodies(layout_chart(state, *SIZE))):
        assert target_at(state, *SIZE, body.x + 5, body.y + 5) == (number, 0)


def test_the_colours_are_named_in_the_legend() -> None:
    for mode in ("labels", "legend"):
        fmt = Format(series_names=mode, language="de")  # type: ignore[arg-type]
        texts = [
            p.text
            for p in layout_chart(replace(CANDLES, format=fmt), *SIZE)
            if isinstance(p, Text) and p.role == "series"
        ]
        assert texts == ["Steigend", "Fallend"]
    assert series_names(CANDLES, notes.measured(CANDLES), "en") == ["Rising", "Falling"]


def test_focus_mutes_whole_candles() -> None:
    primitives = layout_chart(replace(CANDLES, focus=Focus(series=(1,))), *SIZE)
    muted = [body.muted for body in _bodies(primitives)]
    assert muted == [body.series == 0 for body in _bodies(primitives)]
    assert [whisker.muted for whisker in _whiskers(primitives)] == muted


def test_the_structure_does_not_depend_on_the_size() -> None:
    small, big = (layout_chart(CANDLES, *size) for size in ((6000, 4000), (25000, 14000)))
    assert [type(p) for p in small] == [type(p) for p in big]


def test_the_variant_is_offered_when_the_data_fit() -> None:
    plain = options.changed(CANDLES, "variant=clustered")
    assert not plain.candlestick
    assert "candlestick" in options.offered(plain)
    assert "candlestick" not in options.offered(sample_state())
    assert "candlestick" not in options.offered(replace(plain, kind="bar"))
    commands = [item.command for item in chart_menu(plain, "en").children]
    assert "org.librecharts:ChangeChart?variant=candlestick" in commands
    with pytest.raises(ValueError, match="open, high, low and close"):
        options.changed(sample_state(), "variant=candlestick")


def test_switching_on_drops_what_does_not_combine() -> None:
    before = replace(CANDLES, candlestick=False, sort="ascending", trends=(Trend(0),), lines=(1,))
    assert options.changed(before, "variant=candlestick") == CANDLES
    for query in ("grouping=clustered", "percent=true"):
        assert not options.changed(CANDLES, query).candlestick
    for query in ("sort=ascending", "line=0&on=true", "range=true", "errors=true"):
        with pytest.raises(ValueError, match=r"."):
            options.changed(CANDLES, query)


@pytest.mark.parametrize(
    "change",
    [{"kind": "bar"}, {"percent": True, "grouping": "stacked"}, {"sort": "ascending"}],
)
def test_the_model_refuses_other_variants(change: dict[str, object]) -> None:
    with pytest.raises(ValueError, match="candlestick"):
        replace(CANDLES, **change)  # type: ignore[arg-type]


def test_menu_and_sidebar_offer_only_what_works() -> None:
    menu = chart_menu(CANDLES, "en")
    titles = [item.title for item in menu.children]
    assert "Labels" not in titles
    assert "Sort categories" not in titles
    assert "Add axis break" not in titles
    assert not supports(CANDLES, "axis_break")
    assert supports(CANDLES, "value_line")
    assert not formats.supports(CANDLES, "axis")
    assert not labels.movable(CANDLES)
    assert samescale.orientation(CANDLES) is None
    chart = content(CANDLES, True, "en").section("chart")
    assert chart is not None
    variant = next(c for c in chart.controls if isinstance(c, Choice) and c.key == "variant")
    assert variant.current == len(variant.options) - 1
    assert isinstance(variant.options[0], Option)


def test_title_guide_and_stored_form() -> None:
    assert alttext.title(CANDLES) == "Candlestick chart"
    assert guide(CANDLES).hint == "guide_candlestick"
    assert from_json(to_json(CANDLES)) == CANDLES
    raw = json.loads(to_json(sample_state()))
    del raw["candlestick"]
    raw["v"] = 25
    assert from_json(json.dumps(raw)) == sample_state()
    entry = deck_export.state_to_entry("prices", CANDLES)
    assert deck.chart_spec(entry).state.candlestick
