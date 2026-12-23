"""Double-click on chart elements (M39): part tags, the hit test and the command for a click."""

from __future__ import annotations

from dataclasses import replace

import pytest

from librecharts.core import format as formats
from librecharts.core import hit, labels, parts
from librecharts.core.annotations import SUPPORTED
from librecharts.core.datasheet import SAMPLES
from librecharts.core.layout.chart import layout_chart
from librecharts.core.model import Annotation, ChartKind, ChartState, Note, Trend
from librecharts.core.primitives import (
    Line,
    Marker,
    Part,
    Polygon,
    Polyline,
    Primitive,
    Rect,
    Text,
    bounds,
)

WIDTH, HEIGHT = 16000.0, 9000.0
FONT = 12.0


def _layout(state: ChartState) -> tuple[Primitive, ...]:
    return layout_chart(state, WIDTH, HEIGHT)


def _parts(primitives: tuple[Primitive, ...]) -> set[Part]:
    tagged = (Rect, Line, Text, Polyline, Polygon)
    return {p.part for p in primitives if isinstance(p, tagged) and p.part}


def _commands(state: ChartState) -> set[str]:
    return {parts.command_for(state, p) for p in _layout(state)}


VALUE_LINES = [(k, False) for k, v in SUPPORTED.items() if "value_line" in v]


@pytest.mark.parametrize(("kind", "horizontal"), sorted([*VALUE_LINES, ("waterfall", True)]))
def test_every_value_line_names_its_index(kind: ChartKind, horizontal: bool) -> None:
    # A date line of a Gantt chart takes its date from the data.
    value = None if kind == "gantt" else 1.0
    line = Annotation("value_line", 0, 0, value=value)
    # Two equal lines are still told apart.
    state = replace(SAMPLES[kind](), annotations=(line, replace(line)), horizontal=horizontal)

    found = _parts(_layout(state))

    assert {Part("value_line", 0), Part("value_line", 1)} <= found


@pytest.mark.parametrize("kind", sorted(k for k, v in SUPPORTED.items() if "axis_break" in v))
def test_axis_break_marks_can_be_reached(kind: ChartKind) -> None:
    state = SAMPLES[kind]()
    state = replace(
        state,
        format=replace(state.format, axis=True),
        annotations=(Annotation("axis_break", 0, 0, lower=1.0, upper=2.0),),
    )

    assert "EditAxisBreak" in _commands(state)


@pytest.mark.parametrize("kind", ["column", "bar"])
def test_group_brackets_keep_their_stored_index_under_sorting(kind: ChartKind) -> None:
    state = SAMPLES[kind]()
    annotations = (
        Annotation("category_gap", 0, 1),  # not drawn once sorting separates its categories
        Annotation("group_bracket", 0, 1, text="G"),
        Annotation("value_line", 0, 0, value=10.0),
    )
    state = replace(state, sort="descending", annotations=annotations)

    found = _parts(_layout(state))

    assert {p for p in found if p.kind != "source"} == {
        Part("group_bracket", 1),
        Part("value_line", 2),
    }


@pytest.mark.parametrize("kind", ["column", "line", "scatter"])
def test_trendlines_name_their_series(kind: ChartKind) -> None:
    state = SAMPLES[kind]()
    if kind == "column":
        state = replace(state, grouping="clustered")
    state = replace(state, trends=(Trend(1, forecast=1 if kind != "column" else 0),))

    assert "EditTrendline?series=1" in _commands(state)


@pytest.mark.parametrize("kind", sorted(SAMPLES))
def test_source_and_notes_can_be_reached(kind: ChartKind) -> None:
    state = replace(
        SAMPLES[kind](), source="Survey", notes=(Note("one", 0.1, 0.1), Note("two", 0.5, 0.5))
    )

    assert {"SetSource", "EditNote?index=0", "EditNote?index=1"} <= _commands(state)


@pytest.mark.parametrize("kind", sorted(SAMPLES))
def test_the_centre_of_every_free_text_finds_it(kind: ChartKind) -> None:
    primitives = _layout(replace(SAMPLES[kind](), source="Survey"))

    for index, p in enumerate(primitives):
        if not isinstance(p, Text) or not p.shown:
            continue
        left, top, width, height = hit.text_box(p, FONT)
        found = hit.at(primitives, left + width / 2, top + height / 2, 100.0, FONT)
        assert found == index, p.text


@pytest.mark.parametrize("kind", sorted(SAMPLES))
def test_axes_open_the_axis_dialog_where_there_is_one(kind: ChartKind) -> None:
    state = SAMPLES[kind]()
    state = replace(state, format=replace(state.format, axis=True))

    has_axis_part = any(
        isinstance(p, (Line, Text)) and p.role == "axis" and p.part is None for p in _layout(state)
    )

    assert ("Axes" in _commands(state)) == (has_axis_part and formats.supports(state, "axis_min"))


def test_a_value_inside_its_column_opens_the_data_sheet() -> None:
    state = SAMPLES["column"]()
    primitives = _layout(state)
    inside = next(p for p in primitives if isinstance(p, Text) and p.role == "value")
    total = next(p for p in primitives if isinstance(p, Text) and p.role == "total")

    assert inside.fill is not None
    assert parts.command_for(state, inside) == "EditData"
    assert total.key is not None
    assert parts.command_for(state, total) == f"EditLabel?role=total&category={total.key.category}"


def test_a_value_outside_a_shape_opens_its_label_dialog() -> None:
    state = SAMPLES["line"]()
    label = next(p for p in _layout(state) if isinstance(p, Text) and p.role == "value")
    assert label.key is not None

    assert parts.command_for(state, label) == (
        f"EditLabel?role=value&category={label.key.category}&series={label.key.series}"
    )


def test_bars_names_and_nothing_open_the_data_sheet() -> None:
    state = SAMPLES["column"]()
    primitives = _layout(state)
    bar = next(p for p in primitives if isinstance(p, Rect))
    category = next(p for p in primitives if isinstance(p, Text) and p.role == "category")

    assert parts.command_for(state, bar) == "EditData"
    assert parts.command_for(state, category) == "EditData"
    assert parts.command_for(state, None) == "EditData"


def test_commands_of_the_parts() -> None:
    state = SAMPLES["column"]()
    expected = {
        "value_line": "EditValueLine?index=3",
        "group_bracket": "EditBracketText?index=3",
        "trend": "EditTrendline?series=3",
        "note": "EditNote?index=3",
        "source": "SetSource",
        "axis_break": "EditAxisBreak",
    }
    for kind, command in expected.items():
        line = Line(0, 0, 1, 0, "annotation", part=Part(kind, 3))  # pyright: ignore[reportArgumentType]
        assert parts.command_for(state, line) == command


def test_a_tagged_polygon_is_hit_and_opens_its_part_command() -> None:
    """ADR 0052: ribbons are polygons with a part; a click on one must reach its command."""
    state = SAMPLES["column"]()
    ribbon = Polygon(
        ((0, 0), (1000, 0), (1000, 500), (0, 500)), 0, transparency=45, part=Part("note", 3)
    )
    primitives: tuple[Primitive, ...] = (ribbon,)

    found = hit.at(primitives, 500, 250, 0, FONT)

    assert found == 0
    assert parts.command_for(state, primitives[found]) == "EditNote?index=3"
    assert parts.command_for(state, replace(ribbon, part=None)) == "EditData"


def test_a_column_is_found_beside_its_value() -> None:
    primitives = _layout(SAMPLES["column"]())
    label = next(p for p in primitives if isinstance(p, Text) and p.role == "value")
    _, top, _, height = bounds(label)

    found = hit.at(primitives, label.x + 50, top + height / 2, 100.0, FONT)

    assert found is not None
    assert isinstance(primitives[found], Rect)


def test_thin_lines_and_points_have_a_tolerance() -> None:
    primitives: tuple[Primitive, ...] = (
        Line(0, 100, 1000, 100, "helper"),
        Polyline(((0, 500), (1000, 500)), 0),
        Marker(2000, 0, 0),
    )

    assert hit.at(primitives, 500, 180, 100, FONT) == 0
    assert hit.at(primitives, 500, 420, 100, FONT) == 1
    assert hit.at(primitives, 2200, 0, 100, FONT) == 2
    assert hit.at(primitives, 500, 300, 100, FONT) is None


def test_hidden_labels_are_not_hit_and_the_topmost_wins() -> None:
    bar = Rect(0, 0, 1000, 1000, 0)
    hidden = Text(0, 0, 1000, 1000, "12", "center", "value", hidden=True)

    assert hit.at((bar, hidden), 500, 500, 0, FONT) == 0
    assert hit.at((bar, bar), 500, 500, 0, FONT) == 1


def test_the_view_scale_ignores_the_axis_with_a_stale_area() -> None:
    nominal, zoom = 0.0313, 75.0

    # An info bar took 41 pixels of the height; LibreOffice still reports the old area.
    assert hit.view_scale((978, 491), (31216, 16966), nominal, zoom) == 978 / 31216
    assert hit.view_scale((700, 532), (31216, 16966), nominal, zoom) == 532 / 16966
    # Both are stale, or unknown: the zoom decides.
    assert hit.view_scale((700, 491), (31216, 16966), nominal, zoom) == nominal
    assert hit.view_scale((978, 532), (0, 0), nominal, zoom) == nominal


def test_the_label_command_names_a_label_the_chart_draws() -> None:
    state = SAMPLES["line"]()
    primitives = _layout(state)
    label = next(p for p in primitives if isinstance(p, Text) and p.role == "value")
    query = parts.command_for(state, label).partition("?")[2]

    key = labels.key_from_query(query)

    assert key == label.key
    assert labels.text_of(primitives, key) == label.text
    assert labels.text_of((), key) is None
