# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Linked texts after saving, copying and moving between files (M33, ADR 0044)."""

import uno
from helpers import close, dispatch, first_page, new_impress, save_and_reload, uno_command
from textlink_helpers import change, folder, link, links_of, text_box, workbook

from librecharts.lo import textlinks

UPDATE_ALL = "org.librecharts:UpdateAllLinks"


def _deck(ctx, source):
    """A title (B2), a text box (C2) and a text box in a group (B2), all linked."""
    doc = new_impress(ctx)
    page = first_page(doc)
    page.Layout = 1
    link(ctx, doc, page.getByIndex(0), source)
    link(ctx, doc, text_box(doc, "x", y=9000), source, "C2")
    group = doc.createInstance("com.sun.star.drawing.GroupShape")
    page.add(group)
    inner = doc.createInstance("com.sun.star.drawing.TextShape")
    inner.Size = uno.createUnoStruct("com.sun.star.awt.Size", 4000, 1000)
    group.add(inner)
    inner.setString("x")
    link(ctx, doc, inner, source)
    return doc


def _cells(doc):
    return sorted((text, cell) for _, text, cell in links_of(doc))


LINKED = [("12.3 Mio. EUR", "B2"), ("12.3 Mio. EUR", "B2"), ("Plan reached", "C2")]
UPDATED = [("15.0 Mio. EUR", "B2"), ("15.0 Mio. EUR", "B2"), ("Plan reached", "C2")]


def _round_trip(ctx, fmt):
    source = workbook(ctx, folder() / "kpi.ods")
    doc = _deck(ctx, source)
    try:
        assert _cells(doc) == LINKED
        reloaded = save_and_reload(ctx, doc, fmt)
        try:
            assert _cells(reloaded) == LINKED
            change(ctx, source, "B2", 15)
            dispatch(ctx, reloaded, UPDATE_ALL)
            assert _cells(reloaded) == UPDATED
        finally:
            close(ctx, reloaded)
    finally:
        close(ctx, doc)


def test_links_survive_odp(ctx):
    _round_trip(ctx, "odp")


def test_links_survive_pptx_even_in_a_title(ctx):
    _round_trip(ctx, "pptx")


def test_looking_for_links_changes_nothing(ctx):
    source = workbook(ctx, folder() / "kpi.ods")
    doc = _deck(ctx, source)
    try:
        reloaded = save_and_reload(ctx, doc, "pptx")
        try:
            names = [shape.Name for shape in first_page(reloaded)]
            assert len(links_of(reloaded)) == 3
            assert [shape.Name for shape in first_page(reloaded)] == names
        finally:
            close(ctx, reloaded)
    finally:
        close(ctx, doc)


def test_texts_on_a_duplicated_slide_have_links_of_their_own(ctx):
    source = workbook(ctx, folder() / "kpi.ods")
    doc = _deck(ctx, source)
    try:
        doc.duplicate(first_page(doc))
        assert [slide for slide, _, _ in links_of(doc)] == [1, 1, 1, 2, 2, 2]
        dispatch(ctx, doc, UPDATE_ALL)
        ids = [target.link_id for target in textlinks.find(doc, claim=False)]
        assert len(set(ids)) == 6

        copy = next(t.shape for t in textlinks.find(doc) if t.slide == 2 and t.link.range == "C2")
        doc.getCurrentController().setCurrentPage(doc.getDrawPages().getByIndex(1))
        doc.getCurrentController().select(copy)
        dispatch(ctx, doc, "org.librecharts:RemoveLink")
        assert [slide for slide, _, _ in links_of(doc)] == [1, 1, 1, 2, 2]
        uno_command(ctx, doc, ".uno:Undo")
        assert len(links_of(doc)) == 6
    finally:
        close(ctx, doc)
