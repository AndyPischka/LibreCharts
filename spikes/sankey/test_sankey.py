"""Tests of the Sankey spike: layout invariants on synthetic data (plan, test strategy).

Run from the repository root: ``uv run pytest spikes/sankey -o addopts=""``
(``poe test`` only collects ``tests/``; the spike stays out of the CI gate on purpose.)
"""

from __future__ import annotations

import itertools
import time

import pytest

from librecharts.core.primitives import Polygon, Rect, Text
from spikes.sankey.sankey import (
    MAX_LINKS,
    MAX_NODES,
    NODE_PADDING,
    NODE_WIDTH,
    Link,
    SankeyError,
    example_links,
    layout,
    parse_matrix,
)

WIDTH, HEIGHT = 24000.0, 12000.0


def test_parse_matrix_derives_links_from_headers() -> None:
    links = parse_matrix(
        ["A", "B", "C"],
        [("A", [0, 3, 0]), ("B", [0, 0, 2]), ("C", [1, 0, 0])],
    )
    assert [(link.source, link.target, link.value) for link in links] == [
        ("A", "B", 3.0),
        ("B", "C", 2.0),
        ("C", "A", 1.0),
    ]


def test_parse_matrix_skips_the_diagonal_and_zero_cells() -> None:
    links = parse_matrix(["A", "B"], [("A", [5, 0]), ("B", [0, 7])])
    assert links == []


def test_parse_matrix_refuses_negative_cells() -> None:
    with pytest.raises(SankeyError, match="negative flow"):
        parse_matrix(["A", "B"], [("A", [0, -1]), ("B", [0, 0])])


def test_parse_matrix_refuses_a_ragged_row() -> None:
    with pytest.raises(SankeyError, match="expected 2"):
        parse_matrix(["A", "B"], [("A", [0, 1, 2])])


def test_layout_is_deterministic() -> None:
    first = layout(example_links(), WIDTH, HEIGHT)
    second = layout(example_links(), WIDTH, HEIGHT)
    assert first.primitives == second.primitives


def test_primitive_structure_is_independent_of_size() -> None:
    small = layout(example_links(), 16000, 9000)
    large = layout(example_links(), WIDTH, HEIGHT)
    assert [type(p) for p in small.primitives] == [type(p) for p in large.primitives]
    small_order = [(n.name, n.layer) for n in small.nodes]
    large_order = [(n.name, n.layer) for n in large.nodes]
    assert small_order == large_order  # a resize never reorders the nodes
    for layer in {n.layer for n in small.nodes}:
        small_layer = [n.name for n in small.nodes if n.layer == layer]
        large_layer = [n.name for n in large.nodes if n.layer == layer]
        assert small_layer == large_layer


def test_gate_example_has_one_rect_and_one_label_per_node_and_one_ribbon_per_link() -> None:
    placed = layout(example_links(), WIDTH, HEIGHT)
    links = example_links()
    assert len(placed.nodes) == 10
    assert len(placed.ribbons) == len(links) == 15
    assert sum(isinstance(p, Rect) and p.series >= 0 for p in placed.primitives) == 10
    assert sum(isinstance(p, Polygon) for p in placed.primitives) == 15
    assert sum(isinstance(p, Text) for p in placed.primitives) == 10


def test_every_link_runs_to_a_strictly_higher_layer() -> None:
    placed = layout(example_links(), WIDTH, HEIGHT)
    layers = {node.name: node.layer for node in placed.nodes}
    for link in placed.links:
        assert layers[link.target] > layers[link.source]


def test_ribbons_connect_their_nodes_and_keep_their_thickness() -> None:
    placed = layout(example_links(), WIDTH, HEIGHT)
    nodes = {node.name: node for node in placed.nodes}
    for link_index, points, thickness in placed.ribbons:
        link = placed.links[link_index]
        source, target = nodes[link.source], nodes[link.target]
        xs = [x for x, _ in points]
        assert min(xs) == pytest.approx(source.x + NODE_WIDTH)
        assert max(xs) == pytest.approx(target.x)
        assert thickness == pytest.approx(max(link.value * placed.scale, 30.0))
        # the ribbon is a closed band: as many points on the way back as on the way there
        assert len(points) == 2 * 9


def test_ribbon_thickness_is_proportional_to_the_flow() -> None:
    placed = layout(example_links(), WIDTH, HEIGHT)
    by_link = {i: thickness for i, _, thickness in placed.ribbons}
    links = placed.links
    coal_electricity = next(i for i, link in enumerate(links) if link.value == 30)
    coal_heat = next(i for i, link in enumerate(links) if link.value == 10)
    assert by_link[coal_electricity] / by_link[coal_heat] == pytest.approx(3.0)


def test_nodes_of_one_layer_do_not_overlap() -> None:
    placed = layout(example_links(), WIDTH, HEIGHT)
    for layer in {n.layer for n in placed.nodes}:
        nodes = sorted((n for n in placed.nodes if n.layer == layer), key=lambda n: n.y)
        for upper, lower in itertools.pairwise(nodes):
            assert lower.y - (upper.y + upper.height) == pytest.approx(NODE_PADDING)


def test_everything_stays_inside_the_chart() -> None:
    placed = layout(example_links(), WIDTH, HEIGHT)
    for primitive in placed.primitives:
        if isinstance(primitive, Rect | Text):
            assert primitive.x >= 0
            assert primitive.y >= 0
            assert primitive.x + primitive.width <= WIDTH + 1
            assert primitive.y + primitive.height <= HEIGHT + 1
        elif isinstance(primitive, Polygon):
            xs = [x for x, _ in primitive.points]
            ys = [y for _, y in primitive.points]
            assert min(xs) >= 0
            assert max(xs) <= WIDTH + 1
            assert min(ys) >= 0
            assert max(ys) <= HEIGHT + 1


def test_cycles_are_broken_and_the_layout_terminates() -> None:
    cyclic = [Link("A", "B", 5), Link("B", "C", 5), Link("C", "A", 5)]
    placed = layout(cyclic, WIDTH, HEIGHT)
    layers = {node.name: node.layer for node in placed.nodes}
    for link in placed.links:
        assert layers[link.target] > layers[link.source]


def test_zero_value_links_are_dropped() -> None:
    placed = layout([Link("A", "B", 0), Link("A", "B", 4)], WIDTH, HEIGHT)
    assert len(placed.links) == 1
    assert len(placed.ribbons) == 1


def test_negative_flows_are_refused() -> None:
    with pytest.raises(SankeyError, match="negative"):
        layout([Link("A", "B", -1)], WIDTH, HEIGHT)


def test_self_links_are_refused() -> None:
    with pytest.raises(SankeyError, match="itself"):
        layout([Link("A", "A", 1)], WIDTH, HEIGHT)


def test_empty_data_is_refused() -> None:
    with pytest.raises(SankeyError, match="no flows"):
        layout([], WIDTH, HEIGHT)


def test_too_many_nodes_are_refused() -> None:
    links = [Link(f"N{i}", f"N{i + 1}", 1) for i in range(MAX_NODES)]
    with pytest.raises(SankeyError, match="too complex"):
        layout(links, WIDTH, HEIGHT)


def test_too_many_links_are_refused() -> None:
    links = [Link("A", "B", 1)] * (MAX_LINKS + 1)
    with pytest.raises(SankeyError, match="too complex"):
        layout(links, WIDTH, HEIGHT)


def test_a_presentation_sized_graph_lays_out_fast() -> None:
    links = [Link(f"S{i % 10}", f"M{i % 20}", (i % 7) + 1) for i in range(60)] + [
        Link(f"M{i % 20}", f"T{i % 20}", (i % 5) + 1) for i in range(60)
    ]
    start = time.perf_counter()
    placed = layout(links, WIDTH, HEIGHT)
    elapsed = time.perf_counter() - start
    assert len(placed.nodes) == 50
    assert elapsed < 2.0  # generous bound for CI; the finding records the measured value
