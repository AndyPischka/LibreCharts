"""Colour swatches for the sidebar, as PNG bytes built in memory (M37).

A button can carry a generated image, so the swatches need no image files.
"""

from __future__ import annotations

import struct
import zlib
from functools import cache

SIZE = 16
_BORDER = 0x808080  # visible on light and dark themes
_RING = 2  # width of the frame that marks the current colour
_DARK, _LIGHT = 0x000000, 0xFFFFFF


@cache
def png(rgb: int, current: bool = False, size: int = SIZE) -> bytes:
    """A square of ``rgb`` with a grey border; the ``current`` one has a dark and light frame."""
    rows = bytearray()
    for y in range(size):
        rows.append(0)  # PNG filter: none
        for x in range(size):
            edge = min(x, y, size - 1 - x, size - 1 - y)
            if current and edge < _RING:
                colour = _DARK
            elif current and edge == _RING:
                colour = _LIGHT
            elif edge == 0:
                colour = _BORDER
            else:
                colour = rgb
            rows += colour.to_bytes(3, "big")
    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)  # 8 bit RGB
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", header)
        + _chunk(b"IDAT", zlib.compress(bytes(rows)))
        + _chunk(b"IEND", b"")
    )


def _chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
