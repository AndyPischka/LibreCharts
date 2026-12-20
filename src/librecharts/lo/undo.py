# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Undo support for chart operations.

LibreOffice does not record shapes inserted through the API, so an undo context alone leaves a
no-op entry in the undo list. Instead, chart operations run with LibreOffice's own recording locked
and register one explicit action that knows how to undo and redo the whole change.

Actions may hold shapes: a redo puts the very same group back. But LibreOffice crashes when a shape
loses its last reference on another thread while its document is being closed, and it drops the
undo list, and with it our actions, right in the middle of that (ADR 0050). So the actions of a
document that closes are kept until the next one closes. By then their shapes are cut off from the
document, and letting go of them is harmless. This holds wherever the actions live: inside
LibreOffice, or in a process that drives it over a bridge (the command line, the tests).
"""

from __future__ import annotations

import weakref
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import unohelper
from com.sun.star.document import XUndoAction
from com.sun.star.util import XCloseListener

# The actions of every open document by its RuntimeUID. Weak: an action that LibreOffice has dropped
# from the undo list must not stay alive here.
_actions: dict[str, weakref.WeakSet[_Action]] = {}
_kept: list[_Action] = []  # those of the document that was closed last


class _Action(unohelper.Base, XUndoAction):
    def __init__(self, title: str, undo: Callable[[], None], redo: Callable[[], None]) -> None:
        self.Title = title  # UNO attribute XUndoAction::Title
        self._undo = undo
        self._redo = redo

    def undo(self) -> None:
        self._undo()

    def redo(self) -> None:
        self._redo()


class _KeepOnClose(unohelper.Base, XCloseListener):
    """Keeps the undo actions of one document while it closes (see the module docstring)."""

    def __init__(self, key: str) -> None:
        self.key = key

    def queryClosing(self, event: Any, gets_ownership: bool) -> None:
        pass  # no objection

    def notifyClosing(self, event: Any) -> None:
        _kept[:] = _actions.pop(self.key, ())

    def disposing(self, event: Any) -> None:
        pass  # notifyClosing came first


@contextmanager
def recording_locked(doc: Any) -> Iterator[None]:
    """Keep LibreOffice from recording its own (partial) undo actions inside the block."""
    manager = doc.getUndoManager()
    manager.lock()
    try:
        yield
    finally:
        manager.unlock()


@contextmanager
def grouped(doc: Any, title: str) -> Iterator[None]:
    """Make the undo actions added inside the block one step of the undo list."""
    manager = doc.getUndoManager()
    manager.enterUndoContext(title)
    try:
        yield
    finally:
        manager.leaveUndoContext()


def add_action(doc: Any, title: str, undo: Callable[[], None], redo: Callable[[], None]) -> None:
    action = _Action(title, undo, redo)
    key = str(doc.RuntimeUID)
    if key not in _actions:
        _actions[key] = weakref.WeakSet()
        doc.addCloseListener(_KeepOnClose(key))
    _actions[key].add(action)
    doc.getUndoManager().addUndoAction(action)
