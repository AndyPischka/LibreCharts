# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Puts a new data sheet below its presentation (``core/sheetwindow``), and gives the windows
their old places back.

LibreOffice remembers the last place of a module's window, so both windows go back before they
close: otherwise the next presentation or spreadsheet would open as a strip.
"""

from __future__ import annotations

import contextlib
import traceback
from dataclasses import dataclass
from typing import Any

import uno

from librecharts.core import sheetwindow

_POS, _SIZE = 3, 12  # com.sun.star.awt.PosSize
_SLACK = 8  # pixels the window system may round a size by
_TITLE_BAR = 900  # about the height of a window's title bar, 1/100 mm
_MM_100TH = 0  # com.sun.star.util.MeasureUnit.MM_100TH


@dataclass
class _Place:
    """A window as it was, and where we put it."""

    window: Any
    maximized: bool
    before: sheetwindow.Rectangle
    after: sheetwindow.Rectangle

    def restore(self) -> None:
        """Back to where it was, unless the user has moved or resized it meanwhile."""
        with contextlib.suppress(Exception):  # the window may be gone
            now = _geometry(self.window)
            if any(abs(a - b) > _SLACK for a, b in zip(now, self.after, strict=True)):
                return
            _set(self.window, self.before)
            if self.maximized:
                self.window.IsMaximized = True


# By presentation RuntimeUID: its window, and the data sheets below it.
_presentations: dict[str, _Place] = {}
_sheets: dict[str, dict[str, _Place]] = {}


def arrange(calc: Any, doc: Any, chart_id: str) -> None:
    """Put the new data sheet ``calc`` below the window of ``doc``, which makes room for it."""
    try:
        uid = str(doc.RuntimeUID)
        presentation = doc.getCurrentController().getFrame().getContainerWindow()
        place = _presentations.get(uid)
        area = _geometry(presentation) if place is None else place.before
        sample = uno.createUnoStruct("com.sun.star.awt.Size", 0, _TITLE_BAR)
        title_bar = presentation.convertSizeToPixel(sample, _MM_100TH).Height
        tiles = sheetwindow.tile(area, title_bar)
        if tiles is None:
            return
        if place is None:
            _presentations[uid] = _move(presentation, tiles[0])
        window = calc.getCurrentController().getFrame().getContainerWindow()
        sheet = _move(window, tiles[1])
        _sheets.setdefault(uid, {})[chart_id] = sheet
    except Exception:  # e.g. a presentation without a view; the sheet is open either way
        traceback.print_exc()


def closing_sheet(uid: str, chart_id: str) -> None:
    """The data sheet of a chart of the presentation ``uid`` closes: its window and, after the
    last one, the presentation's go back. May be called more than once."""
    try:
        sheets = _sheets.get(uid, {})
        sheet = sheets.pop(chart_id, None)
        if sheet is not None:
            sheet.restore()
        if not sheets:
            release(uid)
    except Exception:
        traceback.print_exc()


def release(uid: str) -> None:
    """Give the window of the presentation ``uid`` its place back."""
    _sheets.pop(uid, None)
    place = _presentations.pop(uid, None)
    if place is not None:
        place.restore()


def _geometry(window: Any) -> sheetwindow.Rectangle:
    found = window.getPosSize()
    return found.X, found.Y, found.Width, found.Height


def _set(window: Any, to: sheetwindow.Rectangle) -> None:
    # The size first: LibreOffice keeps a window on the screen with the size it has when moved.
    window.setPosSize(*to, _SIZE)
    window.setPosSize(*to, _POS)


def _move(window: Any, to: sheetwindow.Rectangle) -> _Place:
    maximized = bool(window.IsMaximized)
    if maximized:
        window.IsMaximized = False
    before = _geometry(window)
    _set(window, to)
    return _Place(window, maximized, before, _geometry(window))
