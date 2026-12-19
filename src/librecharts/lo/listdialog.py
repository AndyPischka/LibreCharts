# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""A dialog to pick one entry of a list: an icon (M26) or a chart template (M36)."""

from __future__ import annotations

import traceback
from collections.abc import Sequence
from typing import Any

import unohelper
from com.sun.star.awt import XActionListener

from librecharts.core.messages import text
from librecharts.lo import ui

_PUSH_BUTTON_CANCEL = 2


def ask(ctx: Any, frame: Any, title_key: str, entries: Sequence[str]) -> int | None:
    """The index of the entry the user picked, or ``None`` if cancelled."""
    dialog = _build(ctx, frame, ui.ui_locale(ctx), title_key, entries)
    outcome: list[int] = []
    choose = _Choose(dialog, outcome)
    dialog.getControl("ok").addActionListener(choose)
    dialog.getControl("entries").addActionListener(choose)  # a double-click on an entry
    try:
        dialog.execute()
    finally:
        dialog.dispose()
    return outcome[0] if outcome else None


class _Choose(unohelper.Base, XActionListener):
    def __init__(self, dialog: Any, outcome: list[int]) -> None:
        self.dialog, self.outcome = dialog, outcome

    def actionPerformed(self, event: Any) -> None:
        try:
            index = int(self.dialog.getControl("entries").getSelectedItemPos())
            if index >= 0 and not self.outcome:
                self.outcome.append(index)
                self.dialog.endExecute()
        except Exception:
            traceback.print_exc()

    def disposing(self, event: Any) -> None:
        pass


def _build(ctx: Any, frame: Any, locale: str, title_key: str, entries: Sequence[str]) -> Any:
    smgr = ctx.ServiceManager
    model = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlDialogModel", ctx)
    model.Title, model.Width, model.Height = text(title_key, locale), 190, 230

    def add(kind: str, name: str, x: int, y: int, width: int, height: int, **props: Any) -> None:
        control = model.createInstance(f"com.sun.star.awt.UnoControl{kind}Model")
        model.insertByName(name, control)
        control.PositionX, control.PositionY = x, y
        control.Width, control.Height = width, height
        for prop, value in props.items():
            setattr(control, prop, value)

    add(
        "ListBox",
        "entries",
        10,
        10,
        170,
        180,
        StringItemList=tuple(entries),
        SelectedItems=(0,),
        LineCount=10,
        Dropdown=False,
    )
    add("Button", "ok", 60, 200, 50, 14, Label=text("button_ok", locale), DefaultButton=True)
    add(
        "Button",
        "cancel",
        114,
        200,
        50,
        14,
        Label=text("button_cancel", locale),
        PushButtonType=_PUSH_BUTTON_CANCEL,
    )
    dialog = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlDialog", ctx)
    dialog.setModel(model)
    toolkit = smgr.createInstanceWithContext("com.sun.star.awt.Toolkit", ctx)
    dialog.createPeer(toolkit, frame.getContainerWindow())
    return dialog
