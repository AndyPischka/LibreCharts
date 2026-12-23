"""The one legend of every chart kind: entries, room, look and switching (ADR 0053)."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from librecharts.core import format as formats
from librecharts.core import panel, picking, samescale
from librecharts.core.datasheet import SAMPLES, VARIANT_SAMPLES, state_from_table
from librecharts.core.layout import legend
from librecharts.core.layout.chart import layout_chart
from librecharts.core.model import ChartState, Format
from librecharts.core.primitives import BACKGROUND, INK, Line, Primitive, Rect, Text, bounds
from librecharts.core.state_io import from_json, to_json

WIDTH, HEIGHT = 16000.0, 9000.0
TABLE = [["", "2024", "2025"], ["North", 10, 12], ["South", 20, 25], ["West", 5, 9]]


def _column(**fmt: object) -> ChartState:
    state = state_from_table("column", "stacked", TABLE)
    return replace(state, format=Format(series_names="legend", **fmt))  # pyright: ignore


def _legend(state: ChartState) -> list[Primitive]:
    """What the legend adds to the chart: the primitives at the end of the layout."""
    plot = legend.box(state, WIDTH, HEIGHT)
    primitives = layout_chart(state, WIDTH, HEIGHT)
    drawn = legend.draw(state, WIDTH, HEIGHT, primitives)
    assert plot.width <= WIDTH
    assert plot.height <= HEIGHT
    return list(primitives[len(primitives) - len(drawn) :])


def _names(state: ChartState) -> list[str]:
    return [p.text for p in _legend(state) if isinstance(p, Text) and p.role == "series"]


def _symbols(state: ChartState) -> list[Rect]:
    return [p for p in _legend(state) if isinstance(p, Rect) and p.series != BACKGROUND]


def _inside_chart(primitives: list[Primitive] | tuple[Primitive, ...]) -> bool:
    for p in primitives:
        x, y, width, height = bounds(p)
        if x < -0.01 or y < -0.01 or x + width > WIDTH + 0.01 or y + height > HEIGHT + 0.01:
            return False
    return True


@pytest.mark.parametrize("position", ["top", "right", "bottom", "left"])
def test_a_legend_beside_the_plot_takes_its_room(position: str) -> None:
    state = _column(legend=position)
    plot = legend.box(state, WIDTH, HEIGHT)
    for p in _legend(state):
        x, y, width, height = bounds(p)
        apart = {
            "top": y + height <= plot.y + 0.01,
            "bottom": y >= plot.y + plot.height - 0.01,
            "left": x + width <= plot.x + 0.01,
            "right": x >= plot.x + plot.width - 0.01,
        }
        assert apart[position]
    assert _names(state) == ["North", "South", "West"]
    assert _inside_chart(layout_chart(state, WIDTH, HEIGHT))


@pytest.mark.parametrize(
    "position", ["inside_top_left", "inside_top_right", "inside_bottom_left", "inside_bottom_right"]
)
def test_a_legend_in_a_corner_lies_over_the_plot_on_a_background(position: str) -> None:
    state = _column(legend=position)
    assert legend.box(state, WIDTH, HEIGHT) == legend.Box(0.0, 0.0, WIDTH, HEIGHT)
    background = _legend(state)[0]
    assert isinstance(background, Rect)
    assert background.series == BACKGROUND
    assert (background.x < WIDTH / 2) == position.endswith("left")
    assert (background.y < HEIGHT / 2) == ("_top_" in position)
    assert _inside_chart(layout_chart(state, WIDTH, HEIGHT))


def test_a_column_beside_the_plot_fits_the_longest_name() -> None:
    short = legend.box(_column(legend="right"), WIDTH, HEIGHT)
    table = [TABLE[0], ["A very long series name indeed", 1, 2], *TABLE[2:]]
    long = replace(
        state_from_table("column", "stacked", table), format=_column(legend="right").format
    )
    assert legend.box(long, WIDTH, HEIGHT).width < short.width


def test_entries_wrap_into_rows_when_the_chart_is_narrow() -> None:
    state = _column()
    wide = {
        p.y
        for p in layout_chart(state, WIDTH, HEIGHT)
        if isinstance(p, Text) and p.role == "series"
    }
    narrow = {
        p.y for p in layout_chart(state, 4000, HEIGHT) if isinstance(p, Text) and p.role == "series"
    }
    assert len(wide) == 1
    assert len(narrow) > 1
    assert legend.box(state, 4000, HEIGHT).height < legend.box(state, WIDTH, HEIGHT).height


@pytest.mark.parametrize("position", ["top", "right"])
def test_the_legend_can_be_aligned(position: str) -> None:
    axis = 0 if position == "top" else 1
    starts = [
        min(bounds(p)[axis] for p in _symbols(_column(legend=position, legend_align=align)))
        for align in ("start", "center", "end")
    ]
    assert starts[0] < starts[1] < starts[2]


def test_symbol_order_frame_and_title() -> None:
    squares = _symbols(_column())
    assert all(s.width == s.height == legend.SWATCH and not s.round for s in squares)
    assert all(s.round for s in _symbols(_column(legend_symbol="circle")))
    lines = _symbols(_column(legend_symbol="line"))
    assert all(s.width > s.height for s in lines)
    assert [s.series for s in _symbols(_column(legend_reverse=True))] == [2, 1, 0]
    assert _names(_column(legend_reverse=True)) == ["West", "South", "North"]
    framed = _legend(_column(legend_frame=True))
    assert len([p for p in framed if isinstance(p, Line)]) == 4
    title = next(p for p in _legend(_column(legend_title="Regions")) if isinstance(p, Text))
    assert (title.text, title.role) == ("Regions", "heading")
    assert title.part is not None
    assert title.part.kind == "legend"


KINDS = {
    "waterfall": ["Increase", "Decrease", "Total"],
    "scatter": ["Group 1", "Group 2"],
    "dumbbell": ["2024", "2025"],
    "bullet": ["Actual", "Target"],
    "matrix": ["A", "B"],
    "gantt": ["Concept", "Implementation"],
    "butterfly": ["Men", "Women"],
    "sankey": ["Coal", "Electricity", "Industry", "Households", "Losses"],
}


@pytest.mark.parametrize("kind", sorted(KINDS))
def test_every_kind_with_colours_that_mean_something_has_a_legend(kind: str) -> None:
    state = SAMPLES[kind]()  # pyright: ignore[reportArgumentType]
    state = replace(state, format=formats.settled(state, state.format, "show_legend=true"))
    assert _names(state) == KINDS[kind]
    assert _inside_chart(layout_chart(state, WIDTH, HEIGHT))


def test_pareto_and_candlestick_have_a_legend() -> None:
    pareto = replace(
        state_from_table("column", "stacked", [["", "a", "b"], ["Faults", 3, 1]]), pareto=True
    )
    pareto = replace(pareto, format=Format(series_names="legend"))
    assert _names(pareto) == ["Faults", "Cumulative share"]
    columns, line = _symbols(pareto)
    assert line.width > line.height
    assert columns.width == columns.height
    candles = VARIANT_SAMPLES["candlestick"]()
    candles = replace(candles, format=Format(series_names="legend"))
    assert _names(candles) == ["Rising", "Falling"]


def test_the_target_of_a_bullet_chart_is_a_line_in_the_line_colour() -> None:
    state = SAMPLES["bullet"]()
    state = replace(state, format=Format(series_names="legend"))
    assert [s.series for s in _symbols(state)] == [0, INK]


@pytest.mark.parametrize("kind", ["funnel", "boxplot", "table"])
def test_a_kind_without_meaningful_colours_has_no_legend(kind: str) -> None:
    state = SAMPLES[kind]()  # pyright: ignore[reportArgumentType]
    assert legend.entries(state) == ()
    assert not formats.supports(state, "legend")
    with pytest.raises(ValueError, match="no show_legend option"):
        formats.settled(state, state.format, "show_legend=true")
    assert panel.content(state, True, "en").section("legend") is None


def test_a_waterfall_lists_only_what_it_draws() -> None:
    state = state_from_table("waterfall", "stacked", [["", "a", "b"], ["Value", 10, 5]])
    assert [e.name for e in legend.entries(state)] == ["Increase"]


@pytest.mark.parametrize(
    ("kind", "grouping", "off"),
    [
        ("column", "stacked", "labels"),
        ("column", "clustered", "none"),
        ("line", "stacked", "labels"),
    ],
)
def test_hiding_the_legend_brings_back_what_a_new_chart_shows(
    kind: str, grouping: str, off: str
) -> None:
    state = state_from_table(kind, grouping, TABLE)  # pyright: ignore[reportArgumentType]
    fmt = formats.settled(state, state.format, "show_legend=true")
    assert fmt.series_names == "legend"
    assert formats.settled(state, fmt, "show_legend=false").series_names == off


@pytest.mark.parametrize(
    "query",
    [
        "legend=inside_top_right",
        "legend_align=center",
        "legend_symbol=circle",
        "legend_reverse=true",
        "legend_frame=true",
        "legend_title=Regions",
    ],
)
def test_every_option_is_changed_and_stored(query: str) -> None:
    state = _column()
    changed = replace(state, format=formats.settled(state, state.format, query))
    assert changed.format != state.format
    assert from_json(to_json(changed)) == changed


def test_the_title_can_be_cleared_and_bad_values_are_refused() -> None:
    state = _column(legend_title="Regions")
    assert formats.settled(state, state.format, "legend_title=").legend_title == ""
    for query in ("legend=middle", "legend_align=left", "legend_symbol=star", "show_legend=1"):
        with pytest.raises(ValueError, match="must be"):
            formats.settled(state, state.format, query)
    with pytest.raises(ValueError, match="80"):
        formats.settled(state, state.format, f"legend_title={'x' * 81}")


def test_an_older_scatter_chart_keeps_the_legend_of_its_groups() -> None:
    state = SAMPLES["scatter"]()
    raw = json.loads(to_json(state))
    raw["v"] = 28
    for name in ("legend_align", "legend_symbol", "legend_reverse", "legend_frame", "legend_title"):
        del raw["format"][name]
    assert from_json(json.dumps(raw)).format.series_names == "legend"


def test_the_sidebar_offers_the_look_while_the_legend_is_shown() -> None:
    off = panel.content(state_from_table("column", "stacked", TABLE), True, "en")
    section = off.section("legend")
    assert section is not None
    assert [c.key for c in section.controls] == ["show_legend", "series_names"]
    on = panel.content(_column(), True, "en").section("legend")
    assert on is not None
    assert [c.key for c in on.controls] == [
        "show_legend",
        "series_names",
        "legend",
        "legend_align",
        "legend_symbol",
        "legend_reverse",
        "legend_frame",
        "org.librecharts:LegendTitle",
    ]
    corner = panel.content(_column(legend="inside_top_left"), True, "en").find("legend_align")
    assert isinstance(corner, panel.Choice)
    assert not corner.enabled


def test_clicks_and_same_scale_use_the_plot_beside_the_legend() -> None:
    state = _column(legend="left")
    bars = [
        p for p in layout_chart(state, WIDTH, HEIGHT) if isinstance(p, Rect) and p.category == 1
    ]
    bar = bars[0]
    target = picking.target_at(state, WIDTH, HEIGHT, bar.x + bar.width / 2, bar.y + bar.height / 2)
    assert target == (1, None)  # a stacked column is picked as a whole
    below = samescale.natural_length_per_unit(_column(legend="top"), WIDTH, HEIGHT)
    beside = samescale.natural_length_per_unit(_column(legend="right"), WIDTH, HEIGHT)
    assert below is not None
    assert beside is not None
    assert beside > below  # a column beside the plot leaves it its height
