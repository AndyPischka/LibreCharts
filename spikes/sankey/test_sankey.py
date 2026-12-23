"""Tests of the Sankey spike: layout invariants on synthetic data (plan, test strategy).

Run from the repository root: ``uv run pytest spikes/sankey -o addopts=""``
(``poe test`` only collects ``tests/``; the spike stays out of the CI gate on purpose.)
"""

from __future__ import annotations

import itertools
import math
import random
import time

import pytest

from librecharts.core.primitives import Polygon, Rect, Text, bounds
from spikes.sankey.label_variants import MODES, calibrated_char_width, primitives_for
from spikes.sankey.sankey import (
    BOTTOM_BAND,
    MAX_LINKS,
    MAX_NODES,
    MIN_RIBBON,
    NODE_PADDING,
    NODE_WIDTH,
    TOP_BAND,
    Link,
    Placed,
    SankeyError,
    example_links,
    example_links_with_skips,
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


def random_links(seed: int) -> list[Link]:
    """An acyclic graph of up to 16 nodes in which many links skip a layer."""
    rng = random.Random(seed)  # noqa: S311 (seeded test data)
    names = [[f"N{layer}{i}" for i in range(4)] for layer in range(4)]
    pairs = set()
    for _ in range(16):
        start = rng.randrange(3)
        pairs.add((rng.choice(names[start]), rng.choice(names[rng.randrange(start + 1, 4)])))
    return [Link(a, b, rng.choice([1, 2, 5, 10, 50, 200])) for a, b in sorted(pairs)]


def stacking(placed: Placed) -> dict[tuple[str, str], list[int]]:
    """The links at each side of each node, from top to bottom."""
    sides: dict[tuple[str, str], list[tuple[float, int]]] = {}
    for i, points, _ in placed.ribbons:
        end = len(points) // 2 - 1
        sides.setdefault((placed.links[i].source, "out"), []).append((points[0][1], i))
        sides.setdefault((placed.links[i].target, "in"), []).append((points[end][1], i))
    return {side: [i for _, i in sorted(stacked)] for side, stacked in sides.items()}


def nodes_behind_ribbons(placed: Placed) -> list[tuple[Link, str]]:
    """Ribbons that overlap a node which is not one of their ends."""
    found = []
    for i, points, thickness in placed.ribbons:
        link = placed.links[i]
        upper = points[: len(points) // 2]
        for node in placed.nodes:
            if node.name in (link.source, link.target):
                continue
            left, right = node.x, node.x + NODE_WIDTH
            for (x1, y1), (x2, y2) in itertools.pairwise(upper):
                if x2 <= left + 1 or x1 >= right - 1:
                    continue
                if min(y1, y2) < node.y + node.height - 1 and max(y1, y2) + thickness > node.y + 1:
                    found.append((link, node.name))
    return found


def test_links_that_skip_layers_run_between_the_nodes() -> None:
    placed = layout(example_links_with_skips(), WIDTH, HEIGHT)
    layers = {node.name: node.layer for node in placed.nodes}
    assert any(layers[link.target] - layers[link.source] > 1 for link in placed.links)
    assert nodes_behind_ribbons(placed) == []
    for seed in range(100):
        assert nodes_behind_ribbons(layout(random_links(seed), WIDTH, HEIGHT)) == []


def test_a_resize_keeps_the_structure_and_the_order_of_the_ribbons() -> None:
    for seed in range(100):
        small = layout(random_links(seed), 16000, 9000)
        large = layout(random_links(seed), WIDTH, HEIGHT)
        assert stacking(small) == stacking(large)
        assert [n.name for n in small.nodes] == [n.name for n in large.nodes]
        assert [len(points) for _, points, _ in small.ribbons] == [
            len(points) for _, points, _ in large.ribbons
        ]


def test_every_accepted_fan_out_stays_inside_the_chart_and_the_rest_is_refused() -> None:
    accepted = []
    for count in range(1, MAX_NODES):
        links = [Link("S", f"T{i}", i + 1) for i in range(count)]
        try:
            placed = layout(links, WIDTH, HEIGHT)
        except SankeyError:
            continue
        accepted.append(count)
        assert max(node.y + node.height for node in placed.nodes) <= HEIGHT
        assert placed.scale > 0
        for i, _, thickness in placed.ribbons:
            assert thickness == pytest.approx(max(links[i].value * placed.scale, MIN_RIBBON))
    assert accepted == list(range(1, 20))  # 19 nodes of the minimum height fit, 20 do not


def test_a_chart_without_room_for_the_nodes_is_refused() -> None:
    with pytest.raises(SankeyError, match="too many nodes"):
        layout(example_links(), 16000, 1500)


def test_the_tallest_layer_fills_the_plot() -> None:
    placed = layout(example_links(), WIDTH, HEIGHT)
    top = min(node.y for node in placed.nodes)
    bottom = max(node.y + node.height for node in placed.nodes)
    assert (top, bottom) == (pytest.approx(TOP_BAND), pytest.approx(HEIGHT - BOTTOM_BAND))


def test_cycles_are_refused_and_named() -> None:
    cyclic = [Link("X", "A", 1), Link("A", "B", 5), Link("B", "C", 5), Link("C", "A", 5)]
    with pytest.raises(SankeyError, match="cycle: A -> B -> C -> A"):
        layout([*cyclic, Link("C", "Y", 1)], WIDTH, HEIGHT)
    with pytest.raises(SankeyError, match="cycle: A -> B -> A"):
        layout([Link("A", "B", 5), Link("B", "A", 3)], WIDTH, HEIGHT)


def test_large_values_are_written_out() -> None:
    placed = layout([Link("A", "B", 1234567)], WIDTH, HEIGHT)
    assert [p.text for p in placed.primitives if isinstance(p, Text)] == ["A 1234567", "B 1234567"]


@pytest.mark.parametrize("value", [math.nan, math.inf])
def test_non_finite_flows_are_refused(value: float) -> None:
    with pytest.raises(SankeyError, match="finite"):
        layout([Link("A", "B", value), Link("A", "C", 1)], WIDTH, HEIGHT)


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


def test_a_graph_at_the_limits_lays_out_fast() -> None:
    links = [
        Link(f"L{layer}-{i}", f"L{layer + 1}-{(i + step) % 10}", (i * step) % 7 + 1)
        for layer in range(4)
        for i in range(10)
        for step in range(5)
    ]
    assert len(links) == MAX_LINKS
    start = time.perf_counter()
    placed = layout(links, WIDTH, HEIGHT)
    elapsed = time.perf_counter() - start
    assert len(placed.nodes) == MAX_NODES
    assert elapsed < 2.0  # generous bound for CI; the finding records the measured value


def test_label_variants_emit_one_label_per_node() -> None:
    placed = layout(example_links(), WIDTH, HEIGHT, char_width=calibrated_char_width())
    for mode in MODES:
        primitives = primitives_for(placed, mode)
        assert sum(isinstance(p, Text) for p in primitives) == len(placed.nodes)
        assert sum(isinstance(p, Polygon) for p in primitives) == len(placed.ribbons)


def test_label_variant_boxes_stay_inside_the_chart() -> None:
    placed = layout(example_links(), WIDTH, HEIGHT, char_width=calibrated_char_width())
    for mode in MODES:
        for primitive in primitives_for(placed, mode):
            x, y, width, height = bounds(primitive)
            assert x >= 0, (mode, primitive)
            assert y >= 0, (mode, primitive)
            assert x + width <= WIDTH + 1, (mode, primitive)
            assert y + height <= HEIGHT + 1, (mode, primitive)
