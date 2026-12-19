"""The default keyboard shortcuts, all Ctrl+Shift and a letter (M40, ADR 0047).

``extension/Accelerators.xcu`` gives them to LibreOffice; a test keeps both in step. This table is
for showing them. A user can change a shortcut in *Tools > Customize > Keyboard*; the sidebar then
still shows the default.
"""

from __future__ import annotations

import sys

from librecharts.core.messages import text

SHORTCUTS: dict[str, str] = {  # command -> letter
    "InsertChart": "I",
    "EditData": "D",
    "CopyChartFormat": "T",
    "ApplyChartFormat": "A",
    "SameScale": "H",
    "UpdateAllLinks": "L",
}


def label(command: str, locale: str, mac: bool = sys.platform == "darwin") -> str:
    """The shortcut of ``command`` as the keyboard names it; empty if it has none."""
    letter = SHORTCUTS.get(command)
    if letter is None:
        return ""
    if mac:
        return chr(0x21E7) + chr(0x2318) + letter  # the symbols of Shift and Command
    return text("shortcut_ctrl_shift", locale, letter=letter)
