# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""The Calc window as a transient view on a chart's data (ADR 0003, M1 plan decision 2).

The chart state in the presentation is the source of truth. Opening the data sheet writes the
stored cells (values and formulas) into a new Calc document; every committed edit is read back
immediately, stored and redrawn. The Calc document is never saved: after each sync its modified
flag is reset, so closing the window does not ask to save it.

The data sheet of a linked chart (ADR 0020) is a protected, read-only view of the fetched values:
its source owns the data. An info bar offers to open the source or remove the link.

Every other data sheet explains itself (M38, ADR 0045): headings are set off and an info bar says
what the rows and columns mean (``core/sheetguide.py``). Formats go to whole rows and columns only:
a formatted cell range below the data counts as used, and would be read back as data.
"""

from __future__ import annotations

import contextlib
import traceback
from dataclasses import replace
from typing import Any

import uno
import unohelper
from com.sun.star.document import XDocumentEventListener
from com.sun.star.lang import Locale
from com.sun.star.util import XModifyListener

from librecharts.core import links
from librecharts.core.datasheet import state_from_sheet
from librecharts.core.gantt import pairs
from librecharts.core.messages import text
from librecharts.core.model import ChartState
from librecharts.core.sheetguide import guide
from librecharts.lo import chart, settings, sheetwindow, store, ui

_DATE = 2  # com.sun.star.util.NumberFormat.DATE
_CONTENTS = 1 | 2 | 4 | 16  # com.sun.star.sheet.CellFlags VALUE, DATETIME, STRING, FORMULA
_INFO = 0  # com.sun.star.frame.InfobarType.INFO
_INFOBAR = "org.librecharts.linked"
GUIDE_BAR = "org.librecharts.guide"
_BOLD, _NORMAL = 150.0, 100.0  # com.sun.star.awt.FontWeight
_HEADER_FILL, _NO_FILL = 0xE7ECF3, -1
_CLOSING = ("OnPrepareViewClosing", "OnPrepareUnload")  # the info bars are still there


class OrphanedChartError(Exception):
    """The chart's state is not stored in this document."""


# Open data sheets by (presentation RuntimeUID, chart id): one window per chart.
_sessions: dict[tuple[str, str], _Session] = {}


def open_datasheet(
    desktop: Any, doc: Any, group: Any, locale: str, load_args: tuple[Any, ...] = ()
) -> Any:
    """Open (or bring to front) the data sheet for the chart in ``group``; returns the Calc doc.

    Raises ``OrphanedChartError`` if the document has no state for the chart and ``StateError``
    if the stored state is unreadable.
    """
    chart_id = store.chart_id_of(group)
    if chart_id is None:
        raise ValueError("shape is not a LibreCharts chart")
    key = (str(doc.RuntimeUID), chart_id)
    if key in _sessions:
        _sessions[key].to_front()
        return _sessions[key].calc

    state = store.read_state(doc, chart_id)
    if state is None:
        raise OrphanedChartError(chart_id)
    calc = desktop.loadComponentFromURL("private:factory/scalc", "_blank", 0, load_args)
    _sessions[key] = _Session(key, doc, group, calc, state, locale)
    if not load_args:  # a hidden sheet has no place on the desktop
        sheetwindow.arrange(calc, doc, chart_id)
    return calc


def select_cell(calc: Any, column: int, row: int) -> None:
    """Put the cursor of the data sheet on the cell at ``column``, ``row`` (0-based)."""
    try:
        sheet = calc.Sheets.getByIndex(0)
        calc.getCurrentController().select(sheet.getCellByPosition(column, row))
    except Exception:  # the sheet is open either way
        traceback.print_exc()


def refresh(doc: Any, chart_id: str) -> None:
    """Show the chart's stored state in its open data sheet, if it has one: after a link brought
    new data, or after the chart was linked or unlinked."""
    session = _sessions.get((str(doc.RuntimeUID), chart_id))
    if session is None:
        return
    state = store.read_state(doc, chart_id)
    if state is not None:
        session.show(state)


def refresh_guide(doc: Any, group: Any) -> None:
    """Tell an open data sheet if a chart option changed what its rows and columns mean."""
    chart_id = store.chart_id_of(group)
    session = _sessions.get((str(doc.RuntimeUID), chart_id or ""))
    if session is None or chart_id is None:
        return
    state = store.read_state(doc, chart_id)
    if state is not None and guide(state) != guide(session.state):
        session.show_guide(state)


def owner(calc: Any) -> tuple[Any, Any] | None:
    """The presentation and the chart group whose data sheet ``calc`` is, else ``None``."""
    try:
        uid = str(calc.RuntimeUID)
    except Exception:  # not a document model
        return None
    for session in _sessions.values():
        if str(session.calc.RuntimeUID) == uid:
            return session.doc, session.group
    return None


class _Session:
    def __init__(
        self,
        key: tuple[str, str],
        doc: Any,
        group: Any,
        calc: Any,
        state: ChartState,
        locale: str,
    ) -> None:
        self.key, self.doc, self.group, self.calc, self.state = key, doc, group, calc, state
        self.locale = locale
        self._syncing = False
        self._disposed = False
        self._hint: str | None = None  # the message key in the guide bar, while it is shown
        self._frozen: tuple[int, int] | None = None
        self._headings: tuple[bool, bool] | None = None  # row and column, as formatted
        self._set_widths(state)
        self._show(state)
        self._doc_listener = _DocListener(self)
        self._calc_listener = _CalcListener(self)
        # Not doc.addEventListener: on documents that name is ambiguous in PyUNO (XComponent vs.
        # the legacy XEventBroadcaster) and picks the wrong one.
        doc.addDocumentEventListener(self._doc_listener)
        calc.addModifyListener(self._calc_listener)
        calc.addDocumentEventListener(self._calc_listener)

    def sync(self) -> None:
        if self._disposed or self._syncing:  # setModified(False) below notifies the listener again
            return
        self._syncing = True
        try:
            self.note_closed_guide()
            chart_id = store.chart_id_of(self.group)
            stored = (store.read_state(self.doc, chart_id) if chart_id else None) or self.state
            if stored.link is not None:  # the source owns the data; the sheet is only a view
                self.calc.setModified(False)
                return
            read = self._read()
            # The data sheet owns cells and values only; annotations added meanwhile stay.
            state = replace(stored, cells=read.cells, values=read.values)
            if state != stored:
                chart.redraw(self.doc, self.group, state)
            self.state = state
            self.calc.setModified(False)
        except Exception:
            # Never let an exception escape into LibreOffice's notification loop.
            traceback.print_exc()
        finally:
            self._syncing = False

    def show(self, state: ChartState) -> None:
        """Write ``state`` into the open sheet, replacing what it showed."""
        if self._disposed:
            return
        self._syncing = True  # our own writes are no edits
        try:
            self._show(state)
            self.state = state
        except Exception:
            traceback.print_exc()
        finally:
            self._syncing = False

    def show_guide(self, state: ChartState) -> None:
        """Explain the sheet anew; its cells and the user's undo steps stay as they are."""
        self._syncing = True
        try:
            self.state = state
            self._format(state)
            self._update_view()
            self.calc.setModified(False)
        except Exception:
            traceback.print_exc()
        finally:
            self._syncing = False

    def _show(self, state: ChartState) -> None:
        sheet = self._sheet()
        sheet.unprotect("")
        self._used().clearContents(_CONTENTS)
        if state.link is None:
            self._write(state)
        else:
            self._write_view(state)
        self._format(state)
        if state.kind == "gantt":
            self._show_dates()
        if state.link is not None:
            sheet.protect("")
        frame = self.calc.getCurrentController().getFrame()
        if state.link is None:
            frame.setTitle(text("datasheet_title", self.locale))
        else:
            source = links.describe(state.link)
            frame.setTitle(text("datasheet_title_linked", self.locale, source=source))
        self._update_view()
        # Calc records all this, also while its undo manager is locked: the user's first undo would
        # take the formats away, the next ones the data.
        self.calc.getUndoManager().clear()
        self.calc.setModified(False)

    def _update_view(self) -> None:
        # A window that has just opened cannot show info bars yet.
        ui.when_ready(uno.getComponentContext(), f"datasheet:{self.calc.RuntimeUID}", self._on_view)

    def _format(self, state: ChartState) -> None:
        """Set off the headings, as whole rows and columns (see the module docstring)."""
        wanted = guide(state)
        headings = wanted.header_row, wanted.header_column
        if headings == self._headings:
            return
        self._headings = headings
        sheet = self._sheet()
        row, column = sheet.getRows().getByIndex(0), sheet.getColumns().getByIndex(0)
        # The corner belongs to both, so what is a heading is written last.
        parts = ((column, wanted.header_column), (row, wanted.header_row))
        for part, heading in sorted(parts, key=lambda item: item[1]):
            part.CharWeight = _BOLD if heading else _NORMAL
        row.CellBackColor = _HEADER_FILL if wanted.header_row else _NO_FILL

    def _set_widths(self, state: ChartState) -> None:
        """Only when the sheet opens: later the widths are the user's."""
        columns = self._sheet().getColumns()
        for index, width in enumerate(guide(state).widths):
            columns.getByIndex(index).Width = width

    def _on_view(self) -> bool:
        """Everything that needs a window the user sees; ``False`` while it is not ready."""
        controller = self.calc.getCurrentController()
        if not ui.is_visible(controller.getFrame()):
            return True
        shown = guide(self.state)
        frozen = int(shown.header_column), int(shown.header_row)
        if frozen != self._frozen:
            controller.freezeAtPosition(*frozen)
            self._frozen = frozen
        self._link_bar(controller)
        self._guide_bar(controller)
        return True

    def _link_bar(self, controller: Any) -> None:
        """While linked: where the data comes from, with buttons to open the source or remove
        the link."""
        link = self.state.link
        if controller.hasInfobar(_INFOBAR):
            controller.removeInfobar(_INFOBAR)
        if link is None:
            return
        buttons = tuple(
            uno.createUnoStruct("com.sun.star.beans.StringPair", text(key, self.locale), command)
            for key, command in (
                ("menu_open_source", "org.librecharts:OpenSource"),
                ("menu_remove_link", "org.librecharts:RemoveLink"),
            )
        )
        controller.appendInfobar(
            _INFOBAR,
            text("datasheet_linked", self.locale, source=links.describe(link)),
            text("datasheet_linked_hint", self.locale),
            _INFO,
            buttons,
            False,
        )

    def _guide_bar(self, controller: Any) -> None:
        """What the rows and columns mean, unless the user closed that for this kind of chart.

        Not for a linked chart: its data sheet cannot be edited.
        """
        self.note_closed_guide()
        hidden = self.state.kind in settings.read(settings.HIDDEN_GUIDES, ())
        wanted = None if self.state.link is not None or hidden else guide(self.state).hint
        if wanted == self._hint:
            return
        if self._hint is not None:
            self._hint = None
            controller.removeInfobar(GUIDE_BAR)
        if wanted is not None:
            hint = text(wanted, self.locale)
            controller.appendInfobar(GUIDE_BAR, "LibreCharts", hint, _INFO, (), True)
            self._hint = wanted

    def note_closed_guide(self) -> None:
        """Remember that the user closed the hint. LibreOffice does not tell, so this looks
        whether the bar is still there: after an edit and before the window closes."""
        if self._hint is None or self.calc.getCurrentController().hasInfobar(GUIDE_BAR):
            return
        self._hint = None
        hidden = tuple(settings.read(settings.HIDDEN_GUIDES, ()))
        if self.state.kind not in hidden:
            settings.write(settings.HIDDEN_GUIDES, (*hidden, self.state.kind))

    def to_front(self) -> None:
        self.calc.getCurrentController().getFrame().getContainerWindow().toFront()

    def close(self) -> None:
        if self._disposed:
            return
        try:
            self.calc.close(True)
        except Exception:
            traceback.print_exc()

    def ended(self) -> None:
        """Unregister all listeners and let go of the chart.

        Called when the data sheet or the presentation goes away. The session and its listeners
        know each other, so Python frees them at some later time, on any thread. For a shape that
        could be just while its document closes, which crashes LibreOffice (ADR 0050).
        """
        if self._disposed:
            return
        self._disposed = True
        self.group = None
        sheetwindow.closing_sheet(*self.key)  # a close by the API sends no event before it
        _sessions.pop(self.key, None)
        with contextlib.suppress(Exception):  # the presentation may already be gone
            self.doc.removeDocumentEventListener(self._doc_listener)
        with contextlib.suppress(Exception):  # the calc doc is being disposed right now
            self.calc.removeModifyListener(self._calc_listener)
            self.calc.removeDocumentEventListener(self._calc_listener)

    def _sheet(self) -> Any:
        return self.calc.getSheets().getByIndex(0)

    def _write(self, state: ChartState) -> None:
        if not state.cells or not state.cells[0]:
            return
        rows, columns = len(state.cells), len(state.cells[0])
        self._sheet().getCellRangeByPosition(0, 0, columns - 1, rows - 1).setFormulaArray(
            state.cells
        )

    def _write_view(self, state: ChartState) -> None:
        if not state.cells or not state.cells[0]:
            return
        rows, columns = len(state.cells), len(state.cells[0])
        self._sheet().getCellRangeByPosition(0, 0, columns - 1, rows - 1).setDataArray(
            links.view(state)
        )

    def _used(self) -> Any:
        sheet = self._sheet()
        cursor = sheet.createCursor()
        cursor.gotoEndOfUsedArea(False)
        end = cursor.getRangeAddress()
        return sheet.getCellRangeByPosition(0, 0, end.EndColumn, end.EndRow)

    def _show_dates(self) -> None:
        """Show the start and end columns of a Gantt sheet as dates, not serial numbers.

        Every bar pair gets the format (B/C, F/G, H/I, ...), so that a pair typed into the sheet
        is read as a date too. The standard date format of the Calc document's locale, so that
        dates typed in that locale's style are recognised as well.
        """
        formats = self.calc.getNumberFormats()
        key = formats.getStandardFormat(_DATE, Locale())
        columns = self._sheet().getColumns()
        width = max(len(self.state.cells[0]) if self.state.cells else 0, 11)  # four bar pairs
        for start, end in pairs(width):
            for column in (start, end):
                columns.getByIndex(column).NumberFormat = key

    def _read(self) -> ChartState:
        used = self._used()
        return state_from_sheet(
            self.state.kind, self.state.grouping, used.getFormulaArray(), used.getDataArray()
        )


class _CalcListener(unohelper.Base, XModifyListener, XDocumentEventListener):
    def __init__(self, session: _Session) -> None:
        self.session = session

    def modified(self, event: Any) -> None:
        self.session.sync()

    def documentEventOccured(self, event: Any) -> None:  # sic, UNO spelling
        if event.EventName in _CLOSING:
            try:
                sheetwindow.closing_sheet(*self.session.key)
                self.session.note_closed_guide()
            except Exception:
                traceback.print_exc()

    def disposing(self, event: Any) -> None:
        self.session.ended()


class _DocListener(unohelper.Base, XDocumentEventListener):
    """Closes the data sheet when the presentation goes away."""

    def __init__(self, session: _Session) -> None:
        self.session = session

    def documentEventOccured(self, event: Any) -> None:  # sic, UNO spelling
        if event.EventName in _CLOSING:  # before LibreOffice remembers the window's place
            with contextlib.suppress(Exception):
                sheetwindow.release(str(self.session.doc.RuntimeUID))
        elif event.EventName == "OnUnload":
            self.session.close()

    def disposing(self, event: Any) -> None:
        self.session.close()
