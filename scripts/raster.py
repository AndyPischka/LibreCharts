"""A small anti-aliased rasteriser for icons and previews: shapes in, PNG bytes out.

Shared by ``make_icons.py`` and ``make_previews.py``; pure Python, no dependencies. Shapes are drawn
row by row into a supersampled buffer, which is then averaged down. Later shapes are on top.
"""

from __future__ import annotations

import math
import struct
import zlib

Color = tuple[int, int, int]
Shape = tuple[str, tuple[float, ...], Color]
SS = 4  # samples per pixel and direction


def rect(x: float, y: float, w: float, h: float, c: Color) -> Shape:
    return ("rect", (x, y, x + w, y + h), c)


def dot(x: float, y: float, r: float, c: Color) -> Shape:
    return ("dot", (x, y, r), c)


def poly(points: list[tuple[float, float]], c: Color) -> Shape:
    return ("poly", tuple(v for p in points for v in p), c)


def line(x1: float, y1: float, x2: float, y2: float, width: float, c: Color) -> Shape:
    """A straight line of ``width`` as a thin polygon."""
    length = math.hypot(x2 - x1, y2 - y1) or 1.0
    dx, dy = (x2 - x1) / length * width / 2, (y2 - y1) / length * width / 2
    return poly([(x1 - dy, y1 + dx), (x2 - dy, y2 + dx), (x2 + dy, y2 - dx), (x1 + dy, y1 - dx)], c)


def _spans(shape: Shape, y: float) -> list[tuple[float, float]]:
    """The horizontal pieces of ``shape`` at height ``y``."""
    kind, v, _ = shape
    if kind == "rect":
        return [(v[0], v[2])] if v[1] <= y < v[3] else []
    if kind == "dot":
        rest = v[2] ** 2 - (y - v[1]) ** 2
        return [(v[0] - math.sqrt(rest), v[0] + math.sqrt(rest))] if rest > 0 else []
    points = list(zip(v[0::2], v[1::2], strict=True))
    crossings = sorted(
        (x2 - x1) * (y - y1) / (y2 - y1) + x1
        for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1], strict=True)
        if (y1 > y) != (y2 > y)
    )
    return list(zip(crossings[0::2], crossings[1::2], strict=True))


def render(
    shapes: list[Shape], width: int, height: int, scale: float, background: Color | None = None
) -> bytes:
    """A PNG of ``width`` x ``height`` pixels; ``scale`` is pixels per unit of the shapes.

    Without a ``background`` the picture is transparent where nothing is drawn.
    """
    columns = width * SS
    blank = bytes((*background, 1)) if background else bytes(4)
    rows = bytearray()
    for py in range(height):
        samples = [bytearray(blank * columns) for _ in range(SS)]
        for sy, row in enumerate(samples):
            y = (py + (sy + 0.5) / SS) / scale
            for shape in shapes:
                for left, right in _spans(shape, y):
                    start = min(max(math.ceil(left * scale * SS - 0.5), 0), columns)
                    end = min(max(math.ceil(right * scale * SS - 0.5), 0), columns)
                    if end > start:
                        row[4 * start : 4 * end] = bytes((*shape[2], 1)) * (end - start)
        rows.append(0)  # PNG filter: none
        for px in range(width):
            pixel = [0, 0, 0, 0]
            for row in samples:
                part = row[4 * SS * px : 4 * SS * (px + 1)]
                for channel in range(4):
                    pixel[channel] += sum(part[channel::4])
            covered = pixel[3]
            if covered:
                rows += bytes(value // covered for value in pixel[:3])
                rows.append(255 * covered // (SS * SS))
            else:
                rows += bytes(4)
    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", header)
        + _chunk(b"IDAT", zlib.compress(bytes(rows), 9))
        + _chunk(b"IEND", b"")
    )


def _chunk(tag: bytes, data: bytes) -> bytes:
    body = tag + data
    return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))
