"""Sankey layout spike (M31 research, topic 1 of docs/plans/research-flow-hierarchy-motion.md).

Prototype, not part of the extension: no chart state, no persistence, no UNO. The question of
the spike is whether a useful flow diagram can be laid out with the *existing* primitive set,
so the layout emits ``Rect`` (nodes), ``Polygon`` (link ribbons) and ``Text`` (labels) from
``librecharts.core.primitives`` and nothing else.

The layout is a pure, deterministic function of the links and the size: longest-path layering,
value-weighted barycentre ordering that keeps the sweep with the fewest crossings, node heights
by flow, ribbons as sampled bezier bands. The primitive structure depends only on the data,
never on the size (ADR 0007).

Labels: beside the nodes of the first and last layer (in reserved side bands), above the nodes
of the middle layers. Known limitation, recorded in the finding: a very long name in a middle
layer can overflow the chart edge, because the label box is estimated from the character count.

Units are 1/100 mm like the rest of core/, origin top-left, y downwards.
"""

from __future__ import annotations

import itertools
from collections.abc import Iterator
from dataclasses import dataclass

from librecharts.core.primitives import BACKGROUND, Polygon, Primitive, Rect, Text

NODE_WIDTH = 500.0  # 5 mm wide node bars
NODE_PADDING = 500.0  # vertical gap between two nodes of one layer; fits one label line
MIN_NODE_HEIGHT = 120.0  # thinner nodes are clamped (documented fallback)
MIN_RIBBON = 30.0  # thinner flows are clamped to this thickness (documented fallback)
LABEL_HEIGHT = 320.0  # about 9 pt
LABEL_GAP = 80.0  # between a node and its label
TOP_BAND = 500.0  # room above the plot for the labels of the top middle-layer nodes
BOTTOM_BAND = 100.0
MARGIN = 100.0  # between a side label and the chart edge
MIN_PLOT_WIDTH = 4000.0  # below this the side labels leave no room for the flows
CURVE_STEPS = 8  # fixed sample count per ribbon side: structure independent of size
MAX_NODES = 50  # beyond this the diagram is "too complex" for a slide
MAX_LINKS = 200
ORDER_SWEEPS = 6  # barycentre down/up sweeps for crossing reduction
CHAR_WIDTH = 170.0  # estimated average character width at LABEL_HEIGHT, for label boxes


class SankeyError(ValueError):
    """The data cannot be laid out: negative flows, self links, too many nodes or links."""


@dataclass(frozen=True)
class Link:
    """One flow from ``source`` to ``target``; the node names derive from the links."""

    source: str
    target: str
    value: float


@dataclass
class Node:
    name: str
    index: int
    layer: int = 0
    value: float = 0.0  # max(sum of in, sum of out)
    x: float = 0.0
    y: float = 0.0
    height: float = 0.0


@dataclass
class Placed:
    """The layout result: placed nodes, ribbons and the primitives a renderer would draw."""

    nodes: list[Node]
    links: list[Link]  # after cycle breaking; a reversed link keeps its data meaning
    ribbons: list[tuple[int, tuple[tuple[float, float], ...], float]]  # (link, points, thickness)
    primitives: list[Primitive]
    scale: float  # 1/100 mm per flow unit, shared by all layers so ribbons stay comparable


def example_links() -> list[Link]:
    """The gate example of the plan: 10 nodes, 15 links, four layers, acyclic."""
    return [
        Link("Coal", "Electricity", 30),
        Link("Coal", "Heat", 10),
        Link("Gas", "Electricity", 20),
        Link("Gas", "Heat", 15),
        Link("Renewables", "Electricity", 25),
        Link("Renewables", "Heat", 5),
        Link("Electricity", "Industry", 40),
        Link("Electricity", "Transport", 10),
        Link("Electricity", "Households", 25),
        Link("Heat", "Industry", 15),
        Link("Heat", "Households", 10),
        Link("Industry", "Services", 20),
        Link("Industry", "Losses", 12),
        Link("Transport", "Losses", 8),
        Link("Households", "Losses", 10),
    ]


def parse_matrix(columns: list[str], rows: list[tuple[str, list[float]]]) -> list[Link]:
    """Derive links from a square matrix: row header = source, column header = target.

    A square matrix fits the Calc data sheet without a second sheet. Empty and zero cells
    carry no flow, the diagonal (a node to itself) is skipped, negative cells are refused.
    """
    links = []
    for row_name, cells in rows:
        if len(cells) != len(columns):
            raise SankeyError(f"row {row_name!r} has {len(cells)} cells, expected {len(columns)}")
        for column_name, value in zip(columns, cells, strict=True):
            if value < 0:
                raise SankeyError(f"negative flow {row_name!r} -> {column_name!r}: {value}")
            if value == 0 or row_name == column_name:
                continue
            links.append(Link(row_name, column_name, float(value)))
    return links


def _nodes_of(links: list[Link]) -> list[Node]:
    """The nodes in order of first appearance, so the layout is deterministic."""
    names: list[str] = []
    for link in links:
        for name in (link.source, link.target):
            if name not in names:
                names.append(name)
    return [Node(name, index) for index, name in enumerate(names)]


def _break_cycles(nodes: list[Node], links: list[Link]) -> list[Link]:
    """Reverse DFS back edges so the graph becomes acyclic, deterministically in input order.

    Limitation recorded in the finding: a reversed link is laid out and drawn in its reversed
    direction, so the drawing misrepresents that one flow direction. A real implementation
    would draw backward ribbons or refuse cyclic data.
    """
    index = {node.name: node.index for node in nodes}
    out_edges: list[list[int]] = [[] for _ in nodes]
    for i, link in enumerate(links):
        out_edges[index[link.source]].append(i)
    state = [0] * len(nodes)  # 0 = unvisited, 1 = on the stack, 2 = done
    reversed_edges: set[int] = set()
    for start in range(len(nodes)):
        if state[start] != 0:
            continue
        state[start] = 1
        stack: list[tuple[int, Iterator[int]]] = [(start, iter(out_edges[start]))]
        while stack:
            node, edges = stack[-1]
            descended = False
            for edge in edges:
                target = index[links[edge].target]
                if state[target] == 1:
                    reversed_edges.add(edge)
                elif state[target] == 0:
                    state[target] = 1
                    stack.append((target, iter(out_edges[target])))
                    descended = True
                    break
            if not descended:
                state[node] = 2
                stack.pop()
    return [
        Link(link.target, link.source, link.value) if i in reversed_edges else link
        for i, link in enumerate(links)
    ]


def _layers(nodes: list[Node], links: list[Link]) -> None:
    """Longest-path layering: every link runs to a strictly higher layer."""
    index = {node.name: node.index for node in nodes}
    preds: list[set[int]] = [set() for _ in nodes]
    succs: list[set[int]] = [set() for _ in nodes]
    for link in links:
        preds[index[link.target]].add(index[link.source])
        succs[index[link.source]].add(index[link.target])
    indegree = [len(p) for p in preds]
    queue = sorted(i for i, degree in enumerate(indegree) if degree == 0)
    order = []
    while queue:
        node = queue.pop(0)
        order.append(node)
        for target in sorted(succs[node]):
            indegree[target] -= 1
            if indegree[target] == 0:
                queue.append(target)
                queue.sort()
    if len(order) != len(nodes):
        raise SankeyError("the graph is cyclic and the cycle could not be broken")
    for node in order:
        nodes[node].layer = 0 if not preds[node] else 1 + max(nodes[p].layer for p in preds[node])


def _values(nodes: list[Node], links: list[Link]) -> None:
    index = {node.name: node.index for node in nodes}
    flowing_in = [0.0] * len(nodes)
    flowing_out = [0.0] * len(nodes)
    for link in links:
        flowing_out[index[link.source]] += link.value
        flowing_in[index[link.target]] += link.value
    for node in nodes:
        node.value = max(flowing_in[node.index], flowing_out[node.index])


def _by_layer(nodes: list[Node]) -> list[list[Node]]:
    by_layer: dict[int, list[Node]] = {}
    for node in nodes:
        by_layer.setdefault(node.layer, []).append(node)
    return [by_layer[key] for key in sorted(by_layer)]


def _order(nodes: list[Node], links: list[Link]) -> None:
    """Order the nodes within each layer by value-weighted barycentre sweeps and keep the
    ordering with the fewest link crossings. Rewrites ``nodes`` grouped by layer, so the
    placement follows the ordering. Deterministic: ties break by node index."""
    layers = _by_layer(nodes)
    by_name = {node.name: node for node in nodes}
    index = {node.name: node.index for node in nodes}
    out_neighbours: list[list[tuple[int, float]]] = [[] for _ in nodes]
    in_neighbours: list[list[tuple[int, float]]] = [[] for _ in nodes]
    for link in links:
        out_neighbours[index[link.source]].append((index[link.target], link.value))
        in_neighbours[index[link.target]].append((index[link.source], link.value))
    pos = {node.index: rank for layer in layers for rank, node in enumerate(layer)}

    def barycentre(node: Node, neighbours: list[list[tuple[int, float]]]) -> float:
        total = sum(value for _, value in neighbours[node.index])
        if total == 0:
            return float(pos[node.index])
        return sum(pos[other] * value for other, value in neighbours[node.index]) / total

    def sort_layer(layer: list[Node], neighbours: list[list[tuple[int, float]]]) -> None:
        layer.sort(key=lambda node: (barycentre(node, neighbours), node.index))
        for rank, node in enumerate(layer):
            pos[node.index] = rank

    def crossings() -> int:
        """Link crossings between adjacent layers; links that skip a layer are not counted."""
        total = 0
        for upper, lower in itertools.pairwise(layers):
            upper_layer, lower_layer = upper[0].layer, lower[0].layer
            edges = [
                (pos[index[link.source]], pos[index[link.target]])
                for link in links
                if by_name[link.source].layer == upper_layer
                and by_name[link.target].layer == lower_layer
            ]
            for i, (a, b) in enumerate(edges):
                for c, d in edges[i + 1 :]:
                    if (a - c) * (b - d) < 0:
                        total += 1
        return total

    best = [list(layer) for layer in layers]
    best_crossings = crossings()

    def keep_if_better() -> None:
        nonlocal best, best_crossings
        found = crossings()
        if found < best_crossings:
            best, best_crossings = [list(layer) for layer in layers], found

    for layer in layers[1:]:
        sort_layer(layer, in_neighbours)
    keep_if_better()
    for _ in range(ORDER_SWEEPS):
        for layer in layers[1:]:
            sort_layer(layer, in_neighbours)
        keep_if_better()
        for layer in reversed(layers[:-1]):
            sort_layer(layer, out_neighbours)
        keep_if_better()
    nodes[:] = [node for layer in best for node in layer]


def _place(
    nodes: list[Node], links: list[Link], left: float, top: float, width: float, height: float
) -> float:
    """Set x, y and height of every node inside the plot area; returns the shared scale."""
    layers = _by_layer(nodes)
    index = {node.name: node.index for node in nodes}
    out_sum = [0.0] * len(nodes)
    in_sum = [0.0] * len(nodes)

    def side_sums(scale: float) -> None:
        for sums in (out_sum, in_sum):
            for i in range(len(nodes)):
                sums[i] = 0.0
        for link in links:
            thickness = max(link.value * scale, MIN_RIBBON)
            out_sum[index[link.source]] += thickness
            in_sum[index[link.target]] += thickness

    scale = min(
        (height - NODE_PADDING * (len(layer) - 1)) / sum(node.value for node in layer)
        for layer in layers
    )
    for _ in range(10):  # clamping can overflow a layer: shrink the scale and retry
        side_sums(scale)
        for node in nodes:
            node.height = max(
                node.value * scale, MIN_NODE_HEIGHT, out_sum[node.index], in_sum[node.index]
            )
        worst = max(
            sum(node.height for node in layer) + NODE_PADDING * (len(layer) - 1) for layer in layers
        )
        if worst <= height:
            break
        scale *= height / worst
    layer_count = len(layers)
    for layer in layers:
        total = sum(node.height for node in layer) + NODE_PADDING * (len(layer) - 1)
        cursor = top + max(0.0, (height - total) / 2)  # centre the layer vertically
        for node in layer:
            node.y = cursor
            cursor += node.height + NODE_PADDING
            node.x = (
                left + node.layer * (width - NODE_WIDTH) / (layer_count - 1)
                if layer_count > 1
                else left + (width - NODE_WIDTH) / 2
            )
    return scale


def _curve(x1: float, y1: float, x2: float, y2: float) -> list[tuple[float, float]]:
    """Sample a cubic bezier with horizontal controls at the mid x, ``CURVE_STEPS + 1`` points."""
    mx = (x1 + x2) / 2
    points = []
    for i in range(CURVE_STEPS + 1):
        t = i / CURVE_STEPS
        u = 1 - t
        x = u**3 * x1 + 3 * u * u * t * mx + 3 * u * t * t * mx + t**3 * x2
        y = u**3 * y1 + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t**3 * y2
        points.append((x, y))
    return points


def _ribbons(
    nodes: list[Node], links: list[Link], scale: float
) -> list[tuple[int, tuple[tuple[float, float], ...], float]]:
    """Stack the ribbons at each node and sample them; ribbons at a node follow the vertical
    order of the nodes on the other side, which keeps crossings minimal."""
    by_name = {node.name: node for node in nodes}
    out_links: dict[str, list[int]] = {node.name: [] for node in nodes}
    in_links: dict[str, list[int]] = {node.name: [] for node in nodes}
    for i, link in enumerate(links):
        out_links[link.source].append(i)
        in_links[link.target].append(i)
    out_top = [0.0] * len(links)
    in_top = [0.0] * len(links)
    thickness = [max(link.value * scale, MIN_RIBBON) for link in links]
    for node in nodes:
        out_links[node.name].sort(
            key=lambda i: (by_name[links[i].target].y, by_name[links[i].target].index)
        )
        in_links[node.name].sort(
            key=lambda i: (by_name[links[i].source].y, by_name[links[i].source].index)
        )
        cursor = node.y
        for i in out_links[node.name]:
            out_top[i] = cursor
            cursor += thickness[i]
        cursor = node.y
        for i in in_links[node.name]:
            in_top[i] = cursor
            cursor += thickness[i]
    ribbons = []
    for i, link in enumerate(links):
        source, target = by_name[link.source], by_name[link.target]
        x1, x2 = source.x + NODE_WIDTH, target.x
        upper = _curve(x1, out_top[i], x2, in_top[i])
        lower = _curve(x1, out_top[i] + thickness[i], x2, in_top[i] + thickness[i])
        ribbons.append((i, tuple(upper) + tuple(reversed(lower)), thickness[i]))
    return ribbons


def layout(links: list[Link], width: float, height: float, show_values: bool = True) -> Placed:
    """Lay out the flows into ``width`` x ``height`` (1/100 mm) and return nodes, ribbons and
    the primitives. Zero-value links are dropped; negative values, self links and diagrams
    beyond ``MAX_NODES``/``MAX_LINKS`` raise :class:`SankeyError`."""
    if any(link.value < 0 for link in links):
        raise SankeyError("negative flows cannot be drawn")
    links = [link for link in links if link.value > 0]
    if not links:
        raise SankeyError("no flows to draw")
    if any(link.source == link.target for link in links):
        raise SankeyError("a node cannot flow to itself")
    nodes = _nodes_of(links)
    if len(nodes) > MAX_NODES or len(links) > MAX_LINKS:
        raise SankeyError(f"too complex for a slide: {len(nodes)} nodes, {len(links)} links")
    links = _break_cycles(nodes, links)
    _layers(nodes, links)
    _values(nodes, links)
    _order(nodes, links)
    layers = _by_layer(nodes)
    last_layer = layers[-1][0].layer

    def label(node: Node) -> str:
        return f"{node.name} {node.value:g}" if show_values else node.name

    left_band = max(len(label(node)) for node in layers[0]) * CHAR_WIDTH + LABEL_GAP + MARGIN
    right_band = max(len(label(node)) for node in layers[-1]) * CHAR_WIDTH + LABEL_GAP + MARGIN
    plot_left, plot_width = left_band, width - left_band - right_band
    if plot_width < MIN_PLOT_WIDTH:
        raise SankeyError("the node names leave no room for the flows")
    scale = _place(nodes, links, plot_left, TOP_BAND, plot_width, height - TOP_BAND - BOTTOM_BAND)
    ribbons = _ribbons(nodes, links, scale)
    index = {node.name: node.index for node in nodes}
    primitives: list[Primitive] = [
        Polygon(points, series=index[links[i].source]) for i, points, _ in ribbons
    ]
    primitives += [
        Rect(node.x, node.y, NODE_WIDTH, node.height, series=node.index) for node in nodes
    ]
    for node in nodes:
        text = label(node)
        box_width = len(text) * CHAR_WIDTH
        if node.layer == 0:  # beside the first layer, right-aligned, vertically centred
            primitives.append(
                Text(
                    node.x - LABEL_GAP - box_width,
                    node.y + node.height / 2 - LABEL_HEIGHT / 2,
                    box_width,
                    LABEL_HEIGHT,
                    text,
                    "right",
                    "category",
                )
            )
        elif node.layer == last_layer:  # beside the last layer, left-aligned
            primitives.append(
                Text(
                    node.x + NODE_WIDTH + LABEL_GAP,
                    node.y + node.height / 2 - LABEL_HEIGHT / 2,
                    box_width,
                    LABEL_HEIGHT,
                    text,
                    "left",
                    "category",
                )
            )
        else:  # above a middle-layer node, on a background box so ribbons cannot spoil it
            label_y = node.y - LABEL_GAP - LABEL_HEIGHT
            primitives.append(
                Rect(node.x - 60, label_y - 20, box_width + 120, LABEL_HEIGHT + 40, BACKGROUND)
            )
            primitives.append(
                Text(
                    node.x,
                    label_y,
                    box_width,
                    LABEL_HEIGHT,
                    text,
                    "left",
                    "category",
                )
            )
    return Placed(nodes, links, ribbons, primitives, scale)
