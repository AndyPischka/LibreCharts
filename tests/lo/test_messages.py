# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Messages in an info bar instead of a box (M36). They need a visible window."""

import time

from helpers import close, dispatch, new_impress, save_and_reload, skip_on_headless_linux

from librecharts.lo import scheme, simulation, ui

COPY = "org.librecharts:CopyChartFormat"
INSERT = "org.librecharts:InsertColumnChart"


def _wait_for(condition, timeout_s):
    deadline = time.monotonic() + timeout_s
    while not condition():
        assert time.monotonic() < deadline, "condition not met in time"
        time.sleep(0.1)


def _visible_impress(ctx):
    """A visible presentation whose view can show info bars (it cannot for about a second)."""
    doc = new_impress(ctx, hidden=False)
    controller = doc.getCurrentController()

    def ready():
        try:
            controller.appendInfobar("test.ready", "", "", 0, (), True)
        except Exception:  # "Could not create Infobar"
            return False
        controller.removeInfobar("test.ready")
        return True

    _wait_for(ready, 10)
    return doc


def test_a_hint_stays_and_a_success_message_goes_away(ctx):
    skip_on_headless_linux("visible documents abort headless LibreOffice on Linux")
    doc = _visible_impress(ctx)
    try:
        controller = doc.getCurrentController()
        dispatch(ctx, doc, "org.librecharts:EditData")  # nothing is selected
        assert controller.hasInfobar(ui.MESSAGE_BAR)

        dispatch(ctx, doc, INSERT)
        dispatch(ctx, doc, COPY)
        assert controller.hasInfobar(ui.MESSAGE_BAR)
        _wait_for(lambda: not controller.hasInfobar(ui.MESSAGE_BAR), 12)
    finally:
        close(ctx, doc)


def test_a_hint_after_a_success_message_is_not_removed_with_it(ctx):
    skip_on_headless_linux("visible documents abort headless LibreOffice on Linux")
    doc = _visible_impress(ctx)
    try:
        controller = doc.getCurrentController()
        dispatch(ctx, doc, INSERT)
        dispatch(ctx, doc, COPY)
        dispatch(ctx, doc, "org.librecharts:SimulateColorblind?kind=unknown")
        time.sleep(7)  # longer than a success message stays
        assert controller.hasInfobar(ui.MESSAGE_BAR)
    finally:
        close(ctx, doc)


def test_the_simulation_bar_comes_back_after_reopening(ctx):
    skip_on_headless_linux("visible documents abort headless LibreOffice on Linux")
    doc = _visible_impress(ctx)
    reloaded = None
    try:
        dispatch(ctx, doc, INSERT)
        dispatch(ctx, doc, "org.librecharts:SimulateColorblind?kind=protanopia")
        shown = doc.getCurrentController()
        _wait_for(lambda: shown.hasInfobar(simulation.INFOBAR), 10)

        reloaded = save_and_reload(ctx, doc, "odp", hidden=False)
        controller = reloaded.getCurrentController()
        _wait_for(lambda: controller.hasInfobar(simulation.INFOBAR), 10)
        dispatch(ctx, reloaded, simulation.END)
        _wait_for(lambda: not controller.hasInfobar(simulation.INFOBAR), 10)
        assert scheme.simulation(reloaded) is None
    finally:
        if reloaded is not None:
            close(ctx, reloaded)
        close(ctx, doc)
