"""SVG rendering of the spike primitives, only for the visual gate of the plan.

Not part of the extension: the real renderer lives in ``librecharts.lo.render``. This one maps
the ``series`` tag of a primitive to a fixed palette so a layout can be eyeballed as a PNG
(LibreOffice converts the SVG headless).
"""

from __future__ import annotations

from librecharts.core.primitives import BACKGROUND, Polygon, Primitive, Rect, Text

PALETTE = [
    "#4472C4",
    "#ED7D31",
    "#A5A5A5",
    "#FFC000",
    "#5B9BD5",
    "#70AD47",
    "#264478",
    "#9E480E",
    "#636363",
    "#997300",
]
PX_PER_UNIT = 0.06  # 1/100 mm to px for the SVG width/height attributes


def _colour(series: int) -> str:
    if series == BACKGROUND:
        return "#FFFFFF"
    return PALETTE[series % len(PALETTE)]


def to_svg(primitives: list[Primitive], width: float, height: float) -> str:
    """Render the primitives into an SVG document of ``width`` x ``height`` (1/100 mm)."""
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width * PX_PER_UNIT:.0f}" height="{height * PX_PER_UNIT:.0f}">',
        f'<rect x="0" y="0" width="{width}" height="{height}" fill="white"/>',
    ]
    for primitive in primitives:
        if isinstance(primitive, Polygon):
            points = " ".join(f"{x:.1f},{y:.1f}" for x, y in primitive.points)
            parts.append(
                f'<polygon points="{points}" fill="{_colour(primitive.series)}" '
                f'fill-opacity="0.45" stroke="{_colour(primitive.series)}" stroke-width="15"/>'
            )
        elif isinstance(primitive, Rect):
            parts.append(
                f'<rect x="{primitive.x:.1f}" y="{primitive.y:.1f}" '
                f'width="{primitive.width:.1f}" height="{primitive.height:.1f}" '
                f'fill="{_colour(primitive.series)}"/>'
            )
        elif isinstance(primitive, Text):
            anchor = {"left": "start", "center": "middle", "right": "end"}[primitive.align]
            x = {
                "left": primitive.x,
                "center": primitive.x + primitive.width / 2,
                "right": primitive.x + primitive.width,
            }[primitive.align]
            parts.append(
                f'<text x="{x:.1f}" y="{primitive.y + primitive.height * 0.8:.1f}" '
                f'font-family="sans-serif" font-size="{primitive.height * 0.75:.0f}" '
                f'text-anchor="{anchor}" fill="#222222">{primitive.text}</text>'
            )
        else:
            raise TypeError(f"the spike renderer does not draw {type(primitive).__name__}")
    parts.append("</svg>")
    return "\n".join(parts)
