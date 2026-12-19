"""The UI strings outside ``core/messages.py``: the add-on menu and toolbar titles.

They live in ``extension/Addons.xcu`` as static XML in English and German; the build adds the other
languages from ``core/locales/`` (ADR 0031). These tests keep the XML in step with
``core/messages.py``, so menu, toolbar, context menu and sidebar agree.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from librecharts.core.messages import ADDON_GROUPS, ADDON_KEYS, MESSAGES, addon_title

ROOT = Path(__file__).parents[1]
ADDONS = ROOT / "extension" / "Addons.xcu"
OOR = "{http://openoffice.org/2001/registry}"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"


def entries() -> list[tuple[str, dict[str, str]]]:
    """Every add-on entry's command (without the protocol prefix) and its title by language."""
    root = ET.parse(ADDONS).getroot()  # noqa: S314 - our own file, not untrusted input
    result: list[tuple[str, dict[str, str]]] = []
    for node in root.iter("node"):
        url, title = None, {}
        for prop in node.findall("prop"):
            name = prop.get(OOR + "name")
            if name == "URL":
                value = prop.find("value")
                url = value.text if value is not None else None
            elif name == "Title":
                for value in prop.findall("value"):
                    language = value.get(XML_LANG)
                    if language:
                        title[language] = value.text
        if url and title:
            result.append((url.removeprefix("org.librecharts:"), title))
    return result


ENTRIES = entries()
TITLES = dict(ENTRIES)


def test_the_menu_and_the_toolbar_agree_on_a_command() -> None:
    seen: dict[str, dict[str, str]] = {}
    for command, title in ENTRIES:
        assert seen.setdefault(command, title) == title, command


@pytest.mark.parametrize("command", sorted(TITLES))
def test_every_add_on_title_exists_in_english_and_german(command: str) -> None:
    title = TITLES[command]
    assert set(title) == {"en-US", "de"}
    assert all(title.values())


@pytest.mark.parametrize("command", sorted(TITLES))
def test_add_on_titles_match_the_messages(command: str) -> None:
    title = TITLES[command]
    assert title["en-US"] == addon_title(command, "en")
    assert title["de"] == addon_title(command, "de")


def test_every_add_on_key_names_an_entry() -> None:
    assert set(ADDON_KEYS) <= set(TITLES)
    assert set(MESSAGES) >= set(ADDON_KEYS.values())


def test_submenu_titles_match_the_messages() -> None:
    root = ET.parse(ADDONS).getroot()  # noqa: S314 - our own file, not untrusted input
    found: dict[str, dict[str | None, str | None]] = {}
    for node in root.iter("node"):
        name = node.get(OOR + "name") or ""
        if name.startswith("m") and node.find("node") is not None:
            title = next(p for p in node.findall("prop") if p.get(OOR + "name") == "Title")
            found[name] = {value.get(XML_LANG): value.text for value in title.findall("value")}
    assert set(found) == set(ADDON_GROUPS)
    for name, title in found.items():
        assert title["en-US"] == MESSAGES[ADDON_GROUPS[name]]["en"]
        assert title["de"] == MESSAGES[ADDON_GROUPS[name]]["de"]


def test_the_toolbar_and_the_menu_separate_their_groups() -> None:
    source = ADDONS.read_text(encoding="utf-8")
    menu, toolbar = source.split('"OfficeToolBar"')
    assert menu.count("private:separator") > 10
    assert toolbar.count("private:separator") == 4


def test_entries_are_shown_in_the_order_of_the_file() -> None:
    # LibreOffice sorts the entries of a level by the length of their names, then by name: "t1b"
    # came after "t9".
    def check(parent: ET.Element) -> None:
        names = [n.get(OOR + "name") or "" for n in parent.findall("node")]
        numbered = [name for name in names if name[:1] in "mt" and name[1:2].isdigit()]
        assert len({len(name) for name in numbered}) <= 1, numbered
        assert numbered == sorted(numbered)
        for child in parent.findall("node"):
            check(child)

    check(ET.parse(ADDONS).getroot())  # noqa: S314 - our own file, not untrusted input
