"""How a presentation window and the window of a data sheet share the room: the presentation
above, the data sheet below it, so the chart stays in sight while its numbers are edited.

Lengths are pixels of the desktop.
"""

from __future__ import annotations

Rectangle = tuple[int, int, int, int]  # x, y, width, height

SHARE = 0.42  # of the height, for the data sheet
MIN_SHEET = 340  # menu, toolbars, formula bar and a few rows
MIN_PRESENTATION = 360  # menu, toolbars and a slide that can still be read


def tile(area: Rectangle, title_bar: int = 0) -> tuple[Rectangle, Rectangle] | None:
    """The presentation's and the data sheet's part of ``area``, the room the presentation window
    takes now; ``None`` if there is not enough of it for both.

    Window positions are those of the content, so the data sheet leaves ``title_bar`` above it
    for its own."""
    x, y, width, height = area
    sheet = max(MIN_SHEET, round(height * SHARE))
    rest = height - sheet
    if rest < MIN_PRESENTATION:
        return None
    return (x, y, width, rest), (x, y + rest + title_bar, width, sheet - title_bar)
