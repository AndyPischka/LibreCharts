# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""The Sankey gate through the real renderer (ADR 0052, finding condition 1).

Spike tooling on branch `spike/sankey`, not a permanent test: it lays the gate example out with
`spikes/sankey/sankey.py`, draws it with `lo/render.py` at the default 10 pt with the ribbons at
45 % transparency, exports PNGs for the visual check and writes the drawing times to a file
(prints inside LibreOffice show nowhere on Windows). Run: python scripts/test_lo.py test_sankey_gate
"""

import sys
import time
from dataclasses import replace
from pathlib import Path

import uno

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the repository root, for spikes

from helpers import close, first_page, new_impress, prop

from librecharts.core.primitives import Polygon
from librecharts.lo import render
from spikes.sankey.sankey import example_links, example_links_with_skips, layout

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "spikes" / "sankey" / "out"
RIBBON_TRANSPARENCY = 45  # percent, ADR 0052
WIDTH, HEIGHT = 24000, 12000  # 1/100 mm, a wide slide chart


def _export_png(ctx, shape, path):
    exporter = ctx.ServiceManager.createInstanceWithContext(
        "com.sun.star.drawing.GraphicExportFilter", ctx
    )
    exporter.setSourceDocument(shape)
    filter_data = uno.Any(
        "[]com.sun.star.beans.PropertyValue",
        (prop("PixelWidth", 1600), prop("PixelHeight", 800)),
    )
    ok = exporter.filter(
        (
            prop("URL", uno.systemPathToFileUrl(str(path))),
            prop("MediaType", "image/png"),
            prop("FilterData", filter_data),
        )
    )
    assert ok, f"the PNG export of {path.name} failed"


def _ribbon_transparencies(group):
    """FillTransparence of every polygon child, read in one pass (proxies do not survive)."""
    found = []
    for i in range(1, group.getCount()):
        child = group.getByIndex(i)
        if child.ShapeType.endswith("PolyPolygonShape"):
            found.append(child.FillTransparence)
    return found


def test_the_gate_through_the_real_renderer(ctx):
    OUT.mkdir(parents=True, exist_ok=True)
    timings = []
    doc = new_impress(ctx)
    try:
        page = first_page(doc)
        for name, links in (("gate", example_links()), ("skips", example_links_with_skips())):
            placed = layout(links, WIDTH, HEIGHT)
            primitives = tuple(
                replace(p, transparency=RIBBON_TRANSPARENCY) if isinstance(p, Polygon) else p
                for p in placed.primitives
            )
            start = time.perf_counter()
            group = render.render_group(doc, page, primitives, 0, 0, WIDTH, HEIGHT)
            elapsed = time.perf_counter() - start

            assert group.getCount() == len(primitives) + 1  # the frame comes first
            assert set(_ribbon_transparencies(group)) == {RIBBON_TRANSPARENCY}
            _export_png(ctx, group, OUT / f"lo_gate_{name}.png")
            timings.append(f"{name}: {len(primitives)} primitives in {elapsed * 1000:.0f} ms")
            page.remove(group)
    finally:
        close(ctx, doc)
    (OUT / "gate_timings.txt").write_text("\n".join(timings) + "\n", encoding="utf-8")
