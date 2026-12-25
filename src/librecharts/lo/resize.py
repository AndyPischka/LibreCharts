# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Re-lay out charts after the user resized them, and keep labels the user moved (ADR 0023).

Each presentation gets one watcher (``watch``), registered by the document-open job in
extension/entry.py. Modify events are coalesced and handled asynchronously on the main thread, so
the document is never changed from inside its own notification. A chart is only looked at when the
size of its layout box (the invisible frame, ``render.layout_box``) differs from the last one seen;
``chart.fit_to_size`` then compares the shapes with the layout for that size, which makes the check
idempotent and safe across undo, redo and reloads.

Reading every child of a chart costs milliseconds, so the children are only read where a label can
have moved (``lo/labels.py``): in the chart whose child is selected (a label is selected while it
is dragged, nudged or placed with the position dialog, and after an undo or redo inside the group),
and in the charts of the current slide after an undo or redo that is not one of ours.
"""

from __future__ import annotations

import contextlib
import traceback
from typing import Any

import uno
import unohelper
from com.sun.star.awt import XCallback
from com.sun.star.document import XUndoManagerListener
from com.sun.star.util import XModifyListener

from librecharts.lo import chart, graphics, labels, render, samescale, store
from librecharts.lo import elements as slide_elements

_watchers: dict[str, _Watcher] = {}
_OURS = "LibreCharts"  # in the title of every undo action of ours


def watch(doc: Any) -> None:
    """Start watching ``doc`` for resized charts and moved labels (idempotent)."""
    key = str(doc.RuntimeUID)
    if key not in _watchers:
        _watchers[key] = _Watcher(key, doc)


def is_watched(doc: Any) -> bool:
    return str(doc.RuntimeUID) in _watchers


class _Watcher(unohelper.Base, XModifyListener, XUndoManagerListener, XCallback):
    def __init__(self, key: str, doc: Any) -> None:
        self.key, self.doc = key, doc
        self._sizes: dict[str, tuple[int, int]] = {}
        self._pending = False
        self._busy = False
        self._disposed = False
        self._undone = False  # an undo or redo that is not ours happened since the last look
        ctx = uno.getComponentContext()
        self._async = ctx.ServiceManager.createInstanceWithContext(
            "com.sun.star.awt.AsyncCallback", ctx
        )
        for group, _ in store.all_charts(doc):
            self._sizes[group.Name] = render.layout_box(group)[2:]
        for group in graphics.all_graphics(doc):
            self._sizes[group.Name] = render.layout_box(group)[2:]
        doc.addModifyListener(self)
        doc.getUndoManager().addUndoManagerListener(self)

    # XModifyListener
    def modified(self, event: Any) -> None:
        if self._disposed or self._pending or self._busy:  # coalesce, ignore our own changes
            return
        self._schedule()

    def _schedule(self) -> None:
        try:
            # None is the void "any". An explicit uno.Any("void", None) works on LibreOffice 26.8
            # but is rejected by the PyUNO of 25.8 ("uno.Any instance not accepted").
            self._async.addCallback(self, None)
            self._pending = True
        except Exception:
            # Never let an exception escape into the notification of LibreOffice.
            traceback.print_exc()

    def disposing(self, event: Any) -> None:
        """Unregister our listeners, so that the document and the watcher do not keep each other
        alive. We listen on both the document and its undo manager, so this can run twice."""
        if self._disposed:
            return
        self._disposed = True
        _watchers.pop(self.key, None)
        self._sizes.clear()
        doc = self.doc
        with contextlib.suppress(Exception):
            doc.removeModifyListener(self)
        with contextlib.suppress(Exception):
            doc.getUndoManager().removeUndoManagerListener(self)

    # XUndoManagerListener
    def actionUndone(self, event: Any) -> None:
        self._undone_or_redone(event)

    def actionRedone(self, event: Any) -> None:
        self._undone_or_redone(event)

    def _undone_or_redone(self, event: Any) -> None:
        try:
            if self._disposed:
                return
            if _OURS not in str(event.UndoActionTitle):
                self._undone = True
                if not (self._pending or self._busy):
                    self._schedule()
        except Exception:
            traceback.print_exc()

    def undoActionAdded(self, event: Any) -> None:
        pass

    def allActionsCleared(self, event: Any) -> None:
        pass

    def redoActionsCleared(self, event: Any) -> None:
        pass

    def resetAll(self, event: Any) -> None:
        pass

    def enteredContext(self, event: Any) -> None:
        pass

    def enteredHiddenContext(self, event: Any) -> None:
        pass

    def leftContext(self, event: Any) -> None:
        pass

    def leftHiddenContext(self, event: Any) -> None:
        pass

    def cancelledContext(self, event: Any) -> None:
        pass

    # XCallback
    def notify(self, data: Any) -> None:
        self._pending = False
        if self._disposed:  # disposed while the callback was pending
            return
        doc = self.doc
        if samescale.is_busy(doc):  # our own redraw: nothing to find in half-updated shapes
            return
        self._busy = True
        try:
            inspect, fresh = self._charts_to_inspect()
            for group, _ in store.all_charts(doc):
                size = render.layout_box(group)[2:]
                if self._sizes.get(group.Name) != size:
                    chart.fit_to_size(doc, group)
                    self._sizes[group.Name] = render.layout_box(group)[2:]
                elif group.Name in inspect:
                    labels.check(doc, group, fresh=group.Name in fresh)
            # Elements share their names, so their sizes are not tracked; the check is idempotent.
            for group, _ in slide_elements.all_elements(doc):
                slide_elements.fit_to_size(group)
            for group in graphics.all_graphics(doc):
                size = render.layout_box(group)[2:]
                if self._sizes.get(group.Name) != size:
                    graphics.fit_to_size(doc, group)
                    self._sizes[group.Name] = render.layout_box(group)[2:]
        except Exception:
            # Never let an exception escape into the event handling of LibreOffice.
            traceback.print_exc()
        finally:
            # An undo heard while we were busy was our own (a dragged date, lo/ganttdrag.py).
            self._undone = False
            self._busy = False

    def _charts_to_inspect(self) -> tuple[set[str], set[str]]:
        """The names of the charts a label may have moved in (see the module docstring), and of
        those among them the user has just changed by hand: a child is selected and no undo or
        redo brought us here."""
        names: set[str] = set()
        fresh: set[str] = set()
        if self._disposed:
            return names, fresh
        controller = self.doc.getCurrentController()
        if controller is None:
            return names, fresh
        undone = self._undone
        if undone:
            self._undone = False
            page = controller.getCurrentPage()
            if page is not None:
                names.update(str(group.Name) for group, _ in store.find_charts(page))
        selection = controller.getSelection()
        if selection is None or _is_chart(selection):  # the whole chart, not a child of it
            return names, fresh
        count = selection.getCount() if hasattr(selection, "getCount") else 0
        for index in range(count):
            try:
                parent = selection.getByIndex(index).getParent()
                if store.chart_id_of(parent) is not None:
                    names.add(str(parent.Name))
                    if not undone:
                        fresh.add(str(parent.Name))
            except AttributeError:  # not a shape inside a group
                continue
        return names, fresh


def _is_chart(shape: Any) -> bool:
    try:
        return store.chart_id_of(shape) is not None
    except AttributeError:  # e.g. a shape collection has no Name
        return False
