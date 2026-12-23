# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Polygons in a real LibreOffice: fill transparency on draw and redraw (ADR 0052, Sankey)."""

from helpers import close, first_page, new_impress

from librecharts.core.primitives import Polygon, Rect
from librecharts.lo import render

POINTS = ((0, 0), (2000, 0), (2000, 1000), (0, 1000))


def _transparencies(group):
    """FillTransparence of every child but the frame, read in one pass (proxies do not survive)."""
    found = []
    for i in range(1, group.getCount()):
        child = group.getByIndex(i)
        found.append(child.FillTransparence)
    return found


def test_a_translucent_polygon_is_drawn_translucent(ctx):
    doc = new_impress(ctx)
    try:
        group = render.render_group(
            doc,
            first_page(doc),
            (
                Rect(0, 0, 1000, 1000, 0),
                Polygon(POINTS, 1, transparency=45),
                Polygon(POINTS, 2),
            ),
            0,
            0,
            4000,
            4000,
        )

        assert _transparencies(group) == [0, 45, 0]
    finally:
        close(ctx, doc)


def test_a_redraw_updates_the_transparency_in_place(ctx):
    doc = new_impress(ctx)
    try:
        group = render.render_group(
            doc, first_page(doc), (Polygon(POINTS, 0, transparency=45),), 0, 0, 4000, 4000
        )
        count = group.getCount()

        render.rerender(doc, group, (Polygon(POINTS, 0, transparency=20),))

        assert _transparencies(group) == [20]
        assert group.getCount() == count  # same structure: updated, not replaced
    finally:
        close(ctx, doc)
