# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Coloured regions of a scatter chart (M35). Headless LibreOffice closes a modal dialog at once, so
the dialog is built and driven without ``execute``; its look is checked by hand."""

from helpers import close, dispatch, first_page, new_impress, save_and_reload, uno_command

from librecharts.core.messages import text
from librecharts.core.model import Region
from librecharts.lo import regiondialog, render, scheme, store, ui

INSERT = "org.librecharts:InsertScatterChart"


def _state(doc, chart_id):
    state = store.read_state(doc, chart_id)
    assert state is not None
    return state


def test_regions_are_added_changed_and_removed_in_one_undo_step_each(ctx):
    doc = new_impress(ctx)
    try:
        dispatch(ctx, doc, INSERT)
        group, chart_id = store.find_charts(first_page(doc))[0]
        box, count = render.layout_box(group), group.getCount()
        manager = doc.getUndoManager()
        depth = len(manager.getAllUndoActionTitles())

        dispatch(ctx, doc, "org.librecharts:AddRegion?x1=25&y2=40&color=1&text=Target")
        assert _state(doc, chart_id).regions == (Region(x1=25, y2=40, color=1, text="Target"),)
        assert group.getCount() == count + 2  # the area and its text
        tint = scheme.load(doc).tint(1)
        children = [group.getByIndex(i) for i in range(group.getCount())]
        assert tint in [c.FillColor for c in children if hasattr(c, "FillColor")]
        assert "Target" in [c.String for c in children]
        assert render.layout_box(group) == box

        dispatch(ctx, doc, "org.librecharts:EditRegion?index=0&text=Goal")
        assert _state(doc, chart_id).regions[0].text == "Goal"
        dispatch(ctx, doc, "org.librecharts:AddRegion?columns=2&rows=2")
        assert len(_state(doc, chart_id).regions) == 5
        dispatch(ctx, doc, "org.librecharts:RemoveRegion?index=0")
        assert len(_state(doc, chart_id).regions) == 4
        dispatch(ctx, doc, "org.librecharts:RemoveRegions")
        assert _state(doc, chart_id).regions == ()
        assert len(manager.getAllUndoActionTitles()) == depth + 5

        uno_command(ctx, doc, ".uno:Undo")
        assert len(_state(doc, chart_id).regions) == 4
        for fmt in ("odp", "pptx"):
            reloaded = save_and_reload(ctx, doc, fmt)
            try:
                ((_, reloaded_id),) = store.find_charts(first_page(reloaded))
                assert len(_state(reloaded, reloaded_id).regions) == 4, fmt
            finally:
                close(ctx, reloaded)
    finally:
        close(ctx, doc)


def test_a_wrong_region_changes_nothing(ctx):
    doc = new_impress(ctx)
    try:
        dispatch(ctx, doc, INSERT)
        _, chart_id = store.find_charts(first_page(doc))[0]
        for command in ("AddRegion?x1=5&x2=1", "EditRegion?index=3", "RemoveRegion?index=x"):
            dispatch(ctx, doc, "org.librecharts:" + command)
            assert _state(doc, chart_id).regions == ()
    finally:
        close(ctx, doc)


def test_the_dialog_checks_and_returns_the_region(ctx):
    doc = new_impress(ctx)
    locale = ui.ui_locale(ctx)
    try:
        dispatch(ctx, doc, INSERT)
        _, chart_id = store.find_charts(first_page(doc))[0]
        dispatch(ctx, doc, "org.librecharts:AddRegion?x1=20&color=2&text=Target")
        state, look = _state(doc, chart_id), scheme.load(doc)
        frame = doc.getCurrentController().getFrame()
        dialog = regiondialog._build(ctx, frame, locale, state, state.regions[0], look, grid=False)
        try:
            listener = regiondialog._Listener(dialog, locale, state, 0, look)
            model = dialog.getModel()
            assert dialog.getControl("x1").getText() == "20"
            assert dialog.getControl("text").getText() == "Target"
            assert model.getByName("color").SelectedItems == (2,)
            assert not model.hasByName("columns")  # a grid is only for new regions

            dialog.getControl("x2").setText("10")
            listener.actionPerformed(None)
            assert listener.outcome is None
            assert model.getByName("error").Label == text("region_order", locale)

            dialog.getControl("x2").setText("30")
            listener.actionPerformed(None)
            assert listener.outcome is not None
            dispatch(ctx, doc, "org.librecharts:EditRegion?" + listener.outcome)
            assert _state(doc, chart_id).regions == (Region(20, 30, color=2, text="Target"),)
        finally:
            dialog.dispose()
    finally:
        close(ctx, doc)
