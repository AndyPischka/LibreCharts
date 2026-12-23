# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""The Sankey label variants through the real renderer (finding, condition 2).

Spike tooling on branch `spike/sankey`: renders the gate example in each label mode of
`spikes/sankey/label_variants.py` with lo/render.py at the default 10 pt and exports PNGs for
the visual comparison. Run: python scripts/test_lo.py test_sankey_labels
"""

import sys
import time
from pathlib import Path

import uno

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the repository root, for spikes

from helpers import close, first_page, new_impress, prop

from librecharts.lo import render
from spikes.sankey.label_variants import MODES, calibrated_char_width, primitives_for
from spikes.sankey.sankey import example_links, layout

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "spikes" / "sankey" / "out"
WIDTH, HEIGHT = 24000, 12000  # 1/100 mm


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


def test_the_label_variants_through_the_real_renderer(ctx):
    OUT.mkdir(parents=True, exist_ok=True)
    timings = []
    doc = new_impress(ctx)
    try:
        page = first_page(doc)
        for mode in MODES:
            placed = layout(example_links(), WIDTH, HEIGHT, char_width=calibrated_char_width())
            primitives = tuple(primitives_for(placed, mode))
            start = time.perf_counter()
            group = render.render_group(doc, page, primitives, 0, 0, WIDTH, HEIGHT)
            elapsed = time.perf_counter() - start
            assert group.getCount() == len(primitives) + 1  # the frame comes first
            _export_png(ctx, group, OUT / f"lo_labels_{mode}.png")
            timings.append(f"{mode}: {len(primitives)} primitives in {elapsed * 1000:.0f} ms")
            page.remove(group)
    finally:
        close(ctx, doc)
    (OUT / "label_timings.txt").write_text("\n".join(timings) + "\n", encoding="utf-8")
