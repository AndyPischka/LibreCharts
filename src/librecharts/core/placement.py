"""Where a new chart goes on a slide (M38, ADR 0045).

An empty content placeholder is the room the layout set aside for a chart, so a new chart takes its
box. Without one it goes to the middle of the slide, next to a chart that is already there. Looking
for free space between arbitrary shapes is out of scope: the result would be hard to predict.

All lengths are in 1/100 mm.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

SHARE = 0.6  # without a placeholder a chart covers this share of the slide's width and height
MIN_WIDTH, MIN_HEIGHT = 4000, 3000  # some layouts cannot draw in a smaller placeholder
STEP = 500  # how far a chart moves right and down from one that is already there
TRIES = 8
_NEAR = 200  # charts this close count as being in the same position


@dataclass(frozen=True, slots=True)
class Box:
    x: int
    y: int
    width: int
    height: int


@dataclass(frozen=True, slots=True)
class Slot:
    """An empty content placeholder; ``index`` is its position on the slide."""

    index: int
    box: Box
    selected: bool = False


@dataclass(frozen=True, slots=True)
class Place:
    """The box of a new chart and the ``index`` of the placeholder it replaces, if any."""

    box: Box
    placeholder: int | None = None


def place(width: int, height: int, slots: Sequence[Slot], charts: Sequence[Box]) -> Place:
    """Where a new chart goes on a slide of ``width`` x ``height`` with these empty placeholders
    and ``charts``: the selected placeholder, else the largest, else the middle of the slide."""
    usable = [s for s in slots if s.box.width >= MIN_WIDTH and s.box.height >= MIN_HEIGHT]
    if usable:
        best = min(
            usable,
            key=lambda s: (not s.selected, -s.box.width * s.box.height, s.box.y, s.box.x),
        )
        return Place(best.box, best.index)
    return Place(_beside(centred(width, height), width, height, charts))


def centred(width: int, height: int) -> Box:
    """The middle of a slide, where a chart goes if nothing else is asked for."""
    chart_width, chart_height = round(width * SHARE), round(height * SHARE)
    return Box((width - chart_width) // 2, (height - chart_height) // 2, chart_width, chart_height)


def _beside(box: Box, width: int, height: int, charts: Sequence[Box]) -> Box:
    """``box`` moved right and down until no chart sits there, never out of the slide."""
    for _ in range(TRIES):
        if not any(abs(c.x - box.x) <= _NEAR and abs(c.y - box.y) <= _NEAR for c in charts):
            break
        box = Box(
            min(box.x + STEP, width - box.width),
            min(box.y + STEP, height - box.height),
            box.width,
            box.height,
        )
    return box
