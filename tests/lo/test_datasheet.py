# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Edit chart data in a Calc window, driven through the menu commands."""

import time

from helpers import (
    close,
    close_datasheets,
    close_from_menu,
    datasheets,
    dispatch,
    first_page,
    new_impress,
    skip_on_headless_linux,
)

from librecharts.core.sheetguide import guide
from librecharts.lo import settings, store
from librecharts.lo.datasheet import GUIDE_BAR

INSERT = "org.librecharts:InsertColumnChart"
EDIT = "org.librecharts:EditData"


def _chart_with_open_datasheet(ctx):
    doc = new_impress(ctx)
    dispatch(ctx, doc, INSERT)  # inserting selects the new chart
    dispatch(ctx, doc, EDIT)
    group, chart_id = store.find_charts(first_page(doc))[0]
    sheets = datasheets(ctx)
    assert len(sheets) == 1, f"expected one data sheet, found {len(sheets)}"
    return doc, group, chart_id, sheets[0]


def _wait_for(condition, timeout_s=5.0):
    deadline = time.monotonic() + timeout_s
    while not condition():
        assert time.monotonic() < deadline, "condition not met in time"
        time.sleep(0.05)


def _state(doc, chart_id):
    state = store.read_state(doc, chart_id)
    assert state is not None
    return state


def _cell(calc, name):
    return calc.getSheets().getByIndex(0).getCellRangeByName(name)


def test_datasheet_shows_the_stored_cells(ctx):
    doc, _, _, calc = _chart_with_open_datasheet(ctx)
    try:
        assert _cell(calc, "A2").getFormula() == "Product A"
        assert _cell(calc, "B1").getFormula() == "2023"
        assert _cell(calc, "B2").getValue() == 10
        assert not calc.isModified()
    finally:
        close_datasheets(ctx)
        close(ctx, doc)


def test_editing_a_value_updates_state_and_chart(ctx):
    doc, group, chart_id, calc = _chart_with_open_datasheet(ctx)
    try:
        _cell(calc, "D4").setValue(90)  # Product C, 2025
        _wait_for(lambda: _state(doc, chart_id).values[3][3] == 90)
        labels = [group.getByIndex(i).String for i in range(group.getCount())]
        assert "90" in labels
        assert "126" in labels  # new 2025 total: 15 + 21 + 90
        assert not calc.isModified(), "closing the data sheet would ask to save"
    finally:
        close_datasheets(ctx)
        close(ctx, doc)


def test_formula_survives_closing_and_reopening(ctx):
    doc, group, chart_id, calc = _chart_with_open_datasheet(ctx)
    try:
        _cell(calc, "B2").setFormula("=4*5")
        _wait_for(lambda: _state(doc, chart_id).cells[1][1] == "=4*5")
        assert _state(doc, chart_id).values[1][1] == 20
        close(ctx, calc)
        assert datasheets(ctx) == []

        doc.getCurrentController().select(group)
        dispatch(ctx, doc, EDIT)
        (reopened,) = datasheets(ctx)
        assert _cell(reopened, "B2").getFormula() == "=4*5"
    finally:
        close_datasheets(ctx)
        close(ctx, doc)


def test_editing_again_reuses_the_open_window(ctx):
    doc, _, _, _ = _chart_with_open_datasheet(ctx)
    try:
        dispatch(ctx, doc, EDIT)
        assert len(datasheets(ctx)) == 1
    finally:
        close_datasheets(ctx)
        close(ctx, doc)


def test_datasheet_of_a_hidden_presentation_is_hidden(ctx):
    doc, _, _, calc = _chart_with_open_datasheet(ctx)
    try:
        assert not calc.getCurrentController().getFrame().getContainerWindow().isVisible()
    finally:
        close_datasheets(ctx)
        close(ctx, doc)


def test_closing_the_presentation_closes_its_datasheet(ctx):
    doc, _, _, _ = _chart_with_open_datasheet(ctx)
    close(ctx, doc)
    _wait_for(lambda: datasheets(ctx) == [])


KINDS = {
    **dict.fromkeys(
        (
            "Column",
            "Bar",
            "Line",
            "Area",
            "Waterfall",
            "Mekko",
            "Pie",
            "Scatter",
            "Butterfly",
            "Gantt",
            "Dumbbell",
            "Bullet",
            "Funnel",
            "Boxplot",
            "Table",
            "Matrix",
        ),
        "B2",
    ),
    "Sankey": "C2",  # B2 is the diagonal of the matrix: a self link, which is refused
}


def _grid(name):
    """The zero-based (row, column) of a cell name like ``C2``."""
    return int(name[1:]) - 1, ord(name[0]) - ord("A")


def test_every_kind_reads_back_what_its_data_sheet_shows(ctx):
    """The guidance must not change the data: a formatted cell range would count as used."""
    for kind, name in KINDS.items():
        doc = new_impress(ctx)
        try:
            dispatch(ctx, doc, f"org.librecharts:Insert{kind}Chart")
            assert datasheets(ctx) == [], "a hidden presentation opens no data sheet by itself"
            dispatch(ctx, doc, EDIT)
            (calc,) = datasheets(ctx)
            _, chart_id = store.find_charts(first_page(doc))[0]
            before = _state(doc, chart_id)
            cell = _cell(calc, name)
            original = cell.getFormula()
            row, column = _grid(name)
            cell.setFormula("123")
            _wait_for(
                lambda d=doc, c=chart_id, r=row, col=column: _state(d, c).cells[r][col] == "123"
            )
            cell.setFormula(original)
            _wait_for(
                lambda d=doc, c=chart_id, r=row, col=column, o=original: (
                    _state(d, c).cells[r][col] == o
                )
            )
            after = _state(doc, chart_id)
            assert after.cells == before.cells, (kind, after.cells, before.cells)
            # A year as a name is text in the sample and a number once it is read back.
            changed = [
                (was, now)
                for cells, old, new in zip(before.cells, before.values, after.values, strict=True)
                for cell, was, now in zip(cells, old, new, strict=True)
                if was != now and not (was is None and cell == f"{now:g}")
            ]
            assert changed == [], kind
        finally:
            close_datasheets(ctx)
            close(ctx, doc)


def test_headings_are_set_off_and_names_get_room(ctx):
    doc, _, chart_id, calc = _chart_with_open_datasheet(ctx)
    try:
        assert _cell(calc, "B1").CharWeight == _cell(calc, "A2").CharWeight == 150
        assert _cell(calc, "B2").CharWeight == 100
        assert _cell(calc, "B1").CellBackColor != -1
        assert _cell(calc, "A2").CellBackColor == -1
        width = calc.getSheets().getByIndex(0).getColumns().getByIndex(0).Width
        assert abs(width - guide(_state(doc, chart_id)).widths[0]) < 50
    finally:
        close_datasheets(ctx)
        close(ctx, doc)


def test_undo_in_a_new_data_sheet_cannot_empty_it(ctx):
    doc, _, _, calc = _chart_with_open_datasheet(ctx)
    try:
        titles = calc.getUndoManager().getAllUndoActionTitles()
        assert titles == (), titles
    finally:
        close_datasheets(ctx)
        close(ctx, doc)


def test_a_table_without_headings_shows_none(ctx):
    doc = new_impress(ctx)
    try:
        dispatch(ctx, doc, "org.librecharts:InsertTableChart")
        dispatch(ctx, doc, EDIT)
        (calc,) = datasheets(ctx)
        assert _cell(calc, "B1").CharWeight == 150
        dispatch(ctx, doc, "org.librecharts:TableOptions?header=false")
        assert _cell(calc, "B1").CharWeight == 100
        assert _cell(calc, "B1").CellBackColor == -1
        assert _cell(calc, "A1").CharWeight == 150  # still in the column of names
    finally:
        close_datasheets(ctx)
        close(ctx, doc)


def test_a_new_chart_opens_its_data_with_a_hint_until_that_is_closed(ctx):
    skip_on_headless_linux("visible documents abort headless LibreOffice on Linux")
    doc = new_impress(ctx, hidden=False)
    try:
        dispatch(ctx, doc, INSERT)
        time.sleep(1)
        assert datasheets(ctx) == [], "switched off in helpers.new_impress"

        dispatch(ctx, doc, "org.librecharts:OpenDataOnInsert?on=true")
        assert settings.read(settings.OPEN_DATA, None, ctx) is True
        dispatch(ctx, doc, INSERT)
        _wait_for(lambda: len(datasheets(ctx)) == 1)
        (calc,) = datasheets(ctx)
        controller = calc.getCurrentController()
        _wait_for(lambda: controller.hasInfobar(GUIDE_BAR), 10)
        assert controller.hasFrozenPanes()

        dispatch(ctx, doc, "org.librecharts:ChangeChart?range=true")  # another hint, not closed
        _wait_for(lambda: controller.hasInfobar(GUIDE_BAR), 10)
        assert settings.read(settings.HIDDEN_GUIDES, (), ctx) == ()

        controller.removeInfobar(GUIDE_BAR)  # what its close button does
        _cell(calc, "B2").setValue(11)
        _wait_for(lambda: settings.read(settings.HIDDEN_GUIDES, (), ctx) == ("column",))
        close_from_menu(ctx, calc)
        _wait_for(lambda: datasheets(ctx) == [])

        dispatch(ctx, doc, "org.librecharts:InsertPieChart")  # closed without an edit after it
        _wait_for(lambda: len(datasheets(ctx)) == 1)
        (calc,) = datasheets(ctx)
        pie = calc.getCurrentController()
        _wait_for(lambda: pie.hasInfobar(GUIDE_BAR), 10)
        pie.removeInfobar(GUIDE_BAR)
        close_from_menu(ctx, calc)
        _wait_for(lambda: datasheets(ctx) == [])
        assert settings.read(settings.HIDDEN_GUIDES, (), ctx) == ("column", "pie")
    finally:
        close_datasheets(ctx)
        close(ctx, doc)


def _window(doc):
    return doc.getCurrentController().getFrame().getContainerWindow()


def test_a_new_data_sheet_goes_below_the_presentation_until_it_is_closed(ctx):
    skip_on_headless_linux("window positions need a visible document")
    doc = new_impress(ctx, hidden=False)
    try:
        _window(doc).setPosSize(0, 0, 1000, 740, 12)  # headless: a 1024x768 screen
        _window(doc).setPosSize(0, 0, 1000, 740, 3)
        time.sleep(0.5)
        before = _window(doc).getPosSize()
        dispatch(ctx, doc, INSERT)
        dispatch(ctx, doc, EDIT)
        calc = datasheets(ctx)[0]
        above, below = _window(doc).getPosSize(), _window(calc).getPosSize()
        assert above.Height < before.Height, (before, above)
        assert above.Y + above.Height - 8 <= below.Y, (above, below)  # no overlap
        assert abs(below.Width - above.Width) < 16, (above, below)
        close_from_menu(ctx, calc)
        _wait_for(lambda: not datasheets(ctx))
        _wait_for(lambda: abs(_window(doc).getPosSize().Height - before.Height) <= 8)
    finally:
        close_datasheets(ctx)
        close(ctx, doc)
