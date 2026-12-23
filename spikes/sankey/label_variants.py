"""Label variants for the Sankey spike (finding, condition 2).

The renderer gate showed two label problems the SVG check hid: at the real 10 pt the estimated
boxes are too narrow (names wrap onto two lines), and the background boxes of middle-layer labels
cut into ribbons. This module re-emits the labels of a placed Sankey in three variants, all with
the calibrated text metrics of core/hit.py, for rendering through lo/render.py:

- ``boxed``: middle labels above the node on a background box (the current spike behaviour,
  but with calibrated widths),
- ``plain``: middle labels above the node directly on the translucent ribbons, no box,
- ``rotated``: middle labels rotated 90 degrees inside the node bar where the text fits,
  above the node without a box where it does not.

Side labels (first and last layer) are the same in every variant: beside the node, vertically
centred, in the bands the layout reserved for the calibrated width.
"""

from __future__ import annotations

from librecharts.core.layout.common import format_value
from librecharts.core.primitives import BACKGROUND, Polygon, Primitive, Rect, Text
from spikes.sankey.sankey import LABEL_GAP, NODE_WIDTH, Placed

PT = 35.28  # 1/100 mm per point (core/hit.py)
CHAR_FACTOR = 0.6  # average character width per point of font size (core/hit.py)
LINE_FACTOR = 1.25  # line height per point of font size (core/hit.py)
FONT_SIZE = 10.0  # the default scheme (core/style.py)
RIBBON_TRANSPARENCY = 45  # percent, ADR 0052
MODES = ("boxed", "plain", "rotated")


def calibrated_char_width(font_size: float = FONT_SIZE) -> float:
    """The estimated character width at ``font_size`` points, as core/hit.py estimates it."""
    return CHAR_FACTOR * font_size * PT


def primitives_for(placed: Placed, mode: str, font_size: float = FONT_SIZE) -> list[Primitive]:
    """Ribbons, node bars and the labels of ``mode`` for a placed Sankey."""
    if mode not in MODES:
        raise ValueError(f"unknown label mode: {mode}")
    char = calibrated_char_width(font_size)
    line = LINE_FACTOR * font_size * PT
    index = {node.name: node.index for node in placed.nodes}
    primitives: list[Primitive] = [
        Polygon(points, series=index[placed.links[i].source], transparency=RIBBON_TRANSPARENCY)
        for i, points, _ in placed.ribbons
    ]
    primitives += [
        Rect(node.x, node.y, NODE_WIDTH, node.height, series=node.index) for node in placed.nodes
    ]
    last_layer = max(node.layer for node in placed.nodes)
    for node in placed.nodes:
        text = f"{node.name} {format_value(node.value)}"
        box_width = len(text) * char
        if node.layer == 0:  # beside the first layer, right-aligned, vertically centred
            primitives.append(
                Text(
                    node.x - LABEL_GAP - box_width,
                    node.y + node.height / 2 - line / 2,
                    box_width,
                    line,
                    text,
                    "right",
                    "category",
                )
            )
        elif node.layer == last_layer:  # beside the last layer, left-aligned
            primitives.append(
                Text(
                    node.x + NODE_WIDTH + LABEL_GAP,
                    node.y + node.height / 2 - line / 2,
                    box_width,
                    line,
                    text,
                    "left",
                    "category",
                )
            )
        elif mode == "rotated" and box_width <= node.height - 100:
            # inside the bar, reading along it; ``fill`` picks a contrasting text colour
            primitives.append(
                Text(
                    node.x,
                    node.y,
                    NODE_WIDTH,
                    node.height,
                    text,
                    "center",
                    "category",
                    fill=node.index,
                    rotation=90,
                )
            )
        else:  # above a middle-layer node
            label_y = node.y - LABEL_GAP - line
            if mode == "boxed":
                primitives.append(
                    Rect(node.x - 60, label_y - 20, box_width + 120, line + 40, BACKGROUND)
                )
            primitives.append(Text(node.x, label_y, box_width, line, text, "left", "category"))
    return primitives
