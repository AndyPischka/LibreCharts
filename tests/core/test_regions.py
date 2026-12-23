"""Coloured regions of a scatter chart (M35, ADR 0049)."""

import json
import math
from dataclasses import replace

import pytest

from librecharts.core import alttext, deck, deck_export, hit, panel, parts, regions, style
from librecharts.core.datasheet import sample_scatter_state
from librecharts.core.layout.chart import layout_chart
from librecharts.core.layout.scatter import scatter_axes
from librecharts.core.menu import chart_menu
from librecharts.core.model import (
    Annotation,
    ChartState,
    Focus,
    Format,
    LabelKey,
    LabelOffset,
    Region,
    Trend,
)
from librecharts.core.picking import target_at
from librecharts.core.primitives import Line, Marker, Part, Rect, Text
from librecharts.core.scatter import parse_scatter
from librecharts.core.state_io import from_json, to_json

SCATTER = sample_scatter_state()  # x from 12 to 40 on an axis from 10 to 40, y from 18 to 55
SIZE = (16000, 9000)


def _add(state: ChartState, query: str) -> ChartState:
    return regions.changed(state, query, "AddRegion")


def _rects(state: ChartState) -> list[Rect]:
    return [p for p in layout_chart(state, *SIZE) if isinstance(p, Rect) and p.tint]


def _plot(state: ChartState) -> tuple[float, float, float, float]:
    """Left, top, right and bottom of the plot: the two axis lines."""
    lines = [p for p in layout_chart(state, *SIZE) if isinstance(p, Line) and p.role == "axis"]
    vertical, horizontal = lines[:2]
    return vertical.x1, vertical.y1, horizontal.x2, horizontal.y1


def test_an_open_region_fills_the_plot_behind_everything() -> None:
    state = _add(replace(SCATTER, format=Format(gridlines=True)), "color=3")
    (rect,) = _rects(state)
    left, top, right, bottom = _plot(state)
    assert (rect.x, rect.y) == pytest.approx((left, top))
    assert (rect.x + rect.width, rect.y + rect.height) == pytest.approx((right, bottom))
    assert rect.series == 3
    kinds = [type(p) for p in layout_chart(state, *SIZE)]
    assert kinds.index(Line) > layout_chart(state, *SIZE).index(rect)
    assert kinds.index(Marker) > layout_chart(state, *SIZE).index(rect)


def test_a_region_is_placed_by_its_values_and_cut_off_at_the_axes() -> None:
    state = _add(SCATTER, "x1=25&x2=999&y1=-5&y2=40")
    (rect,) = _rects(state)
    left, top, right, bottom = _plot(state)
    x_axis, y_axis = scatter_axes(parse_scatter(state), state.format)
    share = (25 - x_axis.minimum) / (x_axis.maximum - x_axis.minimum)
    assert rect.x == pytest.approx(left + share * (right - left))
    assert rect.x + rect.width == pytest.approx(right)
    assert rect.y == pytest.approx(bottom - y_axis.fraction(40) * (bottom - top))
    assert rect.y + rect.height == pytest.approx(bottom)


def test_regions_change_neither_the_axes_nor_anything_else() -> None:
    state = _add(SCATTER, "x1=-100&x2=900&y1=-100&y2=900")
    drawn = [p for p in layout_chart(state, *SIZE) if not (isinstance(p, Rect) and p.tint)]
    assert tuple(drawn) == layout_chart(SCATTER, *SIZE)
    outside = _add(SCATTER, "x1=500&x2=600")
    assert layout_chart(outside, *SIZE) == layout_chart(SCATTER, *SIZE)


def test_the_text_sits_in_the_corner_and_both_open_the_dialog() -> None:
    state = _add(_add(SCATTER, "x1=500"), "x1=20&text=Target")  # the first one is not drawn
    (rect,) = _rects(state)
    primitives = layout_chart(state, *SIZE)
    label = next(p for p in primitives if isinstance(p, Text) and p.text == "Target")
    assert (label.y, label.align) == (rect.y, "left")
    assert rect.part == label.part == Part("region", 1)
    found = hit.at(primitives, rect.x + 900, rect.y + rect.height - 900, 50, 12)
    assert found is not None
    assert parts.command_for(state, primitives[found]) == "EditRegion?index=1"
    marker = next(p for p in primitives if isinstance(p, Marker) and p.x > rect.x)
    found = hit.at(primitives, marker.x, marker.y, 50, 12)
    assert found is not None
    assert parts.command_for(state, primitives[found]) == "EditData"


def test_a_region_is_never_muted_and_gives_a_label_no_colour() -> None:
    state = replace(_add(SCATTER, "color=1"), focus=Focus(series=(0,)))
    assert not _rects(state)[0].muted
    moved = replace(state, labels=(LabelOffset(LabelKey("value", 0), 3000, 1500),))
    label = next(p for p in layout_chart(moved, *SIZE) if isinstance(p, Text) and p.key)
    assert label.fill is None


def test_text_is_readable_on_every_tint() -> None:
    for scheme in style.BUILT_INS:
        for entry in range(len(scheme.palette)):
            tint = scheme.tint(entry)
            light, dark = sorted((style.luminance(tint), style.luminance(scheme.text)))[::-1]
            assert (light + 0.05) / (dark + 0.05) >= 4.5


def test_a_grid_covers_its_area_with_equal_cells() -> None:
    state = _add(SCATTER, "columns=3&rows=2&color=1&x1=10")
    assert [(r.x1, r.x2, r.y1, r.y2, r.color) for r in state.regions] == [
        (10, 20, None, 35, 1),
        (20, 30, None, 35, 2),
        (30, None, None, 35, 3),
        (10, 20, 35, None, 2),
        (20, 30, 35, None, 3),
        (30, None, 35, None, 4),
    ]
    assert len({round(rect.width) for rect in _rects(state)}) == 1
    assert len({round(rect.height) for rect in _rects(state)}) == 1


def test_a_grid_on_a_logarithmic_axis_has_cells_that_look_equal() -> None:
    log = replace(SCATTER, format=Format(axis_scale="log"))
    heights = [rect.height for rect in _rects(_add(log, "rows=2"))]
    assert heights[0] == pytest.approx(heights[1], rel=0.01)


def test_the_logarithmic_y_axis_of_a_scatter_chart() -> None:
    log = replace(SCATTER, format=Format(axis_scale="log"))
    points = parse_scatter(log).points
    markers = [p for p in layout_chart(log, *SIZE) if isinstance(p, Marker)]
    low, high = markers[4], markers[3]  # y = 18 and 55
    middle = markers[1]  # y = 42
    share = (low.y - middle.y) / (low.y - high.y)
    assert share == pytest.approx(math.log(42 / 18) / math.log(55 / 18))
    assert target_at(log, *SIZE, middle.x, middle.y) == (1, None)
    assert points[1].y == 42
    falling = replace(log, trends=(Trend(0, forecast=0), Trend(1, forecast=0)))
    assert layout_chart(falling, *SIZE)
    negative = replace(
        log, values=(*log.values[:1], (None, 12.0, -1.0, None, None), *log.values[2:])
    )
    with pytest.raises(ValueError, match="positive"):
        layout_chart(negative, *SIZE)


@pytest.mark.parametrize(
    "state",
    [
        replace(SCATTER, format=Format(axis_min=0.0, axis_max=200.0)),
        replace(SCATTER, trends=(Trend(0, forecast=30),)),
        replace(SCATTER, annotations=(Annotation("value_line", 0, 0, value=0.0),)),
    ],
)
def test_points_are_picked_where_they_are_drawn(state: ChartState) -> None:
    markers = [p for p in layout_chart(state, *SIZE) if isinstance(p, Marker)]
    assert [target_at(state, *SIZE, m.x, m.y) for m in markers] == [(i, None) for i in range(8)]


def test_a_region_is_changed_and_removed_by_its_index() -> None:
    state = _add(_add(SCATTER, "x1=1,5&text=A"), "text=B")
    assert state.regions[0] == Region(x1=1.5, text="A")
    state = regions.changed(state, "index=0&x1=&x2=20&color=2", "EditRegion")
    assert state.regions == (Region(x2=20, color=2, text="A"), Region(text="B"))
    assert regions.changed(state, "index=0", "RemoveRegion").regions == (Region(text="B"),)
    assert regions.changed(state, "", "RemoveRegions").regions == ()


@pytest.mark.parametrize(
    ("query", "command", "key"),
    [
        ("x1=5&x2=5", "AddRegion", "region_order"),
        ("y1=5&y2=1", "AddRegion", "region_order"),
        ("x1=a", "AddRegion", "region_not_a_number"),
        ("x1=inf", "AddRegion", "region_not_a_number"),
        ("color=-1", "AddRegion", "region_invalid"),
        (f"text={'x' * 81}", "AddRegion", "region_invalid"),
        ("columns=11", "AddRegion", "region_grid_size"),
        ("rows=0", "AddRegion", "region_grid_size"),
        ("rows=%C2%B2", "AddRegion", "region_grid_size"),
        ("x1=500&columns=2", "AddRegion", "region_order"),
        ("index=0", "EditRegion", "region_missing"),
        ("", "RemoveRegion", "region_missing"),
    ],
)
def test_wrong_arguments_say_what_is_wrong(query: str, command: str, key: str) -> None:
    with pytest.raises(regions.RegionError) as caught:
        regions.changed(SCATTER, query, command)
    assert caught.value.key == key


def test_other_limits() -> None:
    full = _add(SCATTER, "columns=10&rows=10")
    with pytest.raises(regions.RegionError, match="too_many"):
        _add(full, "")
    with pytest.raises(ValueError, match="at most 100"):
        replace(full, regions=(*full.regions, Region()))
    with pytest.raises(regions.RegionError, match="no_points"):
        _add(replace(SCATTER, cells=(), values=()), "columns=2")
    with pytest.raises(regions.RegionError, match="unsupported"):
        _add(ChartState("pie", "stacked", (), ()), "")
    with pytest.raises(ValueError, match="only a scatter"):
        ChartState("pie", "stacked", (), (), regions=(Region(),))
    with pytest.raises(ValueError, match="unknown region command"):
        regions.changed(full, "index=0", "MoveRegion")


def test_edges_are_shown_exactly_and_read_back() -> None:
    assert regions.edge_text(None, ",") == ""
    assert regions.edge_text(1234567.125, ",") == "1234567,125"
    assert _add(SCATTER, "x1=1234567,125").regions[0].x1 == 1234567.125


def test_menu_and_sidebar_list_the_regions() -> None:
    state = _add(_add(SCATTER, "text=Target"), "")
    menu = {item.title: item for item in chart_menu(state, "en").children}["Regions"]
    assert [item.title for item in menu.children] == [
        "Add region...",
        "Target",
        "Region 2",
        "Remove all regions",
    ]
    assert menu.children[2].children[0].command.endswith("EditRegion?index=1")
    shown = panel.content(state, True, "en").section("regions")
    assert shown is not None
    assert [c.key for c in shown.controls if isinstance(c, panel.Entry)] == ["region:0", "region:1"]
    many = panel.content(_add(SCATTER, "columns=10&rows=10"), True, "en").section("regions")
    assert many is not None
    assert len(many.controls) == regions.LISTED + 2
    pie = panel.content(ChartState("pie", "stacked", (), ()), True, "en")
    assert pie.section("regions") is None


def test_the_alternative_text_names_regions_with_a_text() -> None:
    state = _add(_add(SCATTER, "x1=20&y2=30&text=Target"), "color=2")
    content = alttext.description(state)
    assert 'Region "Target": x from 20 to 40, y from 10 to 30.' in content
    assert content.count("Region") == 1


def test_regions_are_stored_and_older_charts_have_none() -> None:
    state = _add(SCATTER, "x1=20&color=2&text=Target")
    assert from_json(to_json(state)) == state
    raw = json.loads(to_json(SCATTER))
    del raw["regions"]
    raw["v"] = 24
    # a scatter chart of that time drew the legend of its groups without being asked to
    legend = replace(SCATTER.format, series_names="legend")
    assert from_json(json.dumps(raw)) == replace(SCATTER, format=legend)


def test_a_deck_specification_carries_the_regions() -> None:
    state = _add(_add(SCATTER, "x1=20&color=2&text=Target"), "")
    entry = deck_export.state_to_entry("risk", state)
    assert entry["regions"] == [{"x1": 20.0, "color": 2, "text": "Target"}, {"color": 0}]
    assert deck.chart_spec(entry).state.regions == state.regions


@pytest.mark.parametrize(
    "found",
    [3, {"x1": "a"}, {"color": 1.5}, {"color": True}, {"text": 1}, {"x1": 2, "x2": 1}, {"z": 1}],
)
def test_a_deck_specification_with_a_wrong_region_is_refused(found: object) -> None:
    entry = {**deck_export.state_to_entry("risk", SCATTER), "regions": [found]}
    with pytest.raises(deck.DeckError) as caught:
        deck.chart_spec(entry)
    assert caught.value.key in ("deck_bad_region", "deck_unknown_key")
