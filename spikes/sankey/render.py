"""Render the gate example, without and with links that skip layers, for the visual check.

Writes SVG and PNG (via headless LibreOffice).

Run from the repository root: ``uv run python -m spikes.sankey.render <out-dir>``.
The PNGs go through LibreOffice with a throwaway profile; nothing is installed or changed.
"""

from __future__ import annotations

import itertools
import subprocess
import sys
import tempfile
from pathlib import Path

from spikes.sankey.sankey import example_links, example_links_with_skips, layout
from spikes.sankey.svg import to_svg

SOFFICE = Path("C:/Program Files/LibreOffice/program/soffice.exe")
EXAMPLES = {"sankey": example_links(), "sankey_skips": example_links_with_skips()}
SIZES = [(24000, 12000), (16000, 9000)]  # a wide slide chart and a smaller one, 1/100 mm


def main(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    svgs = []
    for (name, links), (width, height) in itertools.product(EXAMPLES.items(), SIZES):
        placed = layout(links, width, height)
        svg = out_dir / f"{name}_{width}x{height}.svg"
        svg.write_text(to_svg(placed.primitives, width, height), encoding="utf-8")
        svgs.append(svg)
        print(
            f"{svg}: {len(placed.nodes)} nodes, {len(placed.ribbons)} ribbons, "
            f"{len(placed.primitives)} primitives, scale {placed.scale:.2f}"
        )
    with tempfile.TemporaryDirectory() as profile:
        subprocess.run(
            [
                str(SOFFICE),
                "--headless",
                f"-env:UserInstallation={Path(profile).as_uri()}",
                "--convert-to",
                "png",
                "--outdir",
                str(out_dir),
                *map(str, svgs),
            ],
            check=True,
            capture_output=True,
        )
    for svg in svgs:
        print(svg.with_suffix(".png"))


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("spikes/sankey/out"))
