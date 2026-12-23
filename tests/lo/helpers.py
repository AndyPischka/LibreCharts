# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Shared helpers for UNO integration tests (run under LibreOffice's Python)."""

import json
import re
import sys
import tempfile
import threading
from pathlib import Path

import uno
import unohelper
from com.sun.star.awt import XCallback
from com.sun.star.beans import PropertyValue

from librecharts.lo import closing

FILTERS = {"odp": "impress8", "pptx": "Impress MS PowerPoint 2007 XML"}


def prop(name, value):
    p = PropertyValue()
    p.Name, p.Value = name, value
    return p


def desktop(ctx):
    return ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)


class _Task(unohelper.Base, XCallback):
    """A function that LibreOffice calls from its main thread, see ``on_main_thread``."""

    def __init__(self, action):
        self.action, self.error, self.done = action, None, threading.Event()

    def notify(self, data):
        try:
            self.action()
        except Exception as error:  # raised again in the test
            self.error = error
        finally:
            self.done.set()


def on_main_thread(ctx, action):
    """Call ``action`` so that LibreOffice carries out its UNO calls on the main thread.

    Other calls of a test run on a thread of the bridge, beside what LibreOffice and the extension
    do on the main thread. A call made while the main thread waits for our callback runs there.
    """
    task = _Task(action)
    service = ctx.ServiceManager.createInstanceWithContext("com.sun.star.awt.AsyncCallback", ctx)
    service.addCallback(task, None)
    while not task.done.wait(1):
        desktop(ctx)  # raises if LibreOffice is gone
    if task.error is not None:
        raise task.error


def close(ctx, doc):
    """Close ``doc`` like a user does; tests use this instead of ``doc.close(True)``.

    LibreOffice crashes when a shape loses its last reference while its document is being closed
    (ADR 0050). So this first waits for the releases of the shapes the test has looked at, and
    closes on the main thread, where the extension cannot be in the middle of something.
    """
    assert closing.settle(ctx), "LibreOffice did not handle our releases in time"
    on_main_thread(ctx, lambda: doc.close(True))


def new_impress(ctx, hidden=True):
    """An empty presentation; the caller closes it with ``close``.

    Keep test documents hidden where possible: in headless mode LibreOffice 26.8 intermittently
    aborts when a *visible* Calc window is closed, and visible documents abort LibreOffice in
    headless Linux. Only tests that need real mouse input use ``hidden=False``.
    """
    args = _load_args(ctx, hidden)
    doc = desktop(ctx).loadComponentFromURL("private:factory/simpress", "_blank", 0, args)
    page = doc.getCurrentController().getCurrentPage()
    while page.getCount():
        page.remove(page.getByIndex(0))
    return doc


def _load_args(ctx, hidden):
    """In a visible presentation a new chart opens its data sheet (M38). Tests that insert one to
    click on it, for example, must not get a Calc window in front: the setting is off for them."""
    from librecharts.lo import settings

    if hidden:
        return (prop("Hidden", True),)
    settings.write(settings.OPEN_DATA, False, ctx)
    return ()


def dispatch(ctx, doc, command):
    """Dispatch a LibreCharts command like the menu does."""
    url = uno.createUnoStruct("com.sun.star.util.URL")
    url.Complete = command
    transformer = ctx.ServiceManager.createInstanceWithContext(
        "com.sun.star.util.URLTransformer", ctx
    )
    _, url = transformer.parseStrict(url)
    handler = doc.getCurrentController().getFrame().queryDispatch(url, "_self", 0)
    assert handler is not None, f"no dispatch for {command} (extension not loaded?)"
    handler.dispatch(url, ())


def save_and_reload(ctx, doc, fmt, hidden=True):
    """Store ``doc`` as ``fmt`` in a temp dir and load it again; the caller closes both.

    ``hidden=False`` is needed where document-open jobs matter: LibreOffice runs them for visible
    documents only.
    """
    path = Path(tempfile.mkdtemp(prefix="librecharts_")) / f"roundtrip.{fmt}"
    url = uno.systemPathToFileUrl(str(path))
    doc.storeToURL(url, (prop("FilterName", FILTERS[fmt]),))
    args = _load_args(ctx, hidden)
    return desktop(ctx).loadComponentFromURL(url, "_blank", 0, args)


def first_page(doc):
    return doc.getDrawPages().getByIndex(0)


def datasheets(ctx):
    """All open LibreCharts data sheets (Calc documents whose window title says so)."""
    found = []
    components = desktop(ctx).getComponents().createEnumeration()
    while components.hasMoreElements():
        component = components.nextElement()
        if not component.supportsService("com.sun.star.sheet.SpreadsheetDocument"):
            continue
        title = component.getCurrentController().getFrame().Title
        if title.startswith("LibreCharts"):
            found.append(component)
    return found


def close_datasheets(ctx):
    for calc in datasheets(ctx):
        close(ctx, calc)


def uno_command(ctx, doc, command, args=()):
    """Run a LibreOffice UI command such as ``.uno:Undo`` like the menu or keyboard does.

    Use this instead of ``doc.getUndoManager().undo()/redo()``: called from this test process,
    those run on a bridge thread inside LibreOffice and made it abort intermittently while the
    extension's resize watcher was active. Users trigger undo through the UI command.
    """
    helper = ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.DispatchHelper", ctx)
    helper.executeDispatch(doc.getCurrentController().getFrame(), command, "", 0, args)


def close_from_menu(ctx, doc):
    """Close ``doc`` with ``.uno:CloseDoc``, as the user does from the menu.

    The command runs on the main thread: dispatched from the test's bridge thread it closes the
    frame beside the main thread, which takes LibreOffice down (ADR 0051).
    """
    assert closing.settle(ctx), "LibreOffice did not handle our releases in time"
    on_main_thread(ctx, lambda: uno_command(ctx, doc, ".uno:CloseDoc"))


def point_decimals(text):
    """``text`` with decimal points: arrow labels follow the language of the profile."""
    return re.sub(r"(?<=\d),(?=\d)", ".", text)


class Skip(Exception):
    """Raised by a test that cannot run in this environment; the runner reports it as SKIP."""


def skip_on_headless_linux(reason):
    if sys.platform.startswith("linux"):
        raise Skip(reason)


def without_format(state):
    """``state`` without the format a newly inserted chart gets (locale-dependent)."""
    from dataclasses import replace

    from librecharts.core.model import Format

    return replace(state, format=Format())


def set_chart_state(ctx, doc, chart_id, state):
    """Give the selected chart ``state`` (without annotations) and redraw it inside LibreOffice.

    Only the document property is written from this test process; the RemoveAnnotations command
    then redraws from it inside LibreOffice. A redraw over the bridge (``chart.redraw`` called
    from here) is suspected of aborting LibreOffice 25.8 in headless Linux CI while the
    extension's resize watcher is active.

    The redraw's undo action cannot restore the state from before this call: the new state is
    already stored when the command reads it. Tests of undo must edit through the data sheet (or
    another command that reads the old state itself).
    """
    from librecharts.lo import store

    store.write_state(doc, chart_id, state)
    dispatch(ctx, doc, "org.librecharts:RemoveAnnotations")


def click(ctx, doc, x, y, clicks=1):
    """Click the left mouse button ``clicks`` times near document position (``x``, ``y``).

    Coordinates are in 1/100 mm on the slide, mapped to pixels through the view's visible area.
    The mapping is only rough (ADR 0010), so aim at large shapes such as a whole chart. Needs a
    *visible* ``doc``. LibreOffice counts double-clicks itself from the timing of the presses (the
    event's own ClickCount is ignored), so a double-click is two quick clicks.
    """
    controller = doc.getCurrentController()
    window = controller.getFrame().getComponentWindow()
    size, area = window.getPosSize(), controller.VisibleArea
    event = uno.createUnoStruct("com.sun.star.awt.MouseEvent")
    event.Source, event.Buttons, event.ClickCount = window, 1, 1
    event.X = round((x - area.X) / area.Width * size.Width)
    event.Y = round((y - area.Y) / area.Height * size.Height)
    robot = ctx.ServiceManager.createInstanceWithContext("com.sun.star.awt.Toolkit", ctx)
    for _ in range(clicks):
        robot.mousePress(event)
        robot.mouseRelease(event)


# Deck specification and templates (M18, ADR 0028).


def url_of(path):
    """``path`` as a file URL."""
    return uno.systemPathToFileUrl(str(path))


def placeholder_rect(doc, page, key, x=1000, y=1000, width=9000, height=5000):
    """A rectangle named after the deck placeholder ``key`` on ``page``."""
    from librecharts.core.deck import placeholder_name

    shape = doc.createInstance("com.sun.star.drawing.RectangleShape")
    shape.Position = uno.createUnoStruct("com.sun.star.awt.Point", x, y)
    shape.Size = uno.createUnoStruct("com.sun.star.awt.Size", width, height)
    page.add(shape)
    shape.Name = placeholder_name(key)
    return shape


def deck_template(ctx, keys, pages=1):
    """A presentation with one placeholder rectangle per key on its last slide, saved as .odp."""
    doc = new_impress(ctx)
    try:
        while doc.getDrawPages().getCount() < pages:
            doc.getDrawPages().insertNewByIndex(doc.getDrawPages().getCount() - 1)
        page = doc.getDrawPages().getByIndex(pages - 1)
        for index, key in enumerate(keys):
            placeholder_rect(doc, page, key, y=1000 + index * 6000)
        path = Path(tempfile.mkdtemp(prefix="librecharts_")) / "template.odp"
        doc.storeToURL(url_of(path), (prop("FilterName", FILTERS["odp"]),))
    finally:
        close(ctx, doc)
    return path


def deck_spec(charts):
    """A deck specification file (JSON) with ``charts``."""
    path = Path(tempfile.mkdtemp(prefix="librecharts_")) / "charts.json"
    path.write_text(json.dumps({"version": 1, "charts": charts}), encoding="utf-8")
    return path
