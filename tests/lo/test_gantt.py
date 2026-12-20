# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Gantt charts in a real LibreOffice: insert, dates in the data sheet, date lines, persistence."""

import datetime
import tempfile
import time
from pathlib import Path

import uno
from helpers import (
    close,
    close_datasheets,
    datasheets,
    dispatch,
    first_page,
    new_impress,
    save_and_reload,
    uno_command,
)

from librecharts.core.gantt import serial
from librecharts.lo import store

INSERT = "org.librecharts:InsertGanttChart"
EDIT = "org.librecharts:EditData"
DATE_LINE = "org.librecharts:AddAnnotation?kind=value_line&start=0&end=0&value={value}"
DATE_FORMAT = 2  # com.sun.star.util.NumberFormat.DATE


def _state(doc, chart_id):
    state = store.read_state(doc, chart_id)
    assert state is not None
    return state


def _texts(group):
    texts = []
    for i in range(group.getCount()):
        child = group.getByIndex(i)
        if child.String:
            texts.append(child.String)
    return texts


def _shapes(group, kind):
    """(x, width, CharWeight or None) of every child of ``kind``, read in one pass."""
    found = []
    for i in range(group.getCount()):
        child = group.getByIndex(i)
        if child.ShapeType.endswith(kind):
            weight = child.CharWeight if kind == "TextShape" else None
            found.append((child.Position.X, child.Size.Width, weight, child.String))
    return found


def _wait_for(condition, seconds=10.0):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return
        time.sleep(0.1)
    raise AssertionError("condition not reached in time")


def _size(width, height):
    import uno

    return uno.createUnoStruct("com.sun.star.awt.Size", width, height)


def _cell(calc, name):
    return calc.getSheets().getByIndex(0).getCellRangeByName(name)


def test_a_gantt_chart_draws_rows_milestones_and_bold_phases(ctx):
    doc = new_impress(ctx)
    try:
        dispatch(ctx, doc, INSERT)
        group, chart_id = store.find_charts(first_page(doc))[0]
        state = _state(doc, chart_id)
        assert state.kind == "gantt"
        texts = _texts(group)
        for expected in ("Concept", "Testing", "Go-live", "Jan 2026", "Team A"):
            assert expected in texts, (expected, texts)
        assert len(_shapes(group, "PolyPolygonShape")) == 2  # milestones
        weights = {text: weight for _, _, weight, text in _shapes(group, "TextShape")}
        assert weights["Concept"] == 150  # a phase label is bold
        assert weights["Testing"] < 150
    finally:
        close(ctx, doc)


def test_the_data_sheet_shows_dates_and_an_edited_date_moves_the_bar(ctx):
    doc = new_impress(ctx)
    try:
        dispatch(ctx, doc, INSERT)
        group, chart_id = store.find_charts(first_page(doc))[0]
        dispatch(ctx, doc, EDIT)
        (calc,) = datasheets(ctx)
        formats = calc.getNumberFormats()
        for name in ("B3", "C3", "B20"):  # whole columns, new rows included
            key = _cell(calc, name).NumberFormat
            assert formats.getByKey(key).Type & DATE_FORMAT, name
        assert _cell(calc, "B3").getValue() == serial(datetime.date(2026, 1, 5))
        assert not calc.isModified()

        before = sorted(x for x, _, _, _ in _shapes(group, "RectangleShape"))
        _cell(calc, "B3").setValue(serial(datetime.date(2026, 1, 19)))  # Requirements
        _wait_for(lambda: _state(doc, chart_id).values[2][1] == serial(datetime.date(2026, 1, 19)))
        after = sorted(x for x, _, _, _ in _shapes(group, "RectangleShape"))
        assert after != before
        assert not calc.isModified()
    finally:
        close_datasheets(ctx)
        close(ctx, doc)


def test_an_extra_bar_pair_is_a_date_column_and_draws_a_second_bar(ctx):
    doc = new_impress(ctx)
    try:
        dispatch(ctx, doc, INSERT)
        group, chart_id = store.find_charts(first_page(doc))[0]
        dispatch(ctx, doc, EDIT)
        (calc,) = datasheets(ctx)
        formats = calc.getNumberFormats()
        for name in ("F3", "G3", "K3"):  # the second pair and the last formatted pair
            key = _cell(calc, name).NumberFormat
            assert formats.getByKey(key).Type & DATE_FORMAT, name

        before = sorted(x for x, _, _, _ in _shapes(group, "RectangleShape"))
        # The sample's Testing row (row 8) has a second bar in F/G.
        _cell(calc, "F8").setValue(serial(datetime.date(2026, 6, 1)))
        _wait_for(lambda: _state(doc, chart_id).values[7][5] == serial(datetime.date(2026, 6, 1)))
        after = sorted(x for x, _, _, _ in _shapes(group, "RectangleShape"))
        assert after != before
        assert not calc.isModified()
    finally:
        close_datasheets(ctx)
        close(ctx, doc)


PROJECT = """<?xml version="1.0" encoding="UTF-8"?>
<Project xmlns="http://schemas.microsoft.com/project">
  <BaseCalendarUID>1</BaseCalendarUID>
  <Calendars>
    <Calendar>
      <UID>1</UID>
      <WeekDays>
        <WeekDay><DayType>1</DayType><DayWorking>0</DayWorking></WeekDay>
        <WeekDay><DayType>2</DayType><DayWorking>1</DayWorking></WeekDay>
        <WeekDay><DayType>3</DayType><DayWorking>1</DayWorking></WeekDay>
        <WeekDay><DayType>4</DayType><DayWorking>1</DayWorking></WeekDay>
        <WeekDay><DayType>5</DayType><DayWorking>1</DayWorking></WeekDay>
        <WeekDay><DayType>6</DayType><DayWorking>1</DayWorking></WeekDay>
        <WeekDay><DayType>7</DayType><DayWorking>0</DayWorking></WeekDay>
      </WeekDays>
      <Exceptions>
        <Exception>
          <TimePeriod>
            <FromDate>2026-12-25T00:00:00</FromDate>
            <ToDate>2026-12-25T23:59:59</ToDate>
          </TimePeriod>
        </Exception>
      </Exceptions>
    </Calendar>
  </Calendars>
  <Tasks>
    <Task>
      <UID>1</UID><ID>1</ID><Name>Design</Name>
      <Start>2026-01-05T08:00:00</Start><Finish>2026-01-30T17:00:00</Finish>
    </Task>
    <Task>
      <UID>2</UID><ID>2</ID><Name>Approved</Name>
      <Start>2026-02-27T08:00:00</Start><Finish>2026-02-27T17:00:00</Finish>
      <Milestone>1</Milestone>
    </Task>
  </Tasks>
</Project>
"""


def test_a_csv_import_replaces_the_data_sheet_in_one_undo_step(ctx):
    doc = new_impress(ctx)
    try:
        dispatch(ctx, doc, INSERT)
        _, chart_id = store.find_charts(first_page(doc))[0]
        dispatch(ctx, doc, EDIT)
        (calc,) = datasheets(ctx)
        manager = doc.getUndoManager()
        depth = len(manager.getAllUndoActionTitles())

        path = Path(tempfile.mkdtemp(prefix="librecharts_")) / "project.csv"
        path.write_text(
            "Activity,Start,End,Remark,Phase\n"
            "Design,2026-03-01,2026-03-20,Team A,\n"
            "Approved,2026-04-01,,,\n",
            encoding="utf-8",
        )
        dispatch(
            ctx, doc, f"org.librecharts:ImportGanttCsv?url={uno.systemPathToFileUrl(str(path))}"
        )
        state = _state(doc, chart_id)
        assert [row[0] for row in state.cells[1:]] == ["Design", "Approved"]
        assert state.values[1][1] == serial(datetime.date(2026, 3, 1))
        assert state.values[2][1] == serial(datetime.date(2026, 4, 1))
        assert len(manager.getAllUndoActionTitles()) == depth + 1
        _wait_for(lambda: _cell(calc, "A2").getString() == "Design")

        uno_command(ctx, doc, ".uno:Undo")
        restored = _state(doc, chart_id)
        assert restored.cells[1][0] == "Concept"
        assert restored.values[1][1] == serial(datetime.date(2026, 1, 5))
    finally:
        close_datasheets(ctx)
        close(ctx, doc)


def test_a_project_import_reads_tasks_and_the_calendar(ctx):
    doc = new_impress(ctx)
    try:
        dispatch(ctx, doc, INSERT)
        _, chart_id = store.find_charts(first_page(doc))[0]
        path = Path(tempfile.mkdtemp(prefix="librecharts_")) / "project.xml"
        path.write_text(PROJECT, encoding="utf-8")
        dispatch(
            ctx,
            doc,
            f"org.librecharts:ImportGanttProject?url={uno.systemPathToFileUrl(str(path))}",
        )
        state = _state(doc, chart_id)
        assert [row[0] for row in state.cells[1:]] == ["Design", "Approved"]
        assert state.values[1][1] == serial(datetime.date(2026, 1, 5))
        assert state.calendar.working_days == (0, 1, 2, 3, 4)
        assert state.calendar.holidays == (datetime.date(2026, 12, 25),)
    finally:
        close(ctx, doc)


def test_a_date_line_and_a_today_line_are_one_undo_step_each(ctx):
    doc = new_impress(ctx)
    try:
        dispatch(ctx, doc, INSERT)
        group, chart_id = store.find_charts(first_page(doc))[0]
        manager = doc.getUndoManager()
        depth = len(manager.getAllUndoActionTitles())

        dispatch(ctx, doc, DATE_LINE.format(value=serial(datetime.date(2026, 3, 16))))
        assert len(manager.getAllUndoActionTitles()) == depth + 1
        assert any(text.startswith("16 Mar") or text.startswith("16.03.") for text in _texts(group))

        dispatch(ctx, doc, "org.librecharts:TodayLine")
        assert len(manager.getAllUndoActionTitles()) == depth + 2
        values = [a.value for a in _state(doc, chart_id).annotations]
        assert values == [
            serial(datetime.date(2026, 3, 16)),
            serial(datetime.date.today()),
        ]

        uno_command(ctx, doc, ".uno:Undo")
        assert len(_state(doc, chart_id).annotations) == 1
        uno_command(ctx, doc, ".uno:Undo")
        assert _state(doc, chart_id).annotations == ()
    finally:
        close(ctx, doc)


def test_a_date_line_refuses_the_median_mode(ctx):
    doc = new_impress(ctx)
    try:
        dispatch(ctx, doc, INSERT)
        _, chart_id = store.find_charts(first_page(doc))[0]
        dispatch(ctx, doc, DATE_LINE.format(value=serial(datetime.date(2026, 3, 16))))
        day = serial(datetime.date(2026, 3, 16))
        assert [a.value for a in _state(doc, chart_id).annotations] == [day]
        manager = doc.getUndoManager()
        depth = len(manager.getAllUndoActionTitles())

        # the automation API cannot give a date line a median mode; nothing changes, no undo step
        dispatch(ctx, doc, "org.librecharts:AddAnnotation?kind=value_line&mode=median")
        dispatch(ctx, doc, "org.librecharts:ChangeAnnotation?index=0&mode=median")
        annotations = _state(doc, chart_id).annotations
        assert len(annotations) == 1
        assert annotations[0].value == day
        assert annotations[0].value_line_mode is None
        assert len(manager.getAllUndoActionTitles()) == depth
    finally:
        close(ctx, doc)


def test_working_days_are_set_in_one_undo_step_and_survive_reload(ctx):
    doc = new_impress(ctx)
    try:
        dispatch(ctx, doc, INSERT)
        _, chart_id = store.find_charts(first_page(doc))[0]
        manager = doc.getUndoManager()
        depth = len(manager.getAllUndoActionTitles())

        dispatch(
            ctx,
            doc,
            "org.librecharts:WorkingDays?working=1,2,3,4,5&holidays=2026-04-03",
        )
        state = _state(doc, chart_id)
        assert state.calendar.working_days == (0, 1, 2, 3, 4)
        assert state.calendar.holidays == (datetime.date(2026, 4, 3),)
        assert len(manager.getAllUndoActionTitles()) == depth + 1

        for fmt in ("odp", "pptx"):
            reloaded = save_and_reload(ctx, doc, fmt)
            try:
                ((_, reloaded_id),) = store.find_charts(first_page(reloaded))
                assert _state(reloaded, reloaded_id).calendar == state.calendar, fmt
            finally:
                close(ctx, reloaded)

        uno_command(ctx, doc, ".uno:Undo")
        assert _state(doc, chart_id).calendar.working_days == (0, 1, 2, 3, 4, 5, 6)
    finally:
        close(ctx, doc)


def test_sorting_by_start_date_is_one_undo_step(ctx):
    doc = new_impress(ctx)
    try:
        dispatch(ctx, doc, INSERT)
        _, chart_id = store.find_charts(first_page(doc))[0]
        dispatch(ctx, doc, "org.librecharts:ChangeChart?sort=ascending")
        assert _state(doc, chart_id).sort == "ascending"
        uno_command(ctx, doc, ".uno:Undo")
        assert _state(doc, chart_id).sort == "none"
    finally:
        close(ctx, doc)


def test_a_resize_keeps_the_milestones_small(ctx):
    doc = new_impress(ctx)
    try:
        dispatch(ctx, doc, INSERT)
        group, _ = store.find_charts(first_page(doc))[0]
        diamonds = [width for _, width, _, _ in _shapes(group, "PolyPolygonShape")]
        bars = [width for _, width, _, _ in _shapes(group, "RectangleShape")]
        wide = group.Size.Width * 2
        group.Size = _size(wide, group.Size.Height)
        _wait_for(lambda: group.Size.Width == wide)
        _wait_for(lambda: [w for _, w, _, _ in _shapes(group, "RectangleShape")] != bars)
        time.sleep(0.5)
        resized = [width for _, width, _, _ in _shapes(group, "PolyPolygonShape")]
        assert all(abs(a - b) <= 2 for a, b in zip(resized, diamonds, strict=True))
    finally:
        close(ctx, doc)


def test_a_gantt_chart_survives_reload(ctx):
    doc = new_impress(ctx)
    try:
        dispatch(ctx, doc, INSERT)
        dispatch(ctx, doc, DATE_LINE.format(value=serial(datetime.date(2026, 3, 16))))
        for fmt in ("odp", "pptx"):
            reloaded = save_and_reload(ctx, doc, fmt)
            try:
                ((reloaded_group, reloaded_id),) = store.find_charts(first_page(reloaded))
                state = _state(reloaded, reloaded_id)
                assert state.kind == "gantt", fmt
                assert len(state.annotations) == 1, fmt
                if fmt == "odp":  # PPTX import turns polygons into custom shapes
                    assert len(_shapes(reloaded_group, "PolyPolygonShape")) == 2, fmt
                assert "Go-live" in _texts(reloaded_group), fmt
            finally:
                close(ctx, reloaded)
    finally:
        close(ctx, doc)
