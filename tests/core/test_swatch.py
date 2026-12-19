import struct
import zlib

from librecharts.core import swatch


def _pixels(png: bytes) -> list[list[bytes]]:
    width, height = struct.unpack(">II", png[16:24])
    length = struct.unpack(">I", png[33:37])[0]
    raw = zlib.decompress(png[41 : 41 + length])
    stride = 1 + 3 * width
    return [
        [raw[y * stride + 1 + 3 * x : y * stride + 4 + 3 * x] for x in range(width)]
        for y in range(height)
    ]


def test_a_swatch_is_a_bordered_square_of_the_colour() -> None:
    png = swatch.png(0x336699)
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    pixels = _pixels(png)
    assert (len(pixels), len(pixels[0])) == (swatch.SIZE, swatch.SIZE)
    assert pixels[8][8] == bytes.fromhex("336699")
    assert pixels[0][0] == bytes.fromhex("808080")


def test_the_current_colour_has_a_dark_and_light_frame() -> None:
    pixels = _pixels(swatch.png(0x336699, True))
    assert pixels[0][0] == bytes(3)
    assert pixels[2][2] == b"\xff\xff\xff"
    assert pixels[8][8] == bytes.fromhex("336699")
