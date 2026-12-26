# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""The two sidebar decks are registered and the chart panel follows the selection.

The panel is created like the sidebar does it, but without one (headless LibreOffice has none);
what it looks like and the clicks are checked by hand. Its contents are tested in
tests/core/test_panel.py.
"""

import datetime
import time

from helpers import (
    close,
    close_datasheets,
    datasheets,
    dispatch,
    first_page,
    new_impress,
    prop,
    uno_command,
)

from librecharts.core.gantt import serial
from librecharts.core.messages import text
from librecharts.lo import settings, sidebar, store, ui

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


def _open_all(ctx):
    """Show every section; a new user sees some of them closed."""
    settings.write(settings.COLLAPSED, ("insert+",), ctx)


def _find(element, label):
    """The control with this label (or tooltip)."""
    for control in element.getRealInterface().getControls():
        model = control.getModel()
        if label in (getattr(model, "Label", None), getattr(model, "HelpText", None)):
            return control
    raise AssertionError(f"no control {label!r}: {[name for name, _ in _controls(element)]}")


def _press(control):
    control.getAccessibleContext().doAccessibleAction(0)


def _shows(element, label):
    """Wait until the panel has followed the selection."""
    _wait(lambda: label in dict(_controls(element)), f"the panel does not show {label!r}")


def _wait(condition, message):
    deadline = time.monotonic() + 10
    while not condition():
        assert time.monotonic() < deadline, message
        time.sleep(0.05)


def _state(doc, index=0):
    group, _ = store.find_charts(first_page(doc))[index]
    chart_id = store.resolve(doc, group)
    assert chart_id
    state = store.read_state(doc, chart_id)
    assert state is not None
    return state


def _undo_steps(doc):
    return len(doc.getUndoManager().getAllUndoActionTitles())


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
        assert say("menu_insert_template") in charts
        assert say("menu_insert_template") not in presentation
        assert say("menu_insert_agenda") in presentation
        assert say("menu_insert_agenda") not in charts
        assert say("menu_update_all_links") in presentation
        assert say("insert_harvey") in presentation
        assert say("insert_harvey") not in charts
    finally:
        close(ctx, doc)


def test_panel_follows_the_selected_chart(ctx):
    doc = new_impress(ctx)
    try:
        say = lambda key: text(key, ui.ui_locale(ctx))  # noqa: E731 - the profile's language varies
        _open_all(ctx)
        element = _panel(ctx, doc)
        assert element is not None, "factory not found for the panel URL"
        labels = dict(_controls(element))
        assert labels[say("status_none")]
        assert say("menu_edit_data") not in labels

        dispatch(ctx, doc, "org.librecharts:InsertColumnChart")  # selects the new chart
        _shows(element, say("menu_edit_data"))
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
        _wait(
            lambda: dict(_controls(element)).get(say("menu_remove_all")) is True,
            "the annotation is not listed",
        )
        labels = dict(_controls(element))
        difference = text("menu_bracket", ui.ui_locale(ctx), start="", end="").split(" ")[0]
        assert any(label.startswith(difference) for label in labels)
    finally:
        close(ctx, doc)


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
        close(ctx, doc)


def _marked(listed):
    """The positions of the list's entries marked as the chapter of the current slide."""
    return [i for i, item in enumerate(listed.StringItemList) if item.startswith("\u25b8")]


def _wait_for(condition, timeout_s=5.0):
    deadline = time.monotonic() + timeout_s
    while not condition():
        assert time.monotonic() < deadline, "condition not met in time"
        time.sleep(0.05)


def test_no_label_of_the_panel_is_cut_off(ctx):
    doc = new_impress(ctx)
    original = ui.ui_locale
    try:
        _open_all(ctx)
        dispatch(ctx, doc, "org.librecharts:InsertColumnChart")  # selects the new chart
        dispatch(ctx, doc, "org.librecharts:InsertAgenda")
        group, _ = store.find_charts(first_page(doc))[0]
        doc.getCurrentController().setCurrentPage(first_page(doc))
        doc.getCurrentController().select(group)
        frame = doc.getCurrentController().getFrame()
        args = (prop("Frame", frame), prop("ParentWindow", frame.getContainerWindow()))
        for locale in ("de", "fr"):  # long words; the panel is built here, in the test process
            ui.ui_locale = lambda _ctx, locale=locale: locale
            for url in (PANEL_URL, PRESENTATION_URL):
                element = sidebar.create(ctx, url, args)
                try:
                    wraps, cut = 0, []
                    for control in element.getRealInterface().getControls():
                        model = control.getModel()
                        if not getattr(model, "Label", "") or not hasattr(model, "MultiLine"):
                            continue
                        if model.supportsService("com.sun.star.awt.UnoControlFixedTextModel"):
                            continue
                        if model.MultiLine:
                            wraps += 1
                        elif control.getPreferredSize().Width > control.getPosSize().Width:
                            cut.append(model.Label)
                    assert not cut, ascii(cut)  # the console cannot print every label
                    assert wraps, "no label needed a second line: is the measure still right?"
                finally:
                    element.dispose()
                    element.getRealInterface().dispose()
    finally:
        ui.ui_locale = original
        close(ctx, doc)


def test_start_chapter_is_pressable_without_updating_the_agenda_first(ctx):
    # After inserting an agenda, *Start chapter here* stayed grey on a content slide until
    # *Update agenda* changed the document and refreshed the panel.
    doc = new_impress(ctx)
    try:
        say = lambda key: text(key, ui.ui_locale(ctx))  # noqa: E731 - the profile's language varies
        dispatch(ctx, doc, "org.librecharts:InsertAgenda")  # shows the main agenda slide
        element = _panel(ctx, doc, PRESENTATION_URL)
        labels = dict(_controls(element))
        assert labels[say("menu_start_chapter")] is True
        assert labels[say("menu_update_agenda")] is True
        assert say("menu_edit_agenda") in labels
        # the chapters are listed, the first one without a divider is picked
        shown = [c.getModel() for c in element.getRealInterface().getControls()]
        listed = next(m for m in shown if len(getattr(m, "StringItemList", ())) == 3)
        assert not listed.Dropdown
        assert tuple(listed.SelectedItems) == (0,)
        assert labels[say("agenda_go_to")] is False
        assert labels[say("agenda_start_selected")] is True

        # switching slides marks the chapter the slide belongs to
        pages, controller = doc.getDrawPages(), doc.getCurrentController()
        controller.setCurrentPage(pages.getByIndex(pages.getCount() - 1))
        pages.insertNewByIndex(pages.getCount() - 1)
        controller.setCurrentPage(pages.getByIndex(pages.getCount() - 1))
        dispatch(ctx, doc, "org.librecharts:StartChapter")  # a divider before the last slide
        divider = controller.getCurrentPage().Number
        _wait_for(lambda: _marked(listed) == [0])
        controller.setCurrentPage(pages.getByIndex(0))  # the slide before every divider
        _wait_for(lambda: _marked(listed) == [])
        controller.setCurrentPage(pages.getByIndex(divider - 1))
        _wait_for(lambda: _marked(listed) == [0])
    finally:
        close(ctx, doc)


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
        close(ctx, doc)


def test_another_chart_of_the_same_kind_keeps_the_controls(ctx):
    doc = new_impress(ctx)
    try:
        say = lambda key: text(key, ui.ui_locale(ctx))  # noqa: E731 - the profile's language varies
        _open_all(ctx)
        element = _panel(ctx, doc)
        dispatch(ctx, doc, "org.librecharts:InsertColumnChart")
        dispatch(ctx, doc, "org.librecharts:InsertColumnChart")
        first, _ = store.find_charts(first_page(doc))[0]
        _shows(element, say("menu_edit_data"))
        before = _find(element, say("menu_edit_data"))
        doc.getCurrentController().select(first)
        time.sleep(0.5)  # nothing to wait for: the panel should not change
        assert _find(element, say("menu_edit_data")) == before

        dispatch(ctx, doc, "org.librecharts:InsertPieChart")
        pie = say("kind_pie")
        _wait(
            lambda: any(name.startswith(pie + ", ") for name, _ in _controls(element)),
            "the panel does not show the pie chart",
        )
        assert _find(element, say("menu_edit_data")) != before
    finally:
        close(ctx, doc)


def test_a_checkbox_changes_the_chart_in_one_undo_step(ctx):
    doc = new_impress(ctx)
    try:
        say = lambda key: text(key, ui.ui_locale(ctx))  # noqa: E731 - the profile's language varies
        _open_all(ctx)
        element = _panel(ctx, doc)
        dispatch(ctx, doc, "org.librecharts:InsertColumnChart")
        _shows(element, say("panel_patterns"))
        box = _find(element, say("panel_patterns"))
        steps = _undo_steps(doc)

        _press(box)
        _wait(lambda: _state(doc).format.patterns, "the checkbox did not switch the patterns")
        _wait(lambda: _undo_steps(doc) == steps + 1, "not one undo step")
        assert _find(element, say("panel_patterns")) == box
        assert box.getModel().State == 1

        uno_command(ctx, doc, ".uno:Undo")
        _wait(lambda: box.getModel().State == 0, "undo is not shown in the panel")
    finally:
        close(ctx, doc)


def test_a_list_applies_the_choice_and_only_then(ctx):
    doc = new_impress(ctx)
    try:
        say = lambda key: text(key, ui.ui_locale(ctx))  # noqa: E731 - the profile's language varies
        _open_all(ctx)
        element = _panel(ctx, doc)
        dispatch(ctx, doc, "org.librecharts:InsertColumnChart")
        steps = _undo_steps(doc)
        box = _find(element, say("panel_variant"))
        assert box.getModel().SelectedItems == (0,)
        assert box.getItem(1) == say("menu_clustered")

        # moving through the list: only where it stops counts
        box.selectItemPos(2, True)
        box.selectItemPos(1, True)
        _wait(lambda: _state(doc).grouping == "clustered", "the list did not change the chart")
        assert not _state(doc).percent
        _wait(lambda: _undo_steps(doc) == steps + 1, "not one undo step")
        assert box.getModel().SelectedItems == (1,)
        assert _find(element, say("panel_variant")) == box
    finally:
        close(ctx, doc)


def test_the_series_list_and_its_swatches_colour_one_series(ctx):
    doc = new_impress(ctx)
    try:
        say = lambda key: text(key, ui.ui_locale(ctx))  # noqa: E731 - the profile's language varies
        _open_all(ctx)
        element = _panel(ctx, doc)
        dispatch(ctx, doc, "org.librecharts:InsertColumnChart")
        steps = _undo_steps(doc)
        _shows(element, say("panel_series"))
        _find(element, say("panel_series")).selectItemPos(1, True)
        assert _undo_steps(doc) == steps  # picking a series changes nothing

        swatch_title = text("menu_color", ui.ui_locale(ctx), index="4")
        assert _find(element, swatch_title).getModel().Graphic is not None
        _press(_find(element, swatch_title))
        _wait(lambda: _state(doc).colors[1:2] == (3,), "the swatch did not colour the series")
        _wait(lambda: _undo_steps(doc) == steps + 1, "not one undo step")
    finally:
        close(ctx, doc)


def test_a_section_opens_closes_and_stays_that_way(ctx):
    doc = new_impress(ctx)
    try:
        say = lambda key: text(key, ui.ui_locale(ctx))  # noqa: E731 - the profile's language varies
        settings.write(settings.COLLAPSED, ("data",), ctx)
        element = _panel(ctx, doc)
        dispatch(ctx, doc, "org.librecharts:InsertColumnChart")
        closed = chr(0x25B8) + " " + say("panel_data")
        _shows(element, closed)
        assert say("menu_link_data") not in dict(_controls(element))

        _press(_find(element, closed))
        _wait(lambda: say("menu_link_data") in dict(_controls(element)), "the section stays closed")
        assert "data" not in settings.read(settings.COLLAPSED, (), ctx)
        other = _panel(ctx, doc)  # a panel built later, as after a restart
        assert say("menu_link_data") in dict(_controls(other))
    finally:
        close(ctx, doc)
