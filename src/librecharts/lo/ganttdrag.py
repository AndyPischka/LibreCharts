# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Dates the user dragged on a Gantt chart: write them into the chart's state (ADR 0056).

The resize watcher calls :func:`check` through ``lo/labels.py``. ``core/ganttdrag.py`` says what
the boxes of the shapes mean. A drag LibreOffice has just recorded is undone and replaced by one
undo step of ours, because new dates can change the time scale and the order of the rows: the old
step would then move a shape to a place that means another date. Everything else is put back.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

import uno

from librecharts.core import ganttdrag
from librecharts.core.labels import Box
from librecharts.core.layout.gantt import format_date
from librecharts.core.messages import text
from librecharts.core.model import ChartState
from librecharts.core.primitives import Polygon, Primitive, Rect, bounds
from librecharts.lo import datasheet, render, samescale, ui, undo

_OURS = "LibreCharts"  # in the title of every undo action of ours
_TITLE = "Change LibreCharts dates"


def check(
    doc: Any,
    group: Any,
    chart_id: str,
    state: ChartState,
    primitives: tuple[Primitive, ...],
    boxes: Sequence[Box],
    look: render.Look,
    *,
    fresh: bool,
    say: Callable[[str], None],
) -> bool:
    """Take over the dates of a mark the user dragged, else put the shapes back; ``True`` if the
    dates changed.

    ``say`` tells the user something; an empty message takes back what was said.

    ``fresh`` says that a child of this chart is selected and no undo or redo brought us here. A
    drag counts only then, if LibreOffice has just recorded it and if nothing but selected marks
    moved: a chart whose shapes differ for another reason must not change its dates.
    """
    selected = _selected(doc, group)
    if _turned(group.getByIndex(0)):  # the whole chart was rotated, frame and all
        if fresh and selected:
            say(_message("gantt_drag_rotated"))
        return False
    turned = [shape for shape in selected if _turned(shape)]
    for shape in turned:  # the layout never turns a mark
        shape.RotateAngle = 0
        shape.ShearAngle = 0
    result = None
    if fresh and not turned and _dragged(doc):
        _, _, width, height = render.layout_box(group)
        result = ganttdrag.drag(state, primitives, boxes, width, height)
        if result is not None and not _only_selected(group, primitives, boxes, selected):
            result = None
    if isinstance(result, ganttdrag.Dragged):
        _apply(doc, chart_id, state, result, say)
        return True
    render.sync_geometry(group, primitives, look)
    if isinstance(result, ganttdrag.Refused):
        say(_message(f"gantt_drag_{result.reason}"))
    elif turned and fresh:  # a second click switches Impress to rotate mode
        say(_message("gantt_drag_turned"))
    return False


def _apply(
    doc: Any,
    chart_id: str,
    previous: ChartState,
    result: ganttdrag.Dragged,
    say: Callable[[str], None],
) -> None:
    _undo_drag(doc)
    told = _told(result)

    def draw(state: ChartState, message: str) -> None:
        samescale.apply_states(doc, {chart_id: state})
        # an open data sheet would write its old dates back with the next edit
        datasheet.refresh(doc, chart_id)
        say(message)

    draw(result.state, told)
    undo.add_action(
        doc, _TITLE, undo=lambda: draw(previous, ""), redo=lambda: draw(result.state, told)
    )


def _told(result: ganttdrag.Dragged) -> str:
    """The new dates of the dragged marks, in the chart's date style."""
    locale = ui.ui_locale(uno.getComponentContext())
    language = result.state.format.language
    return "; ".join(
        text("gantt_dragged_day", locale, label=c.label, day=format_date(c.start, language))
        if c.start == c.end
        else text(
            "gantt_dragged",
            locale,
            label=c.label,
            start=format_date(c.start, language),
            end=format_date(c.end, language),
        )
        for c in result.changes
    )


def _undo_drag(doc: Any) -> None:
    """Undo LibreOffice's step for the drag, like the user would.

    Through the dispatcher: ``XUndoManager.undo()`` is not safe from everywhere (AGENTS.md).
    """
    ctx = uno.getComponentContext()
    helper = ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.DispatchHelper", ctx)
    synchronous = uno.createUnoStruct("com.sun.star.beans.PropertyValue")
    synchronous.Name, synchronous.Value = "SynchronMode", True
    frame = doc.getCurrentController().getFrame()
    helper.executeDispatch(frame, ".uno:Undo", "", 0, (synchronous,))


def _dragged(doc: Any) -> bool:
    """Whether the last undo step is one LibreOffice recorded: a drag, not a change of ours."""
    manager = doc.getUndoManager()
    return bool(manager.isUndoPossible()) and _OURS not in str(manager.getCurrentUndoActionTitle())


def _selected(doc: Any, group: Any) -> list[Any]:
    """The selected children of ``group``."""
    selection = doc.getCurrentController().getSelection()
    if selection is None or not hasattr(selection, "getCount"):
        return []
    found = []
    for index in range(selection.getCount()):
        shape = selection.getByIndex(index)
        parent = shape.getParent()
        if str(getattr(parent, "Name", "")) == str(group.Name):
            found.append(shape)
    return found


def _turned(shape: Any) -> bool:
    return bool(getattr(shape, "RotateAngle", 0) or getattr(shape, "ShearAngle", 0))


def _only_selected(
    group: Any,
    primitives: tuple[Primitive, ...],
    boxes: Sequence[Box],
    selected: list[Any],
) -> bool:
    """Whether every mark that differs from the layout is one of the ``selected`` shapes."""
    x, y, _, _ = render.layout_box(group)
    moved_by_hand = [
        (shape.Position.X - x, shape.Position.Y - y, shape.Size.Width, shape.Size.Height)
        for shape in selected
    ]
    for primitive, box in zip(primitives, boxes, strict=True):
        if not isinstance(primitive, (Rect, Polygon)) or primitive.mark is None:
            continue
        off = any(
            abs(a - b) > ganttdrag.TOLERANCE for a, b in zip(box, bounds(primitive), strict=True)
        )
        if off and not any(
            all(abs(a - b) <= ganttdrag.TOLERANCE for a, b in zip(box, other, strict=True))
            for other in moved_by_hand
        ):
            return False
    return True


def _message(key: str) -> str:
    return text(key, ui.ui_locale(uno.getComponentContext()))
