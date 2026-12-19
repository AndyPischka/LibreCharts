# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""The LibreCharts submenu in the context menu of a selected chart (contents: core/menu.py).

One interceptor per presentation, registered by the document-open job and by the LibreCharts
commands, like the double-click handler. The menu cannot tell which column was right-clicked
(the selection is the whole chart), so it offers commands for the chart and its annotations.
"""

from __future__ import annotations

import traceback
from typing import Any

import uno
import unohelper
from com.sun.star.ui import XContextMenuInterceptor

from librecharts.core.menu import MenuItem, chart_menu, element_menu, text_menu
from librecharts.lo import commands, scheme, store, textlinks, ui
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
        """Unregister so no reference cycle remains (issue #4): the pyuno GC thread must not
        release the controller proxy from its own thread during document teardown."""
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
            _insert(container, 0, chart_menu(state, ui.ui_locale(self.ctx), palette))
            _insert(container, 1, MenuItem())
            return _EXECUTE_MODIFIED
        except Exception:
            # Never let an exception escape into LibreOffice's menu handling.
            traceback.print_exc()
            return _IGNORED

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
