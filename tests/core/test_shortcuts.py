import xml.etree.ElementTree as ET
from pathlib import Path

from librecharts.core.datasheet import sample_state
from librecharts.core.panel import Button, content
from librecharts.core.shortcuts import SHORTCUTS, label

ACCELERATORS = Path(__file__).parents[2] / "extension" / "Accelerators.xcu"
NAME = "{http://openoffice.org/2001/registry}name"


def _registered() -> list[tuple[str, str]]:
    """(key, command) for every shortcut the extension registers."""
    root = ET.parse(ACCELERATORS).getroot()  # noqa: S314 - our own file, not untrusted input
    return [
        (node.get(NAME) or "", value.text or "")
        for node in root.iter("node")
        for prop in node.findall("prop")
        for value in prop.findall("value")
    ]


def test_the_table_equals_what_libreoffice_gets() -> None:
    expected = sorted(
        (f"{letter}_SHIFT_MOD1", f"org.librecharts:{command}")
        for command, letter in SHORTCUTS.items()
    )
    assert sorted(_registered()) == expected


def test_no_key_is_used_twice() -> None:
    assert len(set(SHORTCUTS.values())) == len(SHORTCUTS)


def test_a_shortcut_is_named_like_on_the_keyboard() -> None:
    assert label("EditData", "en-US", mac=False) == "Ctrl+Shift+D"
    assert label("EditData", "de-DE", mac=False) == "Strg+Umschalt+D"
    assert label("EditData", "de-DE", mac=True) == "\u21e7\u2318D"
    assert label("ExportCsv", "en-US") == ""


def test_the_sidebar_button_carries_its_shortcut() -> None:
    edit = content(sample_state(), True, "en-US").find("org.librecharts:EditData")
    assert isinstance(edit, Button)
    assert edit.shortcut == label("EditData", "en-US")
