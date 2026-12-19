# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""The two sidebar decks are registered and the chart panel follows the selection.

The panel is created like the sidebar does it, but without one (headless LibreOffice has none);
what it looks like and the clicks are checked by hand. Its contents are tested in
tests/core/test_panel.py.
"""

import datetime
import time

from helpers import close_datasheets, datasheets, dispatch, first_page, new_impress, prop

from librecharts.core.gantt import serial
from librecharts.core.messages import text
from librecharts.lo import settings, store, ui

PANEL_URL = "private:resource/toolpanel/org.librecharts/Panel"
PRESENTATION_URL = "private:resource/toolpanel/org.librecharts/Presentation"


def _configuration(ctx, path):
    provider = ctx.getValueByName("/singletons/com.sun.star.configuration.theDefaultProvider")
    return provider.createInstanceWithArguments(
        "com.sun.star.configuration.ConfigurationAccess", (prop("nodepath", path),)
    )


def _panel(ctx, doc, url=PANEL_URL):
    frame = doc.getCurrentController().getFrame()
    manager = ctx.ServiceManager.createInstanceWithContext(
        "com.sun.star.ui.UIElementFactoryManager", ctx
    )
    args = (prop("Frame", frame), prop("ParentWindow", frame.getContainerWindow()))
    return manager.createUIElement(url, args)


def _controls(element):
    """Label (the tooltip for icon-only buttons) and enabled state of every control in the panel,
    top to bottom."""
    found = []
    for control in element.getRealInterface().getControls():
        model = control.getModel()
        if not hasattr(model, "Label"):  # the scrollbar
            continue
        found.append((model.Label or model.HelpText, model.Enabled))
    return found


def test_deck_and_panel_are_registered(ctx):
    content = _configuration(ctx, "/org.openoffice.Office.UI.Sidebar/Content")
    deck = content.getByName("DeckList").getByName("org.librecharts.deck")
    assert deck.Title == "LibreCharts"
    assert deck.IconURL.endswith("/images/difference_26.png")
    panel = content.getByName("PanelList").getByName("org.librecharts.panel")
    assert panel.DeckId == "org.librecharts.deck"
    assert panel.ImplementationURL == PANEL_URL
    deck = content.getByName("DeckList").getByName("org.librecharts.deck.presentation")
    assert deck.IconURL.endswith("/images/arrange_align_hcenter_26.png")
    panel = content.getByName("PanelList").getByName("org.librecharts.panel.presentation")
    assert panel.DeckId == "org.librecharts.deck.presentation"
    assert panel.ImplementationURL == PRESENTATION_URL


def test_the_decks_split_the_sections(ctx):
    doc = new_impress(ctx)
    try:
        say = lambda key: text(key, ui.ui_locale(ctx))  # noqa: E731 - the profile's language varies
        charts = dict(_controls(_panel(ctx, doc)))
        presentation_element = _panel(ctx, doc, PRESENTATION_URL)
        assert presentation_element is not None, "factory not found for the presentation URL"
        presentation = dict(_controls(presentation_element))
        assert say("menu_edit_data") in charts
        assert say("menu_add_break") in charts
        assert say("menu_edit_data") not in presentation
        assert say("menu_insert_agenda") in presentation
        assert say("menu_insert_agenda") not in charts
        assert say("menu_update_all_links") in presentation
        assert say("insert_harvey") in presentation
        assert say("insert_harvey") not in charts
    finally:
        doc.close(True)


def test_panel_follows_the_selected_chart(ctx):
    doc = new_impress(ctx)
    try:
        say = lambda key: text(key, ui.ui_locale(ctx))  # noqa: E731 - the profile's language varies
        element = _panel(ctx, doc)
        assert element is not None, "factory not found for the panel URL"
        labels = dict(_controls(element))
        assert labels[say("status_none")]
        assert labels[say("menu_edit_data")] is False
        assert labels[say("menu_add_break")] is False
        assert labels[say("menu_link_data")] is False

        dispatch(ctx, doc, "org.librecharts:InsertColumnChart")  # selects the new chart
        labels = dict(_controls(element))
        assert any(label.startswith(say("kind_column") + ", ") for label in labels)
        assert labels[say("menu_edit_data")] is True
        assert labels[say("menu_add_break")] is True
        assert labels[say("menu_link_data")] is True
        assert labels[say("menu_remove_all")] is False

        group, _ = store.find_charts(first_page(doc))[0]
        dispatch(ctx, doc, "org.librecharts:AddAnnotation?kind=difference&start=0&end=1")
        group, _ = store.find_charts(first_page(doc))[0]
        doc.getCurrentController().select(group)
        labels = dict(_controls(element))
        assert labels[say("menu_remove_all")] is True
        difference = text("menu_bracket", ui.ui_locale(ctx), start="", end="").split(" ")[0]
        assert any(label.startswith(difference) for label in labels)
    finally:
        doc.close(True)


def test_a_redraw_refreshes_the_panel_once_not_per_shape(ctx):
    doc = new_impress(ctx)
    try:
        say = lambda key: text(key, ui.ui_locale(ctx))  # noqa: E731 - the profile's language varies
        element = _panel(ctx, doc)
        dispatch(ctx, doc, "org.librecharts:InsertGanttChart")  # selects the new chart
        dispatch(ctx, doc, "org.librecharts:EditData")
        (calc,) = datasheets(ctx)
        sheet = calc.getSheets().getByIndex(0)

        start = time.monotonic()
        sheet.getCellRangeByName("C3").setValue(serial(datetime.date(2026, 2, 10)))
        # Refreshing on every modify event of the redraw took over 20 s here, the redraw < 1 s.
        assert time.monotonic() - start < 5

        # The panel still follows a change of the document that keeps the selection.
        sheet.getCellRangeByName("A11:C11").setDataArray(
            (("Extra", serial(datetime.date(2026, 7, 1)), serial(datetime.date(2026, 7, 3))),)
        )

        def status():
            labels = [label for label, _ in _controls(element)]
            prefix = say("kind_gantt") + ", "  # not the insert button, whose tooltip is the kind
            return next((label for label in labels if label.startswith(prefix)), labels)

        deadline = time.monotonic() + 10
        while "10" not in status() and time.monotonic() < deadline:
            time.sleep(0.1)
        assert "10" in status(), status()
    finally:
        close_datasheets(ctx)
        doc.close(True)


def test_start_chapter_is_pressable_without_updating_the_agenda_first(ctx):
    # Switching slides fires neither a selection nor a modify event, so the panel cannot know the
    # current slide: after inserting an agenda, *Start chapter here* stayed grey on a content
    # slide until *Update agenda* changed the document and refreshed the panel.
    doc = new_impress(ctx)
    try:
        say = lambda key: text(key, ui.ui_locale(ctx))  # noqa: E731 - the profile's language varies
        dispatch(ctx, doc, "org.librecharts:InsertAgenda")  # shows the main agenda slide
        element = _panel(ctx, doc, PRESENTATION_URL)
        labels = dict(_controls(element))
        assert labels[say("menu_start_chapter")] is True
        assert labels[say("menu_update_agenda")] is True

        # like a user switching to a content slide, which the panel does not hear
        doc.getCurrentController().setCurrentPage(doc.getDrawPages().getByIndex(0))
        labels = dict(_controls(element))
        assert labels[say("menu_start_chapter")] is True
    finally:
        doc.close(True)


def test_the_checkbox_switches_opening_the_data_after_inserting(ctx):
    doc = new_impress(ctx)
    try:
        title = text("panel_open_data", ui.ui_locale(ctx))
        panel = _panel(ctx, doc)
        (box,) = [
            control
            for control in panel.getRealInterface().getControls()
            if getattr(control.getModel(), "Label", "") == title
        ]
        assert box.getModel().State == 1
        action = box.getAccessibleContext()
        for expected in (False, True):
            action.doAccessibleAction(0)
            deadline = time.monotonic() + 5
            while settings.read(settings.OPEN_DATA, None, ctx) is not expected:
                assert time.monotonic() < deadline, "the setting did not follow the checkbox"
                time.sleep(0.05)
            assert box.getModel().State == int(expected)  # still the same control
    finally:
        doc.close(True)
