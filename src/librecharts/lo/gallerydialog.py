# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""The chart gallery: search, list, preview and hint of every chart and template (M40, ADR 0047).

What it lists and finds is ``core/gallery.py``. The dialog only returns the choice; the caller
inserts the chart after the dialog is closed.
"""

from __future__ import annotations

import traceback
from collections.abc import Sequence
from typing import Any

import uno
import unohelper
from com.sun.star.awt import XActionListener, XItemListener, XKeyListener, XTextListener

from librecharts.core import gallery
from librecharts.core.gallery import Item
from librecharts.core.messages import text
from librecharts.lo import ui

_PUSH_BUTTON_CANCEL = 2
_KEY_DOWN = 1024  # com.sun.star.awt.Key.DOWN
_ISOTROPIC = 1  # com.sun.star.awt.ImageScaleMode.ISOTROPIC


def ask(ctx: Any, frame: Any, items: Sequence[Item], last: str = "") -> Item | None:
    """The entry the user picked, or ``None`` if cancelled. ``last`` is the command of the entry
    that is selected first."""
    dialog = Gallery(ctx, frame, items, last)
    try:
        dialog.window.getControl("search").setFocus()
        dialog.window.execute()
    finally:
        dialog.window.dispose()
    return dialog.outcome


class Gallery:
    """The dialog's window and what it shows now."""

    def __init__(self, ctx: Any, frame: Any, items: Sequence[Item], last: str = "") -> None:
        self.items = self.shown = tuple(items)
        self.outcome: Item | None = None
        self.locale = ui.ui_locale(ctx)
        self.images = ui.extension_url(ctx)
        self.window = _build(ctx, frame, self.locale)
        listener = _Listener(self)
        self.window.getControl("search").addTextListener(listener)
        self.window.getControl("search").addKeyListener(listener)
        entries = self.window.getControl("entries")
        entries.addItemListener(listener)
        entries.addActionListener(listener)  # a double-click
        self.window.getControl("ok").addActionListener(listener)
        self._list(gallery.position(self.shown, last))

    def search(self, query: str) -> None:
        """Show what matches ``query``, the best match selected."""
        found = gallery.search(self.items, query)
        if found != self.shown:
            self.shown = found
            self._list(0)

    def _list(self, position: int) -> None:
        model = self.window.getModel().getByName("entries")
        _set(model, "StringItemList", "[]string", tuple(item.title for item in self.shown))
        _set(model, "SelectedItems", "[]short", (position,) if self.shown else ())
        if self.shown:
            self.window.getControl("entries").makeVisible(position)
        self.describe()

    def selected(self) -> Item | None:
        positions = self.window.getModel().getByName("entries").SelectedItems
        if positions and 0 <= positions[0] < len(self.shown):
            return self.shown[positions[0]]
        return None

    def describe(self) -> None:
        """Preview and hint of the selected entry."""
        item = self.selected()
        model = self.window.getModel()
        model.getByName("hint").Label = item.hint if item else text("gallery_none", self.locale)
        model.getByName("ok").Enabled = item is not None
        model.getByName("preview").ImageURL = (
            f"{self.images}/images/previews/{item.preview}.png" if item and self.images else ""
        )

    def into_list(self) -> None:
        if self.shown:
            self.window.getControl("entries").setFocus()

    def choose(self) -> None:
        item = self.selected()
        if item is not None and self.outcome is None:
            self.outcome = item
            self.window.endExecute()


class _Listener(unohelper.Base, XTextListener, XKeyListener, XItemListener, XActionListener):
    """Every event of the dialog; nothing may raise into LibreOffice."""

    def __init__(self, dialog: Gallery) -> None:
        self.dialog = dialog

    def textChanged(self, event: Any) -> None:
        try:
            self.dialog.search(self.dialog.window.getControl("search").getText())
        except Exception:
            traceback.print_exc()

    def keyPressed(self, event: Any) -> None:
        try:
            if event.KeyCode == _KEY_DOWN:
                self.dialog.into_list()
        except Exception:
            traceback.print_exc()

    def keyReleased(self, event: Any) -> None:
        pass

    def itemStateChanged(self, event: Any) -> None:
        try:
            self.dialog.describe()
        except Exception:
            traceback.print_exc()

    def actionPerformed(self, event: Any) -> None:
        try:
            self.dialog.choose()
        except Exception:
            traceback.print_exc()

    def disposing(self, event: Any) -> None:
        pass


def _set(model: Any, name: str, kind: str, value: tuple[Any, ...]) -> None:
    uno.invoke(model, "setPropertyValue", (name, uno.Any(kind, value)))


def _build(ctx: Any, frame: Any, locale: str) -> Any:
    smgr = ctx.ServiceManager
    model = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlDialogModel", ctx)
    model.Title, model.Width, model.Height = text("gallery_title", locale), 282, 186

    def add(kind: str, name: str, x: int, y: int, width: int, height: int, **props: Any) -> None:
        control = model.createInstance(f"com.sun.star.awt.UnoControl{kind}Model")
        model.insertByName(name, control)
        control.PositionX, control.PositionY = x, y
        control.Width, control.Height = width, height
        for prop, value in props.items():
            setattr(control, prop, value)

    add("FixedText", "search_label", 10, 10, 46, 10, Label=text("gallery_search", locale))
    add("Edit", "search", 58, 8, 214, 13)
    add("ListBox", "entries", 10, 28, 118, 126, Dropdown=False)
    add(
        "ImageControl",
        "preview",
        136,
        28,
        136,
        90,
        ScaleImage=True,
        ScaleMode=_ISOTROPIC,
        Tabstop=False,
    )
    add("FixedText", "hint", 136, 122, 136, 32, Label="", MultiLine=True)
    add(
        "Button",
        "ok",
        158,
        164,
        55,
        14,
        Label=text("panel_insert_button", locale),
        DefaultButton=True,
    )
    add(
        "Button",
        "cancel",
        217,
        164,
        55,
        14,
        Label=text("button_cancel", locale),
        PushButtonType=_PUSH_BUTTON_CANCEL,
    )
    dialog = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlDialog", ctx)
    dialog.setModel(model)
    toolkit = smgr.createInstanceWithContext("com.sun.star.awt.Toolkit", ctx)
    dialog.createPeer(toolkit, frame.getContainerWindow())
    return dialog
