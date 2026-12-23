"""Alternative text of a chart, generated from its data (M20, ADR 0030).

Screen readers and the PDF/PPTX export read a shape's title and description. Every chart group gets
both: the title names the chart type, the description lists the data in reading order, formatted
like the chart's labels and in the chart's own language. Pure Python, no UNO.
"""

from __future__ import annotations

from librecharts.core.datasheet import ChartData, parse
from librecharts.core.gantt import parse_gantt
from librecharts.core.layout.common import format_value
from librecharts.core.layout.scatter import scatter_axes
from librecharts.core.mekko import display as display_mekko
from librecharts.core.messages import text
from librecharts.core.model import ChartState, Format
from librecharts.core.sankey import SankeyError
from librecharts.core.sankey import parse as parse_sankey
from librecharts.core.scatter import parse_scatter
from librecharts.core.timescale import format_date
from librecharts.core.waterfall import parse_waterfall

MAX_DESCRIPTION = 4000  # characters; a longer description is cut with an ellipsis
ELLIPSIS = "…"


def kind_key(state: ChartState) -> str:
    """The message key suffix naming the chart type and variant (``column_percent``, ``bubble``)."""
    kind = state.kind
    if state.pareto:
        return "pareto"
    if state.candlestick:
        return "candlestick"
    if kind == "mekko" and not state.percent:
        return "mekko_units"
    if kind in ("column", "bar", "area") and state.percent:
        return kind + "_percent"
    if kind == "column" and state.lines:
        return "column_lines"
    if kind == "pie" and state.doughnut:
        return "doughnut"
    if kind == "pie" and (state.gauge or state.concentric):
        return "gauge" if state.gauge else "concentric"
    if kind == "scatter" and parse_scatter(state).bubbles:
        return "bubble"
    return kind


def title(state: ChartState) -> str:
    """The chart's alternative title: its type, e.g. ``Column chart (100 %)``."""
    return text(f"kind_{kind_key(state)}", state.format.language)


def description(state: ChartState) -> str:
    """The chart's data as sentences, in the chart's language and number format."""
    language = state.format.language
    kind = title(state)
    if state.kind == "waterfall":
        lines = _waterfall(state, kind)
    elif state.kind == "scatter":
        lines = _scatter(state, kind)
    elif state.kind == "gantt":
        lines = _gantt(state, kind)
    elif state.kind == "mekko":
        # what you see: the displayed series, with small ones combined into *Other* (M34)
        lines = _series(display_mekko(state)[0].data, state, kind)
    elif state.kind == "sankey":
        lines = _sankey(state, kind)
    else:
        lines = _series(parse(state), state, kind)
    if lines is None:
        return text("alt_no_data", language, kind=kind)
    if state.format.axis_title:
        lines.append(text("alt_axis", language, title=state.format.axis_title))
    if state.secondary and state.format.secondary_title:
        lines.append(text("alt_secondary_axis", language, title=state.format.secondary_title))
    for trend in state.trends:
        lines.append(
            text(
                "alt_trend",
                language,
                series=str(trend.series + 1),
                kind=text(f"trend_{trend.kind}", language),
            )
        )
    lines += _regions(state)
    if state.source:
        lines.append(text("alt_source", language, source=state.source))
    for note in state.notes:
        lines.append(text("alt_note", language, text=note.text))
    return _cut(" ".join(lines))


def _series(data: ChartData, state: ChartState, kind: str) -> list[str] | None:
    if not data.categories or not data.series:
        return None
    fmt = state.format
    lines = [
        text(
            "alt_summary",
            fmt.language,
            kind=kind,
            categories=str(len(data.categories)),
            series=str(len(data.series)),
        )
    ]
    for index, series in enumerate(data.series):
        number = fmt.on_secondary_axis() if index in state.secondary else fmt
        values = ", ".join(
            f"{category} = {_value(value, number)}"
            for category, value in zip(data.categories, series.values, strict=True)
        )
        lines.append(f"{series.name}: {values}.")
    return lines


def _sankey(state: ChartState, kind: str) -> list[str] | None:
    """The flows of a Sankey chart, one part per flow from its source to its target (ADR 0052).

    A malformed matrix has no drawable flows; the description then says there is no data, like
    every other kind whose data cannot be read.
    """
    try:
        data = parse_sankey(state)
    except SankeyError:
        return None
    fmt = state.format
    lines = [
        text(
            "alt_sankey",
            fmt.language,
            kind=kind,
            nodes=str(len(data.nodes)),
            flows=str(len(data.flows)),
        )
    ]
    parts = [
        f"{data.nodes[flow.source]} → {data.nodes[flow.target]} = {format_value(flow.value, fmt)}"
        for flow in data.flows
    ]
    lines.append(", ".join(parts) + ".")
    return lines


def _waterfall(state: ChartState, kind: str) -> list[str] | None:
    steps = parse_waterfall(state).steps
    if not steps:
        return None
    fmt = state.format
    lines = [text("alt_steps", fmt.language, kind=kind, count=str(len(steps)))]
    parts: list[str] = []
    for step in steps:
        if step.is_total:
            parts.append(f"{step.name} = {format_value(step.end, fmt)}")
        elif step.has_value:
            sign = "+" if step.change >= 0 else "-"
            parts.append(f"{step.name} {sign}{format_value(abs(step.change), fmt)}")
        else:
            parts.append(f"{step.name} = {text('alt_empty', fmt.language)}")
    lines.append(", ".join(parts) + ".")
    return lines


def _scatter(state: ChartState, kind: str) -> list[str] | None:
    data = parse_scatter(state)
    if not data.points:
        return None
    fmt = state.format
    lines = [text("alt_points", fmt.language, kind=kind, count=str(len(data.points)))]
    for point in data.points:
        detail = f"x = {format_value(point.x, fmt)}, y = {format_value(point.y, fmt)}"
        if point.size is not None:
            detail += ", " + text("alt_size", fmt.language, size=format_value(point.size, fmt))
        group = data.groups[point.group] if point.group < len(data.groups) else ""
        name = f"{point.label} ({group})" if group and point.label else point.label or group
        lines.append(f"{name}: {detail}." if name else f"{detail}.")
    return lines


def _regions(state: ChartState) -> list[str]:
    """The regions with a text; the cells of a plain grid would only be noise."""
    named = [region for region in state.regions if region.text]
    data, fmt = parse_scatter(state) if named else None, state.format
    if data is None or not data.points:
        return []
    try:
        x_axis, y_axis = scatter_axes(data, fmt, state.annotations, state.trends)
    except ValueError:  # no such axis for this data: the chart cannot be drawn either
        return []

    def edge(value: float | None, limit: float) -> str:
        return format_value(limit if value is None else value, fmt)

    return [
        text(
            "alt_region",
            fmt.language,
            name=region.text,
            x1=edge(region.x1, x_axis.minimum),
            x2=edge(region.x2, x_axis.maximum),
            y1=edge(region.y1, y_axis.minimum),
            y2=edge(region.y2, y_axis.maximum),
        )
        for region in named
    ]


def _gantt(state: ChartState, kind: str) -> list[str] | None:
    rows = parse_gantt(state, state.sort).rows
    if not rows:
        return None
    language = state.format.language
    lines = [text("alt_rows", language, kind=kind, count=str(len(rows)))]
    for row in rows:
        marks = [
            text("alt_milestone", language, date=format_date(mark.start, language))
            if mark.kind == "milestone"
            else text(
                "alt_range",
                language,
                start=format_date(mark.start, language),
                end=format_date(mark.end, language),
            )
            for mark in row.marks
        ]
        detail = "; ".join(marks)
        lines.append(f"{row.label}: {detail}." if detail else f"{row.label}.")
    return lines


def _value(value: float | None, fmt: Format) -> str:
    return text("alt_empty", fmt.language) if value is None else format_value(value, fmt)


def _cut(content: str) -> str:
    if len(content) <= MAX_DESCRIPTION:
        return content
    return content[: MAX_DESCRIPTION - 1].rstrip() + ELLIPSIS
