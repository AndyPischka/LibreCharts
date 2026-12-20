"""Gauges, concentric rings and broken out segments (M35, ADR 0049)."""

import json
import math
from dataclasses import replace

import pytest

from librecharts.core import alttext, deck, deck_export, options, panel
from librecharts.core.datasheet import parse, sample_pie_state, state_from_table
from librecharts.core.layout.chart import layout_chart
from librecharts.core.layout.pie import BREAK_OUT, layout_pie, pie_at
from librecharts.core.menu import chart_menu
from librecharts.core.model import Annotation, ChartState, Format
from librecharts.core.picking import target_at
from librecharts.core.primitives import Polygon, Primitive, Text, bounds
from librecharts.core.sheetguide import guide
from librecharts.core.state_io import from_json, to_json

PIE = sample_pie_state()  # three products in 2024 and 2025
GAUGE = replace(
    state_from_table("pie", "stacked", [[None, "Load"], ["Used", 72], ["Free", 28]]), gauge=True
)
RINGS = replace(PIE, concentric=True)
SIZE = (16000, 9000)


def _polygons(primitives: tuple[Primitive, ...]) -> list[Polygon]:
    return [p for p in primitives if isinstance(p, Polygon)]


def _texts(primitives: tuple[Primitive, ...], role: str) -> list[Text]:
    return [p for p in primitives if isinstance(p, Text) and p.role == role]


def _middle(polygon: Polygon) -> tuple[float, float]:
    """A point inside a doughnut segment: between its outer and its inner arc, half way round."""
    half = len(polygon.points) // 2
    (x1, y1), (x2, y2) = polygon.points[half // 2], polygon.points[half + half // 2]
    return (x1 + x2) / 2, (y1 + y2) / 2


def test_a_gauge_fills_a_half_circle_from_left_to_right() -> None:
    used, free = _polygons(layout_chart(GAUGE, *SIZE))
    start, end = used.points[0], free.points[len(free.points) // 2 - 1]
    assert start[1] == pytest.approx(end[1])  # both ends stand on the same line
    assert start[0] < end[0]
    assert max(y for _, y in (*used.points, *free.points)) <= start[1] + 1e-6
    assert len(used.points) == 2 * (math.ceil(0.72 * 180) + 1)  # 72 % of 180 degrees


def test_a_gauge_shows_its_value_and_with_more_series_the_sum() -> None:
    (value,) = _texts(layout_chart(replace(GAUGE, format=Format(unit="%")), *SIZE), "total")
    assert value.text == "72 %"
    sums = _texts(layout_chart(replace(PIE, gauge=True), *SIZE), "total")
    assert [text.text for text in sums] == ["100", "100"]


def test_the_name_of_a_gauge_is_next_to_its_arc() -> None:
    primitives = layout_chart(GAUGE, 8000, 20000)
    (name,) = _texts(primitives, "category")
    low = max(y for p in _polygons(primitives) for _, y in p.points)
    assert low < name.y < low + 1000


def test_concentric_rings_share_a_centre_and_the_first_category_is_inside() -> None:
    polygons = _polygons(layout_chart(RINGS, *SIZE))
    inner = [p for p in polygons if p.category == 0]
    outer = [p for p in polygons if p.category == 1]
    assert [p.series for p in inner] == [p.series for p in outer] == [0, 1, 2]
    # the first points lie straight above the common centre
    assert inner[0].points[0][0] == pytest.approx(outer[0].points[0][0])
    assert outer[0].points[0][1] < outer[0].points[-1][1] < inner[0].points[0][1]


def test_the_rings_are_named_in_order_and_show_no_sum() -> None:
    primitives = layout_chart(replace(RINGS, format=Format(language="de")), *SIZE)
    assert [text.text for text in _texts(primitives, "category")] == ["Von innen: 2024, 2025"]
    assert _texts(primitives, "total") == []
    one = state_from_table("pie", "stacked", [[None, "2024"], ["A", 1], ["B", 2]])
    (name,) = _texts(layout_chart(replace(one, concentric=True), *SIZE), "category")
    assert name.text == "2024"


def test_a_share_that_does_not_fit_into_its_ring_is_hidden_not_dropped() -> None:
    state = state_from_table("pie", "stacked", [[None, "X"], ["Big", 98], ["Small", 2]])
    big, small = _texts(layout_chart(replace(state, concentric=True), *SIZE), "value")
    assert (big.shown, small.shown) == ("98%", "")
    assert small.text == "2%"


def test_a_broken_out_segment_moves_along_its_own_direction_with_its_label() -> None:
    data = parse(PIE)
    plain = layout_pie(data, False, *SIZE)
    moved = layout_pie(data, False, *SIZE, exploded=(1,))
    centre, away = _polygons(moved)[0].points[0], _polygons(moved)[1].points[0]
    first, last = _polygons(moved)[1].points[1], _polygons(moved)[1].points[-1]
    radius = math.dist(away, first)
    assert math.dist(centre, away) == pytest.approx(BREAK_OUT * radius)
    assert math.dist(centre, first) == pytest.approx(math.dist(centre, last))
    assert radius < math.dist(_polygons(plain)[0].points[0], _polygons(plain)[0].points[1])
    label = next(t for t in _texts(moved, "value") if t.fill == 1)
    x, y = label.x + label.width / 2, label.y + label.height / 2
    assert pie_at(data, False, *SIZE, x, y, exploded=(1,)) == (0, 1)


def test_rings_ignore_broken_out_segments_and_so_does_a_missing_series() -> None:
    assert layout_chart(replace(RINGS, exploded=(0,)), *SIZE) == layout_chart(RINGS, *SIZE)
    assert layout_chart(replace(PIE, exploded=(9,)), *SIZE) == layout_chart(PIE, *SIZE)


@pytest.mark.parametrize(
    "state",
    [
        replace(PIE, doughnut=True),
        replace(PIE, gauge=True),
        replace(PIE, gauge=True, sort="descending", exploded=(0, 2)),
        replace(PIE, doughnut=True, exploded=(1,)),
        RINGS,
        replace(RINGS, format=Format(series_names="legend", legend="left")),
    ],
)
def test_a_click_into_a_segment_finds_it(state: ChartState) -> None:
    polygons = _polygons(layout_chart(state, *SIZE))
    assert len(polygons) == 6
    for polygon in polygons:
        assert target_at(state, *SIZE, *_middle(polygon)) == (polygon.category, polygon.series)
    assert target_at(state, *SIZE, 0, 0) is None
    assert target_at(state, 500, 500, 100, 100) is None  # too small to be drawn


@pytest.mark.parametrize("legend", ["left", "top"])
def test_names_and_arrows_stay_with_their_pies_beside_a_legend(legend: str) -> None:
    fmt = Format(series_names="legend", legend=legend)  # pyright: ignore[reportArgumentType]
    arrow = Annotation("difference", 0, 1)
    primitives = layout_chart(replace(PIE, format=fmt, annotations=(arrow,)), *SIZE)
    centres = sorted({p.points[0][0] for p in _polygons(primitives)})
    names = [t.x + t.width / 2 for t in _texts(primitives, "category")]
    assert names == pytest.approx(centres)


ARROWS = (Annotation("difference", 0, 1, series=0), Annotation("difference", 0, 1, style="level"))


@pytest.mark.parametrize(
    "state",
    [
        replace(PIE, gauge=True, annotations=ARROWS),
        replace(RINGS, annotations=ARROWS),
        replace(PIE, exploded=(0,), annotations=ARROWS),
    ],
)
def test_variants_keep_their_structure_and_stay_in_the_box(state: ChartState) -> None:
    def shape(width: float, height: float) -> list[tuple[str, int]]:
        found = layout_chart(state, width, height)
        for p in found:
            x, y, w, h = bounds(p)
            assert min(x, y) >= -1, p
            assert x + w <= width + 1, p
            assert y + h <= height + 1, p
        return [(type(p).__name__, len(getattr(p, "points", ()))) for p in found]

    assert shape(12000, 8000) == shape(30000, 10000) == shape(14000, 20000)


def test_too_many_rings_are_refused() -> None:
    table = [[None, *(str(i) for i in range(20))], ["A", *([1] * 20)]]
    state = replace(state_from_table("pie", "stacked", table), concentric=True)
    with pytest.raises(ValueError, match="too small"):
        layout_chart(state, 6000, 6000)


def test_the_variants_exclude_each_other() -> None:
    state = options.changed(PIE, "gauge=true")
    assert state.gauge
    state = options.changed(state, "concentric=true")
    assert (state.doughnut, state.gauge, state.concentric) == (False, False, True)
    assert options.changed(state, "doughnut=false") == PIE
    with pytest.raises(ValueError, match="either"):
        replace(PIE, doughnut=True, gauge=True)
    with pytest.raises(ValueError, match="only a pie"):
        ChartState("column", "stacked", (), (), gauge=True)
    with pytest.raises(ValueError, match="no gauge option"):
        options.changed(ChartState("column", "stacked", (), ()), "gauge=true")


def test_segments_are_broken_out_and_put_back_per_series() -> None:
    state = options.changed(options.changed(PIE, "explode=2&on=true"), "explode=0&on=true")
    assert state.exploded == (0, 2)
    assert options.changed(state, "explode=2&on=false").exploded == (0,)
    for query in ("explode=3&on=true", "explode=x&on=true", "explode=0&on=maybe"):
        with pytest.raises(ValueError, match=r"series|on must"):
            options.changed(PIE, query)
    with pytest.raises(ValueError, match="no segments"):
        options.changed(RINGS, "explode=0&on=true")
    for wrong in ((1, 1), (-1,)):
        with pytest.raises(ValueError, match="unique"):
            replace(PIE, exploded=wrong)


def test_menu_and_sidebar_offer_the_variants_and_the_switch() -> None:
    state = replace(PIE, gauge=True, exploded=(1,))
    menu = {item.title: item for item in chart_menu(state, "en").children}
    assert "Gauge" not in menu  # the current one
    assert menu["Concentric rings"].command.endswith("ChangeChart?concentric=true")
    entries = menu["Break out segment"].children
    assert [e.title for e in entries] == ["Product A", "\u2713 Product B", "Product C"]
    assert entries[1].command.endswith("explode=1&on=false")
    assert "Break out segment" not in {i.title for i in chart_menu(RINGS, "en").children}

    shown = panel.content(state, True, "en", panel.Context(series=1))
    variant, toggle = shown.find("variant"), shown.find("explode")
    assert isinstance(variant, panel.Choice)
    assert variant.current == 2
    assert isinstance(toggle, panel.Toggle)
    assert toggle.on
    assert toggle.enabled
    toggle = panel.content(RINGS, True, "en").find("explode")
    assert isinstance(toggle, panel.Toggle)
    assert not toggle.enabled


def test_names_and_hint_of_the_variants() -> None:
    assert alttext.title(GAUGE) == "Gauge chart"
    assert alttext.title(RINGS) == "Concentric doughnut chart"
    assert guide(GAUGE).hint == "guide_gauge"


def test_variants_are_stored_and_older_charts_have_none() -> None:
    state = replace(PIE, gauge=True, exploded=(0, 2))
    assert from_json(to_json(state)) == state
    raw = json.loads(to_json(PIE))
    for key in ("gauge", "concentric", "exploded"):
        del raw[key]
    raw["v"] = 23
    assert from_json(json.dumps(raw)) == PIE


def test_a_deck_specification_carries_the_variants() -> None:
    state = replace(PIE, gauge=True, exploded=(1,))
    entry = deck_export.state_to_entry("share", state)
    built = deck.chart_spec(entry).state
    assert (built.gauge, built.exploded) == (True, (1,))
    ring = deck.chart_state({"template": "T", "concentric": True}, loader=lambda _: state)
    assert (ring.gauge, ring.concentric) == (False, True)


def test_an_exported_pareto_chart_can_be_built_again() -> None:
    table = [[None, "A", "B"], ["Defects", 5, 3]]
    state = replace(state_from_table("column", "clustered", table), pareto=True)
    assert deck.chart_spec(deck_export.state_to_entry("p", state)).state.pareto
