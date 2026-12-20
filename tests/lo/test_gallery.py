# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""The chart gallery (M40). Headless LibreOffice closes a modal dialog at once, so the dialog is
built and driven here without ``execute``; its look and keyboard use are checked by hand."""

import uno
from helpers import close, dispatch, first_page, new_impress

from librecharts.core import gallery
from librecharts.core.datasheet import SAMPLES, VARIANT_SAMPLES, sample_pie_state
from librecharts.core.messages import text
from librecharts.core.templates import Template
from librecharts.lo import store, templates, ui
from librecharts.lo.gallerydialog import Gallery


def _kinds(doc):
    kinds = []
    for group, _ in store.find_charts(first_page(doc)):
        state = store.read_state(doc, store.resolve(doc, group) or "")
        assert state is not None
        kinds.append(state.kind)
    return kinds


def test_the_command_inserts_every_kind_without_the_dialog(ctx):
    for kind in SAMPLES:
        doc = new_impress(ctx)
        try:
            dispatch(ctx, doc, f"org.librecharts:InsertChart?kind={kind}")
            assert _kinds(doc) == [kind]
        finally:
            close(ctx, doc)


def test_the_command_inserts_the_variants_as_they_are_sampled(ctx):
    doc = new_impress(ctx)
    try:
        for name in VARIANT_SAMPLES:
            dispatch(ctx, doc, "org.librecharts:" + gallery.variant_command(name))
        states = [
            store.read_state(doc, store.resolve(doc, group) or "")
            for group, _ in store.find_charts(first_page(doc))
        ]
        states = [state for state in states if state is not None]
        assert [(s.gauge, s.concentric, s.candlestick) for s in states] == [
            (True, False, False),
            (False, True, False),
            (False, False, True),
        ]
        assert states[2].format.series_names == "legend"
    finally:
        close(ctx, doc)


def test_an_unknown_kind_inserts_nothing(ctx):
    doc = new_impress(ctx)
    try:
        dispatch(ctx, doc, "org.librecharts:InsertChart?kind=nonsense")
        assert _kinds(doc) == []
    finally:
        close(ctx, doc)


def test_a_template_with_a_special_name_is_inserted(ctx):
    template = Template("Gr\u00f6\u00dfe & 100 % + x", sample_pie_state())
    path = templates.save(ctx, template)
    doc = new_impress(ctx)
    try:
        found = [known.name for known, _ in templates.list_templates(ctx)]
        assert template.name in found
        dispatch(ctx, doc, "org.librecharts:" + gallery.template_command(template.name))
        assert _kinds(doc) == ["pie"]
    finally:
        path.unlink()
        close(ctx, doc)


def test_the_dialog_searches_previews_and_describes(ctx):
    doc = new_impress(ctx)
    locale = ui.ui_locale(ctx)
    frame = doc.getCurrentController().getFrame()
    dialog = Gallery(ctx, frame, gallery.items((), locale), "InsertGanttChart")
    try:
        model = dialog.window.getModel()
        entries = model.getByName("entries")
        assert len(entries.StringItemList) == len(SAMPLES) + len(VARIANT_SAMPLES)
        last = dialog.selected()
        assert last is not None
        assert last.preview == "gantt"  # the chart inserted last

        dialog.window.getControl("search").setText("doughnut")
        dialog.search("doughnut")  # setText does not fire the listener everywhere
        pie = text("insert_pie", locale)
        found = gallery.search(gallery.items((), locale), "doughnut")
        assert entries.StringItemList == tuple(item.title for item in found)
        assert 1 < len(found) < len(SAMPLES)  # the rings and, depending on the language, the gauge
        uno.invoke(
            entries,
            "setPropertyValue",
            ("SelectedItems", uno.Any("[]short", (entries.StringItemList.index(pie),))),
        )
        dialog.describe()
        assert model.getByName("hint").Label == text("gallery_hint_pie", locale)
        preview = model.getByName("preview")
        assert preview.ImageURL.endswith("/images/previews/pie.png")
        assert preview.Graphic is not None
        assert model.getByName("ok").Enabled

        dialog.search("xyzzy")
        assert entries.StringItemList == ()
        assert model.getByName("hint").Label == text("gallery_none", locale)
        assert not model.getByName("ok").Enabled
        dialog.choose()
        assert dialog.outcome is None

        dialog.search("")
        dialog.choose()
        assert dialog.outcome is not None
        assert dialog.outcome.command == "InsertColumnChart"
    finally:
        dialog.window.dispose()
        close(ctx, doc)
