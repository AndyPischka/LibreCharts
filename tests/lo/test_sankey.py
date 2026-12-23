# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Sankey charts (ADR 0052): insert, the matrix data sheet, validation info bars, arrows, export.

The matrix cells are addressed like the user sees them: row 1 and column A are the headers, B2 is
the diagonal (a self link, refused), C2 the flow from the row node of row 2 to the column node of
column C.
"""

import csv
import tempfile
import time
from pathlib import Path
from urllib.parse import quote

import uno
from helpers import (
    close,
    close_datasheets,
    datasheets,
    deck_spec,
    deck_template,
    desktop,
    dispatch,
    first_page,
    new_impress,
    point_decimals,
    prop,
    save_and_reload,
    skip_on_headless_linux,
    uno_command,
    url_of,
    without_format,
)

from librecharts.core import alttext, csvexport
from librecharts.core import deck as core_deck
from librecharts.core.datasheet import sample_sankey_state, state_from_table
from librecharts.core.layout.chart import layout_chart
from librecharts.core.model import Annotation
from librecharts.core.sankey import parse as parse_sankey
from librecharts.lo import deck, render, store, ui

INSERT = "org.librecharts:InsertSankeyChart"
EDIT = "org.librecharts:EditData"
ARROW = "org.librecharts:AddAnnotation?kind=difference&start=0&end=2"
ARROW_SHAPES = 4  # three lines and a label
WIDTH, HEIGHT = 24000, 12000  # 1/100 mm, a wide slide chart
RIBBON_TRANSPARENCY = 45  # percent, ADR 0052

SKIPS = [
    ["Source \\ Target", "A", "B", "C"],
    ["A", None, 10, 5],  # A -> C skips layer 1: it runs through an invisible lane node
    ["B", None, None, 10],
    ["C", None, None, None],
]


def _wait_for(condition, timeout_s=5.0):
    deadline = time.monotonic() + timeout_s
    while not condition():
        assert time.monotonic() < deadline, "condition not met in time"
        time.sleep(0.05)


def _texts(group):
    """The text of every child, read in one pass (proxies do not survive, see AGENTS.md)."""
    return [group.getByIndex(i).String for i in range(group.getCount())]


def _arrowheads(group):
    count = 0
    for i in range(group.getCount()):
        child = group.getByIndex(i)
        if child.ShapeType != "com.sun.star.drawing.LineShape":
            continue
        if child.LineEndName:
            assert len(child.LineEnd.Coordinates) > 0, "arrowhead has no shape"
            count += 1
        elif child.LineStartName:
            assert len(child.LineStart.Coordinates) > 0, "arrowhead has no shape"
            count += 1
    return count


def _chart(ctx, hidden=True):
    doc = new_impress(ctx, hidden=hidden)
    dispatch(ctx, doc, INSERT)  # inserting selects the new chart
    group, chart_id = store.find_charts(first_page(doc))[0]
    return doc, group, chart_id


def _visible_impress(ctx):
    """A visible presentation whose view can show info bars (it cannot for about a second)."""
    doc = new_impress(ctx, hidden=False)
    controller = doc.getCurrentController()

    def ready():
        try:
            controller.appendInfobar("test.ready", "", "", 0, (), True)
        except Exception:  # "Could not create Infobar"
            return False
        controller.removeInfobar("test.ready")
        return True

    _wait_for(ready, 10)
    return doc


def test_sankey_is_inserted_and_survives_odp_and_pptx(ctx):
    doc, group, chart_id = _chart(ctx)
    try:
        assert group.getCount() > 10
        assert without_format(store.read_state(doc, chart_id)) == sample_sankey_state()
        for fmt in ("odp", "pptx"):
            reloaded = save_and_reload(ctx, doc, fmt)
            try:
                ((_, reloaded_id),) = store.find_charts(first_page(reloaded))
                assert (
                    without_format(store.read_state(reloaded, reloaded_id)) == sample_sankey_state()
                ), fmt
            finally:
                close(ctx, reloaded)
    finally:
        close(ctx, doc)


def test_sample_labels_show_the_nodes_with_their_totals(ctx):
    doc, group, _ = _chart(ctx)
    try:
        texts = _texts(group)
        for expected in ("Coal 30", "Electricity 30", "Industry 20", "Households 10", "Losses 30"):
            assert expected in texts, (expected, texts)
    finally:
        close(ctx, doc)


def test_editing_a_flow_cell_redraws_the_chart(ctx):
    doc, group, chart_id = _chart(ctx)
    try:
        dispatch(ctx, doc, EDIT)
        (calc,) = datasheets(ctx)
        sheet = calc.getSheets().getByIndex(0)

        sheet.getCellRangeByName("C2").setValue(45)  # Coal -> Electricity: 30 -> 45
        _wait_for(lambda: "Coal 45" in _texts(group))
        state = store.read_state(doc, chart_id)
        assert state is not None
        assert state.cells[1][2] == "45"
        assert not calc.isModified()
    finally:
        close_datasheets(ctx)
        close(ctx, doc)


def test_an_invalid_edit_shows_an_info_bar_and_keeps_the_raw_edit(ctx):
    skip_on_headless_linux("visible documents abort headless LibreOffice on Linux")
    doc = _visible_impress(ctx)
    try:
        dispatch(ctx, doc, INSERT)
        group, chart_id = store.find_charts(first_page(doc))[0]
        dispatch(ctx, doc, EDIT)
        (calc,) = datasheets(ctx)
        sheet = calc.getSheets().getByIndex(0)

        sheet.getCellRangeByName("C2").setValue(-5)  # a negative flow is refused
        controller = doc.getCurrentController()
        _wait_for(lambda: controller.hasInfobar(ui.MESSAGE_BAR), 10)
        state = store.read_state(doc, chart_id)
        assert state is not None
        assert state.cells[1][2] == "-5"  # the raw edit stays stored for correction
        assert "Coal 30" in _texts(group)  # the chart keeps its last valid drawing

        sheet.getCellRangeByName("C2").setValue(45)  # corrected: the chart redraws again
        _wait_for(lambda: "Coal 45" in _texts(group), 10)
    finally:
        close_datasheets(ctx)
        close(ctx, doc)


def test_a_difference_arrow_between_two_nodes_is_stored_drawn_and_undoable(ctx):
    doc, group, chart_id = _chart(ctx)
    try:
        children = group.getCount()
        dispatch(ctx, doc, ARROW)
        state = store.read_state(doc, chart_id)
        assert state is not None
        assert state.annotations == (Annotation("difference", 0, 2),)
        assert group.getCount() == children + ARROW_SHAPES
        assert "-33.3%" in [point_decimals(t) for t in _texts(group)]  # Coal 30 to Industry 20
        assert _arrowheads(group) == 1

        uno_command(ctx, doc, ".uno:Undo")
        _wait_for(lambda: group.getCount() == children)
        uno_command(ctx, doc, ".uno:Redo")
        _wait_for(lambda: group.getCount() == children + ARROW_SHAPES)

        reloaded = save_and_reload(ctx, doc, "odp")
        try:
            (group, reloaded_id) = store.find_charts(first_page(reloaded))[0]
            state = store.read_state(reloaded, reloaded_id)
            assert state is not None
            assert state.annotations == (Annotation("difference", 0, 2),)
            assert "-33.3%" in [point_decimals(t) for t in _texts(group)]
        finally:
            close(ctx, reloaded)
    finally:
        close(ctx, doc)


def test_the_matrix_exports_as_csv(ctx):
    doc, _, chart_id = _chart(ctx)
    try:
        path = Path(tempfile.mkdtemp(prefix="librecharts_")) / "data.csv"
        url = uno.systemPathToFileUrl(str(path))
        dispatch(ctx, doc, f"org.librecharts:ExportCsv?url={url}")

        state = store.read_state(doc, chart_id)
        assert state is not None
        delimiter = csvexport.delimiter(state)
        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.reader(stream, delimiter=delimiter))
        assert rows[0] == [
            "Source \\ Target",
            "Coal",
            "Electricity",
            "Industry",
            "Households",
            "Losses",
        ]
        assert rows[1] == ["Coal", "", "30", "", "", ""]
        assert rows[5] == ["Losses", "", "", "", "", ""]
    finally:
        close(ctx, doc)


def test_a_sankey_chart_carries_alternative_text(ctx):
    doc, group, chart_id = _chart(ctx)
    try:
        state = store.read_state(doc, chart_id)
        assert state is not None
        assert group.Title == alttext.title(state)
        assert group.Description == alttext.description(state)
        assert "Coal → Electricity = 30" in group.Description

        reloaded = save_and_reload(ctx, doc, "odp")
        try:
            group, _ = store.find_charts(first_page(reloaded))[0]
            assert "Coal → Electricity = 30" in group.Description
        finally:
            close(ctx, reloaded)
    finally:
        close(ctx, doc)


def test_a_deck_build_places_a_sankey_chart(ctx):
    template = deck_template(ctx, ["flows"])
    spec = deck_spec([{"placeholder": "flows", "kind": "sankey", "data": SKIPS}])
    out = Path(tempfile.mkdtemp(prefix="librecharts_deck_")) / "deck.odp"
    parsed = core_deck.parse(spec.read_text("utf-8"), "en")
    report = deck.build(ctx, str(template), parsed, str(out))
    assert "1 chart written to deck.odp" in report, report

    doc = desktop(ctx).loadComponentFromURL(url_of(out), "_blank", 0, (prop("Hidden", True),))
    try:
        ((group, chart_id),) = store.find_charts(first_page(doc))
        state = store.read_state(doc, chart_id)
        assert state is not None
        assert state.kind == "sankey"
        assert "A 15" in _texts(group)  # the node total: 10 to B plus 5 to C
        assert deck.placeholders(doc) == {}
    finally:
        close(ctx, doc)


def test_the_gate_through_the_real_renderer(ctx):
    """The production layout draws through the real renderer at the default 10 pt (ADR 0052)."""
    doc = new_impress(ctx)
    try:
        page = first_page(doc)
        for state in (sample_sankey_state(), state_from_table("sankey", "stacked", SKIPS)):
            primitives = layout_chart(state, WIDTH, HEIGHT)
            group = render.render_group(doc, page, primitives, 0, 0, WIDTH, HEIGHT)
            assert group.getCount() == len(primitives) + 1  # the frame comes first
            transparencies = {
                child.FillTransparence
                for i in range(1, group.getCount())
                if (child := group.getByIndex(i)).ShapeType.endswith("PolyPolygonShape")
            }
            assert transparencies == {RIBBON_TRANSPARENCY}
            page.remove(group)
    finally:
        close(ctx, doc)


MATRIX = (
    ("Source \\ Target", "Coal", "Electricity", "Industry", "Households", "Losses"),
    ("Coal", "", 30.0, "", "", ""),
    ("Electricity", "", "", 20.0, 10.0, ""),
    ("Industry", "", "", "", "", 20.0),
    ("Households", "", "", "", "", 10.0),
    ("Losses", "", "", "", "", ""),
)
CALC_FILTERS = {"ods": "calc8"}


def _workbook(ctx, path):
    """Write the sample matrix to the sheet "Data" of a new workbook at ``path``."""
    calc = desktop(ctx).loadComponentFromURL(
        "private:factory/scalc", "_blank", 0, (prop("Hidden", True),)
    )
    try:
        sheet = calc.getSheets().getByIndex(0)
        sheet.setName("Data")
        sheet.getCellRangeByPosition(0, 0, 5, 5).setDataArray(MATRIX)
        calc.storeToURL(url_of(path), (prop("FilterName", CALC_FILTERS["ods"]),))
    finally:
        close(ctx, calc)
    return path


def _change(ctx, path, cell, value):
    """Open the workbook at ``path``, set ``cell`` to ``value``, save and close it."""
    time.sleep(1.1)  # a new modification time even on file systems that keep whole seconds
    calc = desktop(ctx).loadComponentFromURL(url_of(path), "_blank", 0, (prop("Hidden", True),))
    try:
        calc.getSheets().getByIndex(0).getCellRangeByName(cell).setValue(value)
        calc.store()
    finally:
        close(ctx, calc)


def test_a_linked_matrix_stays_read_only_and_updates(ctx):
    """Data links work kind-agnostically through the cached grids (milestone plan)."""
    source = _workbook(ctx, Path(tempfile.mkdtemp(prefix="librecharts_links_")) / "flows.ods")
    doc, group, chart_id = _chart(ctx)
    try:
        command = f"org.librecharts:LinkData?url={quote(str(source), safe='')}"
        dispatch(ctx, doc, command + f"&sheet=Data&range={quote('A1:F6', safe='')}")
        state = store.read_state(doc, chart_id)
        assert state is not None
        assert state.link is not None, "linking failed"
        assert parse_sankey(state) == parse_sankey(sample_sankey_state())

        dispatch(ctx, doc, EDIT)
        (calc,) = datasheets(ctx)
        assert calc.getSheets().getByIndex(0).isProtected()  # the source owns the data
        close_datasheets(ctx)

        _change(ctx, source, "C2", 45)  # Coal -> Electricity: 30 -> 45
        dispatch(ctx, doc, "org.librecharts:UpdateLink")
        _wait_for(lambda: "Coal 45" in _texts(group))
    finally:
        close_datasheets(ctx)
        close(ctx, doc)
