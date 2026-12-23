"""The Sankey layout: nodes and ribbons, and difference arrows between node totals (ADR 0052)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from librecharts.core.datasheet import sample_sankey_state
from librecharts.core.layout.chart import layout_chart
from librecharts.core.layout.column import LANE_HEIGHT
from librecharts.core.layout.sankey import MARGIN, NODE_WIDTH, layout_sankey, sankey_at
from librecharts.core.model import Annotation, ChartState, Format
from librecharts.core.primitives import Line, Polygon, Primitive, Rect, Text
from librecharts.core.sankey import SankeyError, parse

WIDTH, HEIGHT = 20000.0, 12000.0
FMT = Format()


def _state(*annotations: Annotation) -> ChartState:
    return replace(sample_sankey_state(), annotations=annotations)


def _annotation_parts(primitives: tuple[Primitive, ...]) -> list[Primitive]:
    return [p for p in primitives if getattr(p, "role", None) == "annotation"]


def _inside_box(primitives: tuple[Primitive, ...], width: float, height: float) -> bool:
    """Whether every primitive lies inside the width x height box."""
    for p in primitives:
        if isinstance(p, Rect | Text):
            if not (p.x >= 0 and p.x + p.width <= width and p.y >= 0 and p.y + p.height <= height):
                return False
        elif isinstance(p, Line):
            if not (
                min(p.x1, p.x2) >= 0
                and max(p.x1, p.x2) <= width
                and min(p.y1, p.y2) >= 0
                and max(p.y1, p.y2) <= height
            ):
                return False
        elif isinstance(p, Polygon) and not all(
            x >= 0 and x <= width and y >= 0 and y <= height for x, y in p.points
        ):
            return False
    return True


def test_nodes_ribbons_and_labels_are_laid_out() -> None:
    primitives = layout_sankey(parse(_state()), WIDTH, HEIGHT, FMT)
    rects = [p for p in primitives if isinstance(p, Rect)]
    assert sorted(r.series for r in rects) == [0, 1, 2, 3, 4]  # one bar per node
    assert all(r.width == NODE_WIDTH for r in rects)
    ribbons = [p for p in primitives if isinstance(p, Polygon)]
    assert len(ribbons) == 5  # one per flow of the sample
    labels = [p.text for p in primitives if isinstance(p, Text)]
    assert "Coal 30" in labels  # the node totals (ADR 0052)
    assert "Losses 30" in labels
    assert _inside_box(primitives, WIDTH, HEIGHT)


def test_a_difference_arrow_runs_in_a_lane_below_the_plot() -> None:
    primitives = layout_chart(_state(Annotation("difference", 0, 2)), WIDTH, HEIGHT)
    parts = _annotation_parts(primitives)
    lines = [p for p in parts if isinstance(p, Line)]
    texts = [p for p in parts if isinstance(p, Text)]
    assert len(lines) == 3  # up, across, down with the arrowhead
    assert len(texts) == 1
    assert texts[0].text == "-33.3%"  # Coal 30 to Industry 20
    lowest_node = max(p.y + p.height for p in primitives if isinstance(p, Rect))
    across = [p for p in lines if p.y1 == p.y2]
    assert len(across) == 1
    assert across[0].y1 > lowest_node  # the lane is below every node
    assert texts[0].y >= lowest_node  # and so is its label
    assert _inside_box(primitives, WIDTH, HEIGHT)


def test_arrow_labels_measure_the_node_totals() -> None:
    state = _state(Annotation("difference", 0, 2), Annotation("difference", 0, 4, label="absolute"))
    texts = [
        p.text for p in _annotation_parts(layout_chart(state, WIDTH, HEIGHT)) if isinstance(p, Text)
    ]
    assert texts == ["-33.3%", "0"]  # 30 to 20, and 30 to 30 as an absolute difference


def test_a_level_style_arrow_is_drawn_as_a_bracket() -> None:
    # Defensive: a level arrow stored by a macro or a copied format still draws as a bracket.
    state = _state(Annotation("difference", 0, 2, style="level"))
    parts = _annotation_parts(layout_chart(state, WIDTH, HEIGHT))
    assert len([p for p in parts if isinstance(p, Line)]) == 3
    assert [p.text for p in parts if isinstance(p, Text)] == ["-33.3%"]


def test_a_dangling_arrow_is_not_drawn() -> None:
    state = _state(Annotation("difference", 0, 99))
    assert _annotation_parts(layout_chart(state, WIDTH, HEIGHT)) == []


def test_the_lanes_shrink_the_plot() -> None:
    plain = layout_chart(_state(), WIDTH, HEIGHT)
    with_arrow = layout_chart(_state(Annotation("difference", 0, 2)), WIDTH, HEIGHT)
    lowest_plain = max(p.y + p.height for p in plain if isinstance(p, Rect))
    lowest_arrow = max(p.y + p.height for p in with_arrow if isinstance(p, Rect))
    assert lowest_plain <= HEIGHT - MARGIN
    assert lowest_arrow <= HEIGHT - MARGIN - LANE_HEIGHT


def test_a_chart_too_small_for_its_lanes_is_rejected() -> None:
    data = parse(_state())
    layout_sankey(data, WIDTH, 2000, FMT)  # fits without arrows
    with pytest.raises(SankeyError) as error:
        layout_sankey(data, WIDTH, 2000, FMT, (Annotation("difference", 0, 2),))
    assert error.value.key == "sankey_too_small"


def test_the_structure_does_not_depend_on_the_size() -> None:
    data = parse(_state())
    arrows = (Annotation("difference", 0, 2),)
    small = layout_sankey(data, 16000, 9000, FMT, arrows)
    large = layout_sankey(data, WIDTH, HEIGHT, FMT, arrows)
    assert [type(p).__name__ for p in small] == [type(p).__name__ for p in large]
    assert [getattr(p, "role", None) for p in small] == [getattr(p, "role", None) for p in large]


def test_sankey_at_hits_the_node_bars_only() -> None:
    data = parse(_state())
    primitives = layout_sankey(data, WIDTH, HEIGHT, FMT)
    rects = [p for p in primitives if isinstance(p, Rect)]
    for rect in rects:
        centre = (rect.x + rect.width / 2, rect.y + rect.height / 2)
        assert sankey_at(data, WIDTH, HEIGHT, (), *centre, FMT) == (rect.series, None)
    for text in (p for p in primitives if isinstance(p, Text)):
        centre = (text.x + text.width / 2, text.y + text.height / 2)
        assert not any(
            r.x <= centre[0] <= r.x + r.width and r.y <= centre[1] <= r.y + r.height for r in rects
        )
        assert sankey_at(data, WIDTH, HEIGHT, (), *centre, FMT) is None


def test_sankey_at_uses_the_geometry_with_the_arrows() -> None:
    arrows = (Annotation("difference", 0, 2),)
    data = parse(_state())
    primitives = layout_sankey(data, WIDTH, HEIGHT, FMT, arrows)
    rect = next(p for p in primitives if isinstance(p, Rect))
    centre = (rect.x + rect.width / 2, rect.y + rect.height / 2)
    assert sankey_at(data, WIDTH, HEIGHT, arrows, *centre, FMT) == (rect.series, None)


def test_sankey_at_of_a_too_small_chart_is_none() -> None:
    data = parse(_state())
    assert sankey_at(data, WIDTH, 100, (), 10, 10, FMT) is None
