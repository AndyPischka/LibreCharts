# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""The dialog that edits the agenda: its chapters, their levels and their dividers.

It edits a ``core/agendadraft.py`` draft and changes nothing itself: *OK* hands over what
``lo/agenda.py`` applies as one undo step. Enter in the title field adds the next chapter, so an
outline is typed in one go; a double-click on a chapter applies and goes to its divider. The dialog
can be made larger: the list grows with it, the fields widen and the buttons stay at their edge.
"""

from __future__ import annotations

import traceback
from collections.abc import Mapping
from typing import Any

import uno
import unohelper
from com.sun.star.awt import (
    Selection,
    Size,
    XActionListener,
    XItemListener,
    XKeyListener,
    XMouseListener,
    XTextListener,
    XWindowListener,
)
from com.sun.star.awt.grid import XGridSelectionListener

from librecharts.core import agendadraft
from librecharts.core.agenda import Agenda, numbers
from librecharts.core.agendadraft import Draft, Edit
from librecharts.core.messages import text
from librecharts.lo import ui

_PUSH_BUTTON_CANCEL = 2  # com.sun.star.awt.PushButtonType.CANCEL
_RETURN = 1280  # com.sun.star.awt.Key.RETURN
_APPFONT = 17  # com.sun.star.util.MeasureUnit.APPFONT
_WIDTH, _HEIGHT = 294, 244  # "Map AppFont" units; the smallest size the controls are laid out for
_SINGLE = uno.Enum("com.sun.star.view.SelectionType", "SINGLE")
_INDENT = "      "  # in front of the title of a subchapter
_WARNING = 0xB35900
_VISIBLE_ROWS = 10  # the list gets a scrollbar beyond these
# How a control follows the size of the dialog, as factors for the extra width and height: it moves
# (x, y) or grows (width, height). Controls not listed stay.
_RIGHT, _BELOW, _WIDE = (1, 0, 0, 0), (0, 1, 0, 0), (0, 1, 1, 0)
_FOLLOW = {
    "rows": (0, 0, 1, 1),
    "new": _RIGHT,
    "up": _RIGHT,
    "down": _RIGHT,
    "to_chapter": _RIGHT,
    "to_subchapter": _RIGHT,
    "delete": _RIGHT,
    "title_label": _BELOW,
    "title": _WIDE,
    "slide_label": _BELOW,
    "slide": _WIDE,
    "place": _BELOW,
    "remove": _BELOW,
    "hint": _WIDE,
    "ok": (1, 1, 0, 0),
    "cancel": (1, 1, 0, 0),
}
# name, message, top of the buttons right of the list
_SIDE = (
    ("new", "agenda_new", 10),
    ("up", "agenda_up", 30),
    ("down", "agenda_down", 46),
    ("to_chapter", "agenda_to_chapter", 66),
    ("to_subchapter", "agenda_to_subchapter", 82),
    ("delete", "agenda_delete", 102),
)


def ask(ctx: Any, frame: Any, start: Draft, titles: Mapping[int, str]) -> Edit | None:
    """What the user changed, or ``None`` if cancelled. ``titles`` name the slides of
    ``start.starts``."""
    session = Session(ctx, frame, start, titles)
    try:
        session.dialog.execute()
    finally:
        session.dialog.dispose()
    return session.outcome


class Session(
    unohelper.Base,
    XActionListener,
    XItemListener,
    XKeyListener,
    XMouseListener,
    XTextListener,
    XGridSelectionListener,
    XWindowListener,
):
    """The open dialog and the draft it shows."""

    def __init__(self, ctx: Any, frame: Any, start: Draft, titles: Mapping[int, str]) -> None:
        self.locale = ui.ui_locale(ctx)
        self.draft, self.titles = start, titles
        # the slide a divider goes before: the current one, else the next that can take one
        later = [n for n in start.starts if n >= (start.current or 0)]
        self.before = (later or list(start.starts) or [0])[0]
        self.outcome: Edit | None = None
        self.selected = 0
        self.busy = False  # while the dialog writes its own controls
        self.error = ""
        self.dialog, self.data = _build(ctx, frame, self.locale)
        for name, _, _ in _SIDE:
            self.dialog.getControl(name).addActionListener(self)
        for name in ("place", "remove", "ok"):
            self.dialog.getControl(name).addActionListener(self)
        rows = self.dialog.getControl("rows")
        rows.addSelectionListener(self)
        rows.addMouseListener(self)
        self.dialog.getControl("title").addTextListener(self)
        self.dialog.getControl("title").addKeyListener(self)
        self.dialog.getControl("slide").addItemListener(self)
        self.base = {}
        for name in _FOLLOW:
            model = self.dialog.getModel().getByName(name)
            self.base[name] = (model.PositionX, model.PositionY, model.Width, model.Height)
        self.dialog.addWindowListener(self)
        self.show()

    # what the user does

    def actionPerformed(self, event: Any) -> None:
        try:
            self.press(str(event.Source.getModel().Name))
        except Exception:
            traceback.print_exc()

    def press(self, name: str) -> None:
        draft, at = self.draft, self.selected
        self.error = ""
        if name == "ok":
            self.finish()
            return
        if name == "new":
            draft, at = agendadraft.add(draft, at, text("agenda_new_chapter", self.locale))
        elif name in ("up", "down"):
            draft, at = agendadraft.move(draft, at, -1 if name == "up" else 1)
        elif name in ("to_chapter", "to_subchapter"):
            draft = agendadraft.set_level(draft, at, 1 if name == "to_chapter" else 2)
        elif name == "delete" and len(draft.chapters) > 1:
            draft = agendadraft.delete(draft, at)
        elif name == "place":
            draft = agendadraft.place(draft, draft.chapters[at].id, self.before)
        elif name == "remove":
            draft = agendadraft.unplace(draft, draft.chapters[at].id)
        self.draft, self.selected = draft, min(at, len(draft.chapters) - 1)
        self.show()
        if name == "new":  # ready to type the title over
            field = self.dialog.getControl("title")
            field.setFocus()
            field.setSelection(Selection(0, len(field.getText())))

    def selectionChanged(self, event: Any) -> None:
        try:
            rows = self.dialog.getControl("rows").getSelectedRows()
            if not self.busy and rows:
                self.selected = int(rows[0])
                self._follow()
                self.show(rows=False)
        except Exception:
            traceback.print_exc()

    def textChanged(self, event: Any) -> None:
        try:
            if self.busy:
                return
            title = str(self.dialog.getControl("title").getText())
            self.draft = agendadraft.rename(self.draft, self.selected, title)
            self.error = ""
            self.data.updateCellData(1, self.selected, self._title(self.selected))
        except Exception:
            traceback.print_exc()

    def itemStateChanged(self, event: Any) -> None:
        try:
            position = int(self.dialog.getControl("slide").getSelectedItemPos())
            if not self.busy and 0 <= position < len(self.draft.starts):
                self.before = self.draft.starts[position]
        except Exception:
            traceback.print_exc()

    def keyPressed(self, event: Any) -> None:
        try:
            title = str(self.dialog.getControl("title").getText())
            # Enter again on an untouched new chapter adds nothing
            if event.KeyCode == _RETURN and title != text("agenda_new_chapter", self.locale):
                self.press("new")
        except Exception:
            traceback.print_exc()

    def keyReleased(self, event: Any) -> None:
        pass

    def mousePressed(self, event: Any) -> None:
        try:
            row = event.Source.getRowAtPoint(event.X, event.Y) if event.ClickCount == 2 else -1
            if row >= 0:
                self.open(int(row))
        except Exception:
            traceback.print_exc()

    def mouseReleased(self, event: Any) -> None:
        pass

    def mouseEntered(self, event: Any) -> None:
        pass

    def mouseExited(self, event: Any) -> None:
        pass

    def open(self, row: int) -> None:
        """Apply the changes and go to the divider of the chapter in ``row``."""
        self.selected, chapter_id = row, self.draft.chapters[row].id
        if chapter_id in agendadraft.dividers(self.draft):
            self.finish(show=chapter_id)
        else:
            self.error = text("agenda_no_divider_yet", self.locale)
            self.show()

    def _follow(self) -> None:
        """Offer the slide the selected chapter's divider stands before."""
        plan = agendadraft.planned(self.draft)
        divider = agendadraft.dividers(self.draft).get(self.draft.chapters[self.selected].id)
        if divider is not None:
            behind = (n for n in self.draft.starts if plan.numbers[n] > divider)
            self.before = next(behind, self.before)

    def finish(self, show: str = "") -> None:
        empty = next((i for i, c in enumerate(self.draft.chapters) if not c.title.strip()), None)
        if empty is not None:  # keep the dialog open and say what is wrong
            self.selected, self.error = empty, text("agenda_empty_title", self.locale)
            self.show()
            return
        self.outcome = agendadraft.result(self.draft, show)
        self.dialog.endExecute()

    def windowResized(self, event: Any) -> None:
        try:
            pixels = Size(event.Width, event.Height)
            size = self.dialog.getPeer().convertSizeToLogic(pixels, _APPFONT)
            self.arrange(max(size.Width - _WIDTH, 0), max(size.Height - _HEIGHT, 0))
        except Exception:
            traceback.print_exc()

    def windowMoved(self, event: Any) -> None:
        pass

    def windowShown(self, event: Any) -> None:
        pass

    def windowHidden(self, event: Any) -> None:
        pass

    def disposing(self, event: Any) -> None:
        pass

    def arrange(self, wider: int, higher: int) -> None:
        """Lay the controls out for a dialog that much larger than the smallest one."""
        for name, (x, y, width, height) in self.base.items():
            right, down, wide, high = _FOLLOW[name]
            model = self.dialog.getModel().getByName(name)
            model.PositionX, model.PositionY = x + right * wider, y + down * higher
            model.Width, model.Height = width + wide * wider, height + high * higher

    # what the dialog shows

    def _list_slides(self, plan: agendadraft.Plan) -> None:
        """The slides a divider can go before, numbered as they will be."""
        items = []
        for number in self.draft.starts:
            new, title = str(plan.numbers[number]), self.titles.get(number, "")
            key = "agenda_slide_item" if title else "agenda_on_slide"
            items.append(text(key, self.locale, number=new, title=title))
        model = self.dialog.getModel().getByName("slide")
        selected = (
            (self.draft.starts.index(self.before),) if self.before in self.draft.starts else ()
        )
        _set_typed(model, "StringItemList", "[]string", tuple(items))
        _set_typed(model, "SelectedItems", "[]short", selected)

    def _title(self, index: int) -> str:
        chapter = self.draft.chapters[index]
        return (_INDENT if chapter.level > 1 else "") + chapter.title

    def show(self, rows: bool = True) -> None:
        draft, at = self.draft, self.selected
        self.busy = True
        try:
            plan = agendadraft.planned(draft)
            dividers = agendadraft.dividers(draft)
            disordered = agendadraft.out_of_order(draft)
            if rows:
                scroll = len(draft.chapters) > _VISIBLE_ROWS
                self.dialog.getModel().getByName("rows").VScroll = scroll
                self.data.removeAllRows()
                for i, number in enumerate(numbers(Agenda(draft.chapters))):
                    slide = dividers.get(draft.chapters[i].id)
                    where = "-"
                    if slide is not None:
                        where = text("agenda_on_slide", self.locale, number=str(slide))
                        where += "  !" if draft.chapters[i].id in disordered else ""
                    self.data.addRow("", (number, self._title(i), where))
                self.dialog.getControl("rows").selectRow(at)
            chapter = draft.chapters[at]
            self.dialog.getControl("title").setText(chapter.title)
            self._list_slides(plan)
            for name, enabled in (
                ("up", at > 0),
                ("down", at < len(draft.chapters) - 1),
                ("to_chapter", chapter.level > 1),
                ("to_subchapter", at > 0 and chapter.level == 1),
                ("delete", len(draft.chapters) > 1),
                ("place", bool(draft.starts)),
                ("remove", chapter.id in dividers),
            ):
                self.dialog.getModel().getByName(name).Enabled = enabled
            hint = self.error
            if not hint and disordered:
                hint = text("agenda_order_hint", self.locale)
            if not hint and not draft.starts:
                hint = text("agenda_place_hint", self.locale)
            label = self.dialog.getModel().getByName("hint")
            label.Label = hint
            label.TextColor = _WARNING
        finally:
            self.busy = False


def _set_typed(model: Any, name: str, kind: str, value: Any) -> None:
    uno.invoke(model, "setPropertyValue", (name, uno.Any(kind, value)))


def _build(ctx: Any, frame: Any, locale: str) -> tuple[Any, Any]:
    """The dialog control, not yet shown, and the data of its list. Sizes are in "Map AppFont"
    units."""
    smgr = ctx.ServiceManager
    model = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlDialogModel", ctx)
    model.Title = text("agenda_dialog_title", locale)
    model.Width, model.Height = _WIDTH, _HEIGHT
    model.Sizeable = True

    def add(kind: str, name: str, x: int, y: int, width: int, height: int, **props: Any) -> Any:
        control = model.createInstance(f"com.sun.star.awt.{kind}Model")
        model.insertByName(name, control)
        control.Name = name  # actionPerformed tells the buttons apart by it
        control.PositionX, control.PositionY = x, y
        control.Width, control.Height = width, height
        for prop, value in props.items():
            setattr(control, prop, value)
        return control

    columns = smgr.createInstanceWithContext("com.sun.star.awt.grid.DefaultGridColumnModel", ctx)
    for key, width in (
        ("agenda_column_number", 24),
        ("agenda_column_title", 112),
        ("agenda_column_divider", 46),
    ):
        column = columns.createColumn()
        column.Title, column.ColumnWidth = text(key, locale), width
        column.Flexibility = 1 if key == "agenda_column_title" else 0  # takes the extra width
        columns.addColumn(column)
    data = smgr.createInstanceWithContext("com.sun.star.awt.grid.DefaultGridDataModel", ctx)
    add(
        "grid.UnoControlGrid",
        "rows",
        10,
        10,
        194,
        130,
        ColumnModel=columns,
        GridDataModel=data,
        ShowColumnHeader=True,
        SelectionModel=_SINGLE,
        HelpText=text("agenda_dblclick_hint", locale),
        HScroll=False,
        VScroll=False,
    )
    for name, key, top in _SIDE:
        add("UnoControlButton", name, 210, top, 74, 14, Label=text(key, locale))
    add(
        "UnoControlFixedText",
        "title_label",
        10,
        148,
        30,
        10,
        Label=text("agenda_title_label", locale),
    )
    add("UnoControlEdit", "title", 42, 146, 162, 12, MaxTextLen=120)
    add(
        "UnoControlFixedText",
        "slide_label",
        10,
        166,
        30,
        10,
        Label=text("agenda_before_label", locale),
    )
    add("UnoControlListBox", "slide", 42, 164, 162, 12, Dropdown=True, LineCount=12)
    add("UnoControlButton", "place", 42, 180, 80, 14, Label=text("agenda_place", locale))
    add("UnoControlButton", "remove", 126, 180, 78, 14, Label=text("agenda_remove_divider", locale))
    add("UnoControlFixedText", "hint", 10, 200, 274, 18, Label="", MultiLine=True)
    add("UnoControlButton", "ok", 180, 224, 50, 14, Label=text("button_ok", locale))
    add(
        "UnoControlButton",
        "cancel",
        234,
        224,
        50,
        14,
        Label=text("button_cancel", locale),
        PushButtonType=_PUSH_BUTTON_CANCEL,
    )
    dialog = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlDialog", ctx)
    dialog.setModel(model)
    toolkit = smgr.createInstanceWithContext("com.sun.star.awt.Toolkit", ctx)
    dialog.createPeer(toolkit, frame.getContainerWindow())
    return dialog, data
