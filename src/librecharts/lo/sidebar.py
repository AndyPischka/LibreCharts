# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""The LibreCharts panels in the Impress sidebar (contents: core/panel.py).

Two decks with one panel each, registered by ``Sidebar.xcu`` (decks and panels) and
``Factories.xcu`` (the factory, which ``extension/entry.py`` implements with ``create``): the
*charts* panel (``.../Panel``) and the *presentation* panel (``.../Presentation``). A panel is a
plain window container with its controls. It follows the selection and the document: if only values
changed it writes them to the existing controls, else it builds its controls again and restores the
scroll position and the keyboard focus (ADR 0046). Nothing here may raise into LibreOffice's
listener handling.

Lists and checkboxes are only ever written through their model: ``selectItemPos`` and friends fire
the listeners, sometimes twice.
"""

from __future__ import annotations

import contextlib
import threading
import traceback
from typing import Any

import uno
import unohelper
from com.sun.star.awt import (
    XActionListener,
    XAdjustmentListener,
    XCallback,
    XFocusListener,
    XItemListener,
    XWindowListener,
)
from com.sun.star.beans import XPropertyChangeListener
from com.sun.star.ui import LayoutSize, XSidebarPanel, XToolPanel, XUIElement
from com.sun.star.util import XModifyListener
from com.sun.star.view import XSelectionChangeListener

from librecharts.core import swatch
from librecharts.core.menu import PROTOCOL
from librecharts.core.panel import (
    DEFAULT_COLLAPSED,
    LOCAL,
    Button,
    Choice,
    Context,
    Control,
    Entry,
    Flow,
    Icons,
    Label,
    Section,
    Swatches,
    Toggle,
    content,
    flow_columns,
    structure,
    toggled,
)
from librecharts.core.state_io import StateError
from librecharts.lo import (
    agenda,
    arrange,
    commands,
    scheme,
    settings,
    store,
    templates,
    textlinks,
    ui,
)
from librecharts.lo import elements as lo_elements

_TOOLPANEL = 7  # com.sun.star.ui.UIElementType.TOOLPANEL
_POSSIZE = 15  # com.sun.star.awt.PosSize.POSSIZE
CHARTS, PRESENTATION = "Panel", "Presentation"  # the last part of the resource URL

MARGIN, GAP, BUTTON_HEIGHT, LABEL_HEIGHT, HEADING_HEIGHT = 8, 4, 26, 18, 26
ROW_HEIGHT = 18  # one entry of a list that does not drop down
ICON_SIZE, SWATCH_SIZE, FLOW_MIN_WIDTH = 30, 24, 100
WRAP_HEIGHT = 16  # added for the second line of a label that does not fit in one
ACTION_WIDTH = 24
REMOVE_LABEL = chr(0xD7)  # multiplication sign
CHANGE_LABEL = chr(0x2026)  # ellipsis
OPEN_MARK, CLOSED_MARK = chr(0x25BE), chr(0x25B8)  # small triangles down and right
DEFAULT_WIDTH = 240
MIN_HEIGHT, SCROLLBAR_WIDTH, LINE_STEP = 150, 16, 30
CHOICE_DELAY = 0.3  # seconds after the last arrow key in a closed list, before it applies

Rect = tuple[int, int, int, int]
Key = tuple[str, int]  # a control of the content and the position within it


def create(ctx: Any, resource_url: str, args: Any) -> Any:
    """The panel for ``private:resource/toolpanel/org.librecharts/Panel`` (charts) or
    ``.../Presentation``; ``args`` as passed by LibreOffice's sidebar (``Frame``,
    ``ParentWindow``, ``Sidebar``)."""
    values = {a.Name: a.Value for a in args}
    part = PRESENTATION if resource_url.rstrip("/").endswith("/" + PRESENTATION) else CHARTS
    return _Panel(
        ctx, resource_url, values["Frame"], values["ParentWindow"], values.get("Sidebar"), part
    )


class _Panel(unohelper.Base, XUIElement, XToolPanel, XSidebarPanel):
    def __init__(
        self, ctx: Any, url: str, frame: Any, parent: Any, sidebar: Any, part: str = CHARTS
    ) -> None:
        # the attributes of XUIElement
        self.Frame, self.ResourceURL, self.Type = frame, url, _TOOLPANEL
        self.ctx, self.sidebar, self.part = ctx, sidebar, part
        self.locale = ui.ui_locale(ctx)
        self.shown: tuple[Section, ...] | None = None
        self.width, self.height = DEFAULT_WIDTH, 200  # of the container; of the content
        self.view_height = self.height  # what the sidebar gives the container
        self.offset = 0  # how far the content is scrolled up
        self.controls: list[tuple[Any, Rect]] = []  # scrolled with the content
        self.fixed: list[Any] = []  # the scrollbar
        self.values: dict[str, Control] = {}  # the content by key, always the latest
        self.built: dict[str, list[Any]] = {}  # the UNO controls of each key
        self.focused: Key | None = None
        self.series = 0  # picked in the lists of the panel
        self.template = 0
        self.chapter = ""
        self.chart_id: str | None = None
        self.images = ui.extension_url(ctx)
        self.graphics: dict[tuple[int, bool], Any] = {}
        self.disposers: list[Any] = []

        smgr = ctx.ServiceManager
        self.model = smgr.createInstanceWithContext(
            "com.sun.star.awt.UnoControlContainerModel", ctx
        )
        self.container = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlContainer", ctx)
        self.container.setModel(self.model)
        toolkit = smgr.createInstanceWithContext("com.sun.star.awt.Toolkit", ctx)
        self.container.createPeer(toolkit, parent)
        self.container.setPosSize(0, 0, self.width, self.view_height, _POSSIZE)
        self.container.setVisible(True)

        self.delayed = _Delayed(self)
        resized = _Resized(self)
        self.container.addWindowListener(resized)
        self.disposers.append(lambda: self.container.removeWindowListener(resized))
        controller = frame.getController()
        selection = _Changed(self)
        controller.addSelectionChangeListener(selection)
        self.disposers.append(lambda: controller.removeSelectionChangeListener(selection))
        if self.part == PRESENTATION:  # it marks the chapter of the current slide
            controller.addPropertyChangeListener("CurrentPage", selection)
            self.disposers.append(
                lambda: controller.removePropertyChangeListener("CurrentPage", selection)
            )
        document = controller.getModel()
        document.addModifyListener(selection)
        self.disposers.append(lambda: document.removeModifyListener(selection))
        self.disposers.append(selection.stop)
        self.disposers.append(self.delayed.cancel)
        self.refresh()

    # XUIElement
    def getRealInterface(self) -> Any:
        return self.container

    # XToolPanel
    def getWindow(self) -> Any:
        return self.container

    def createAccessible(self, parent: Any) -> Any:
        return None

    # XSidebarPanel
    def getHeightRequest(self) -> Any:
        # Take what fits; the panel scrolls itself when the sidebar gives it less than the content.
        return LayoutSize(MIN_HEIGHT, -1, self.height)

    def dispose(self) -> None:
        for disposer in self.disposers:
            with contextlib.suppress(Exception):  # the frame may be gone already
                disposer()
        self.disposers.clear()

    # content

    def refresh(self) -> None:
        """Show what the selection and the document say now, changing as little as possible."""
        sections = self._current()
        if sections == self.shown:
            return
        old, self.shown = self.shown, sections
        if old is None or structure(old) != structure(sections):
            self.draw()
        else:
            self._update(old, sections)

    def _current(self) -> tuple[Section, ...]:
        controller = self.Frame.getController()
        doc = controller.getModel()
        group = commands.selected_chart(controller)
        state = chart_id = None
        if group is not None:
            chart_id = store.resolve(doc, group)
            try:
                state = store.read_state(doc, chart_id) if chart_id else None
            except StateError:
                state = None
        if chart_id != self.chart_id:  # another chart starts at its first series
            self.chart_id, self.series = chart_id, 0
        texts = textlinks.selected(controller) if group is None else []
        linked = textlinks.target_of(doc, texts[0], claim=False) if len(texts) == 1 else None
        colours = scheme.load(doc)
        context = Context(
            scheme_name=colours.name,
            palette=colours.palette,
            element_selected=bool(lo_elements.selected_elements(controller)),
            shapes_selected=len(arrange.selected_shapes(controller)),
            has_agenda=agenda.stored(doc),
            # reads every slide: only for the panel that shows them
            chapters=agenda.chapters(doc) if self.part == PRESENTATION else (),
            chapter=self.chapter,
            slide=_slide_number(controller) if self.part == PRESENTATION else 0,
            templates=tuple(t.name for t, _path in templates.list_templates(self.ctx)),
            simulation=scheme.simulation(doc),
            text_selected=len(texts) == 1,
            text_link=None if linked is None else linked.stored,
            open_data=bool(settings.read(settings.OPEN_DATA, True, self.ctx)),
            series=self.series,
            template=self.template,
            collapsed=self._collapsed(),
        )
        panel = content(state, group is not None, self.locale, context)
        return panel.presentation if self.part == PRESENTATION else panel.charts

    def _collapsed(self) -> tuple[str, ...]:
        return tuple(settings.read(settings.COLLAPSED, DEFAULT_COLLAPSED, self.ctx))

    def draw(self) -> None:
        sections = self.shown
        if sections is None:
            return
        focused = self.focused
        self._clear()
        content_height = self._fill(sections, self.width)
        if content_height > self.view_height:  # narrower, to make room for the scrollbar
            self._clear()
            content_height = self._fill(sections, self.width - SCROLLBAR_WIDTH)
        self.offset = max(min(self.offset, content_height - self.view_height), 0)
        self.scroll_to(self.offset)
        if content_height > self.view_height:
            self._add_scrollbar(content_height)
        if content_height != self.height:
            self.height = content_height
            if self.sidebar is not None:
                self.sidebar.requestLayout()
        if focused is not None:
            self._focus(focused)

    def _focus(self, key: Key) -> None:
        """Give the keyboard focus back to the control that had it before the rebuild."""
        controls = self.built.get(key[0], [])
        if key[1] < len(controls):
            with contextlib.suppress(Exception):
                controls[key[1]].setFocus()
                self.focused = key

    def _clear(self) -> None:
        for control in [*self.fixed, *(control for control, _ in self.controls)]:
            self.container.removeControl(control)
            control.dispose()
        self.controls.clear()
        self.fixed.clear()
        self.built.clear()
        self.values.clear()
        self.focused = None

    def _fill(self, sections: tuple[Section, ...], width: int) -> int:
        """Create the controls for ``width``; the height of the content."""
        layout = _Layout(self, width)
        for section in sections:
            layout.section(section)
        return layout.y + MARGIN

    # in-place updates

    def _update(self, old: tuple[Section, ...], new: tuple[Section, ...]) -> None:
        for before, after in zip(old, new, strict=True):
            if after.collapsed:
                continue
            for previous, control in zip(before.controls, after.controls, strict=True):
                if previous != control:
                    self._write(control)

    def _write(self, control: Control) -> None:
        """Write the values of ``control`` to its existing UNO controls."""
        built = self.built.get(control.key)
        if not built:
            return
        self.values[control.key] = control
        if isinstance(control, Label):
            built[0].getModel().Label = control.text
        elif isinstance(control, Button):
            model = built[0].getModel()
            model.Label, model.Enabled = control.title, control.enabled
        elif isinstance(control, Icons | Flow):
            for button, unit in zip(control.buttons, built, strict=True):
                model = unit.getModel()
                model.Enabled, model.HelpText = button.enabled, button.title
                if isinstance(control, Flow):
                    model.Label = button.title
        elif isinstance(control, Toggle):
            model = built[0].getModel()
            model.Label, model.Enabled = control.title, control.enabled
            model.State = int(control.on)
        elif isinstance(control, Choice):
            model = built[0].getModel()
            titles = tuple(option.title for option in control.options)
            if tuple(model.StringItemList) != titles:
                _set_typed(model, "StringItemList", "[]string", titles)
            _set_typed(
                model,
                "SelectedItems",
                "[]short",
                () if control.current is None else (control.current,),
            )
            model.Enabled = control.enabled
        elif isinstance(control, Swatches):
            for item, unit in zip(control.colours, built, strict=True):
                model = unit.getModel()
                model.HelpText = item.title
                model.Graphic = self.graphic(item.rgb, item.current)
        elif isinstance(control, Entry):
            built[0].getModel().Label = control.title
            for button, unit in zip(control.actions, built[1:], strict=True):
                unit.getModel().HelpText = button.title

    # scrolling

    def _add_scrollbar(self, content_height: int) -> None:
        bar = self._create("ScrollBar", Orientation=1, ScrollValueMax=content_height)
        model = bar.getModel()
        model.VisibleSize = self.view_height
        model.LineIncrement = LINE_STEP
        model.BlockIncrement = max(self.view_height - LINE_STEP, LINE_STEP)
        model.ScrollValue = self.offset
        self.container.addControl("scrollbar", bar)
        bar.setPosSize(self.width - SCROLLBAR_WIDTH, 0, SCROLLBAR_WIDTH, self.view_height, _POSSIZE)
        bar.addAdjustmentListener(_Scrolled(self))
        self.fixed.append(bar)

    def scroll_to(self, offset: int) -> None:
        self.offset = offset
        for control, (x, y, width, height) in self.controls:
            control.setPosSize(x, y - offset, width, height, _POSSIZE)

    def reveal(self, rect: Rect) -> None:
        """Scroll so that a control that got the keyboard focus can be seen."""
        _x, y, _width, height = rect
        if y - self.offset < 0:
            offset = max(y - GAP, 0)
        elif y + height - self.offset > self.view_height:
            offset = y + height + GAP - self.view_height
        else:
            return
        self.scroll_to(offset)
        for bar in self.fixed:
            bar.getModel().ScrollValue = offset

    # controls

    def _create(self, kind: str, **props: Any) -> Any:
        smgr = self.ctx.ServiceManager
        model = smgr.createInstanceWithContext(f"com.sun.star.awt.UnoControl{kind}Model", self.ctx)
        for prop, value in props.items():
            setattr(model, prop, value)
        control = smgr.createInstanceWithContext(f"com.sun.star.awt.UnoControl{kind}", self.ctx)
        control.setModel(model)
        return control

    def wanted_width(self, kind: str, **props: Any) -> int:
        """The width a control with ``props`` needs to show its label in one line."""
        control = self._create(kind, **props)
        self.container.addControl("measure", control)  # only with a peer it knows its size
        width = int(control.getPreferredSize().Width)
        self.container.removeControl(control)
        control.dispose()
        return width

    def add_control(self, kind: str, rect: Rect, key: str, **props: Any) -> Any:
        control = self._create(kind, **props)
        self.container.addControl(f"c{len(self.controls)}", control)
        x, y, width, height = rect
        control.setPosSize(x, y - self.offset, width, height, _POSSIZE)
        self.controls.append((control, rect))
        built = self.built.setdefault(key, [])
        if kind != "FixedText":
            control.addFocusListener(_Focus(self, (key, len(built)), rect))
        built.append(control)
        return control

    def image(self, icon: str) -> str:
        return f"{self.images}/images/{icon}_16.png" if icon and self.images else ""

    def graphic(self, rgb: int, current: bool) -> Any:
        """The picture of a colour swatch."""
        found = self.graphics.get((rgb, current))
        if found is None:
            smgr = self.ctx.ServiceManager
            stream = smgr.createInstanceWithContext("com.sun.star.io.SequenceInputStream", self.ctx)
            stream.initialize((uno.ByteSequence(swatch.png(rgb, current)),))
            provider = smgr.createInstanceWithContext(
                "com.sun.star.graphic.GraphicProvider", self.ctx
            )
            found = provider.queryGraphic((ui.prop("InputStream", stream),))
            self.graphics[(rgb, current)] = found
        return found

    # what the user does

    def press(self, key: str, position: int) -> None:
        """A button was pressed: its command is the one the content has now."""
        control = self.values.get(key)
        if isinstance(control, Button):
            self.dispatch(control.command)
        elif isinstance(control, Icons | Flow):
            self.dispatch(control.buttons[position].command)
        elif isinstance(control, Swatches):
            self.dispatch(control.colours[position].command)
        elif isinstance(control, Entry):
            self.dispatch(control.actions[position - 1].command)  # 0 is the title
        elif key.startswith("section:"):
            self.toggle_section(key.removeprefix("section:"))

    def toggle_section(self, key: str) -> None:
        section = next((s for s in self.shown or () if s.key == key), None)
        if section is None:
            return
        stored = toggled(self._collapsed(), key, not section.collapsed)
        settings.write(settings.COLLAPSED, stored, self.ctx)
        self.refresh()

    def switch(self, key: str, on: bool) -> None:
        """Carry out a click on a checkbox."""
        control = self.values.get(key)
        if isinstance(control, Toggle) and control.on != on:
            self.dispatch(control.command_on if on else control.command_off, key)

    def choose(self, key: str, position: int) -> None:
        """A list shows another entry: apply it once the user stops moving through the list."""
        control = self.values.get(key)
        if not isinstance(control, Choice):
            return
        if position == control.current or not 0 <= position < len(control.options):
            self.delayed.cancel()
            return
        command = control.options[position].command
        if command.startswith(LOCAL):
            self.dispatch(command, key)
        elif command:
            self.delayed.start(command, key)

    def dispatch(self, command: str, key: str | None = None) -> None:
        """Carry out ``command``. ``key`` names a list or checkbox, which is then set to the state
        again: the command may have been refused."""
        self.delayed.cancel()
        if command.startswith(LOCAL):
            name, _, value = command.removeprefix(LOCAL).partition("=")
            if name == "series":
                self.series = int(value)
            elif name == "template":
                self.template = int(value)
            elif name == "chapter":  # picking a chapter goes to its divider
                self.chapter = value
                self._send(f"{PROTOCOL}ShowChapter?id={value}")
            elif name == "go_to_chapter":
                self._send(f"{PROTOCOL}ShowChapter?id={self._picked_chapter()}")
            elif name == "start_chapter":
                chapter_id, self.chapter = self._picked_chapter(), ""  # on to the next one
                self._send(f"{PROTOCOL}StartChapter?id={chapter_id}")
        else:
            self._send(command)
        self.refresh()
        if key is not None and key in self.values:
            self._write(self.values[key])

    def _send(self, command: str) -> None:
        helper = self.ctx.ServiceManager.createInstanceWithContext(
            "com.sun.star.frame.DispatchHelper", self.ctx
        )
        helper.executeDispatch(self.Frame, command, "", 0, ())

    def _picked_chapter(self) -> str:
        """The id of the chapter the list shows as picked."""
        listed = self.values.get("agenda_chapter")
        if not isinstance(listed, Choice) or listed.current is None:
            return ""
        return listed.options[listed.current].command.partition("=")[2]


class _Layout:
    """Stacks the controls of the sections top to bottom over the panel's width."""

    def __init__(self, panel: _Panel, width: int) -> None:
        self.panel, self.width, self.y = panel, width, MARGIN

    def section(self, section: Section) -> None:
        self.y += GAP
        mark = CLOSED_MARK if section.collapsed else OPEN_MARK
        key = f"section:{section.key}"
        props: dict[str, Any] = {"Label": f"{mark} {section.title}", "FontWeight": 150.0}
        height, wraps = self._wrapped("Button", HEADING_HEIGHT, **props)
        control = self.panel.add_control(
            "Button",
            self._rect(height),
            key,
            Align=0,  # left
            MultiLine=wraps,
            **props,
        )
        control.addActionListener(_Click(self.panel, key, 0))
        if section.collapsed:
            return
        for item in section.controls:
            self.panel.values[item.key] = item
            self.add(item)

    def add(self, item: Control) -> None:
        if isinstance(item, Label):
            self.panel.add_control(
                "FixedText",
                self._rect(LABEL_HEIGHT * item.lines),
                item.key,
                Label=item.text,
                MultiLine=item.lines > 1,
            )
        elif isinstance(item, Button):
            self.button(item)
        elif isinstance(item, Icons):
            self.icons(item)
        elif isinstance(item, Flow):
            self.flow(item)
        elif isinstance(item, Toggle):
            self.toggle(item)
        elif isinstance(item, Choice):
            self.choice(item)
        elif isinstance(item, Swatches):
            self.swatches(item)
        else:
            self.entry(item)

    def _rect(self, height: int, right: int = MARGIN) -> Rect:
        rect = (MARGIN, self.y, max(self.width - MARGIN - right, 20), height)
        self.y += height + GAP
        return rect

    def _wrapped(self, kind: str, height: int, **props: Any) -> tuple[int, bool]:
        """The height of a control as wide as the panel, and whether its label needs a second
        line there."""
        wraps = self.panel.wanted_width(kind, **props) > max(self.width - 2 * MARGIN, 20)
        return height + WRAP_HEIGHT * wraps, wraps

    def button(self, button: Button) -> None:
        props: dict[str, Any] = {
            "Label": button.title,
            "ImageURL": self.panel.image(button.icon),
            "ImageAlign": 0,  # left
        }
        height, wraps = self._wrapped("Button", BUTTON_HEIGHT, **props)
        control = self.panel.add_control(
            "Button",
            self._rect(height),
            button.key,
            Enabled=button.enabled,
            HelpText=button.shortcut,
            MultiLine=wraps,
            **props,
        )
        control.addActionListener(_Click(self.panel, button.key, 0))

    def toggle(self, toggle: Toggle) -> None:
        height, wraps = self._wrapped("CheckBox", LABEL_HEIGHT, Label=toggle.title)
        control = self.panel.add_control(
            "CheckBox",
            self._rect(height),
            toggle.key,
            Label=toggle.title,
            State=int(toggle.on),
            Enabled=toggle.enabled,
            MultiLine=wraps,
        )
        control.addItemListener(_Switched(self.panel, toggle.key))

    def choice(self, choice: Choice) -> None:
        # The title is part of the same key, after the list: the list is number 0.
        title = self._rect(LABEL_HEIGHT)
        control = self.panel.add_control(
            "ListBox",
            self._rect(choice.rows * ROW_HEIGHT + GAP if choice.rows else BUTTON_HEIGHT),
            choice.key,
            Dropdown=not choice.rows,
            LineCount=min(len(choice.options), 12),
            Enabled=choice.enabled,
            HelpText=choice.title,
        )
        self.panel.add_control("FixedText", title, choice.key, Label=choice.title)
        model = control.getModel()
        _set_typed(
            model, "StringItemList", "[]string", tuple(option.title for option in choice.options)
        )
        if choice.current is not None:
            _set_typed(model, "SelectedItems", "[]short", (choice.current,))
        control.addItemListener(_Chosen(self.panel, choice.key))

    def icons(self, icons: Icons) -> None:
        def button(position: int, rect: Rect, item: Button) -> None:
            image = self.panel.image(item.icon)
            control = self.panel.add_control(
                "Button",
                rect,
                icons.key,
                Label="" if image else item.title,
                Enabled=item.enabled,
                ImageURL=image,
                ImageAlign=1,  # centre
                HelpText=item.title,
            )
            control.addActionListener(_Click(self.panel, icons.key, position))

        self._grid(icons.buttons, ICON_SIZE, button)

    def swatches(self, swatches: Swatches) -> None:
        title = self._rect(LABEL_HEIGHT)

        def button(position: int, rect: Rect, item: Any) -> None:
            control = self.panel.add_control(
                "Button",
                rect,
                swatches.key,
                Label="",
                HelpText=item.title,
                Graphic=self.panel.graphic(item.rgb, item.current),
                ImageAlign=1,  # centre
            )
            control.addActionListener(_Click(self.panel, swatches.key, position))

        self._grid(swatches.colours, SWATCH_SIZE, button)
        # after the buttons, so that they are number 0 and on, like the colours
        self.panel.add_control("FixedText", title, swatches.key, Label=swatches.title)

    def _grid(self, items: tuple[Any, ...], size: int, add: Any) -> None:
        """Squares of ``size`` side by side, wrapping into rows."""
        width = max(self.width - 2 * MARGIN, size)
        columns = max((width + GAP) // (size + GAP), 1)
        for start in range(0, len(items), columns):
            top = self.y
            for column, item in enumerate(items[start : start + columns]):
                add(start + column, (MARGIN + column * (size + GAP), top, size, size), item)
            self.y = top + size + GAP

    def flow(self, flow: Flow) -> None:
        """Text buttons side by side, as many per row as fit."""
        width = max(self.width - 2 * MARGIN, FLOW_MIN_WIDTH)
        wanted = [self.panel.wanted_width("Button", Label=b.title) for b in flow.buttons]
        columns = flow_columns(max(FLOW_MIN_WIDTH, *wanted), len(wanted), width, GAP)
        cell = (width - (columns - 1) * GAP) // columns
        for start in range(0, len(flow.buttons), columns):
            top = self.y
            wraps = max(wanted[start : start + columns]) > cell
            height = BUTTON_HEIGHT + WRAP_HEIGHT * wraps
            for column, button in enumerate(flow.buttons[start : start + columns]):
                control = self.panel.add_control(
                    "Button",
                    (MARGIN + column * (cell + GAP), top, cell, height),
                    flow.key,
                    Label=button.title,
                    Enabled=button.enabled,
                    HelpText=button.title,
                    MultiLine=wraps,
                )
                control.addActionListener(_Click(self.panel, flow.key, start + column))
            self.y = top + height + GAP

    def entry(self, entry: Entry) -> None:
        """An annotation or note: its title, and the buttons that change or remove it."""
        top = self.y
        buttons = len(entry.actions) * (ACTION_WIDTH + GAP)
        self.panel.add_control(
            "FixedText",
            self._rect(BUTTON_HEIGHT, right=MARGIN + buttons),
            entry.key,
            Label=entry.title,
            VerticalAlign=1,  # middle
        )
        left = self.width - MARGIN - buttons + GAP
        for number, action in enumerate(entry.actions):
            control = self.panel.add_control(
                "Button",
                (left + number * (ACTION_WIDTH + GAP), top, ACTION_WIDTH, BUTTON_HEIGHT),
                entry.key,
                Label=REMOVE_LABEL if action.icon == "remove" else CHANGE_LABEL,
                HelpText=action.title,
            )
            control.addActionListener(_Click(self.panel, entry.key, number + 1))


def _set_typed(model: Any, name: str, kind: str, value: tuple[Any, ...]) -> None:
    """Set a sequence property with its exact type (a plain tuple arrives as ``any``)."""
    uno.invoke(model, "setPropertyValue", (name, uno.Any(kind, value)))


class _Click(unohelper.Base, XActionListener):
    def __init__(self, panel: _Panel, key: str, position: int) -> None:
        self.panel, self.key, self.position = panel, key, position

    def actionPerformed(self, event: Any) -> None:
        try:
            self.panel.press(self.key, self.position)
        except Exception:
            traceback.print_exc()

    def disposing(self, event: Any) -> None:
        pass


class _Switched(unohelper.Base, XItemListener):
    def __init__(self, panel: _Panel, key: str) -> None:
        self.panel, self.key = panel, key

    def itemStateChanged(self, event: Any) -> None:
        try:
            self.panel.switch(self.key, bool(event.Selected))
        except Exception:
            traceback.print_exc()

    def disposing(self, event: Any) -> None:
        pass


class _Chosen(unohelper.Base, XItemListener):
    def __init__(self, panel: _Panel, key: str) -> None:
        self.panel, self.key = panel, key

    def itemStateChanged(self, event: Any) -> None:
        try:
            self.panel.choose(self.key, int(event.Selected))
        except Exception:
            traceback.print_exc()

    def disposing(self, event: Any) -> None:
        pass


class _Delayed(unohelper.Base, XCallback):
    """The command of a list, dispatched on the main thread after a short pause."""

    def __init__(self, panel: _Panel) -> None:
        self.panel = panel
        self.pending: tuple[str, str] | None = None
        self.timer: threading.Timer | None = None
        ctx = panel.ctx
        self._async = ctx.ServiceManager.createInstanceWithContext(
            "com.sun.star.awt.AsyncCallback", ctx
        )

    def start(self, command: str, key: str) -> None:
        self.cancel()
        self.pending = (command, key)
        self.timer = threading.Timer(CHOICE_DELAY, self._post)
        self.timer.daemon = True  # never keeps LibreOffice from closing
        self.timer.start()

    def cancel(self) -> None:
        self.pending = None
        if self.timer is not None:
            self.timer.cancel()
            self.timer = None

    def _post(self) -> None:
        with contextlib.suppress(Exception):  # LibreOffice may be closing
            self._async.addCallback(self, None)  # None: void any, see lo/resize.py

    # XCallback
    def notify(self, data: Any) -> None:
        pending, self.pending = self.pending, None
        if pending is None:  # cancelled in the meantime
            return
        try:
            self.panel.dispatch(*pending)
        except Exception:
            traceback.print_exc()


class _Focus(unohelper.Base, XFocusListener):
    def __init__(self, panel: _Panel, key: Key, rect: Rect) -> None:
        self.panel, self.key, self.rect = panel, key, rect

    def focusGained(self, event: Any) -> None:
        try:
            self.panel.focused = self.key
            self.panel.reveal(self.rect)
        except Exception:
            traceback.print_exc()

    def focusLost(self, event: Any) -> None:
        if self.panel.focused == self.key:
            self.panel.focused = None

    def disposing(self, event: Any) -> None:
        pass


def _slide_number(controller: Any) -> int:
    """The number of the slide the view shows, counted from 1; 0 in a view without one."""
    try:
        return int(controller.getCurrentPage().Number)
    except Exception:  # e.g. the master view or the outline
        return 0


class _Changed(
    unohelper.Base,
    XSelectionChangeListener,
    XModifyListener,
    XPropertyChangeListener,
    XCallback,
):
    """Selection or document changed: show what the panel should show now.

    Events are coalesced into one asynchronous refresh on the main thread. Redrawing a chart sets
    every property of every new shape, thousands of modify events, and refreshing on each made a
    date edit in a Gantt data sheet take half a minute. Selecting another chart reports an empty
    selection in between, which must not rebuild the panel twice.
    """

    def __init__(self, panel: _Panel) -> None:
        self.panel = panel
        self._pending = False
        self._stopped = False
        ctx = panel.ctx
        self._async = ctx.ServiceManager.createInstanceWithContext(
            "com.sun.star.awt.AsyncCallback", ctx
        )

    def stop(self) -> None:
        """No more refreshes, not even an already scheduled one: the panel is gone."""
        self._stopped = True

    def selectionChanged(self, event: Any) -> None:
        try:
            self.panel.delayed.cancel()  # a pending list choice must not hit another chart
        except Exception:
            traceback.print_exc()
        self._schedule()

    def modified(self, event: Any) -> None:
        self._schedule()

    def propertyChange(self, event: Any) -> None:  # the view shows another slide
        self._schedule()

    def _schedule(self) -> None:
        if self._pending:
            return
        try:
            self._async.addCallback(self, None)  # None: the void "any", see lo/resize.py
            self._pending = True
        except Exception:
            traceback.print_exc()

    # XCallback
    def notify(self, data: Any) -> None:
        self._pending = False
        self._refresh()

    def _refresh(self) -> None:
        if self._stopped:
            return
        try:
            self.panel.refresh()
        except Exception:
            traceback.print_exc()

    def disposing(self, event: Any) -> None:
        pass


class _Scrolled(unohelper.Base, XAdjustmentListener):
    def __init__(self, panel: _Panel) -> None:
        self.panel = panel

    def adjustmentValueChanged(self, event: Any) -> None:
        try:
            self.panel.scroll_to(int(event.Value))
        except Exception:
            traceback.print_exc()

    def disposing(self, event: Any) -> None:
        pass


class _Resized(unohelper.Base, XWindowListener):
    def __init__(self, panel: _Panel) -> None:
        self.panel = panel

    def windowResized(self, event: Any) -> None:
        try:
            if (event.Width, event.Height) != (self.panel.width, self.panel.view_height):
                self.panel.width, self.panel.view_height = event.Width, event.Height
                self.panel.draw()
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
