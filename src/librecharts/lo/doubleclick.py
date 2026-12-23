# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Double-click on a chart opens the editor for what was clicked, else its data sheet (M39).

One mouse click handler per presentation, registered by the document-open job and by the
LibreCharts commands. The first click of a double-click selects the chart; on the second press the
handler swallows the event (so Impress does not enter the group), remembers where on the slide it
was and acts asynchronously, outside the mouse event processing: ``core/hit`` finds the element in
the chart's layout, ``core/parts`` names its command. Whatever goes wrong ends in the data sheet.
Double-clicks on anything else, inside a group the user entered, or during a pick session pass
through untouched.
"""

from __future__ import annotations

import contextlib
import time
import traceback
from typing import Any

import uno
import unohelper
from com.sun.star.awt import XCallback, XMouseClickHandler

from librecharts.core import datacell, hit, parts, picking
from librecharts.lo import commands, labelpick, labels, pick, render, samescale, scheme, store, ui

_LEFT, _RIGHT = 1, 2  # com.sun.star.awt.MouseButton
_FRESH_S = 2.0  # a context menu opened later was not opened by that click
_MM_100TH = 0  # com.sun.star.util.MeasureUnit.MM_100TH
_TOLERANCE = 4  # pixels a click may miss a thin line by
_PROTOCOL = "org.librecharts:"

_Place = tuple[float, float, float]  # slide position and size of a pixel, 1/100 mm

_handlers: dict[str, _Handler] = {}


def attach(ctx: Any, frame: Any) -> None:
    """Handle double-clicks in the view of ``frame`` (idempotent per presentation)."""
    controller = frame.getController()
    key = str(controller.getModel().RuntimeUID)
    if key not in _handlers:
        handler = _Handler(key, ctx, frame)
        controller.addMouseClickHandler(handler)
        _handlers[key] = handler


def right_click(doc: Any) -> _Place | None:
    """Where on the slide the right button was pressed a moment ago, if it was."""
    handler = _handlers.get(str(doc.RuntimeUID))
    if handler is None or time.monotonic() - handler.right[0] > _FRESH_S:
        return None
    return handler.right[1]


class _Handler(unohelper.Base, XMouseClickHandler, XCallback):
    def __init__(self, key: str, ctx: Any, frame: Any) -> None:
        self.key, self.ctx, self.frame = key, ctx, frame
        self._disposed = False
        self._place: _Place | None = None
        self.right: tuple[float, _Place | None] = (0.0, None)
        self._async = ctx.ServiceManager.createInstanceWithContext(
            "com.sun.star.awt.AsyncCallback", ctx
        )

    # XMouseClickHandler
    def mousePressed(self, event: Any) -> bool:
        try:
            if self._disposed:
                return False
            if event.Buttons == _RIGHT:  # the context menu asks where it was (right_click)
                place = _place_of(event, self.frame.getController())
                self.right = (time.monotonic(), place)
                return False
            if event.Buttons != _LEFT or event.ClickCount != 2:
                return False
            controller = self.frame.getController()
            if commands.selected_chart(controller) is None:
                return False
            doc = controller.getModel()
            if pick.active(doc) or labelpick.active(doc) or labels.active(doc):
                return False
            self._place = _place_of(event, controller)
            self._async.addCallback(self, None)  # None: void any, see lo/resize.py
            return True  # swallow it: Impress would enter the group
        except Exception:
            # Never let an exception escape into the event handling of LibreOffice.
            traceback.print_exc()
            return False

    def mouseReleased(self, event: Any) -> bool:
        return False

    def disposing(self, event: Any) -> None:
        """Unregister from the controller."""
        if self._disposed:
            return
        self._disposed = True
        _handlers.pop(self.key, None)
        with contextlib.suppress(Exception):
            self.frame.getController().removeMouseClickHandler(self)

    # XCallback
    def notify(self, data: Any) -> None:
        if self._disposed:  # disposed while the callback was pending
            return
        try:
            command, cell = _command(self.frame.getController(), self._place)
            if command == parts.EDIT_DATA:
                commands.edit_data(self.ctx, self.frame, cell)
            else:
                ui.uno_command(self.ctx, self.frame, _PROTOCOL + command)
        except Exception:
            traceback.print_exc()


def view_of(window: Any, controller: Any) -> tuple[float, float, float]:
    """Slide position of the corner of ``window`` and its scale in pixels per 1/100 mm.

    ``window`` is the inner edit window, the ``Source`` of a mouse event: mouse coordinates are
    relative to it, not to the frame's window (ADR 0010).
    """
    size, area, offset = window.getPosSize(), controller.VisibleArea, controller.ViewOffset
    zoom = float(controller.ZoomValue)
    sample = uno.createUnoStruct("com.sun.star.awt.Size", 100000, 100000)
    nominal = window.convertSizeToPixel(sample, _MM_100TH).Width / 100000 * zoom / 100
    scale = hit.view_scale((size.Width, size.Height), (area.Width, area.Height), nominal, zoom)
    return offset.X, offset.Y, scale


def _place_of(event: Any, controller: Any) -> _Place | None:
    """Where on the slide ``event`` was; ``None`` if that cannot be told."""
    try:
        left, top, scale = view_of(event.Source, controller)
        return left + (event.X + 0.5) / scale, top + (event.Y + 0.5) / scale, 1 / scale
    except Exception:  # the click still opens the data sheet
        traceback.print_exc()
        return None


def _command(controller: Any, place: _Place | None) -> tuple[str, datacell.SheetCell | None]:
    """The command for a double-click at ``place`` on the selected chart, and the cell of the data
    sheet to select if it opens that."""
    try:
        group = commands.selected_chart(controller)
        if place is None or group is None or group.RotateAngle:
            return parts.EDIT_DATA, None
        doc = controller.getModel()
        chart_id = store.resolve(doc, group)
        state = store.read_state(doc, chart_id) if chart_id else None
        if chart_id is None or state is None:
            return parts.EDIT_DATA, None  # it explains what is wrong with the chart
        x, y, pixel = place
        left, top, _, _ = render.layout_box(group)
        primitives = samescale.drawn(doc, group, chart_id, state)
        font_size = scheme.look(doc, state).font_size
        index = hit.at(primitives, x - left, y - top, _TOLERANCE * pixel, font_size)
        primitive = None if index is None else primitives[index]
        command = parts.command_for(state, primitive)
        if command != parts.EDIT_DATA:
            return command, None
        width, height = render.layout_box(group)[2:]
        target = picking.target_at(state, width, height, x - left, y - top)
        return command, datacell.cell_of(state, primitive, target)
    except Exception:  # e.g. an unreadable state or a chart too small to lay out
        traceback.print_exc()
        return parts.EDIT_DATA, None
