"""Linked text (M33, ADR 0044)."""

import json
from dataclasses import replace

import pytest

from librecharts.core import textlinks
from librecharts.core.menu import PROTOCOL, text_menu
from librecharts.core.model import Link
from librecharts.core.panel import Context, content
from librecharts.core.state_io import StateError
from librecharts.core.textlinks import TextLink
from tests.core.panel_views import buttons, label

LINK = Link("file:///C:/Reports/Sales.xlsx", "Sheet1", "B2", updated="2026-12-19T10:00")
STORED = TextLink(LINK, "12.3 Mio. €", "Title 1")


def test_a_text_link_survives_storing() -> None:
    assert textlinks.from_json(textlinks.to_json(STORED)) == STORED


@pytest.mark.parametrize(
    "broken",
    [
        "no json",
        "[]",
        "{}",
        json.dumps({**json.loads(textlinks.to_json(STORED)), "v": 2}),
        json.dumps({**json.loads(textlinks.to_json(STORED)), "link": None}),
        json.dumps({**json.loads(textlinks.to_json(STORED)), "shown": 12}),
        textlinks.to_json(STORED).replace('"range": "B2"', '"range": ""'),
    ],
)
def test_a_broken_or_newer_text_link_is_refused(broken: str) -> None:
    with pytest.raises(StateError):
        textlinks.from_json(broken)


def test_only_names_given_by_the_pptx_export_count_as_lost() -> None:
    assert textlinks.lost_its_name("PlaceHolder 1")
    assert not textlinks.lost_its_name("PlaceHolder")
    assert not textlinks.lost_its_name("Title 1")


def test_a_placeholder_is_recognised_by_its_last_text() -> None:
    lost = {"a": STORED, "b": replace(STORED, shown="7 %")}
    assert textlinks.adopted(lost, ["Agenda", "7 %", "12.3 Mio. €"]) == {1: "b", 2: "a"}


def test_an_ambiguous_placeholder_is_left_alone() -> None:
    other = replace(STORED, link=replace(LINK, range="C9"))
    shown = STORED.shown
    assert textlinks.adopted({"a": STORED}, [shown, shown]) == {}
    assert textlinks.adopted({"a": STORED, "b": other}, [shown, shown]) == {}
    assert textlinks.adopted({"a": replace(STORED, shown="")}, [""]) == {}
    # two links to the same cell: either pairing is right
    assert textlinks.adopted({"a": STORED, "b": STORED}, [shown, shown]) == {0: "a", 1: "b"}


def test_empty_and_broken_cells_do_not_reach_a_slide() -> None:
    assert textlinks.problem("12", 0) is None
    assert textlinks.problem(" ", 0) == "link_cell_empty"
    assert textlinks.problem("#DIV/0!", 532) == "link_cell_error"


def test_the_context_menu_offers_linking_or_the_link() -> None:
    assert [item.command for item in text_menu(False, "en").children] == [PROTOCOL + "LinkText"]
    assert [item.command for item in text_menu(True, "en").children] == [
        PROTOCOL + command for command in ("UpdateLink", "LinkText", "OpenSource", "RemoveLink")
    ]


def test_the_sidebar_shows_the_link_of_the_selected_text() -> None:
    nothing = content(None, False, "en")
    offered = buttons(nothing, "text_link")
    assert [(b.command, b.enabled) for b in offered] == [(PROTOCOL + "LinkText", False)]

    plain = content(None, False, "en", Context(text_selected=True))
    assert buttons(plain, "text_link")[0].enabled
    assert label(plain, "text_link_status") == "The selected text is not linked."

    linked = content(None, False, "en", Context(text_selected=True, text_link=STORED))
    assert "Sales.xlsx, Sheet1!B2" in label(linked, "text_link_status")
    assert [b.command for b in buttons(linked, "text_link")] == [
        PROTOCOL + command for command in ("UpdateLink", "LinkText", "OpenSource", "RemoveLink")
    ]
