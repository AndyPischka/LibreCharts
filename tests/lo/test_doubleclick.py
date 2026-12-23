# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Double-click on a chart opens the editor of the clicked element, else its data sheet (M39).

Dialogs return at once in headless LibreOffice, so a click on an element with a dialog is told from
one on a bar by the data sheet that does not open.

These tests send real mouse events, which need a visible document; they are skipped on headless
Linux, where visible documents abort LibreOffice.
"""

import time

import uno
import unohelper
from com.sun.star.awt import XMouseClickHandler
from helpers import (
    click,
    close,
    close_datasheets,
    datasheets,
    dispatch,
    first_page,
    new_impress,
    skip_on_headless_linux,
    uno_command,
)

from librecharts.core.primitives import Line, Rect, Text
from librecharts.lo import commands, doubleclick, render, samescale, store

INSERT = "org.librecharts:InsertColumnChart"
VISIBLE_ONLY = "real mouse events need a visible document, which aborts headless Linux"
DOUBLE_CLICK_GAP_S = 1.0  # longer than any double-click time


def _visible_presentation_with_a_chart(ctx):
    skip_on_headless_linux(VISIBLE_ONLY)
    doc = new_impress(ctx, hidden=False)
    dispatch(ctx, doc, INSERT)  # also registers the double-click handler, inside LibreOffice
    group, _ = store.find_charts(first_page(doc))[0]
    # Inserting selected the chart. Simulated double-clicks on a not yet selected chart lose
    # their second press (Impress starts a drag on the first); with real mouse input the first
    # click selects the chart. That path is checked by hand.
    assert commands.selected_chart(doc.getCurrentController()) is not None
    # The first click on a chart in a fresh LibreOffice keeps it busy for ~0.4 s. LibreOffice
    # counts simulated presses as a double-click by when it handles them, so the second press of a
    # cold double-click often came after the double-click time (500 ms on Windows) and the test
    # failed. A single click first warms it up; then wait so it does not pair with the next one.
    click(ctx, doc, *_centre(group))
    time.sleep(DOUBLE_CLICK_GAP_S)
    return doc, group


def _centre(shape):
    return (
        shape.Position.X + shape.Size.Width // 2,
        shape.Position.Y + shape.Size.Height // 2,
    )


def _drawn(doc, group):
    """The primitives the chart shows, and the position of its box on the slide."""
    chart_id = store.chart_id_of(group)
    state = store.read_state(doc, chart_id) if chart_id else None
    assert chart_id is not None
    assert state is not None
    left, top, _, _ = render.layout_box(group)
    return samescale.drawn(doc, group, chart_id, state), left, top


def _selected_cell(calc):
    address = calc.getCurrentSelection().getCellAddress()
    return address.Column, address.Row


def _settle():
    time.sleep(0.8)  # give a (wrongly) scheduled data sheet time to appear


def _wait_for(condition, timeout_s=5.0):
    deadline = time.monotonic() + timeout_s
    while not condition():
        assert time.monotonic() < deadline, "condition not met in time"
        time.sleep(0.05)


def test_double_click_on_a_chart_opens_its_data_sheet(ctx):
    doc, group = _visible_presentation_with_a_chart(ctx)
    try:
        primitives, left, top = _drawn(doc, group)
        bar = next(p for p in primitives if isinstance(p, Rect))
        window = _edit_window(ctx, doc)
        doc.getCurrentController().select(group)
        x, y = left + bar.x + bar.width * 0.1, top + bar.y + bar.height / 2  # beside its value
        _click_exactly(ctx, doc, window, x, y, clicks=2)
        _wait_for(lambda: len(datasheets(ctx)) == 1)  # opened asynchronously
        assert bar.category is not None
        cell = (bar.category + 1, bar.series + 1)  # the number behind the bar is selected
        _wait_for(lambda: _selected_cell(datasheets(ctx)[0]) == cell)
        # the event was swallowed: Impress did not enter the group, the chart is still selected
        assert commands.selected_chart(doc.getCurrentController()) is not None
    finally:
        close_datasheets(ctx)
        close(ctx, doc)


def test_single_click_does_not_open_the_data_sheet(ctx):
    doc, group = _visible_presentation_with_a_chart(ctx)
    try:
        click(ctx, doc, *_centre(group))
        _settle()
        assert datasheets(ctx) == []
    finally:
        close_datasheets(ctx)
        close(ctx, doc)


def test_double_click_next_to_the_chart_is_left_to_impress(ctx):
    doc, group = _visible_presentation_with_a_chart(ctx)
    try:
        x, _ = _centre(group)
        click(ctx, doc, x, group.Position.Y // 2, clicks=2)  # on the slide, above the chart
        _settle()
        assert datasheets(ctx) == []
    finally:
        close_datasheets(ctx)
        close(ctx, doc)


class _Sources(unohelper.Base, XMouseClickHandler):
    """Collects the windows mouse events name."""

    def __init__(self):
        self.windows = []

    def mousePressed(self, event):
        self.windows.append(event.Source)
        return False

    def mouseReleased(self, event):
        return False

    def disposing(self, event):
        pass


def _edit_window(ctx, doc):
    """The inner window of the view: the one mouse coordinates are relative to."""
    controller, sources = doc.getCurrentController(), _Sources()
    page = controller.getCurrentPage()
    controller.addMouseClickHandler(sources)
    try:
        click(ctx, doc, page.Width // 2, page.Height // 2)
        _wait_for(lambda: sources.windows)
    finally:
        controller.removeMouseClickHandler(sources)
    time.sleep(DOUBLE_CLICK_GAP_S)
    return sources.windows[-1]


def _click_exactly(ctx, doc, window, x, y, clicks=1):
    """Click the slide position (``x``, ``y``), as the handler converts it."""
    left, top, scale = doubleclick.view_of(window, doc.getCurrentController())
    event = uno.createUnoStruct("com.sun.star.awt.MouseEvent")
    event.Source, event.Buttons, event.ClickCount = window, 1, 1
    event.X, event.Y = round((x - left) * scale), round((y - top) * scale)
    robot = ctx.ServiceManager.createInstanceWithContext("com.sun.star.awt.Toolkit", ctx)
    for _ in range(clicks):
        robot.mousePress(event)
        robot.mouseRelease(event)


def test_clicks_reach_small_shapes_also_after_an_info_bar_resized_the_window(ctx):
    skip_on_headless_linux(VISIBLE_ONLY)
    doc = new_impress(ctx, hidden=False)
    try:
        controller, page = doc.getCurrentController(), first_page(doc)
        spots = [
            (round(page.Width * fx), round(page.Height * fy))
            for fx in (0.2, 0.5, 0.8)
            for fy in (0.2, 0.8)
        ]
        for x, y in spots:
            shape = doc.createInstance("com.sun.star.drawing.RectangleShape")
            shape.Position = uno.createUnoStruct("com.sun.star.awt.Point", x - 150, y - 150)
            shape.Size = uno.createUnoStruct("com.sun.star.awt.Size", 300, 300)
            page.add(shape)
        window = _edit_window(ctx, doc)
        for shown in (False, True):
            if shown:
                controller.appendInfobar("org.librecharts.test", "Test", "", 1, (), True)
                time.sleep(0.5)
            for x, y in spots:
                _click_exactly(ctx, doc, window, x, y)
                time.sleep(0.1)
                selection = controller.getSelection()
                assert selection is not None, (shown, x, y)
                assert selection.getCount() == 1
                position = selection.getByIndex(0).Position
                assert abs(position.X + 150 - x) < 5
                assert abs(position.Y + 150 - y) < 5
    finally:
        close(ctx, doc)


def test_double_click_on_an_element_does_not_open_the_data_sheet(ctx):
    doc, group = _visible_presentation_with_a_chart(ctx)
    try:
        controller = doc.getCurrentController()
        controller.select(group)  # the warm-up click may have deselected it
        dispatch(ctx, doc, "org.librecharts:AddAnnotation?kind=value_line&start=0&end=0&value=40")
        primitives, left, top = _drawn(doc, group)
        line = next(p for p in primitives if isinstance(p, Line) and p.part)
        total = next(p for p in primitives if isinstance(p, Text) and p.role == "total")
        inside = next(p for p in primitives if isinstance(p, Text) and p.role == "value")
        window = _edit_window(ctx, doc)

        def double_click(x, y):
            controller.select(group)
            time.sleep(DOUBLE_CLICK_GAP_S)
            _click_exactly(ctx, doc, window, left + x, top + y, clicks=2)

        for x, y in (
            (line.x1 + 100, line.y1),
            (total.x + total.width / 2, total.y + total.height / 2),
        ):
            double_click(x, y)
            _settle()
            assert datasheets(ctx) == []
            assert commands.selected_chart(controller) is not None  # the group was not entered
        double_click(inside.x + inside.width / 2, inside.y + inside.height / 2)
        _wait_for(lambda: len(datasheets(ctx)) == 1)
    finally:
        close_datasheets(ctx)
        close(ctx, doc)


def test_edit_label_and_note_are_one_undo_step_each(ctx):
    doc = new_impress(ctx)
    try:
        dispatch(ctx, doc, INSERT)
        _, chart_id = store.find_charts(first_page(doc))[0]

        def state():
            found = store.read_state(doc, chart_id)
            assert found is not None
            return found

        dispatch(ctx, doc, "org.librecharts:AddNote?text=Old&x=0.2&y=0.2")
        before = state()

        dispatch(ctx, doc, "org.librecharts:EditLabel?role=total&category=1")  # no dialog: cancel
        assert state() == before
        dispatch(ctx, doc, "org.librecharts:EditLabel?role=total&category=1&text=about+60")
        assert state().labels[0].text == "about 60"
        uno_command(ctx, doc, ".uno:Undo")
        assert state() == before

        dispatch(ctx, doc, "org.librecharts:EditNote?index=0")
        assert state() == before
        dispatch(ctx, doc, "org.librecharts:EditNote?index=0&text=New")
        note = state().notes[0]
        assert (note.text, note.x, note.y) == ("New", 0.2, 0.2)
        uno_command(ctx, doc, ".uno:Undo")
        assert state() == before
    finally:
        close(ctx, doc)
