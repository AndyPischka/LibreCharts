"""The drawing primitives: defaults, tagging and equality.

ADR 0052 adds ``transparency`` and ``part`` to Polygon for the Sankey ribbons.
"""

from __future__ import annotations

from librecharts.core.primitives import Bubble, Marker, Part, Polygon, tagged

POINTS = ((0.0, 0.0), (100.0, 0.0), (100.0, 100.0))


def test_a_polygon_is_opaque_and_untagged_by_default() -> None:
    polygon = Polygon(POINTS, 0)

    assert polygon.transparency == 0
    assert polygon.part is None


def test_tagged_marks_a_polygon_and_leaves_marks_alone() -> None:
    part = Part("note", 2)
    polygon, marker, bubble = Polygon(POINTS, 0), Marker(0, 0, 0), Bubble(0, 0, 100, 0)

    marked = tagged((polygon,), part)
    untouched = tagged((marker, bubble), part)

    assert isinstance(marked[0], Polygon)
    assert marked[0].part == part
    assert untouched == [marker, bubble]


def test_the_part_does_not_make_polygons_unequal_but_transparency_does() -> None:
    plain = Polygon(POINTS, 0)

    assert plain == Polygon(POINTS, 0, part=Part("note", 1))
    assert plain != Polygon(POINTS, 0, transparency=45)
