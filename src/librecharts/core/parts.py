"""The command a double-click on a part of a chart runs (ADR 0048). Pure.

Everything without an editor of its own opens the data sheet: bars, category labels and series
names, whose text is data, and arrows. A value inside its bar or segment does so too: it sits where
one clicks to get at the data. Its label dialog stays in the menu.
"""

from __future__ import annotations

from urllib.parse import urlencode

from librecharts.core import format as formats
from librecharts.core import labels
from librecharts.core.model import ChartState
from librecharts.core.primitives import Line, Polygon, Polyline, Primitive, Rect, Text

EDIT_DATA = "EditData"
_INDEXED = {
    "value_line": "EditValueLine?index=",
    "group_bracket": "EditBracketText?index=",
    "trend": "EditTrendline?series=",
    "note": "EditNote?index=",
    "region": "EditRegion?index=",
}


def command_for(state: ChartState, primitive: Primitive | None) -> str:
    """The ``org.librecharts:`` command (without the scheme) for a double-click on ``primitive``
    of the chart ``state``; ``None`` is a click on nothing."""
    part = primitive.part if isinstance(primitive, (Rect, Line, Text, Polyline, Polygon)) else None
    if part is not None:
        if part.kind == "axis_break":
            return "EditAxisBreak"
        if part.kind == "source":
            return "SetSource"
        if part.kind == "legend":  # only its title carries the part; names are data
            return "LegendTitle"
        if part.kind == "secondary_axis":
            return "SecondaryAxis"
        return f"{_INDEXED[part.kind]}{part.index}"
    if isinstance(primitive, Text) and primitive.key is not None:
        return _label_command(state, primitive)
    if isinstance(primitive, (Line, Text)) and primitive.role == "axis":
        return "Axes" if formats.supports(state, "axis_min") else EDIT_DATA
    return EDIT_DATA


def _label_command(state: ChartState, label: Text) -> str:
    key = label.key
    if key is None or not labels.movable(state):
        return EDIT_DATA
    if key.role == "value" and label.fill is not None:
        return EDIT_DATA
    query = {"role": key.role, "category": key.category}
    if key.series is not None:
        query["series"] = key.series
    return f"EditLabel?{urlencode(query)}"
