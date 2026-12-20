# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Linking a text shape to a cell, updating it and undoing that (M33, ADR 0044).

The dialog is tested by hand: headless LibreOffice returns from a modal dialog at once.
"""

import time

import uno
from helpers import (
    close,
    dispatch,
    first_page,
    new_impress,
    skip_on_headless_linux,
    uno_command,
)
from textlink_helpers import (
    change,
    folder,
    link,
    links_of,
    text_box,
    undo_depth,
    workbook,
)

from librecharts.lo import links, store

UPDATE_ALL = "org.librecharts:UpdateAllLinks"


def _portions(shape):
    _ = shape.String  # line breaks and fields just inserted read as empty before this
    return [
        (
            portion.String if portion.TextField is None else "<field>",
            portion.CharWeight,
            portion.CharColor,
        )
        for paragraph in shape
        for portion in paragraph
        if portion.String or portion.TextField is not None
    ]


def _end(shape):
    cursor = shape.createTextCursor()
    cursor.gotoEnd(False)
    return cursor


def _value(doc, chart_id):
    state = store.read_state(doc, chart_id)
    assert state is not None
    return state.values[1][1]


def _adjusted(shape):
    return [str(paragraph.ParaAdjust) for paragraph in shape]


def test_a_text_shows_the_formatted_cell_and_undo_restores_the_old_text(ctx):
    source = workbook(ctx, folder() / "kpi.ods")
    doc = new_impress(ctx)
    try:
        shape = text_box(doc, "Bold rest\nmiddle\nlast")
        shape.Name = "My box"
        cursor = shape.createTextCursor()
        cursor.gotoStart(False)
        cursor.goRight(4, True)
        cursor.CharWeight, cursor.CharColor = 150.0, 0xFF0000
        shape.insertControlCharacter(_end(shape), 1, False)  # LINE_BREAK
        number = doc.createInstance("com.sun.star.text.TextField.PageNumber")
        shape.insertTextContent(_end(shape), number, False)
        for place, adjust in ((shape.getStart(), "CENTER"), (_end(shape), "RIGHT")):
            place.ParaAdjust = uno.Enum("com.sun.star.style.ParagraphAdjust", adjust)
        before, adjusted, depth = _portions(shape), _adjusted(shape), undo_depth(doc)
        assert len(before) == 6, before
        assert len(set(adjusted)) == 3, adjusted

        link(ctx, doc, shape, source)

        assert _portions(shape) == [("12.3 Mio. EUR", 150.0, 0xFF0000)]
        assert links_of(doc) == [(1, "12.3 Mio. EUR", "B2")]
        assert undo_depth(doc) == depth + 1
        linked_name = shape.Name

        uno_command(ctx, doc, ".uno:Undo")
        assert _portions(shape) == before, (_portions(shape), before)
        assert _adjusted(shape) == adjusted, (_adjusted(shape), adjusted)
        assert shape.Name == "My box"
        assert links_of(doc) == []

        uno_command(ctx, doc, ".uno:Redo")
        assert shape.String == "12.3 Mio. EUR"
        assert shape.Name == linked_name
    finally:
        close(ctx, doc)


def test_undoing_the_link_of_an_empty_title_brings_its_prompt_back(ctx):
    source = workbook(ctx, folder() / "kpi.ods")
    doc = new_impress(ctx)
    try:
        page = first_page(doc)
        page.Layout = 1
        title = page.getByIndex(0)
        assert title.IsEmptyPresentationObject

        link(ctx, doc, title, source, "Revenue", sheet="")
        assert title.String == "12.3 Mio. EUR"
        assert not title.IsEmptyPresentationObject

        uno_command(ctx, doc, ".uno:Undo")
        assert title.IsEmptyPresentationObject
    finally:
        close(ctx, doc)


def test_updating_refreshes_charts_and_texts_in_one_undo_step(ctx):
    source = workbook(ctx, folder() / "kpi.xlsx")
    doc = new_impress(ctx)
    try:
        dispatch(ctx, doc, "org.librecharts:InsertColumnChart")
        _, chart_id = store.find_charts(first_page(doc))[0]
        reference = f"&sheet=Data&range=A1%3AB2&url={source.as_uri()}"
        dispatch(ctx, doc, "org.librecharts:LinkData?" + reference)
        shape = text_box(doc, "x", y=500)
        link(ctx, doc, shape, source)
        fixed = text_box(doc, "x", y=3000)
        link(ctx, doc, fixed, source, "C2")
        assert links.changed_sources(ctx, doc) == []

        change(ctx, source, "B2", 15)
        assert len(links.changed_sources(ctx, doc)) == 3
        depth = undo_depth(doc)
        dispatch(ctx, doc, UPDATE_ALL)

        assert shape.String == "15.0 Mio. EUR"
        assert fixed.String == "Plan reached"
        assert _value(doc, chart_id) == 15.0
        assert undo_depth(doc) == depth + 1
        assert links.changed_sources(ctx, doc) == []

        uno_command(ctx, doc, ".uno:Undo")
        assert shape.String == "12.3 Mio. EUR"
        assert _value(doc, chart_id) == 12.3
    finally:
        close(ctx, doc)


def test_bad_cells_leave_the_text_unchanged(ctx):
    source = workbook(ctx, folder() / "kpi.ods")
    doc = new_impress(ctx)
    try:
        shape = text_box(doc, "Keep me")
        for reference in ("B3", "B4", "A1:B2", "Nowhere", "2 cells"):
            link(ctx, doc, shape, source, reference)
            assert shape.String == "Keep me", reference
            assert links_of(doc) == [], reference
    finally:
        close(ctx, doc)


def test_removing_the_link_keeps_the_text_and_gives_the_name_back(ctx):
    source = workbook(ctx, folder() / "kpi.ods")
    doc = new_impress(ctx)
    try:
        shape = text_box(doc, "x")
        shape.Name = "My box"
        link(ctx, doc, shape, source)

        dispatch(ctx, doc, "org.librecharts:RemoveLink")
        assert (shape.String, shape.Name) == ("12.3 Mio. EUR", "My box")
        assert links_of(doc) == []

        uno_command(ctx, doc, ".uno:Undo")
        assert links_of(doc) == [(1, "12.3 Mio. EUR", "B2")]
    finally:
        close(ctx, doc)


def test_undo_works_on_a_shape_that_was_deleted_in_between(ctx):
    source = workbook(ctx, folder() / "kpi.ods")
    doc = new_impress(ctx)
    try:
        shape = text_box(doc, "Before")
        link(ctx, doc, shape, source)
        uno_command(ctx, doc, ".uno:Delete")
        assert first_page(doc).getCount() == 0

        uno_command(ctx, doc, ".uno:Undo")
        uno_command(ctx, doc, ".uno:Undo")
        assert first_page(doc).getByIndex(0).String == "Before"
    finally:
        close(ctx, doc)


def test_texts_of_a_chart_and_of_a_master_slide_are_not_linked(ctx):
    source = workbook(ctx, folder() / "kpi.ods")
    doc = new_impress(ctx)
    try:
        dispatch(ctx, doc, "org.librecharts:InsertColumnChart")
        group, _ = store.find_charts(first_page(doc))[0]
        link(ctx, doc, group, source)
        assert links_of(doc) == []

        controller = doc.getCurrentController()
        controller.IsMasterPageMode = True
        shape = text_box(doc, "Master", page=first_page(doc).MasterPage)
        link(ctx, doc, shape, source)
        assert shape.String == "Master"
    finally:
        close(ctx, doc)


def test_a_text_that_is_being_edited_is_linked_too(ctx):
    skip_on_headless_linux("real key events need a visible document, which aborts headless Linux")
    source = workbook(ctx, folder() / "kpi.ods")
    doc = new_impress(ctx, hidden=False)
    try:
        time.sleep(1.5)  # the view is not complete at once
        shape = text_box(doc, "Edit me")
        controller = doc.getCurrentController()
        controller.select(shape)
        key = uno.createUnoStruct("com.sun.star.awt.KeyEvent")
        key.Source = controller.getFrame().getComponentWindow()
        key.KeyCode = 769  # F2: edit the text
        robot = ctx.ServiceManager.createInstanceWithContext("com.sun.star.awt.Toolkit", ctx)
        robot.keyPress(key)
        robot.keyRelease(key)
        time.sleep(0.5)

        dispatch(ctx, doc, f"org.librecharts:LinkText?sheet=Data&range=B2&url={source.as_uri()}")
        controller.select(None)  # ends any text editing that is still on
        assert shape.String == "12.3 Mio. EUR"
    finally:
        close(ctx, doc)


def test_the_audit_lists_links_and_only_changed_sources_as_stale(ctx):
    from librecharts.lo import audit

    source = workbook(ctx, folder() / "kpi.ods")
    doc = new_impress(ctx)
    try:
        dispatch(ctx, doc, "org.librecharts:InsertColumnChart")
        reference = f"&sheet=Data&range=A1%3AB2&url={source.as_uri()}"
        dispatch(ctx, doc, "org.librecharts:LinkData?" + reference)
        link(ctx, doc, text_box(doc, "x"), source)

        keys = [finding.key for finding in audit.inspect(ctx, doc)]
        assert sorted(keys) == ["audit_linked", "audit_linked_text"]

        change(ctx, source, "B2", 15)
        keys = [finding.key for finding in audit.inspect(ctx, doc)]
        assert keys.count("audit_stale_link") == 2
    finally:
        close(ctx, doc)
