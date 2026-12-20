"""Coloured regions behind the points of a scatter chart (M35, ADR 0049).

A region is decoration in data coordinates, like an annotation: it never changes the axes and is
clipped to them. An edge without a value reaches to the edge of the plot. A grid of regions (a heat
map, a risk matrix) is made in one step and consists of ordinary regions afterwards.
"""

from __future__ import annotations

from dataclasses import replace
from urllib.parse import parse_qs

from librecharts.core.datasheet import number_text
from librecharts.core.layout.scatter import scatter_axes
from librecharts.core.messages import text
from librecharts.core.model import MAX_REGIONS, ChartState, Region
from librecharts.core.scale import Axis
from librecharts.core.scatter import parse_scatter

EDGES = ("x1", "x2", "y1", "y2")
MAX_SIDE = 10  # columns or rows of a grid
LISTED = 20  # the menu and the sidebar list at most this many regions


class RegionError(ValueError):
    """Arguments no region can be made of; ``key`` is the message that says why."""

    def __init__(self, key: str) -> None:
        super().__init__(key)
        self.key = key


def changed(state: ChartState, query: str, command: str) -> ChartState:
    """``state`` after the region command ``command`` with the arguments in ``query``.

    ``AddRegion`` takes the edges ``x1``, ``x2``, ``y1`` and ``y2`` (empty or missing: open), a
    palette entry ``color``, a ``text`` and, for a grid, ``columns`` and ``rows``. ``EditRegion``
    takes an ``index`` and what changes, ``RemoveRegion`` an ``index``, ``RemoveRegions`` nothing.
    Raises :class:`RegionError` for invalid arguments.
    """
    if state.kind != "scatter":
        raise RegionError("option_unsupported")
    args = {key: values[-1] for key, values in parse_qs(query, keep_blank_values=True).items()}
    if command == "RemoveRegions":
        return replace(state, regions=())
    if command == "AddRegion":
        region = _region(Region(), args)
        columns, rows = _count(args, "columns"), _count(args, "rows")
        added = _grid(state, region, columns, rows) if columns * rows > 1 else (region,)
        if len(state.regions) + len(added) > MAX_REGIONS:
            raise RegionError("region_too_many")
        return replace(state, regions=(*state.regions, *added))
    index = index_of(state, args.get("index", ""))
    if command == "RemoveRegion":
        kept = tuple(region for i, region in enumerate(state.regions) if i != index)
        return replace(state, regions=kept)
    if command != "EditRegion":
        raise ValueError(f"unknown region command: {command!r}")
    region = _region(state.regions[index], args)
    return replace(
        state,
        regions=tuple(region if i == index else other for i, other in enumerate(state.regions)),
    )


def index_of(state: ChartState, value: str) -> int:
    """``value`` as the index of a region of ``state``."""
    if not value.isascii() or not value.isdigit() or int(value) >= len(state.regions):
        raise RegionError("region_missing")
    return int(value)


def title(region: Region, index: int, locale: str) -> str:
    """How menus and the sidebar call a region: its text, else its number."""
    return region.text or text("region_number", locale, number=str(index + 1))


def edge_text(value: float | None, separator: str) -> str:
    """An edge as the dialog shows it; empty for an open one."""
    return "" if value is None else number_text(value).replace(".", separator)


def _region(base: Region, args: dict[str, str]) -> Region:
    edges = {name: _number(args[name]) if name in args else getattr(base, name) for name in EDGES}
    for low, high in (("x1", "x2"), ("y1", "y2")):
        first, last = edges[low], edges[high]
        if first is not None and last is not None and first >= last:
            raise RegionError("region_order")
    try:
        colour = int(args["color"]) if "color" in args else base.color
        return Region(**edges, color=colour, text=args.get("text", base.text).strip())
    except ValueError as exc:
        raise RegionError("region_invalid") from exc


def _number(value: str) -> float | None:
    value = value.strip()
    if not value:
        return None
    try:
        number = float(value.replace(",", "."))
        Region(x1=number)  # rejects infinity and the like
    except ValueError as exc:
        raise RegionError("region_not_a_number") from exc
    return number


def _count(args: dict[str, str], name: str) -> int:
    value = args.get(name, "").strip() or "1"
    if not value.isascii() or not value.isdigit() or not 1 <= int(value) <= MAX_SIDE:
        raise RegionError("region_grid_size")
    return int(value)


def _grid(state: ChartState, region: Region, columns: int, rows: int) -> tuple[Region, ...]:
    """``region`` divided into equal cells, row by row from the bottom left.

    The outer cells keep open edges open. The colours start at the region's own and move on with
    every column and row, so the cells on a falling diagonal share one, like in a risk matrix.
    """
    data = parse_scatter(state)
    if not data.points:
        raise RegionError("region_no_points")
    try:
        x_axis, y_axis = scatter_axes(data, state.format, state.annotations, state.trends)
        xs = _splits(x_axis, region.x1, region.x2, columns)
        ys = _splits(y_axis, region.y1, region.y2, rows)
        return tuple(
            Region(xs[c], xs[c + 1], ys[r], ys[r + 1], region.color + c + r, region.text)
            for r in range(rows)
            for c in range(columns)
        )
    except ValueError as exc:  # an open edge beyond the other one
        raise RegionError("region_order") from exc


def _splits(axis: Axis, low: float | None, high: float | None, count: int) -> list[float | None]:
    """The edges of ``count`` cells that look equally long on ``axis``."""
    first = axis.minimum if low is None else low
    last = axis.maximum if high is None else high
    if first >= last or (axis.scale == "log" and first <= 0):
        raise ValueError("no room for a grid")
    if axis.scale == "log":
        inner = [first * (last / first) ** (i / count) for i in range(1, count)]
    else:
        inner = [first + (last - first) * i / count for i in range(1, count)]
    return [low, *(float(f"{value:.6g}") for value in inner), high]
