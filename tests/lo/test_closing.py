# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Closing documents without crashing LibreOffice (ADR 0050, ADR 0051).

Letting go of a shape in the middle of closing its document crashes LibreOffice. That fails the
next call of the test, or the runner's check after the last one. It is a race, hence the
repetitions. So does closing a document with a frame off LibreOffice's main thread, on Windows now
and then: documents that only our code works on are loaded without one (``closing.load``).
"""

import tempfile
from pathlib import Path

from helpers import (
    close,
    deck_spec,
    deck_template,
    desktop,
    dispatch,
    first_page,
    new_impress,
    uno_command,
    url_of,
)
from test_automation import _build_command, _chart
from test_links import _workbook

from librecharts import api
from librecharts.lo import closing, commands, dataimport

REPETITIONS = 6
SPEC = '{"kind": "pie", "data": [[null, "2024", "2025"], ["North", 1, 2], ["South", 3, 4]]}'
SESSIONS = ("PickAnnotation?kind=difference", "MoveLabels", "SetLabelText")  # one per module


def test_after_inserting(ctx):
    for _ in range(REPETITIONS):
        doc = new_impress(ctx)
        dispatch(ctx, doc, "org.librecharts:InsertColumnChart")
        dispatch(ctx, doc, "org.librecharts:InsertGraphic?kind=pyramid")
        assert first_page(doc).getCount() == 2
        close(ctx, doc)


def test_after_undoing_an_insert(ctx):
    """The shapes are on no slide any more: only the undo action keeps them."""
    for _ in range(REPETITIONS):
        doc = new_impress(ctx)
        dispatch(ctx, doc, "org.librecharts:InsertColumnChart")
        uno_command(ctx, doc, ".uno:Undo")
        assert first_page(doc).getCount() == 0
        close(ctx, doc)


def test_with_undo_actions_of_another_process(ctx):
    """The test process is the other one, like the command line: what it lets go of while the
    document closes reaches LibreOffice too late."""
    for _ in range(REPETITIONS):
        doc = new_impress(ctx)
        api.insert_chart(ctx, doc, 0, SPEC)
        assert first_page(doc).getCount() == 1
        close(ctx, doc)


def test_during_a_session(ctx):
    """The user is asked to click something in the chart and closes the presentation instead.

    Harmless as long as Impress does not tell the session, which then simply keeps its chart.
    """
    for command in SESSIONS:
        doc = new_impress(ctx)
        dispatch(ctx, doc, "org.librecharts:InsertColumnChart")
        doc.getCurrentController().select(first_page(doc).getByIndex(0))
        dispatch(ctx, doc, f"org.librecharts:{command}")
        selected = commands.selected_chart(doc.getCurrentController())
        assert selected is None, f"{command} should have entered the chart"
        close(ctx, doc)


def test_a_document_for_our_code_only_has_no_frame(ctx):
    frames = desktop(ctx).getFrames().getCount()
    doc = closing.load(ctx, url_of(deck_template(ctx, ["revenue"])))
    try:
        assert doc.getCurrentController() is None
        assert desktop(ctx).getFrames().getCount() == frames
        assert doc.getDrawPages().getCount() == 1
    finally:
        close(ctx, doc)


def test_a_spreadsheet_file_is_read(ctx):
    """Data import loads the file with ``closing.load``, ODS and XLSX alike."""
    folder = Path(tempfile.mkdtemp(prefix="librecharts_"))
    for name in ("table.ods", "table.xlsx"):
        path = _workbook(ctx, folder / name, (("", "2024"), ("North", 1.0)))
        assert dataimport.read_file(ctx, url_of(path)) == [["", "2024"], ["North", "1"]]


def test_building_decks_from_another_process(ctx):
    """A script dispatches the build command over a bridge, so it runs on a bridge thread. Closing
    a template with a frame there crashed LibreOffice on Windows about once in 50 builds."""
    template = deck_template(ctx, ["revenue"])
    spec = deck_spec([_chart("revenue")])
    folder = Path(tempfile.mkdtemp(prefix="librecharts_deck_"))
    doc = new_impress(ctx)
    try:
        for index in range(REPETITIONS):
            out = folder / f"deck{index}.odp"
            dispatch(ctx, doc, _build_command(template, spec, out))
            assert out.exists()
    finally:
        close(ctx, doc)
