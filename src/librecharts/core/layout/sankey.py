"""Layout of Sankey charts: flows as translucent ribbons between layered nodes (ADR 0052).

Ported from the spike on branch `spike/sankey`, which proved the algorithm and the legibility
through the real renderer. The data comes parsed from ``core/sankey.py`` (nodes in header order,
positive acyclic flows); this module only lays them out. Longest-path layers, lanes for links
that skip layers, value-weighted barycentre ordering that keeps the ordering with the fewest
crossings, one global scale found by bisection, ribbons stacked by the rank of their opposite
nodes so a resize keeps their order (ADR 0007).

Labels use the calibrated metrics of ``core/hit.py`` at the chart's font size: side bands beside
the first and last layer, middle labels above their node without a background box (the label
spike showed boxes cut into ribbons and rotated labels wrap in the narrow bars).

Difference annotations (ADR 0052) measure the node totals and run as bracket arrows in lanes
*below* the plot, anchored at the node bottoms: lanes above would cross the middle-layer labels,
and below the nodes only translucent ribbons are crossed.
"""

from __future__ import annotations

import itertools
import math
from bisect import bisect_right, insort
from dataclasses import dataclass

from librecharts.core import annotations as notes
from librecharts.core.layout.column import LANE_HEIGHT, LANE_LINE_GAP
from librecharts.core.layout.common import LABEL_HEIGHT, bracket, format_value
from librecharts.core.model import Annotation, Format
from librecharts.core.primitives import LabelKey, Polygon, Primitive, Rect, Text
from librecharts.core.sankey import (
    MAX_FLOWS,
    MAX_NODES,
    SankeyData,
    SankeyError,
    measured_view,
    totals,
)

NODE_WIDTH = 500.0  # 5 mm wide node bars
NODE_PADDING = 500.0  # least vertical gap between two nodes of one layer
LANE_PADDING = 150.0  # vertical gap above a lane, which has no label
MIN_NODE_HEIGHT = 120.0  # thinner nodes are clamped (documented fallback)
MIN_RIBBON = 30.0  # 0.3 mm: thinner flows are clamped (ADR 0052)
LABEL_GAP = 80.0  # between a node and its label
MARGIN = 100.0  # between a side label and the chart edge
MIN_PLOT_WIDTH = 4000.0  # below this the side labels leave no room for the flows
CURVE_STEPS = 24  # fixed sample count per ribbon side and layer step (ADR 0007)
SCALE_STEPS = 50  # bisection steps for the scale
ORDER_SWEEPS = 6  # barycentre down/up sweeps for crossing reduction
RELAX_SWEEPS = 4  # right/left sweeps that straighten the ribbons
LANE_WEIGHT = 4.0  # a skipping link pulls its lane straighter than a node is pulled
RIBBON_TRANSPARENCY = 45  # percent, so crossing ribbons stay visible
PT = 35.28  # 1/100 mm per point (core/hit.py)
CHAR_FACTOR = 0.6  # average character width per point of font size (core/hit.py)
LINE_FACTOR = 1.25  # line height per point of font size (core/hit.py)
SCHEME_FONT_SIZE = 10.0  # the default scheme (core/style.py); Format.font_size overrides it


@dataclass(slots=True)
class Node:
    """A node bar during the layout; ``lane`` marks the invisible node of a skipping link."""

    name: str
    index: int
    layer: int = 0
    value: float = 0.0  # max(sum of in, sum of out): the node total
    x: float = 0.0
    y: float = 0.0
    height: float = 0.0
    lane: bool = False


@dataclass(frozen=True, slots=True)
class Link:
    """One flow between node names, internal to the layout."""

    source: str
    target: str
    value: float


def _layers(nodes: list[Node], links: list[Link]) -> None:
    """Longest-path layering: every link runs to a strictly higher layer. The parser refuses
    cycles; this raise is only a defence for callers that bypass it."""
    index = {node.name: node.index for node in nodes}
    preds: list[set[int]] = [set() for _ in nodes]
    succs: list[set[int]] = [set() for _ in nodes]
    for link in links:
        preds[index[link.target]].add(index[link.source])
        succs[index[link.source]].add(index[link.target])
    indegree = [len(p) for p in preds]
    queue = sorted(i for i, degree in enumerate(indegree) if degree == 0)
    order: list[int] = []
    while queue:
        node = queue.pop(0)
        order.append(node)
        for target in sorted(succs[node]):
            indegree[target] -= 1
            if indegree[target] == 0:
                queue.append(target)
                queue.sort()
    if len(order) != len(nodes):
        raise SankeyError("sankey_cycle")
    for node in order:
        nodes[node].layer = 0 if not preds[node] else 1 + max(nodes[p].layer for p in preds[node])


def _by_layer(nodes: list[Node]) -> list[list[Node]]:
    by_layer: dict[int, list[Node]] = {}
    for node in nodes:
        by_layer.setdefault(node.layer, []).append(node)
    return [by_layer[key] for key in sorted(by_layer)]


def _chains(nodes: list[Node], links: list[Link]) -> list[list[int]]:
    """The node indices each link runs through, one per layer. Appends a lane to ``nodes`` for
    every layer a link skips."""
    index = {node.name: node.index for node in nodes}
    chains: list[list[int]] = []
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


def _gaps(layer: list[Node], node_padding: float) -> list[float]:
    """The gap above each node of a layer: room for a label above a node, less above a lane."""
    return [
        0.0 if rank == 0 else LANE_PADDING if node.lane else node_padding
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
    node_padding: float,
) -> float:
    """Set x, y and height of every node inside the plot area; returns the shared scale: the
    largest at which every layer fits, minimum heights included."""
    count = sum(len(layer) for layer in layers)
    padding = [sum(_gaps(layer, node_padding)) for layer in layers]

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
        raise SankeyError("sankey_too_small")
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
        for node, gap in zip(layer, _gaps(layer, node_padding), strict=True):
            node.y = cursor + gap
            cursor = node.y + node.height
            node.x = left + node.layer * (width - NODE_WIDTH) / (len(layers) - 1)
    return scale


def _isotonic(wanted: list[float], weights: list[float]) -> list[float]:
    """The non-decreasing sequence closest to ``wanted`` in weighted least squares."""
    blocks: list[tuple[float, float, int]] = []  # mean, weight, length
    for value, weight in zip(wanted, weights, strict=True):
        length = 1
        while blocks and blocks[-1][0] >= value:
            mean, other, size = blocks.pop()
            value = (value * weight + mean * other) / (weight + other)
            weight, length = weight + other, length + size
        blocks.append((value, weight, length))
    return [mean for mean, _, size in blocks for _ in range(size)]


def _relax(
    layers: list[list[Node]],
    links: list[Link],
    chains: list[list[int]],
    scale: float,
    top: float,
    height: float,
    node_padding: float,
) -> None:
    """Move nodes up and down, keeping their order and gaps, so that the ribbons run as straight
    as they can. Each layer is moved to the value-weighted positions that would straighten its
    ribbons on one side; sweeps go left to right and back."""
    by_index = {node.index: node for layer in layers for node in layer}
    rank = {node.index: r for layer in layers for r, node in enumerate(layer)}
    offsets = _offsets(links, chains, rank, scale)
    thickness = [max(link.value * scale, MIN_RIBBON) for link in links]
    before: dict[int, list[tuple[int, int]]] = {index: [] for index in by_index}
    after: dict[int, list[tuple[int, int]]] = {index: [] for index in by_index}
    for i, chain in enumerate(chains):
        for start, end in itertools.pairwise(chain):
            after[start].append((end, i))
            before[end].append((start, i))

    def straighten(layer: list[Node], sides: dict[int, list[tuple[int, int]]]) -> None:
        own, other = (1, 0) if sides is before else (0, 1)  # which end of a ribbon is mine
        above = 0.0  # the room the nodes above take up
        wanted: list[float] = []
        weights: list[float] = []
        taken: list[float] = []
        for node, gap in zip(layer, _gaps(layer, node_padding), strict=True):
            above += gap
            taken.append(above)
            total = sum(thickness[i] for _, i in sides[node.index])
            target = node.y
            if total:
                target = (
                    sum(
                        (by_index[n].y + offsets[other][n, i] - offsets[own][node.index, i])
                        * thickness[i]
                        for n, i in sides[node.index]
                    )
                    / total
                )
            wanted.append(target - above)
            weights.append((total or MIN_RIBBON) * (LANE_WEIGHT if node.lane else 1.0))
            above += node.height
        highest = top + height - above
        for node, room, start in zip(layer, taken, _isotonic(wanted, weights), strict=True):
            node.y = min(max(start, top), highest) + room

    for _ in range(RELAX_SWEEPS):
        for layer in layers[1:]:
            straighten(layer, before)
        for layer in reversed(layers[:-1]):
            straighten(layer, after)


def _offsets(
    links: list[Link], chains: list[list[int]], rank: dict[int, int], scale: float
) -> tuple[dict[tuple[int, int], float], dict[tuple[int, int], float]]:
    """How far below the top of its node each ribbon leaves (first) and arrives (second), by
    (node, link). Ribbons at a node follow the rank of the nodes they run to in the neighbouring
    layer: that keeps crossings minimal and, unlike a comparison of positions, does not depend on
    the size."""
    outgoing: dict[int, list[tuple[int, int]]] = {index: [] for index in rank}
    incoming: dict[int, list[tuple[int, int]]] = {index: [] for index in rank}
    for i, chain in enumerate(chains):
        for start, end in itertools.pairwise(chain):
            outgoing[start].append((rank[end], i))
            incoming[end].append((rank[start], i))
    thickness = [max(link.value * scale, MIN_RIBBON) for link in links]

    def stacked(sides: dict[int, list[tuple[int, int]]]) -> dict[tuple[int, int], float]:
        found: dict[tuple[int, int], float] = {}
        for index, ribbons in sides.items():
            cursor = 0.0
            for _, i in sorted(ribbons):
                found[index, i] = cursor
                cursor += thickness[i]
        return found

    return stacked(outgoing), stacked(incoming)


def _curve(x1: float, y1: float, x2: float, y2: float) -> list[tuple[float, float]]:
    """Sample a cubic bezier with horizontal controls at the mid x, ``CURVE_STEPS + 1`` points."""
    mx = (x1 + x2) / 2
    points: list[tuple[float, float]] = []
    for i in range(CURVE_STEPS + 1):
        t = i / CURVE_STEPS
        u = 1 - t
        x = u**3 * x1 + 3 * u * u * t * mx + 3 * u * t * t * mx + t**3 * x2
        y = u**3 * y1 + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t**3 * y2
        points.append((x, y))
    return points


def _ribbons(
    layers: list[list[Node]], links: list[Link], chains: list[list[int]], scale: float
) -> list[tuple[tuple[tuple[float, float], ...], float]]:
    """Each link's ribbon sampled along its lanes, as outline points and thickness."""
    by_index = {node.index: node for layer in layers for node in layer}
    rank = {node.index: r for layer in layers for r, node in enumerate(layer)}
    leaving, arriving = _offsets(links, chains, rank, scale)
    ribbons: list[tuple[tuple[tuple[float, float], ...], float]] = []
    for i, (link, chain) in enumerate(zip(links, chains, strict=True)):
        thickness = max(link.value * scale, MIN_RIBBON)
        upper: list[tuple[float, float]] = []
        for start, end in itertools.pairwise(chain):
            x1, x2 = by_index[start].x + NODE_WIDTH, by_index[end].x
            y1 = by_index[start].y + leaving[start, i]
            y2 = by_index[end].y + arriving[end, i]
            upper += _curve(x1, y1, x2, y2)
        lower = [(x, y + thickness) for x, y in reversed(upper)]
        ribbons.append(((*upper, *lower), thickness))
    return ribbons


def _height_at(points: list[tuple[float, float]], x: float) -> float:
    """The y of the sampled curve ``points`` (ascending x) at ``x``."""
    for (x1, y1), (x2, y2) in itertools.pairwise(points):
        if x2 >= x > x1:
            return y1 + (y2 - y1) * (x - x1) / (x2 - x1)
    return points[0][1] if x <= points[0][0] else points[-1][1]


def _flow_labels(
    data: SankeyData,
    ribbons: list[tuple[tuple[tuple[float, float], ...], float]],
    fmt: Format,
    char: float,
    line: float,
) -> list[Primitive]:
    """The value of each flow, inside the end of its ribbon.

    Every flow has a label, so that a resize keeps the structure; it is hidden where a node
    already says the same value and where the ribbon is too thin for the text.
    """
    found: list[Primitive] = []
    node_totals = totals(data)
    for flow, (points, thickness) in zip(data.flows, ribbons, strict=True):
        upper = list(points[: len(points) // 2])
        value = format_value(flow.value, fmt)
        width = len(value) * char
        right = upper[-1][0] - LABEL_GAP
        centre = _height_at(upper, right - width / 2) + thickness / 2
        repeated = any(
            math.isclose(flow.value, node_totals[node]) for node in (flow.source, flow.target)
        )
        room = upper[-1][0] - upper[-CURVE_STEPS - 1][0] - 2 * LABEL_GAP
        found.append(
            Text(
                right - width,
                centre - line / 2,
                width,
                line,
                value,
                "right",
                "value",
                key=LabelKey("value", flow.target, flow.source),
                hidden=repeated or thickness < line or width > room,
            )
        )
    return found


def layout_sankey(
    data: SankeyData,
    width: float,
    height: float,
    fmt: Format,
    annotations: tuple[Annotation, ...] = (),
) -> tuple[Primitive, ...]:
    """Lay the parsed flows out into ``width`` x ``height`` (1/100 mm) and return the primitives.

    Difference annotations measure the node totals and run as bracket arrows in lanes below the
    plot, one lane per arrow, the first one closest to the plot; the lanes shrink the plot.

    Raises :class:`SankeyError` with ``sankey_too_small`` when the size leaves no room for the
    nodes or the node names; the parser has already refused malformed data.
    """
    font_size = fmt.font_size or SCHEME_FONT_SIZE
    char = CHAR_FACTOR * font_size * PT  # calibrated label metrics (core/hit.py)
    line = LINE_FACTOR * font_size * PT
    node_padding = max(NODE_PADDING, line + 2 * LABEL_GAP)
    top_band = line + LABEL_GAP + MARGIN
    nodes = [Node(name, index) for index, name in enumerate(data.nodes)]
    if len(nodes) > MAX_NODES or len(data.flows) > MAX_FLOWS:
        raise SankeyError("sankey_too_many")
    for node, total in zip(nodes, totals(data), strict=True):
        node.value = total
    links = [Link(data.nodes[f.source], data.nodes[f.target], f.value) for f in data.flows]
    _layers(nodes, links)
    all_nodes = list(nodes)
    chains = _chains(all_nodes, links)
    layers = _order(all_nodes, links, chains)
    shown = [node for layer in layers for node in layer if not node.lane]
    last_layer = len(layers) - 1
    view = measured_view(data)
    bracket_arrows, level_arrows = notes.arrows(annotations, view, "sankey")
    arrows = bracket_arrows + level_arrows  # a Sankey draws every difference as a bracket
    lanes = len(arrows) * LANE_HEIGHT

    def label(node: Node) -> str:
        return f"{node.name} {format_value(node.value, fmt)}"

    left_band = max(len(label(node)) for node in layers[0]) * char + LABEL_GAP + MARGIN
    right_band = max(len(label(node)) for node in layers[-1]) * char + LABEL_GAP + MARGIN
    plot_left, plot_width = left_band, width - left_band - right_band
    if plot_width < MIN_PLOT_WIDTH:
        raise SankeyError("sankey_too_small")
    plot_height = height - top_band - MARGIN - lanes
    scale = _place(
        layers, links, chains, plot_left, top_band, plot_width, plot_height, node_padding
    )
    _relax(layers, links, chains, scale, top_band, plot_height, node_padding)
    ribbons = _ribbons(layers, links, chains, scale)
    index = {node.name: node.index for node in shown}
    primitives: list[Primitive] = [
        Polygon(points, series=index[link.source], transparency=RIBBON_TRANSPARENCY)
        for link, (points, _) in zip(links, ribbons, strict=True)
    ]
    primitives += [
        Rect(node.x, node.y, NODE_WIDTH, node.height, series=node.index) for node in shown
    ]
    for node in shown:
        text = label(node)
        box_width = len(text) * char
        if node.layer == 0:  # beside the first layer, right-aligned, vertically centred
            primitives.append(
                Text(
                    node.x - LABEL_GAP - box_width,
                    node.y + node.height / 2 - line / 2,
                    box_width,
                    line,
                    text,
                    "right",
                    "category",
                )
            )
        elif node.layer == last_layer:  # beside the last layer, left-aligned
            primitives.append(
                Text(
                    node.x + NODE_WIDTH + LABEL_GAP,
                    node.y + node.height / 2 - line / 2,
                    box_width,
                    line,
                    text,
                    "left",
                    "category",
                )
            )
        else:  # above a middle-layer node, directly on the translucent ribbons (label spike)
            primitives.append(
                Text(
                    node.x,
                    node.y - LABEL_GAP - line,
                    box_width,
                    line,
                    text,
                    "left",
                    "category",
                )
            )
    if fmt.flow_values:
        primitives += _flow_labels(data, ribbons, fmt, char, line)
    by_index = {node.index: node for node in shown}
    plot_bottom = height - MARGIN - lanes
    for lane, arrow in enumerate(arrows):
        start, end = by_index[arrow.start], by_index[arrow.end]
        line_y = plot_bottom + LABEL_HEIGHT + LANE_LINE_GAP + lane * LANE_HEIGHT
        primitives.extend(
            bracket(
                (start.x + NODE_WIDTH / 2, start.y + start.height + LABEL_GAP),
                (end.x + NODE_WIDTH / 2, end.y + end.height + LABEL_GAP),
                line_y,
                notes.label(arrow, view, separator=fmt.separator),
            )
        )
    return tuple(primitives)


def sankey_at(
    data: SankeyData,
    width: float,
    height: float,
    annotations: tuple[Annotation, ...],
    x: float,
    y: float,
    fmt: Format,
) -> tuple[int, int | None] | None:
    """The node at chart point (x, y) as a pick target (its index, no series), or ``None``.

    Only the node bars are targets: a click on a ribbon or a label hits nothing, so an arrow
    always connects two node totals. A chart too small to lay out has no targets.
    """
    try:
        primitives = layout_sankey(data, width, height, fmt, annotations)
    except SankeyError:
        return None
    for primitive in primitives:
        if (
            isinstance(primitive, Rect)
            and primitive.x <= x <= primitive.x + primitive.width
            and primitive.y <= y <= primitive.y + primitive.height
        ):
            return primitive.series, None
    return None
