# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Marimekko charts: insert, persist, and react to an added width row."""

import time

import uno
from helpers import (
    close,
    close_datasheets,
    datasheets,
    dispatch,
    first_page,
    new_impress,
    point_decimals,
    save_and_reload,
    uno_command,
    without_format,
)

from librecharts.core.datasheet import sample_mekko_state
from librecharts.core.messages import text
from librecharts.lo import store

INSERT = "org.librecharts:InsertMekkoChart"
EDIT = "org.librecharts:EditData"
TO_UNITS = "org.librecharts:ChangeChart?percent=false"
TO_PERCENT = "org.librecharts:ChangeChart?percent=true"
ADD = "org.librecharts:AddAnnotation?"


def _wait_for(condition, timeout_s=5.0):
    deadline = time.monotonic() + timeout_s
    while not condition():
        assert time.monotonic() < deadline, "condition not met in time"
        time.sleep(0.05)


def _texts(group):
    """Strings of all text shapes, read in one pass (see AGENTS.md)."""
    texts = []
    for i in range(group.getCount()):
        child = group.getByIndex(i)
        if child.ShapeType == "com.sun.star.drawing.TextShape":
            texts.append(child.String)
    return [point_decimals(label) for label in texts]


def _bar_widths(group):
    widths = []
    for i in range(group.getCount()):
        child = group.getByIndex(i)
        if child.ShapeType == "com.sun.star.drawing.RectangleShape":
            widths.append(child.Size.Width)
    return widths[1:]  # without the invisible frame


def test_mekko_is_inserted_and_survives_odp_and_pptx(ctx):
    doc = new_impress(ctx)
    try:
        dispatch(ctx, doc, INSERT)
        ((group, chart_id),) = store.find_charts(first_page(doc))
        assert without_format(store.read_state(doc, chart_id)) == sample_mekko_state()
        texts = _texts(group)
        for expected in ("Europe", "Product A", "80", "50%"):  # Europe: A = 40 of 80
            assert expected in texts, (expected, texts)
        for fmt in ("odp", "pptx"):
            reloaded = save_and_reload(ctx, doc, fmt)
            try:
                ((_, reloaded_id),) = store.find_charts(first_page(reloaded))
                assert (
                    without_format(store.read_state(reloaded, reloaded_id)) == sample_mekko_state()
                ), fmt
            finally:
                close(ctx, reloaded)
    finally:
        close(ctx, doc)


def test_a_width_row_in_the_data_sheet_changes_the_column_widths(ctx):
    doc = new_impress(ctx)
    try:
        dispatch(ctx, doc, INSERT)
        ((group, _),) = store.find_charts(first_page(doc))
        before = _bar_widths(group)
        dispatch(ctx, doc, EDIT)
        (calc,) = datasheets(ctx)
        sheet = calc.getSheets().getByIndex(0)
        sheet.insertCells(  # a new row 2 for the widths, as a user would add it
            sheet.getCellRangeByName("A2:E2").getRangeAddress(),
            uno.Enum("com.sun.star.sheet.CellInsertMode", "ROWS"),
        )
        sheet.getCellRangeByName("A2").setString("Width")
        for cell, value in (("B2", 10), ("C2", 10), ("D2", 10), ("E2", 10)):
            sheet.getCellRangeByName(cell).setValue(value)
        _wait_for(lambda: len(set(_bar_widths(group)[::3])) == 1)  # all columns equally wide now
        assert _bar_widths(group) != before
        assert "10" in _texts(group)
    finally:
        close_datasheets(ctx)
        close(ctx, doc)


def _state(doc, chart_id):
    state = store.read_state(doc, chart_id)
    assert state is not None
    return state


def _units_chart(ctx):
    doc = new_impress(ctx)
    dispatch(ctx, doc, INSERT)
    ((group, chart_id),) = store.find_charts(first_page(doc))
    dispatch(ctx, doc, TO_UNITS)
    return doc, group, chart_id


def test_switching_to_units_is_one_undo_step(ctx):
    doc = new_impress(ctx)
    try:
        dispatch(ctx, doc, INSERT)
        ((group, chart_id),) = store.find_charts(first_page(doc))
        manager = doc.getUndoManager()
        depth = len(manager.getAllUndoActionTitles())
        dispatch(ctx, doc, TO_UNITS)
        assert len(manager.getAllUndoActionTitles()) == depth + 1
        assert not _state(doc, chart_id).percent
        texts = _texts(group)
        assert "15" in texts, texts  # Europe: Product C = 15 of 80
        assert "50%" not in texts, texts

        uno_command(ctx, doc, ".uno:Undo")
        assert _state(doc, chart_id).percent
        assert "50%" in _texts(group)
        uno_command(ctx, doc, ".uno:Redo")
        assert not _state(doc, chart_id).percent
        dispatch(ctx, doc, TO_PERCENT)
        assert _state(doc, chart_id).percent
    finally:
        close(ctx, doc)


def test_the_units_variant_survives_odp_and_pptx(ctx):
    doc, _, _ = _units_chart(ctx)
    try:
        for fmt in ("odp", "pptx"):
            reloaded = save_and_reload(ctx, doc, fmt)
            try:
                ((_, reloaded_id),) = store.find_charts(first_page(reloaded))
                assert not _state(reloaded, reloaded_id).percent, fmt
            finally:
                close(ctx, reloaded)
    finally:
        close(ctx, doc)


def test_a_data_sheet_edit_keeps_the_units_variant(ctx):
    doc, _, chart_id = _units_chart(ctx)
    try:
        dispatch(ctx, doc, EDIT)
        (calc,) = datasheets(ctx)
        calc.getSheets().getByIndex(0).getCellRangeByName("B2").setValue(50)
        _wait_for(lambda: _state(doc, chart_id).values[1][1] == 50.0)
        assert not _state(doc, chart_id).percent
    finally:
        close_datasheets(ctx)
        close(ctx, doc)


def test_difference_arrows_measure_segments_in_both_variants(ctx):
    doc = new_impress(ctx)
    try:
        dispatch(ctx, doc, INSERT)
        group, chart_id = store.find_charts(first_page(doc))[0]
        # Product A's shares of Europe and Asia: 50 % -> 22.2 %
        dispatch(ctx, doc, ADD + "kind=difference&start=0&end=2&series=0")
        assert [a.kind for a in _state(doc, chart_id).annotations] == ["difference"]
        assert "-55.6%" in _texts(group)
        dispatch(ctx, doc, TO_UNITS)
        texts = _texts(group)
        # in units the same arrow measures the values: 40 -> 20
        assert "-50%" in texts
        uno_command(ctx, doc, ".uno:Undo")
        assert "-55.6%" in _texts(group)
    finally:
        close(ctx, doc)


def test_a_mekko_arrow_survives_odp_and_pptx(ctx):
    doc = new_impress(ctx)
    try:
        dispatch(ctx, doc, INSERT)
        dispatch(ctx, doc, ADD + "kind=difference&start=0&end=2&series=0")
        for fmt in ("odp", "pptx"):
            reloaded = save_and_reload(ctx, doc, fmt)
            try:
                (group, chart_id), *_ = store.find_charts(first_page(reloaded))
                annotations = _state(reloaded, chart_id).annotations
                assert [a.kind for a in annotations] == ["difference"], fmt
                # PPTX import turns text boxes into custom shapes: do not filter by shape type.
                labels = [
                    point_decimals(group.getByIndex(i).String) for i in range(group.getCount())
                ]
                assert "-55.6%" in labels, fmt
            finally:
                close(ctx, reloaded)
    finally:
        close(ctx, doc)


COMBINE = "org.librecharts:CombineOther"


def test_combining_small_segments_is_one_undo_step(ctx):
    doc = new_impress(ctx)
    try:
        dispatch(ctx, doc, INSERT)
        ((group, chart_id),) = store.find_charts(first_page(doc))
        manager = doc.getUndoManager()
        depth = len(manager.getAllUndoActionTitles())
        # Product C's largest share of a column is 33.3 % (Asia): 35 combines it everywhere
        dispatch(ctx, doc, COMBINE + "?other_threshold=35")
        assert len(manager.getAllUndoActionTitles()) == depth + 1
        state = _state(doc, chart_id)
        assert state.other_threshold == 35.0
        assert [row[0] for row in state.cells] == ["", "Product A", "Product B", "Product C"]
        name = text("other_series", state.format.language)  # "Other" or "Sonstige", by locale
        texts = _texts(group)
        assert name in texts, texts
        assert "Product C" not in texts, texts

        uno_command(ctx, doc, ".uno:Undo")
        assert _state(doc, chart_id).other_threshold is None
        assert "Product C" in _texts(group)
        uno_command(ctx, doc, ".uno:Redo")
        assert _state(doc, chart_id).other_threshold == 35.0
        assert "Product C" not in _texts(group)
        dispatch(ctx, doc, COMBINE + "?other_threshold=0")  # 0 turns the combining off
        assert _state(doc, chart_id).other_threshold is None
        assert "Product C" in _texts(group)
    finally:
        close(ctx, doc)


def test_an_arrow_to_a_combined_series_hides_and_returns(ctx):
    doc = new_impress(ctx)
    try:
        dispatch(ctx, doc, INSERT)
        ((group, chart_id),) = store.find_charts(first_page(doc))
        # Product C's share grows from 18.75 % (Europe) to 33.3 % (Asia)
        dispatch(ctx, doc, ADD + "kind=difference&start=0&end=2&series=2")
        assert "+77.8%" in _texts(group)
        dispatch(ctx, doc, COMBINE + "?other_threshold=35")
        assert "+77.8%" not in _texts(group)  # unresolvable: Product C is combined
        assert _state(doc, chart_id).annotations  # the stored annotation is kept
        dispatch(ctx, doc, COMBINE + "?other_threshold=0")
        assert "+77.8%" in _texts(group)  # lowering the threshold draws it again
    finally:
        close(ctx, doc)


def test_the_other_threshold_survives_odp_and_pptx(ctx):
    doc = new_impress(ctx)
    try:
        dispatch(ctx, doc, INSERT)
        dispatch(ctx, doc, COMBINE + "?other_threshold=35")
        for fmt in ("odp", "pptx"):
            reloaded = save_and_reload(ctx, doc, fmt)
            try:
                ((group, reloaded_id),) = store.find_charts(first_page(reloaded))
                state = _state(reloaded, reloaded_id)
                assert state.other_threshold == 35.0, fmt
                # PPTX import turns text boxes into custom shapes: read every shape's string.
                strings = [group.getByIndex(i).String for i in range(group.getCount())]
                assert "Product C" not in strings, fmt
                assert text("other_series", state.format.language) in strings, fmt
            finally:
                close(ctx, reloaded)
    finally:
        close(ctx, doc)
