from dataclasses import replace

import pytest

from librecharts.core.datasheet import ChartData, Series, parse, sample_line_state, state_from_table
from librecharts.core.layout.chart import layout_chart
from librecharts.core.layout.common import MIN_ARROW_LABEL_WIDTH
from librecharts.core.layout.line import (
    CATEGORY_BAND,
    LABEL_GAP,
    LABEL_HEIGHT,
    LANE_HEIGHT,
    LANE_LINE_GAP,
    LEVEL_ARROW_INSET,
    SERIES_BAND,
    SERIES_LABEL_GAP,
    TOP_BAND,
    layout_line,
)
from librecharts.core.model import Annotation, Format, LabelKey
from librecharts.core.primitives import Line, Marker, Polyline, Primitive, Rect, Text

LABELS = Format(series_names="labels")


def data(*series: tuple[str, tuple[float | None, ...]], categories: tuple[str, ...]) -> ChartData:
    return ChartData(categories, tuple(Series(n, v) for n, v in series))


def test_line_golden_geometry() -> None:
    # axis 0..20 over 8200 from y=800, two slots of 1000, points at the slot centres
    chart = data(("S", (10.0, 20.0)), categories=("A", "B"))
    assert layout_line(chart, 2000, 10000) == (
        Line(0, 9000, 2000, 9000, "baseline"),
        Text(0, 9000, 1000, CATEGORY_BAND, "A", "center", "category"),
        Text(1000, 9000, 1000, CATEGORY_BAND, "B", "center", "category"),
        Polyline(((500, 4900), (1500, 800)), 0),
        Marker(500, 4900, 0, category=0),
        Marker(1500, 800, 0, category=1),
        Text(
            0,
            4900 - LABEL_HEIGHT - LABEL_GAP,
            1000,
            LABEL_HEIGHT,
            "10",
            "center",
            "value",
            key=LabelKey("value", 0, 0),
        ),
        Text(
            1000,
            800 - LABEL_HEIGHT - LABEL_GAP,
            1000,
            LABEL_HEIGHT,
            "20",
            "center",
            "value",
            key=LabelKey("value", 1, 0),
        ),
    )


def test_a_gap_splits_the_line_and_drops_its_marker_and_label() -> None:
    chart = data(("S", (1.0, None, 3.0, 4.0)), categories=("A", "B", "C", "D"))
    primitives = layout_line(chart, 4000, 10000)
    lines = [p for p in primitives if isinstance(p, Polyline)]
    assert [len(p.points) for p in lines] == [1, 2]
    assert len([p for p in primitives if isinstance(p, Marker)]) == 3
    assert [p.text for p in primitives if isinstance(p, Text) and p.role == "value"] == [
        "1",
        "3",
        "4",
    ]


def test_interpolation_bridges_a_gap_with_one_line_and_no_marker_or_label_there() -> None:
    chart = data(("S", (1.0, None, 3.0, 4.0)), categories=("A", "B", "C", "D"))
    bridged = layout_line(chart, 4000, 10000, interpolate=True)
    lines = [p for p in bridged if isinstance(p, Polyline)]
    assert [len(p.points) for p in lines] == [4]  # one continuous line
    # the bridged point sits half way between its neighbours
    assert lines[0].points[1][1] == pytest.approx(
        (lines[0].points[0][1] + lines[0].points[2][1]) / 2
    )
    assert lines[0].points[1][0] == pytest.approx(
        (lines[0].points[0][0] + lines[0].points[2][0]) / 2
    )
    assert len([p for p in bridged if isinstance(p, Marker)]) == 3  # no marker at the gap
    assert [p.text for p in bridged if isinstance(p, Text) and p.role == "value"] == ["1", "3", "4"]


def test_interpolation_bridges_a_multi_point_gap_linearly() -> None:
    chart = data(("S", (0.0, None, None, 6.0)), categories=("A", "B", "C", "D"))
    lines = [
        p for p in layout_line(chart, 4000, 10000, interpolate=True) if isinstance(p, Polyline)
    ]
    assert len(lines) == 1
    ys = [point[1] for point in lines[0].points]
    assert ys[1] - ys[0] == pytest.approx(ys[2] - ys[1]) == pytest.approx(ys[3] - ys[2])


def test_interpolation_never_extrapolates_the_ends() -> None:
    chart = data(("S", (None, 2.0, 4.0, None)), categories=("A", "B", "C", "D"))
    primitives = layout_line(chart, 4000, 10000, interpolate=True)
    lines = [p for p in primitives if isinstance(p, Polyline)]
    assert [len(p.points) for p in lines] == [2]  # one run over B and C only
    assert len([p for p in primitives if isinstance(p, Marker)]) == 2
    assert [p.text for p in primitives if isinstance(p, Text) and p.role == "value"] == ["2", "4"]


def test_a_series_of_only_gaps_draws_nothing_even_with_interpolation() -> None:
    chart = data(("S", (None, None)), ("T", (1.0, 2.0)), categories=("A", "B"))
    lines = [
        p for p in layout_line(chart, 2000, 10000, interpolate=True) if isinstance(p, Polyline)
    ]
    assert len(lines) == 1  # only T's line


def test_interpolation_keeps_the_structure_independent_of_the_size() -> None:
    chart = data(
        ("S", (1.0, None, 3.0, 4.0)),
        ("T", (None, 5.0, None, 2.0)),
        categories=("A", "B", "C", "D"),
    )

    def shape(width: float, height: float, interpolate: bool) -> list[tuple[str, str]]:
        return [
            (type(p).__name__, getattr(p, "role", ""))
            for p in layout_line(chart, width, height, interpolate=interpolate)
        ]

    for interpolate in (False, True):
        assert (
            shape(20000, 6000, interpolate)
            == shape(60000, 30000, interpolate)
            == shape(20000, 4500, interpolate)
        )


def test_markers_can_be_switched_off() -> None:
    chart = data(("S", (10.0, 20.0)), categories=("A", "B"))
    primitives = layout_line(chart, 2000, 10000, fmt=Format(markers=False))
    assert not any(isinstance(p, Marker) for p in primitives)
    assert any(isinstance(p, Polyline) for p in primitives)


def test_negative_values_label_below_the_point() -> None:
    chart = data(("S", (-5.0,)), categories=("A",))
    label = next(
        p for p in layout_line(chart, 1000, 10000) if isinstance(p, Text) and p.text == "-5"
    )
    point = next(p for p in layout_line(chart, 1000, 10000) if isinstance(p, Marker))
    assert label.y > point.y


def test_series_names_sit_right_of_the_last_point() -> None:
    chart = data(("Revenue", (10.0, 20.0)), ("Costs", (5.0, 8.0)), categories=("A", "B"))
    primitives = layout_line(chart, 6000, 10000, fmt=LABELS)
    names = [p for p in primitives if isinstance(p, Text) and p.role == "series"]
    assert names[0].text == "Costs"  # names run bottom-up so that the spread never overlaps
    assert names[1].text == "Revenue"
    assert names[0].y > names[1].y
    # the plot shrinks by the series band, so the names start right of it
    assert all(p.x == 6000 - SERIES_BAND + SERIES_LABEL_GAP for p in names)
    assert names[0].y > names[1].y  # Revenue is the higher point, drawn first
    assert names[0].width == SERIES_BAND - SERIES_LABEL_GAP


def test_series_names_make_room_for_overlapping_points() -> None:
    chart = data(("A", (10.0,)), ("B", (10.0,)), categories=("X",))
    names = [
        p
        for p in layout_line(chart, 6000, 10000, fmt=LABELS)
        if isinstance(p, Text) and p.role == "series"
    ]
    assert abs(names[0].y - names[1].y) == pytest.approx(LABEL_HEIGHT)


def test_a_legend_sits_above_the_plot() -> None:
    state = state_from_table("line", "stacked", [["", "X"], ["A", 10], ["B", 20]])
    primitives = layout_chart(replace(state, format=Format(series_names="legend")), 6000, 10000)
    assert [p.text for p in primitives if isinstance(p, Text) and p.role == "series"] == ["A", "B"]
    swatches = [p for p in primitives if isinstance(p, Rect)]
    assert [p.y < TOP_BAND for p in swatches] == [True, True]


def test_the_value_axis_and_gridlines_are_optional() -> None:
    chart = data(("S", (10.0, 20.0)), categories=("A", "B"))
    plain = layout_line(chart, 2000, 10000)
    with_axis = layout_line(chart, 2000, 10000, fmt=Format(axis=True))
    with_grid = layout_line(chart, 2000, 10000, fmt=Format(axis=True, gridlines=True))
    assert not any(isinstance(p, Line) and p.role == "axis" for p in plain)
    assert any(isinstance(p, Line) and p.role == "axis" for p in with_axis)
    assert not any(isinstance(p, Line) and p.role == "grid" for p in with_axis)
    assert len([p for p in with_grid if isinstance(p, Line) and p.role == "grid"]) == 4


def test_a_break_arrow_lands_on_the_points() -> None:
    chart = data(("S", (10.0, 20.0)), categories=("A", "B"))
    arrow = Annotation("difference", 0, 1)
    primitives = layout_line(chart, 2000, 10000, (arrow,))
    head = next(p for p in primitives if isinstance(p, Line) and p.arrow)
    assert head.x1 == head.x2 == 1500  # the second point
    assert head.y2 == pytest.approx(TOP_BAND + LANE_HEIGHT - LABEL_HEIGHT - LANE_LINE_GAP)
    label = next(p for p in primitives if isinstance(p, Text) and p.role == "annotation")
    assert label.text == "+100%"
    assert label.width == MIN_ARROW_LABEL_WIDTH
    assert label.y == LANE_HEIGHT - LANE_LINE_GAP - LABEL_HEIGHT


def test_a_level_arrow_gets_a_lane_right_of_the_plot() -> None:
    chart = data(("S", (10.0, 20.0)), categories=("A", "B"))
    arrow = Annotation("difference", 0, 1, style="level")
    primitives = layout_line(chart, 4000, 10000, (arrow,))
    baseline = primitives[0]
    assert baseline == Line(0, 9000, 2000, 9000, "baseline")  # plot shrinks by the lane
    heads = [p for p in primitives if isinstance(p, Line) and p.arrow]
    assert heads[0].x1 == 2000 + LEVEL_ARROW_INSET


def test_a_value_line_gets_a_lane_right_of_the_plot() -> None:
    chart = data(("S", (10.0, 20.0)), categories=("A", "B"))
    value = Annotation("value_line", 0, 0, value=15.0)
    primitives = layout_line(chart, 4000, 10000, (value,))
    helper = next(p for p in primitives if isinstance(p, Line) and p.role == "helper")
    assert helper.y1 == pytest.approx(800 + 5 / 20 * 8200)
    label = next(p for p in primitives if p is not None and isinstance(p, Text) and p.text == "15")
    assert label.x == 2000 + LEVEL_ARROW_INSET
    assert helper.x2 == 2000


def test_axis_break_shortens_the_scale() -> None:
    chart = data(("S", (10.0, 100.0, 20.0)), categories=("A", "B", "C"))
    plain = layout_line(chart, 3000, 10000)
    broken = layout_line(chart, 3000, 10000, (Annotation("axis_break", 0, 0),))
    assert broken != plain
    assert any(isinstance(p, Text) and p.role == "axis" for p in broken) is False
    # the lowest point is drawn lower on the shortened scale
    low_plain = min(p.y for p in plain if isinstance(p, Marker))
    low_broken = min(p.y for p in broken if isinstance(p, Marker))
    assert low_broken > low_plain


@pytest.mark.parametrize(("width", "height"), [(0, 10000), (2000, TOP_BAND + CATEGORY_BAND)])
def test_too_small_area_is_rejected(width: float, height: float) -> None:
    with pytest.raises(ValueError, match="too small"):
        layout_line(data(("S", (1.0,)), categories=("X",)), width, height)


def test_empty_data_yields_nothing() -> None:
    assert layout_line(ChartData((), ()), 1000, 5000) == ()


def test_structure_does_not_depend_on_size() -> None:
    chart = parse(sample_line_state())
    arrows = (
        Annotation("difference", 0, 2),
        Annotation("difference", 1, 0, style="level"),
        Annotation("value_line", 0, 0),
    )

    def shape(width: float, height: float) -> list[tuple[str, str]]:
        return [
            (type(p).__name__, getattr(p, "role", ""))
            for p in layout_line(chart, width, height, arrows, LABELS)
        ]

    assert shape(20000, 6000) == shape(60000, 30000) == shape(20000, 4500)


def test_geometry_stays_inside_the_box() -> None:
    chart = parse(sample_line_state())
    arrows = (Annotation("difference", 0, 5), Annotation("value_line", 0, 0))
    primitives: tuple[Primitive, ...] = layout_line(chart, 24000, 12000, arrows, LABELS)
    for p in primitives:
        if isinstance(p, Marker):
            assert 0 <= p.x <= 24000
            assert 0 <= p.y <= 12000
        elif isinstance(p, Polyline):
            assert all(0 <= x <= 24000 and 0 <= y <= 12000 for x, y in p.points)
        elif isinstance(p, Line):
            assert 0 <= min(p.x1, p.x2) <= 24000
            assert 0 <= max(p.y1, p.y2) <= 12000
        else:
            assert isinstance(p, Text)
            assert p.x >= 0
            assert p.x + p.width <= 24000 + 1e-9
            assert p.y >= 0
            assert p.y + p.height <= 12000 + 1e-9


def test_error_bars_draw_a_whisker_at_every_point_with_an_error() -> None:
    chart = data(("S", (10.0, 20.0)), categories=("A", "B"))
    primitives = layout_line(chart, 3000, 10000, errors=((2.0, None),))
    whiskers = [p for p in primitives if isinstance(p, Line) and p.role == "annotation"]
    assert len(whiskers) == 3  # only the first point has an error: a line and two caps
    vertical = [p for p in whiskers if p.x1 == p.x2]
    assert len(vertical) == 1


def test_labels_of_one_category_that_overlap_move_apart() -> None:
    chart = data(("A", (10.0,)), ("B", (10.1,)), categories=("X",))
    labels = [
        p for p in layout_line(chart, 1000, 10000) if isinstance(p, Text) and p.role == "value"
    ]
    assert len(labels) == 2
    upper, lower = sorted(labels, key=lambda p: p.y)
    assert upper.y + LABEL_HEIGHT <= lower.y  # no overlap: the upper one moved up
    assert upper.text == "10.1"
    assert lower.text == "10"  # the lower point keeps its label's place
