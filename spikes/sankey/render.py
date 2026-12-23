"""Render the gate example to SVG and PNG (via headless LibreOffice) for the visual check.

Run from the repository root: ``uv run python -m spikes.sankey.render <out-dir>``.
The PNGs go through LibreOffice with a throwaway profile; nothing is installed or changed.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

from spikes.sankey.sankey import example_links, layout
from spikes.sankey.svg import to_svg

SOFFICE = Path("C:/Program Files/LibreOffice/program/soffice.exe")
SIZES = [(24000, 12000), (16000, 9000)]  # a wide slide chart and a smaller one, 1/100 mm


def main(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    svgs = []
    for width, height in SIZES:
        placed = layout(example_links(), width, height)
        svg = out_dir / f"sankey_{width}x{height}.svg"
        svg.write_text(to_svg(placed.primitives, width, height), encoding="utf-8")
        svgs.append(svg)
        print(
            f"{svg}: {len(placed.nodes)} nodes, {len(placed.ribbons)} ribbons, "
            f"{len(placed.primitives)} primitives, scale {placed.scale:.2f}"
        )
    with tempfile.TemporaryDirectory() as profile:
        for svg in svgs:
            subprocess.run(
                [
                    str(SOFFICE),
                    "--headless",
                    f"-env:UserInstallation={Path(profile).as_uri()}",
                    "--convert-to",
                    "png",
                    "--outdir",
                    str(out_dir),
                    str(svg),
                ],
                check=True,
                capture_output=True,
            )
            print(f"{svg.with_suffix('.png')}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("spikes/sankey/out"))
