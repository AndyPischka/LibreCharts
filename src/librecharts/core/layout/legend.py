"""The legend of a chart: what it lists, how much room it takes and how it is drawn (ADR 0053).

One legend serves every chart kind. A legend beside the plot takes its room from the chart box
(:func:`box`), so the layouts never know about it; a legend in a corner of the plot is drawn over
it, on a background of its own. :func:`draw` returns the primitives.

Entries are sized with the calibrated text metrics of ``core/hit.py`` at the chart's font size, so
entries above or below the plot wrap into rows and a column beside it fits the longest name.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from librecharts.core.candlestick import names as candle_names
from librecharts.core.datasheet import errored, parse, ranged
from librecharts.core.format import NOTHING_TO_EXPLAIN
from librecharts.core.gantt import parse_gantt
from librecharts.core.layout.mekko import fill_tag
from librecharts.core.layout.waterfall import SERIES_DECREASE, SERIES_INCREASE, SERIES_TOTAL
from librecharts.core.matrix import parse as parse_matrix
from librecharts.core.mekko import display as display_mekko
from librecharts.core.messages import text
from librecharts.core.model import ChartState, Format
from librecharts.core.primitives import (
    BACKGROUND,
    INK,
    Bubble,
    Line,
    Marker,
    Part,
    Polygon,
    Polyline,
    Primitive,
    Rect,
    Text,
)
from librecharts.core.sankey import parse as parse_sankey
from librecharts.core.scatter import parse_scatter
from librecharts.core.waterfall import parse_waterfall

SWATCH = 250.0  # the square or circle before a name
LINE_SYMBOL = 400.0  # the length of the line before a name
LINE_THICKNESS = 70.0
SWATCH_GAP = 120.0  # between a symbol and its name
ENTRY_GAP = 500.0  # between two entries of a row
ROW = 600.0  # the least height of a row
PAD = 100.0  # inside the legend's box, around its rows
SPACE = 100.0  # between a column beside the plot and the plot
CORNER = 100.0  # between a legend inside the plot and the plot's edges
MAX_COLUMN_SHARE = 0.4  # of the chart width, for a legend in a column
PT = 35.28  # 1/100 mm per point (core/hit.py)
CHAR_FACTOR = 0.6  # average character width per point of font size (core/hit.py)
LINE_FACTOR = 1.25  # line height per point of font size (core/hit.py)
SCHEME_FONT_SIZE = 10.0  # the default scheme (core/style.py); Format.font_size overrides it


@dataclass(frozen=True, slots=True)
class Entry:
    """A name and the colour it explains; ``line`` draws a line symbol whatever the format says."""

    name: str
    series: int
    line: bool = False


@dataclass(frozen=True, slots=True)
class Box:
    x: float
    y: float
    width: float
    height: float


@dataclass(frozen=True, slots=True)
class _Cell:
    """One entry at (x, y) inside the legend's box, its name ``name_width`` wide."""

    x: float
    y: float
    entry: Entry
    name_width: float


@dataclass(frozen=True, slots=True)
class _Block:
    """The legend's box before it is placed: its size, its title and its entries."""

    width: float
    height: float
    row: float
    title: tuple[float, float, float] | None  # x, y, width
    cells: tuple[_Cell, ...]


def entries(state: ChartState) -> tuple[Entry, ...]:
    """What the legend of ``state`` lists, whether it is switched on or not; empty if the chart
    has nothing to explain (or its data cannot be read)."""
    if state.kind in NOTHING_TO_EXPLAIN:
        return ()
    try:
        return tuple(_entries(state))
    except ValueError:
        return ()


def _named(names: Sequence[str]) -> list[Entry]:
    return [Entry(name or str(index + 1), index) for index, name in enumerate(names)]


def _entries(state: ChartState) -> list[Entry]:
    language = state.format.language
    if state.kind == "waterfall":
        return _waterfall_entries(state)
    if state.kind == "sankey":
        return _named(parse_sankey(state).nodes)
    if state.kind == "scatter":
        groups = parse_scatter(state).groups
        return _named(groups) if any(groups) else []
    if state.kind == "matrix":
        groups = parse_matrix(state).groups
        return _named(groups) if any(groups) else []
    if state.kind == "gantt":
        return _named(parse_gantt(state).phases)
    if state.candlestick:
        return _named(candle_names(language))
    if state.kind == "dumbbell":  # its two rows are the start and the end
        return _named([row[0].strip() for row in state.cells[1:3]])
    if state.kind == "bullet":
        return _bullet_entries(state)
    if state.kind == "mekko":
        data, _ = display_mekko(state)
        return [Entry(s.name, fill_tag(data, i)) for i, s in enumerate(data.data.series)]
    if state.range:
        data = ranged(state)[0]
    elif state.errors:
        data = errored(state)[0]
    else:
        data = parse(state)
    if state.pareto:  # its columns and its cumulative line share a colour: the symbol differs
        return [
            Entry(data.series[0].name, 0),
            Entry(text("legend_cumulative", language), 0, line=True),
        ]
    shown = data.series[:2] if state.kind == "butterfly" else data.series
    return [Entry(series.name, index) for index, series in enumerate(shown)]


def _waterfall_entries(state: ChartState) -> list[Entry]:
    """Increase, decrease and total, as far as the chart draws them."""
    found: set[int] = set()
    for step in parse_waterfall(state).steps:
        if step.is_total:
            found.add(SERIES_TOTAL)
            continue
        changes = [end - start for start, end, has in step.segments if has] or [step.change]
        found.update(SERIES_INCREASE if c >= 0 else SERIES_DECREASE for c in changes)
    order = (
        (SERIES_INCREASE, "legend_increase"),
        (SERIES_DECREASE, "legend_decrease"),
        (SERIES_TOTAL, "legend_total"),
    )
    return [
        Entry(text(key, state.format.language), series) for series, key in order if series in found
    ]


def _bullet_entries(state: ChartState) -> list[Entry]:
    """The column headers of the actual, qualitative and target values."""
    header = [cell.strip() for cell in state.cells[0]]
    rows = state.values[1:]

    def filled(column: int) -> bool:
        return column < len(header) and any(
            column < len(row) and row[column] is not None for row in rows
        )

    found = [Entry(header[1], 0)] if filled(1) else []
    if filled(4):
        found.append(Entry(header[4], 1))
    if filled(2):
        found.append(Entry(header[2], INK, line=True))
    return found


def shown(state: ChartState) -> bool:
    """Whether the chart draws its legend: switched on, and it has something to explain."""
    mode = state.format.series_names
    on = mode != "none" if state.candlestick else mode == "legend"
    return on and bool(entries(state))


def inside(fmt: Format) -> bool:
    """Whether the legend lies in a corner of the plot instead of beside it."""
    return fmt.legend.startswith("inside_")


def box(state: ChartState, width: float, height: float) -> Box:
    """The part of the chart box the layout of ``state`` may use: all of it, less a legend beside
    the plot."""
    whole = Box(0.0, 0.0, width, height)
    fmt = state.format
    if not shown(state) or inside(fmt):
        return whole
    block = _block(state, width, height)
    if fmt.legend == "top":
        return Box(0.0, block.height, width, height - block.height)
    if fmt.legend == "bottom":
        return Box(0.0, 0.0, width, height - block.height)
    taken = block.width + SPACE
    return Box(taken if fmt.legend == "left" else 0.0, 0.0, width - taken, height)


def draw(
    state: ChartState, width: float, height: float, primitives: Sequence[Primitive]
) -> list[Primitive]:
    """The legend of the chart, whose plot is drawn as ``primitives`` (in chart coordinates)."""
    if not primitives or not shown(state):
        return []
    fmt = state.format
    block = _block(state, width, height)
    x, y = _origin(fmt, block, width, height, primitives)
    out: list[Primitive] = []
    if inside(fmt):  # readable over the data it covers
        out.append(Rect(x, y, block.width, block.height, BACKGROUND))
    if fmt.legend_frame:
        right, bottom = x + block.width, y + block.height
        out += [
            Line(x, y, right, y, "axis"),
            Line(x, bottom, right, bottom, "axis"),
            Line(x, y, x, bottom, "axis"),
            Line(right, y, right, bottom, "axis"),
        ]
    line = _line_height(fmt)
    if block.title is not None:
        title_x, title_y, title_width = block.title
        out.append(
            Text(
                x + title_x,
                y + title_y + (block.row - line) / 2,
                title_width,
                line,
                fmt.legend_title,
                "left",
                "heading",
                part=Part("legend"),
            )
        )
    for cell in block.cells:
        out += _entry(fmt, cell, x + cell.x, y + cell.y, block.row, line)
    return out


def _entry(
    fmt: Format, cell: _Cell, x: float, y: float, row: float, line: float
) -> list[Primitive]:
    entry = cell.entry
    centre = y + row / 2
    if entry.line or fmt.legend_symbol == "line":
        symbol = Rect(x, centre - LINE_THICKNESS / 2, LINE_SYMBOL, LINE_THICKNESS, entry.series)
    else:
        symbol = Rect(
            x,
            centre - SWATCH / 2,
            SWATCH,
            SWATCH,
            entry.series,
            round=fmt.legend_symbol == "circle",
        )
    name = Text(
        x + symbol.width + SWATCH_GAP,
        centre - line / 2,
        cell.name_width,
        line,
        entry.name,
        "left",
        "series",
    )
    return [symbol, name]


def _origin(
    fmt: Format,
    block: _Block,
    width: float,
    height: float,
    primitives: Sequence[Primitive],
) -> tuple[float, float]:
    """Where the legend's box starts."""
    if inside(fmt):
        left, top, right, bottom = _plot_bounds(primitives, width, height)
        x = left + CORNER if fmt.legend.endswith("left") else right - CORNER - block.width
        y = top + CORNER if "_top_" in fmt.legend else bottom - CORNER - block.height
        return (
            min(max(x, 0.0), width - block.width),
            min(max(y, 0.0), height - block.height),
        )
    if fmt.legend == "top":
        return 0.0, 0.0
    if fmt.legend == "bottom":
        return 0.0, height - block.height
    x = 0.0 if fmt.legend == "left" else width - block.width
    return x, _aligned(fmt, height - block.height)


def _plot_bounds(
    primitives: Sequence[Primitive], width: float, height: float
) -> tuple[float, float, float, float]:
    """Left, top, right and bottom of what the plot draws, its texts left out."""
    xs: list[float] = []
    ys: list[float] = []
    for p in primitives:
        if isinstance(p, Rect) and p.series != BACKGROUND:
            xs += (p.x, p.x + p.width)
            ys += (p.y, p.y + p.height)
        elif isinstance(p, Line) and p.role in ("axis", "baseline", "grid"):
            xs += (p.x1, p.x2)
            ys += (p.y1, p.y2)
        elif isinstance(p, (Polyline, Polygon)):
            xs += (px for px, _ in p.points)
            ys += (py for _, py in p.points)
        elif isinstance(p, (Marker, Bubble)):
            xs.append(p.x)
            ys.append(p.y)
    if not xs:
        return 0.0, 0.0, width, height
    return min(xs), min(ys), max(xs), max(ys)


def _aligned(fmt: Format, room: float) -> float:
    return {"start": 0.0, "center": room / 2, "end": room}[fmt.legend_align]


def _line_height(fmt: Format) -> float:
    return LINE_FACTOR * (fmt.font_size or SCHEME_FONT_SIZE) * PT


def _text_width(fmt: Format, value: str) -> float:
    # two characters to spare: a short name of wide letters ("Women") must not wrap
    return (len(value) + 2) * CHAR_FACTOR * (fmt.font_size or SCHEME_FONT_SIZE) * PT


def _symbol_width(fmt: Format, entry: Entry) -> float:
    return LINE_SYMBOL if entry.line or fmt.legend_symbol == "line" else SWATCH


def _block(state: ChartState, width: float, height: float) -> _Block:
    fmt = state.format
    found = list(entries(state))
    if fmt.legend_reverse:
        found.reverse()
    row = max(ROW, _line_height(fmt) + 150.0)
    if fmt.legend in ("top", "bottom"):
        return _rows(fmt, found, width, row)
    return _column(fmt, found, width, height, row)


def _rows(fmt: Format, found: Sequence[Entry], width: float, row: float) -> _Block:
    """Entries side by side, as many rows as they need, over the whole chart width."""
    room = max(width - 2 * PAD, 0.0)
    lines: list[list[tuple[Entry, float]]] = [[]]
    used = 0.0
    for entry in found:
        symbol = _symbol_width(fmt, entry) + SWATCH_GAP
        size = min(symbol + _text_width(fmt, entry.name), room)
        if lines[-1] and used + ENTRY_GAP + size > room:
            lines.append([])
            used = 0.0
        used += size + (ENTRY_GAP if lines[-1] else 0.0)
        lines[-1].append((entry, size))
    title = None
    top = PAD
    if fmt.legend_title:
        title_width = min(_text_width(fmt, fmt.legend_title), room)
        title = (PAD + _aligned(fmt, room - title_width), top, title_width)
        top += row
    cells: list[_Cell] = []
    for number, members in enumerate(lines):
        taken = sum(size for _, size in members) + ENTRY_GAP * (len(members) - 1)
        x = PAD + _aligned(fmt, room - taken)
        for entry, size in members:
            symbol = _symbol_width(fmt, entry) + SWATCH_GAP
            cells.append(_Cell(x, top + number * row, entry, max(size - symbol, 0.0)))
            x += size + ENTRY_GAP
    return _Block(width, top + len(lines) * row + PAD, row, title, tuple(cells))


def _column(fmt: Format, found: Sequence[Entry], width: float, height: float, row: float) -> _Block:
    """One entry below the other, as wide as the longest name."""
    symbols = max(_symbol_width(fmt, entry) for entry in found) + SWATCH_GAP
    longest = max(symbols + _text_width(fmt, entry.name) for entry in found)
    title_width = _text_width(fmt, fmt.legend_title) if fmt.legend_title else 0.0
    content = min(max(longest, title_width), width * MAX_COLUMN_SHARE - 2 * PAD)
    top = PAD
    title = None
    if fmt.legend_title:
        title = (PAD, top, content)
        top += row
    fitted = min(row, max(height - top - PAD, 0.0) / len(found))
    cells = tuple(
        _Cell(PAD, top + i * fitted, entry, max(content - symbols, 0.0))
        for i, entry in enumerate(found)
    )
    return _Block(content + 2 * PAD, top + len(found) * fitted + PAD, fitted, title, cells)
