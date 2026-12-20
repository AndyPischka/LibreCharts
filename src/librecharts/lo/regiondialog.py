# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""The dialog for a coloured region of a scatter chart (M35): edges, colour, text and, for a new
one, a grid. ``core/regions.py`` validates and applies what it returns."""

from __future__ import annotations

import traceback
from typing import Any
from urllib.parse import urlencode

import uno
import unohelper
from com.sun.star.awt import XActionListener, XItemListener

from librecharts.core import regions, style
from librecharts.core.messages import text
from librecharts.core.model import ChartState, Region
from librecharts.lo import scheme, ui

_PUSH_BUTTON_CANCEL = 2  # com.sun.star.awt.PushButtonType.CANCEL
_RED = 0xCC0000


def ask(ctx: Any, frame: Any, state: ChartState, index: int | None) -> str | None:
    """The arguments of ``AddRegion`` (``index`` is ``None``) or ``EditRegion`` the user chose,
    ``None`` if cancelled."""
    locale = ui.ui_locale(ctx)
    look = scheme.load(frame.getController().getModel())
    region = Region(color=len(state.regions)) if index is None else state.regions[index]
    dialog = _build(ctx, frame, locale, state, region, look, grid=index is None)
    listener = _Listener(dialog, locale, state, index, look)
    dialog.getControl("ok").addActionListener(listener)
    dialog.getControl("color").addItemListener(listener)
    try:
        dialog.execute()
    finally:
        dialog.dispose()
    return listener.outcome


class _Listener(unohelper.Base, XActionListener, XItemListener):
    """OK (validate, then close) and the sample of the chosen colour."""

    def __init__(
        self, dialog: Any, locale: str, state: ChartState, index: int | None, look: style.Scheme
    ) -> None:
        self.dialog, self.locale, self.state = dialog, locale, state
        self.index, self.look = index, look
        self.outcome: str | None = None

    def _color(self) -> int:
        chosen = self.dialog.getModel().getByName("color").SelectedItems
        return chosen[0] if chosen else 0

    def _query(self) -> str:
        names = [*regions.EDGES, "text", *(("columns", "rows") if self.index is None else ())]
        values = {name: str(self.dialog.getControl(name).getText()) for name in names}
        values["color"] = str(self._color())
        if self.index is not None:
            values["index"] = str(self.index)
        return urlencode(values)

    def actionPerformed(self, event: Any) -> None:
        try:
            query = self._query()
            command = "AddRegion" if self.index is None else "EditRegion"
            try:
                regions.changed(self.state, query, command)
            except regions.RegionError as exc:  # keep the dialog open and say what is wrong
                self.dialog.getModel().getByName("error").Label = text(exc.key, self.locale)
                return
            self.outcome = query
            self.dialog.endExecute()
        except Exception:
            traceback.print_exc()

    def itemStateChanged(self, event: Any) -> None:
        try:
            sample = self.dialog.getModel().getByName("sample")
            sample.BackgroundColor = self.look.tint(self._color())
        except Exception:
            traceback.print_exc()

    def disposing(self, event: Any) -> None:
        pass


def _build(
    ctx: Any,
    frame: Any,
    locale: str,
    state: ChartState,
    region: Region,
    look: style.Scheme,
    *,
    grid: bool,
) -> Any:
    """The dialog control, not yet shown. Sizes are in "Map AppFont" units."""
    smgr = ctx.ServiceManager
    model = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlDialogModel", ctx)
    model.Title, model.Width = text("region_title", locale), 214

    def add(kind: str, name: str, x: int, y: int, width: int, height: int, **props: Any) -> None:
        control = model.createInstance(f"com.sun.star.awt.UnoControl{kind}Model")
        model.insertByName(name, control)
        control.PositionX, control.PositionY = x, y
        control.Width, control.Height = width, height
        for prop, value in props.items():
            setattr(control, prop, value)

    def row(key: str, top: int, *fields: tuple[str, str]) -> None:
        """A label and two short edit fields."""
        add("FixedText", key, 10, top + 2, 70, 10, Label=text(key, locale))
        for position, (name, value) in enumerate(fields):
            add("Edit", name, 82 + position * 64, top, 58, 12, Text=value)

    separator = state.format.separator
    edges = {name: regions.edge_text(getattr(region, name), separator) for name in regions.EDGES}
    row("region_x", 10, ("x1", edges["x1"]), ("x2", edges["x2"]))
    row("region_y", 28, ("y1", edges["y1"]), ("y2", edges["y2"]))
    add(
        "FixedText",
        "open_hint",
        82,
        44,
        122,
        18,
        Label=text("region_open_hint", locale),
        MultiLine=True,
    )
    entry = region.color % len(look.palette)
    add("FixedText", "color_label", 10, 68, 70, 10, Label=text("panel_color", locale))
    titles = tuple(text("menu_color", locale, index=str(i + 1)) for i in range(len(look.palette)))
    add("ListBox", "color", 82, 66, 96, 12, Dropdown=True)
    colours = model.getByName("color")
    for prop, kind, value in (
        ("StringItemList", "[]string", titles),
        ("SelectedItems", "[]short", (entry,)),
    ):
        uno.invoke(colours, "setPropertyValue", (prop, uno.Any(kind, value)))
    add("FixedText", "sample", 184, 66, 20, 12, Label="", BackgroundColor=look.tint(entry))
    add("FixedText", "text_label", 10, 86, 70, 10, Label=text("region_text", locale))
    add("Edit", "text", 82, 84, 122, 12, Text=region.text, MaxTextLen=80)
    bottom = 102
    if grid:
        row("region_grid", bottom, ("columns", "1"), ("rows", "1"))
        bottom += 18
    add("FixedText", "error", 10, bottom, 194, 20, Label="", TextColor=_RED, MultiLine=True)
    buttons = bottom + 24
    add("Button", "ok", 100, buttons, 50, 14, Label=text("button_ok", locale), DefaultButton=True)
    add(
        "Button",
        "cancel",
        154,
        buttons,
        50,
        14,
        Label=text("button_cancel", locale),
        PushButtonType=_PUSH_BUTTON_CANCEL,
    )
    model.Height = buttons + 22
    dialog = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlDialog", ctx)
    dialog.setModel(model)
    toolkit = smgr.createInstanceWithContext("com.sun.star.awt.Toolkit", ctx)
    dialog.createPeer(toolkit, frame.getContainerWindow())
    return dialog
