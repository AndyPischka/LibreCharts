# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Find the empty placeholders of a slide and replace one by a new chart (M38, ADR 0045)."""

from __future__ import annotations

import contextlib
from typing import Any

from librecharts.core import placement as core
from librecharts.core.deck import PLACEHOLDER_PREFIX
from librecharts.core.model import ChartState
from librecharts.lo import chart, render, store, ui, undo

# The placeholders that hold content; titles, footers and the like are other types.
_CONTENT = frozenset(
    f"com.sun.star.presentation.{name}"
    for name in (
        "OutlinerShape",
        "ChartShape",
        "OLE2Shape",
        "TableShape",
        "GraphicObjectShape",
        "CalcShape",
    )
)


def insert(ctx: Any, controller: Any, state: ChartState) -> Any:
    """Insert ``state`` where the current slide has room for it, as one undo step; returns the
    chart's group shape."""
    doc, page = controller.getModel(), controller.getCurrentPage()
    place = _place(ctx, controller, doc, page)
    box = (place.box.x, place.box.y, place.box.width, place.box.height)
    if place.placeholder is None:
        return chart.insert_at(doc, page, state, box)
    with undo.grouped(doc, chart.INSERT_TITLE):
        _delete(ctx, controller, page.getByIndex(place.placeholder))
        return chart.insert_at(doc, page, state, box)


def _place(ctx: Any, controller: Any, doc: Any, page: Any) -> core.Place:
    charts = [core.Box(*render.layout_box(group)) for group, _ in store.find_charts(page)]
    slots = _slots(page, None) if _is_slide(doc, page) else []
    if slots:  # a click into a placeholder starts editing its text: it is selected only after that
        ui.end_text_editing(ctx, controller)
        slots = _slots(page, controller.getSelection())
    return core.place(page.Width, page.Height, slots, charts)


def _slots(page: Any, selection: Any) -> list[core.Slot]:
    found: list[core.Slot] = []
    for index in range(page.getCount()):
        shape = page.getByIndex(index)
        if not _is_empty_content(shape):
            continue
        position, size = shape.Position, shape.Size
        box = core.Box(position.X, position.Y, size.Width, size.Height)
        found.append(core.Slot(index, box, _is_selected(shape, selection)))
    return found


def _is_empty_content(shape: Any) -> bool:
    return (
        str(getattr(shape, "ShapeType", "")) in _CONTENT
        and bool(getattr(shape, "IsEmptyPresentationObject", False))
        and not str(shape.Name).startswith(PLACEHOLDER_PREFIX)  # belongs to the deck builder
    )


def _is_selected(shape: Any, selection: Any) -> bool:
    if selection is None or not hasattr(selection, "getCount"):
        return bool(selection == shape)
    return any(selection.getByIndex(index) == shape for index in range(selection.getCount()))


def _is_slide(doc: Any, page: Any) -> bool:
    """Not a master slide: its placeholders are the layout of every slide."""
    pages = doc.getDrawPages()
    return any(pages.getByIndex(index) == page for index in range(pages.getCount()))


def _delete(ctx: Any, controller: Any, placeholder: Any) -> None:
    """Delete an empty placeholder like the user does, which LibreOffice can undo.

    ``page.remove`` cannot be undone properly: Impress puts a new placeholder there itself, and the
    old one comes back without its height. A view that does not support the command leaves the
    placeholder behind the chart.
    """
    with contextlib.suppress(Exception):
        controller.select(placeholder)
        ui.uno_command(ctx, controller.getFrame(), ".uno:Delete")
