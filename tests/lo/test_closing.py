# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Closing a presentation while our undo actions or a session still know its shapes (ADR 0050).

Letting go of a shape in the middle of closing its document crashes LibreOffice. That fails the
next call of the test, or the runner's check after the last one. It is a race, hence the
repetitions.
"""

from helpers import close, dispatch, first_page, new_impress, uno_command

from librecharts import api
from librecharts.lo import commands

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
