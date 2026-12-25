# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Dragging Gantt bars to new dates (ADR 0056).

A mark is moved like a user does it, as in ``test_labels``: the chart is entered (*Change dates with
the mouse*) and the mark placed with the position dialog, which LibreOffice records as one undo
step. A real mouse drag, the handles of a bar and the info bar are tested by hand.
"""

import time
from dataclasses import replace
from typing import cast

from helpers import (
    close,
    close_datasheets,
    datasheets,
    dispatch,
    first_page,
    new_impress,
    prop,
    set_chart_state,
    uno_command,
)

from librecharts.core import labels as core_labels
from librecharts.core.gantt import START
from librecharts.core.layout.chart import gantt_time_axis, layout_chart
from librecharts.core.model import Link
from librecharts.core.primitives import MarkKey, Polygon, Rect
from librecharts.lo import labels, render, store

INSERT = "org.librecharts:InsertGanttChart"
MOVE = "org.librecharts:MoveDates"
EDIT = "org.librecharts:EditData"
REQUIREMENTS, APPROVED = 2, 4  # data sheet rows of the sample chart
STEP = "Change LibreCharts dates"


def _wait_for(condition, what, timeout_s=5.0):
    deadline = time.monotonic() + timeout_s
    while not condition():
        assert time.monotonic() < deadline, what
        time.sleep(0.05)


def _chart(ctx):
    doc = new_impress(ctx)
    dispatch(ctx, doc, INSERT)  # inserting selects the new chart
    group, chart_id = store.find_charts(first_page(doc))[0]
    return doc, group, chart_id


def _enter(ctx, doc, group):
    doc.getCurrentController().select(group)
    dispatch(ctx, doc, MOVE)


def _state(doc, chart_id):
    state = store.read_state(doc, chart_id)
    assert state is not None
    return state


def _dates(doc, chart_id, row):
    """Start and end of a row; the end of a milestone is ``None``."""
    return cast("tuple[float, float]", _state(doc, chart_id).values[row][1:3])


def _layout(doc, group, chart_id):
    _, _, width, height = render.layout_box(group)
    return layout_chart(_state(doc, chart_id), width, height)


def _mark(doc, group, chart_id, row):
    for index, p in enumerate(_layout(doc, group, chart_id)):
        if isinstance(p, (Rect, Polygon)) and p.mark == MarkKey(row, START):
            return group.getByIndex(index + 1)
    raise AssertionError(f"no mark in row {row}")


def _consistent(doc, group, chart_id):
    """Whether the shapes show exactly what the stored state lays out."""
    boxes = labels.read_boxes(group)
    return core_labels.moved(_layout(doc, group, chart_id), boxes, ()) is not None


def _days(doc, group, chart_id, count):
    """``count`` days as a length on the chart."""
    _, _, width, height = render.layout_box(group)
    axis = gantt_time_axis(_state(doc, chart_id), width, height)
    assert axis is not None
    return round(count * axis.width / axis.scale.days)


def _move(ctx, doc, group, chart_id, row, days, down=0):
    """Move the mark of ``row`` by ``days`` with the position dialog: one LibreOffice step."""
    child = _mark(doc, group, chart_id, row)
    doc.getCurrentController().select(child)
    position = child.Position
    x = position.X + _days(doc, group, chart_id, days)
    uno_command(
        ctx,
        doc,
        ".uno:TransformDialog",
        (prop("TransformPosX", x), prop("TransformPosY", position.Y + down)),
    )


def _drag(ctx, doc, group, chart_id, row, days):
    """Move a mark and wait until the dates have followed and the chart is redrawn."""
    start = _dates(doc, chart_id, row)[0]
    _move(ctx, doc, group, chart_id, row, days)
    _wait_for(lambda: _dates(doc, chart_id, row)[0] == start + days, "the date did not change")
    _wait_for(lambda: _consistent(doc, group, chart_id), "the shapes do not match")


def _titles(doc):
    return list(doc.getUndoManager().getAllUndoActionTitles())


def _put_back(doc, group, chart_id, before):
    """Wait until a drag that means nothing is undone on the slide; the dates stay."""
    _wait_for(lambda: _consistent(doc, group, chart_id), "the shape was not put back")
    assert _state(doc, chart_id).values == before


def test_a_drag_moves_the_dates_as_one_undo_step(ctx):
    doc, group, chart_id = _chart(ctx)
    try:
        start, end = _dates(doc, chart_id, REQUIREMENTS)
        steps = len(_titles(doc))
        _enter(ctx, doc, group)
        _drag(ctx, doc, group, chart_id, REQUIREMENTS, 10)
        assert _dates(doc, chart_id, REQUIREMENTS) == (start + 10, end + 10)
        assert _titles(doc)[0] == STEP
        assert len(_titles(doc)) == steps + 1, _titles(doc)
        uno_command(ctx, doc, ".uno:Undo")
        _wait_for(lambda: _dates(doc, chart_id, REQUIREMENTS) == (start, end), "no undo")
        _wait_for(lambda: _consistent(doc, group, chart_id), "the shapes do not match")
        uno_command(ctx, doc, ".uno:Redo")
        _wait_for(lambda: _dates(doc, chart_id, REQUIREMENTS)[0] == start + 10, "no redo")
        _wait_for(lambda: _consistent(doc, group, chart_id), "the shapes do not match")
    finally:
        close(ctx, doc)


def test_the_next_drag_counts_after_the_scale_changed(ctx):
    doc, group, chart_id = _chart(ctx)
    try:
        _enter(ctx, doc, group)
        children = group.getCount()
        _drag(ctx, doc, group, chart_id, REQUIREMENTS, 300)
        assert group.getCount() != children, "the time scale did not change"
        steps = len(_titles(doc))
        # our own undo of the first drag must not make the second one look like an undo
        start = _dates(doc, chart_id, APPROVED)[0]
        _move(ctx, doc, group, chart_id, APPROVED, -20)
        _wait_for(lambda: _dates(doc, chart_id, APPROVED)[0] != start, "no second drag")
        _wait_for(lambda: _consistent(doc, group, chart_id), "the shapes do not match")
        assert _dates(doc, chart_id, APPROVED)[1] is None  # the milestone keeps its one cell
        assert len(_titles(doc)) == steps + 1, _titles(doc)
    finally:
        close(ctx, doc)


def test_vertical_movement_is_put_back(ctx):
    doc, group, chart_id = _chart(ctx)
    try:
        before = _state(doc, chart_id).values
        _enter(ctx, doc, group)
        _move(ctx, doc, group, chart_id, REQUIREMENTS, 0, down=900)
        _put_back(doc, group, chart_id, before)
    finally:
        close(ctx, doc)


def test_undo_and_redo_of_a_put_back_drag_change_no_date(ctx):
    doc, group, chart_id = _chart(ctx)
    try:
        before = _state(doc, chart_id).values
        _enter(ctx, doc, group)
        _move(ctx, doc, group, chart_id, REQUIREMENTS, 0, down=900)
        _put_back(doc, group, chart_id, before)
        uno_command(ctx, doc, ".uno:Undo")
        _put_back(doc, group, chart_id, before)
        uno_command(ctx, doc, ".uno:Redo")
        _put_back(doc, group, chart_id, before)
    finally:
        close(ctx, doc)


def test_dates_behind_formulas_and_links_are_not_dragged(ctx):
    doc, group, chart_id = _chart(ctx)
    try:
        sample = _state(doc, chart_id)
        formula = (*sample.cells[:-1], ("=A2", *sample.cells[-1][1:]))
        link = Link("file:///tmp/plan.ods", "Sheet1", "A1:G10")
        _enter(ctx, doc, group)  # before the change: the command itself refuses afterwards
        for changed in (replace(sample, cells=formula), replace(sample, link=link)):
            doc.getCurrentController().select(group)
            set_chart_state(ctx, doc, chart_id, changed)
            before = _state(doc, chart_id).values
            _move(ctx, doc, group, chart_id, REQUIREMENTS, 10)
            _put_back(doc, group, chart_id, before)
    finally:
        close(ctx, doc)


def test_a_rotated_mark_is_turned_back(ctx):
    doc, group, chart_id = _chart(ctx)
    try:
        before = _state(doc, chart_id).values
        _enter(ctx, doc, group)
        child = _mark(doc, group, chart_id, REQUIREMENTS)
        doc.getCurrentController().select(child)
        child.RotateAngle = 3000
        _wait_for(lambda: child.RotateAngle == 0, "the mark stayed rotated")
        _put_back(doc, group, chart_id, before)
    finally:
        close(ctx, doc)


def test_an_open_data_sheet_follows_the_drag_and_its_undo(ctx):
    doc, group, chart_id = _chart(ctx)
    try:
        start = _dates(doc, chart_id, REQUIREMENTS)[0]
        doc.getCurrentController().select(group)
        dispatch(ctx, doc, EDIT)
        _wait_for(lambda: datasheets(ctx), "no data sheet")
        sheet = datasheets(ctx)[0].getSheets().getByIndex(0)
        cell = sheet.getCellByPosition(1, REQUIREMENTS)
        _enter(ctx, doc, group)
        _drag(ctx, doc, group, chart_id, REQUIREMENTS, 10)
        _wait_for(lambda: cell.getValue() == start + 10, "the sheet kept the old date")
        # an edit in the sheet keeps the dragged date
        sheet.getCellByPosition(0, REQUIREMENTS).setString("Needs")
        _wait_for(lambda: _state(doc, chart_id).cells[REQUIREMENTS][0] == "Needs", "no sync")
        assert _dates(doc, chart_id, REQUIREMENTS)[0] == start + 10
        uno_command(ctx, doc, ".uno:Undo")  # the edit
        uno_command(ctx, doc, ".uno:Undo")  # the drag
        _wait_for(lambda: cell.getValue() == start, "the sheet kept the dragged date")
    finally:
        close_datasheets(ctx)
        close(ctx, doc)


def test_the_command_leaves_other_charts_alone(ctx):
    doc = new_impress(ctx)
    try:
        dispatch(ctx, doc, "org.librecharts:InsertColumnChart")
        dispatch(ctx, doc, MOVE)
        assert doc.getCurrentController().getSelection().getCount() == 1
    finally:
        close(ctx, doc)


def test_a_shape_moved_without_a_drag_changes_no_date(ctx):
    doc, group, chart_id = _chart(ctx)
    try:
        before = _state(doc, chart_id).values
        _enter(ctx, doc, group)
        # the last undo step is ours (the insert): LibreOffice has recorded no drag
        child = _mark(doc, group, chart_id, REQUIREMENTS)
        doc.getCurrentController().select(child)
        child.Position = _shifted(child, 2000)
        _put_back(doc, group, chart_id, before)
        # a drag step is on top, but the shape that differs is not the selected one
        _move(ctx, doc, group, chart_id, REQUIREMENTS, 0, down=900)
        _put_back(doc, group, chart_id, before)
        other = _mark(doc, group, chart_id, APPROVED)
        doc.getCurrentController().select(_mark(doc, group, chart_id, REQUIREMENTS))
        other.Position = _shifted(other, 2000)
        _put_back(doc, group, chart_id, before)
    finally:
        close(ctx, doc)


def _shifted(shape, dx):
    position = shape.Position
    position.X += dx
    return position
