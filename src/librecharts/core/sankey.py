"""Sankey data: parse the square matrix of the data sheet into nodes and flows (ADR 0052).

The sheet is (N + 1) x (N + 1): A1 a corner label, row headers the sources, column headers the
targets, a cell the flow from its row node to its column node. Headers are data — the node
identities — unlike the fixed-column sheets of the other kinds. The persisted ``cells``/``values``
grids of the chart state carry the matrix unchanged; this module only derives a view of it.

Validation is strict (the BoxError/BulletError pattern): every rule raises :class:`SankeyError`
with a message key from ``core/messages.py`` and a ``detail`` naming the node or cell.
"""

from __future__ import annotations

from dataclasses import dataclass

from librecharts.core.datasheet import ChartData, Series
from librecharts.core.messages import text
from librecharts.core.model import ChartState

MAX_NODES = 50  # of one Sankey chart (ADR 0052)
MAX_FLOWS = 200


class SankeyError(ValueError):
    """The Sankey sheet is malformed; ``key`` names the message, ``detail`` the node or cell."""

    def __init__(self, key: str, detail: str = "") -> None:
        super().__init__(key)
        self.key, self.detail = key, detail

    def message(self, locale: str) -> str:
        """The reason as shown to the user, in ``locale``."""
        return text(self.key, locale, detail=self.detail)


@dataclass(frozen=True, slots=True)
class Flow:
    """One flow; ``source``/``target`` are node indices, ``row``/``column`` the grid coordinates."""

    source: int
    target: int
    value: float
    row: int
    column: int


@dataclass(frozen=True, slots=True)
class SankeyData:
    """The derived view of the matrix: the declared nodes in header order and the positive flows."""

    nodes: tuple[str, ...]
    flows: tuple[Flow, ...]


def _cell(row: int, column: int) -> str:
    """The A1 address of the zero-based grid coordinate, for error details."""
    letters = ""
    rest = column + 1
    while rest:
        rest, remainder = divmod(rest - 1, 26)
        letters = chr(65 + remainder) + letters
    return f"{letters}{row + 1}"


def _blank(raw: str) -> bool:
    return not raw.strip()


def _trim(cells: tuple[tuple[str, ...], ...]) -> tuple[int, int]:
    """The row and column count of the matrix view: trailing wholly blank rows and columns dropped.

    Only trailing blanks go, so the view stays a prefix of the grid and its diagonal is still
    ``row == column``. A formula returning an empty string keeps its raw text and is not blank —
    formatted ranges below the data extend the used area (AGENTS.md), and only genuinely empty
    cells are trimmed. The persisted state is never changed.
    """
    rows = len(cells)
    columns = len(cells[0]) if cells else 0
    changed = True
    while changed:
        changed = False
        while rows > 0 and all(_blank(cells[rows - 1][c]) for c in range(columns)):
            rows -= 1
            changed = True
        while columns > 0 and all(_blank(cells[r][columns - 1]) for r in range(rows)):
            columns -= 1
            changed = True
    return rows, columns


def _cycle(count: int, flows: tuple[Flow, ...]) -> list[int] | None:
    """One concrete cycle as node indices, deterministically the first found, or None."""
    outgoing: list[list[int]] = [[] for _ in range(count)]
    for flow in flows:
        outgoing[flow.source].append(flow.target)
    state = [0] * count  # 0 = unvisited, 1 = on the path, 2 = done
    path: list[int] = []

    def visit(node: int) -> list[int] | None:
        state[node] = 1
        path.append(node)
        for target in outgoing[node]:
            if state[target] == 1:
                return [*path[path.index(target) :], target]
            if state[target] == 0:
                found = visit(target)
                if found is not None:
                    return found
        path.pop()
        state[node] = 2
        return None

    for node in range(count):
        if state[node] == 0:
            found = visit(node)
            if found is not None:
                return found
    return None


def parse(state: ChartState) -> SankeyData:
    """Read the matrix of ``state`` into nodes and flows, or raise :class:`SankeyError`."""
    row_count, column_count = _trim(state.cells)
    if row_count == 0 or column_count == 0:
        raise SankeyError("sankey_empty")
    if row_count != column_count:
        raise SankeyError("sankey_shape")
    count = row_count - 1  # without the header row and column
    if count < 2:
        raise SankeyError("sankey_shape")
    if count > MAX_NODES:
        raise SankeyError("sankey_too_many")

    cells, values = state.cells, state.values
    targets = [cells[0][c].strip() for c in range(1, column_count)]
    sources = [cells[r][0].strip() for r in range(1, row_count)]
    for index, header in enumerate(targets):
        if not header:
            raise SankeyError("sankey_headers", _cell(0, index + 1))
    for index, header in enumerate(sources):
        if not header:
            raise SankeyError("sankey_headers", _cell(index + 1, 0))
    for headers in (targets, sources):
        seen: set[str] = set()
        for header in headers:
            if header in seen:
                raise SankeyError("sankey_headers", f"duplicate {header!r}")
            seen.add(header)
    if sources != targets:
        detail = next(a + " vs " + b for a, b in zip(sources, targets, strict=True) if a != b)
        raise SankeyError("sankey_header_mismatch", detail)
    nodes = tuple(sources)

    flows: list[Flow] = []
    for r in range(1, row_count):
        for c in range(1, column_count):
            raw, value = cells[r][c], values[r][c]
            address = _cell(r, c)
            if _blank(raw):
                continue  # an empty cell carries no flow, on the diagonal too
            if value is None:
                raise SankeyError("sankey_not_a_number", address)
            if value < 0:
                raise SankeyError("sankey_negative", address)
            if value == 0:
                continue
            if r == c:
                raise SankeyError("sankey_self_link", f"{nodes[r - 1]} ({address})")
            flows.append(Flow(r - 1, c - 1, float(value), r, c))
    if not flows:
        raise SankeyError("sankey_empty")
    if len(flows) > MAX_FLOWS:
        raise SankeyError("sankey_too_many")

    touched = {flow.source for flow in flows} | {flow.target for flow in flows}
    for index, node in enumerate(nodes):
        if index not in touched:
            raise SankeyError("sankey_isolated", node)
    cycle = _cycle(count, tuple(flows))
    if cycle is not None:
        raise SankeyError("sankey_cycle", " -> ".join(nodes[i] for i in cycle))
    return SankeyData(nodes, tuple(flows))


def totals(data: SankeyData) -> tuple[float, ...]:
    """The node totals: per node the larger of its flowing in and out (ADR 0052)."""
    flowing_in = [0.0] * len(data.nodes)
    flowing_out = [0.0] * len(data.nodes)
    for flow in data.flows:
        flowing_out[flow.source] += flow.value
        flowing_in[flow.target] += flow.value
    return tuple(max(in_, out) for in_, out in zip(flowing_in, flowing_out, strict=True))


def measured_view(data: SankeyData) -> ChartData:
    """The node totals as a :class:`ChartData`: what the annotations of a Sankey chart measure.

    The node names are the categories and one series holds the totals, so an annotation picked
    on two nodes (series ``None``) reads their totals like a column total (ADR 0052).
    """
    return ChartData(data.nodes, (Series("Total", totals(data)),))
