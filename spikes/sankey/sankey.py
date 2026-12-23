"""Sankey layout spike (M31 research, topic 1 of docs/plans/research-flow-hierarchy-motion.md).

Prototype, not part of the extension: no chart state, no persistence, no UNO. The question of
the spike is whether a useful flow diagram can be laid out with the *existing* primitive set,
so the layout emits ``Rect`` (nodes), ``Polygon`` (link ribbons) and ``Text`` (labels) from
``librecharts.core.primitives`` and nothing else.

The layout is a pure, deterministic function of the links and the size: longest-path layering,
value-weighted barycentre ordering that keeps the sweep with the fewest crossings, node heights
by flow, ribbons as sampled bezier bands. A link that skips layers gets a lane (an invisible
node) in every layer it passes, so its ribbon runs between the nodes and never behind them. The
primitive structure and every order depend only on the data, never on the size (ADR 0007).

Labels: beside the nodes of the first and last layer (in reserved side bands), above the nodes
of the middle layers. Known limitation, recorded in the finding: a very long name in a middle
layer can overflow the chart edge, because the label box is estimated from the character count.

Units are 1/100 mm like the rest of core/, origin top-left, y downwards.
"""

from __future__ import annotations

import itertools
import math
from bisect import bisect_right, insort
from dataclasses import dataclass

from librecharts.core.layout.common import format_value
from librecharts.core.primitives import BACKGROUND, Polygon, Primitive, Rect, Text

NODE_WIDTH = 500.0  # 5 mm wide node bars
NODE_PADDING = 500.0  # vertical gap between two nodes of one layer; fits one label line
LANE_PADDING = 150.0  # vertical gap above a lane, which has no label
MIN_NODE_HEIGHT = 120.0  # thinner nodes are clamped (documented fallback)
MIN_RIBBON = 30.0  # thinner flows are clamped to this thickness (documented fallback)
LABEL_HEIGHT = 320.0  # about 9 pt
LABEL_GAP = 80.0  # between a node and its label
TOP_BAND = 600.0  # room above the plot for a calibrated 10 pt label line (441) plus the gap
BOTTOM_BAND = 100.0
MARGIN = 100.0  # between a side label and the chart edge
MIN_PLOT_WIDTH = 4000.0  # below this the side labels leave no room for the flows
CURVE_STEPS = 8  # fixed sample count per ribbon side: structure independent of size
MAX_NODES = 50  # beyond this the diagram is "too complex" for a slide
MAX_LINKS = 200
SCALE_STEPS = 50  # bisection steps for the scale
ORDER_SWEEPS = 6  # barycentre down/up sweeps for crossing reduction
CHAR_WIDTH = 170.0  # estimated average character width at LABEL_HEIGHT, for label boxes


class SankeyError(ValueError):
    """The data cannot be laid out: invalid flows, cycles, too many nodes or links for the size."""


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
    lane: bool = False  # invisible: keeps room for a link that skips this layer


@dataclass
class Placed:
    """The layout result: placed nodes, ribbons and the primitives a renderer would draw."""

    nodes: list[Node]  # without the lanes
    links: list[Link]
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


def example_links_with_skips() -> list[Link]:
    """The gate example plus two links that skip layers."""
    return [*example_links(), Link("Coal", "Losses", 12), Link("Gas", "Services", 8)]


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


def _cycle(nodes: list[Node], preds: list[set[int]], remaining: set[int]) -> list[str]:
    """The node names of one cycle among ``remaining``, each of which has a predecessor there."""
    path = [min(remaining)]
    while True:
        previous = min(preds[path[-1]] & remaining)
        if previous in path:
            cycle = path[path.index(previous) :][::-1]  # walked against the flow: turn it round
            start = cycle.index(min(cycle))
            cycle = cycle[start:] + cycle[: start + 1]
            return [nodes[i].name for i in cycle]
        path.append(previous)


def _layers(nodes: list[Node], links: list[Link]) -> None:
    """Longest-path layering: every link runs to a strictly higher layer. Cycles are refused:
    reversing a link would misstate its direction and the totals of its nodes."""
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
        cycle = _cycle(nodes, preds, set(range(len(nodes))) - set(order))
        raise SankeyError(f"the flows form a cycle: {' -> '.join(cycle)}")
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


def _chains(nodes: list[Node], links: list[Link]) -> list[list[int]]:
    """The node indices each link runs through, one per layer. Appends a lane to ``nodes`` for
    every layer a link skips."""
    index = {node.name: node.index for node in nodes}
    chains = []
    for link in links:
        source, target = nodes[index[link.source]], nodes[index[link.target]]
        chain = [source.index]
        for layer in range(source.layer + 1, target.layer):
            lane = Node("", len(nodes), layer, link.value, lane=True)
            nodes.append(lane)
            chain.append(lane.index)
        chains.append([*chain, target.index])
    return chains


def _inversions(edges: list[tuple[int, int]]) -> int:
    """How many pairs of edges between two layers cross; edges sharing an end do not."""
    total = 0
    seen: list[int] = []
    for _, end in sorted(edges):
        total += len(seen) - bisect_right(seen, end)
        insort(seen, end)
    return total


def _order(nodes: list[Node], links: list[Link], chains: list[list[int]]) -> list[list[Node]]:
    """Order the nodes and lanes within each layer by value-weighted barycentre sweeps and return
    the layers of the ordering with the fewest link crossings. Deterministic: ties break by node
    index."""
    layers = _by_layer(nodes)
    out_neighbours: list[list[tuple[int, float]]] = [[] for _ in nodes]
    in_neighbours: list[list[tuple[int, float]]] = [[] for _ in nodes]
    segments: list[list[tuple[int, int]]] = [[] for _ in layers]  # by the layer they start in
    for link, chain in zip(links, chains, strict=True):
        for start, end in itertools.pairwise(chain):
            out_neighbours[start].append((end, link.value))
            in_neighbours[end].append((start, link.value))
            segments[nodes[start].layer].append((start, end))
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
        return sum(_inversions([(pos[a], pos[b]) for a, b in pairs]) for pairs in segments)

    best = [list(layer) for layer in layers]
    best_crossings = crossings()

    def keep_if_better() -> None:
        nonlocal best, best_crossings
        found = crossings()
        if found < best_crossings:
            best, best_crossings = [list(layer) for layer in layers], found

    for _ in range(ORDER_SWEEPS):
        for layer in layers[1:]:
            sort_layer(layer, in_neighbours)
        keep_if_better()
        for layer in reversed(layers[:-1]):
            sort_layer(layer, out_neighbours)
        keep_if_better()
    return best


def _gaps(layer: list[Node]) -> list[float]:
    """The gap above each node of a layer: room for a label above a node, less above a lane."""
    return [
        0.0 if rank == 0 else LANE_PADDING if node.lane else NODE_PADDING
        for rank, node in enumerate(layer)
    ]


def _place(
    layers: list[list[Node]],
    links: list[Link],
    chains: list[list[int]],
    left: float,
    top: float,
    width: float,
    height: float,
) -> float:
    """Set x, y and height of every node inside the plot area; returns the shared scale: the
    largest at which every layer fits, minimum heights included."""
    count = sum(len(layer) for layer in layers)
    padding = [sum(_gaps(layer)) for layer in layers]

    def set_heights(scale: float) -> bool:
        """Size the nodes for ``scale``; whether every layer fits into the plot."""
        out_sum, in_sum = [0.0] * count, [0.0] * count
        for link, chain in zip(links, chains, strict=True):
            thickness = max(link.value * scale, MIN_RIBBON)
            for start, end in itertools.pairwise(chain):
                out_sum[start] += thickness
                in_sum[end] += thickness
        for node in itertools.chain.from_iterable(layers):
            flow = max(out_sum[node.index], in_sum[node.index])
            node.height = flow if node.lane else max(flow, MIN_NODE_HEIGHT)
        return all(
            sum(node.height for node in layer) + gaps <= height
            for layer, gaps in zip(layers, padding, strict=True)
        )

    if not set_heights(0.0):
        raise SankeyError("too many nodes or flows in one layer for this height")
    scale, too_large = 0.0, height / max(sum(node.value for node in layer) for layer in layers)
    if set_heights(too_large):  # one node per layer: it fills the plot exactly
        scale = too_large
    else:
        for _ in range(SCALE_STEPS):
            middle = (scale + too_large) / 2
            if set_heights(middle):
                scale = middle
            else:
                too_large = middle
        set_heights(scale)
    for layer, gaps in zip(layers, padding, strict=True):
        total = sum(node.height for node in layer) + gaps
        cursor = top + max(0.0, (height - total) / 2)  # centre the layer vertically
        for node, gap in zip(layer, _gaps(layer), strict=True):
            node.y = cursor + gap
            cursor = node.y + node.height
            node.x = left + node.layer * (width - NODE_WIDTH) / (len(layers) - 1)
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
    layers: list[list[Node]], links: list[Link], chains: list[list[int]], scale: float
) -> list[tuple[int, tuple[tuple[float, float], ...], float]]:
    """Stack the ribbons at each node and sample them along their lanes. Ribbons at a node follow
    the rank of the nodes they run to in the neighbouring layer: that keeps crossings minimal and,
    unlike a comparison of positions, does not depend on the size."""
    by_index = {node.index: node for layer in layers for node in layer}
    rank = {node.index: r for layer in layers for r, node in enumerate(layer)}
    outgoing: dict[int, list[tuple[int, int]]] = {index: [] for index in by_index}
    incoming: dict[int, list[tuple[int, int]]] = {index: [] for index in by_index}
    for i, chain in enumerate(chains):
        for start, end in itertools.pairwise(chain):
            outgoing[start].append((rank[end], i))
            incoming[end].append((rank[start], i))
    thickness = [max(link.value * scale, MIN_RIBBON) for link in links]

    def tops(sides: dict[int, list[tuple[int, int]]]) -> dict[tuple[int, int], float]:
        """The upper edge of each ribbon at each node, by (node, link)."""
        found = {}
        for index, stacked in sides.items():
            cursor = by_index[index].y
            for _, i in sorted(stacked):
                found[index, i] = cursor
                cursor += thickness[i]
        return found

    out_top, in_top = tops(outgoing), tops(incoming)
    ribbons = []
    for i, chain in enumerate(chains):
        upper: list[tuple[float, float]] = []
        for start, end in itertools.pairwise(chain):
            x1, x2 = by_index[start].x + NODE_WIDTH, by_index[end].x
            upper += _curve(x1, out_top[start, i], x2, in_top[end, i])
        lower = [(x, y + thickness[i]) for x, y in reversed(upper)]
        ribbons.append((i, (*upper, *lower), thickness[i]))
    return ribbons


def layout(
    links: list[Link],
    width: float,
    height: float,
    show_values: bool = True,
    char_width: float = CHAR_WIDTH,
) -> Placed:
    """Lay out the flows into ``width`` x ``height`` (1/100 mm) and return nodes, ribbons and
    the primitives. Zero-value links are dropped; negative or non-finite values, self links,
    cycles, diagrams beyond ``MAX_NODES``/``MAX_LINKS`` and sizes without room for the nodes raise
    :class:`SankeyError`. ``char_width`` is the estimated character width for the label boxes and
    the side bands; the label spike passes the calibrated width of core/hit.py."""
    if not all(math.isfinite(link.value) for link in links):
        raise SankeyError("a flow must be a finite number")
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
    _layers(nodes, links)
    _values(nodes, links)
    all_nodes = list(nodes)
    chains = _chains(all_nodes, links)
    layers = _order(all_nodes, links, chains)
    nodes = [node for layer in layers for node in layer if not node.lane]
    last_layer = len(layers) - 1

    def label(node: Node) -> str:
        return f"{node.name} {format_value(node.value)}" if show_values else node.name

    left_band = max(len(label(node)) for node in layers[0]) * char_width + LABEL_GAP + MARGIN
    right_band = max(len(label(node)) for node in layers[-1]) * char_width + LABEL_GAP + MARGIN
    plot_left, plot_width = left_band, width - left_band - right_band
    if plot_width < MIN_PLOT_WIDTH:
        raise SankeyError("the node names leave no room for the flows")
    plot_height = height - TOP_BAND - BOTTOM_BAND
    scale = _place(layers, links, chains, plot_left, TOP_BAND, plot_width, plot_height)
    ribbons = _ribbons(layers, links, chains, scale)
    index = {node.name: node.index for node in nodes}
    primitives: list[Primitive] = [
        Polygon(points, series=index[links[i].source]) for i, points, _ in ribbons
    ]
    primitives += [
        Rect(node.x, node.y, NODE_WIDTH, node.height, series=node.index) for node in nodes
    ]
    for node in nodes:
        text = label(node)
        box_width = len(text) * char_width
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
