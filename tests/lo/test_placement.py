# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""A new chart takes an empty placeholder, as one undo step (M38, ADR 0045)."""

import time

import uno
from helpers import close, dispatch, first_page, new_impress, skip_on_headless_linux, uno_command

from librecharts.lo import render, store

INSERT = "org.librecharts:InsertColumnChart"
TITLE_CONTENT, TITLE_TWO_CONTENT = 1, 3  # com.sun.star.presentation: values of Slide.Layout


def _slide(ctx, layout):
    doc = new_impress(ctx)
    page = first_page(doc)
    page.Layout = layout
    return doc, page


def _placeholders(page):
    """(type, empty, box) of every placeholder on the slide."""
    found = []
    for index in range(page.getCount()):
        shape = page.getByIndex(index)
        if shape.ShapeType.startswith("com.sun.star.presentation."):
            found.append((shape.ShapeType.rpartition(".")[2], _empty(shape), _box(shape)))
    return found


def _empty(shape):
    return bool(shape.IsEmptyPresentationObject)


def _box(shape):
    return shape.Position.X, shape.Position.Y, shape.Size.Width, shape.Size.Height


def _chart_boxes(page):
    return [render.layout_box(group) for group, _ in store.find_charts(page)]


def test_a_chart_replaces_the_placeholder_and_undo_brings_it_back(ctx):
    doc, page = _slide(ctx, TITLE_CONTENT)
    try:
        before = _placeholders(page)
        assert [kind for kind, _, _ in before] == ["TitleTextShape", "OutlinerShape"]
        manager = doc.getUndoManager()
        depth = len(manager.getAllUndoActionTitles())

        dispatch(ctx, doc, INSERT)
        assert _placeholders(page) == before[:1]
        assert _chart_boxes(page) == [before[1][2]]
        assert len(manager.getAllUndoActionTitles()) == depth + 1
        assert "LibreCharts" in manager.getCurrentUndoActionTitle()

        for _ in range(2):
            uno_command(ctx, doc, ".uno:Undo")
            assert _placeholders(page) == before
            assert _chart_boxes(page) == []
            uno_command(ctx, doc, ".uno:Redo")
            assert _placeholders(page) == before[:1]
            assert _chart_boxes(page) == [before[1][2]]
    finally:
        close(ctx, doc)


def test_two_charts_fill_two_placeholders(ctx):
    doc, page = _slide(ctx, TITLE_TWO_CONTENT)
    try:
        boxes = [box for kind, _, box in _placeholders(page) if kind == "OutlinerShape"]
        assert len(boxes) == 2
        dispatch(ctx, doc, INSERT)
        assert _chart_boxes(page) == [boxes[0]]
        dispatch(ctx, doc, "org.librecharts:InsertPieChart")
        assert _chart_boxes(page) == boxes
        assert len(_placeholders(page)) == 1
    finally:
        close(ctx, doc)


def test_the_selected_placeholder_is_taken(ctx):
    doc, page = _slide(ctx, TITLE_TWO_CONTENT)
    try:
        second = page.getByIndex(2)
        box = _box(second)
        doc.getCurrentController().select(second)
        dispatch(ctx, doc, INSERT)
        assert _chart_boxes(page) == [box]
    finally:
        close(ctx, doc)


def test_a_placeholder_with_text_is_never_replaced(ctx):
    doc, page = _slide(ctx, TITLE_CONTENT)
    try:
        content = page.getByIndex(1)
        content.setString("Keep me")
        doc.getCurrentController().select(content)
        dispatch(ctx, doc, INSERT)
        assert page.getByIndex(1).String == "Keep me"
        assert len(_chart_boxes(page)) == 1
    finally:
        close(ctx, doc)


def test_charts_without_a_placeholder_are_moved_apart(ctx):
    doc = new_impress(ctx)
    try:
        for _ in range(2):
            dispatch(ctx, doc, INSERT)
        first, second = _chart_boxes(first_page(doc))
        assert (second[0] - first[0], second[1] - first[1]) == (500, 500)
    finally:
        close(ctx, doc)


def test_the_placeholders_of_a_master_slide_stay(ctx):
    doc = new_impress(ctx)
    try:
        master = first_page(doc).MasterPage
        before = _placeholders(master)
        doc.getCurrentController().setCurrentPage(master)
        dispatch(ctx, doc, INSERT)
        assert _placeholders(master) == before
    finally:
        close(ctx, doc)


def test_a_placeholder_whose_text_is_being_edited_is_replaced_too(ctx):
    """A click into an empty placeholder puts the text cursor there."""
    skip_on_headless_linux("real key events need a visible document, which aborts headless Linux")
    doc = new_impress(ctx, hidden=False)
    try:
        time.sleep(1.5)  # the view is not complete at once
        page = first_page(doc)
        page.Layout = TITLE_TWO_CONTENT
        second = page.getByIndex(2)
        box = _box(second)
        controller = doc.getCurrentController()
        controller.select(second)
        key = uno.createUnoStruct("com.sun.star.awt.KeyEvent")
        key.Source = controller.getFrame().getComponentWindow()
        key.KeyCode = 769  # F2: edit the text
        robot = ctx.ServiceManager.createInstanceWithContext("com.sun.star.awt.Toolkit", ctx)
        robot.keyPress(key)
        robot.keyRelease(key)
        time.sleep(0.5)

        dispatch(ctx, doc, INSERT)
        assert _chart_boxes(page) == [box]
        assert len(_placeholders(page)) == 2
    finally:
        close(ctx, doc)
