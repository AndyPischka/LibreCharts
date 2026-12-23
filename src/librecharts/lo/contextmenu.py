# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""The LibreCharts submenu in the context menu of a selected chart (contents: core/menu.py).

One interceptor per presentation, registered by the document-open job and by the LibreCharts
commands, like the double-click handler. The selection is the whole chart, so which column was
right-clicked comes from the mouse handler (``lo/doubleclick``): on one, "Arrow from here" starts
an arrow there.
"""

from __future__ import annotations

import traceback
from typing import Any

import uno
import unohelper
from com.sun.star.ui import XContextMenuInterceptor

from librecharts.core import picking
from librecharts.core.menu import MenuItem, arrow_menu, chart_menu, element_menu, text_menu
from librecharts.core.model import ChartState
from librecharts.lo import commands, doubleclick, render, scheme, store, textlinks, ui
from librecharts.lo import elements as lo_elements

_IGNORED = uno.Enum("com.sun.star.ui.ContextMenuInterceptorAction", "IGNORED")
_EXECUTE_MODIFIED = uno.Enum("com.sun.star.ui.ContextMenuInterceptorAction", "EXECUTE_MODIFIED")
_SEPARATOR_LINE = 0  # com.sun.star.ui.ActionTriggerSeparatorType.LINE

_attached: set[str] = set()


def attach(ctx: Any, frame: Any) -> None:
    """Add the LibreCharts submenu to context menus in the view of ``frame`` (idempotent)."""
    controller = frame.getController()
    key = str(controller.getModel().RuntimeUID)
    if key not in _attached:
        controller.registerContextMenuInterceptor(_Interceptor(key, ctx, controller))
        _attached.add(key)


class _Interceptor(unohelper.Base, XContextMenuInterceptor):
    def __init__(self, key: str, ctx: Any, controller: Any) -> None:
        self.key, self.ctx, self.controller = key, ctx, controller
        self._disposed = False

    def disposing(self, event: Any) -> None:
        """Unregister from the controller."""
        self._disposed = True
        _attached.discard(self.key)

    def notifyContextMenuExecute(self, event: Any) -> Any:
        try:
            if self._disposed:
                return _IGNORED
            group = commands.selected_chart(self.controller)
            if group is None:
                selected = lo_elements.selected_elements(self.controller)
                if not selected:
                    return self._text_menu(event.ActionTriggerContainer)
                container = event.ActionTriggerContainer
                _insert(container, 0, element_menu(selected[0][1], ui.ui_locale(self.ctx)))
                _insert(container, 1, MenuItem())
                return _EXECUTE_MODIFIED
            doc = self.controller.getModel()
            chart_id = store.resolve(doc, group)
            state = store.read_state(doc, chart_id) if chart_id else None
            if state is None:  # orphaned: the menu commands would only say so
                return _IGNORED
            container = event.ActionTriggerContainer
            palette = scheme.load(doc).palette
            locale = ui.ui_locale(self.ctx)
            arrow = self._arrow(doc, group, state, locale)  # below: the submenu stays first
            items = [chart_menu(state, locale, palette), *([arrow] if arrow else []), MenuItem()]
            for index, item in enumerate(items):
                _insert(container, index, item)
            return _EXECUTE_MODIFIED
        except Exception:
            # Never let an exception escape into LibreOffice's menu handling.
            traceback.print_exc()
            return _IGNORED

    def _arrow(self, doc: Any, group: Any, state: ChartState, locale: str) -> MenuItem | None:
        """ "Arrow from here" for the column that was right-clicked, if it was one."""
        try:
            place = doubleclick.right_click(doc)
            if place is None or group.RotateAngle:
                return None
            x, y, _ = place
            left, top, width, height = render.layout_box(group)
            target = picking.target_at(state, width, height, x - left, y - top)
            return None if target is None else arrow_menu(state, target, locale)
        except Exception:  # the rest of the menu is still useful
            traceback.print_exc()
            return None

    def _text_menu(self, container: Any) -> Any:
        """Below LibreOffice's own entries: most texts are not linked."""
        if self._disposed:
            return _IGNORED
        shapes = textlinks.selected(self.controller)
        if len(shapes) != 1:
            return _IGNORED
        linked = textlinks.target_of(self.controller.getModel(), shapes[0], claim=False)
        _insert(container, container.getCount(), MenuItem())
        menu = text_menu(linked is not None, ui.ui_locale(self.ctx))
        _insert(container, container.getCount(), menu)
        return _EXECUTE_MODIFIED


def _insert(container: Any, index: int, item: MenuItem) -> None:
    if not item.title:
        entry = container.createInstance("com.sun.star.ui.ActionTriggerSeparator")
        entry.setPropertyValue("SeparatorType", _SEPARATOR_LINE)
    else:
        entry = container.createInstance("com.sun.star.ui.ActionTrigger")
        entry.setPropertyValue("Text", item.title)
        if item.children:
            sub = container.createInstance("com.sun.star.ui.ActionTriggerContainer")
            for i, child in enumerate(item.children):
                _insert(sub, i, child)
            entry.setPropertyValue("SubContainer", sub)
        else:
            entry.setPropertyValue("CommandURL", item.command)
    # A plain Python object is not accepted as the ``any`` argument (spike, M4 plan).
    uno.invoke(
        container, "insertByIndex", (index, uno.Any("com.sun.star.beans.XPropertySet", entry))
    )
