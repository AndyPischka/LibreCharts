import struct
from pathlib import Path
from urllib.parse import parse_qs

import pytest

from librecharts.core.datasheet import (
    SAMPLES,
    VARIANT_SAMPLES,
    sample_gantt_state,
    sample_pie_state,
)
from librecharts.core.gallery import Item, items, position, search
from librecharts.core.messages import MESSAGES
from librecharts.core.templates import Template

PREVIEWS = Path(__file__).parents[2] / "extension" / "images" / "previews"


def _titles(query: str, locale: str = "en-US", *templates: Template) -> list[str]:
    return [item.title for item in search(items(templates, locale), query)]


@pytest.mark.parametrize("kind", [*SAMPLES, *VARIANT_SAMPLES])
def test_every_chart_kind_has_a_hint_keywords_and_a_preview(kind: str) -> None:
    for name in ("hint", "keywords"):
        assert set(MESSAGES[f"gallery_{name}_{kind}"]) == {"en", "de"}
    png = (PREVIEWS / f"{kind}.png").read_bytes()
    assert struct.unpack(">II", png[16:24]) == (240, 150)


def test_charts_come_in_menu_order_then_templates_by_name() -> None:
    own = (
        Template("Roadmap", sample_gantt_state(), "Our plan"),
        Template("\u00c4nderungen & Co", sample_pie_state()),
    )
    found = items(own, "en-US")
    charts = [*SAMPLES, *VARIANT_SAMPLES]
    assert [item.preview for item in found[: len(charts)]] == charts
    assert found[0].command == "InsertColumnChart"
    assert found[len(SAMPLES)].command == "InsertChart?kind=gauge"
    first, second = found[len(charts) :]
    assert first.title == "Template: \u00c4nderungen & Co"
    assert first.hint == "Your saved template."
    assert parse_qs(first.command.partition("?")[2]) == {"name": ["\u00c4nderungen & Co"]}
    assert (second.title, second.hint, second.preview) == ("Template: Roadmap", "Our plan", "gantt")


def test_search_ignores_case_and_accents() -> None:
    assert _titles("SAULEN", "de-DE") == ["S\u00e4ulendiagramm"]
    assert "Wasserfalldiagramm" in _titles("br\u00fccke", "de-DE")
    assert "Wasserfalldiagramm" in _titles("brucke", "de-DE")


def test_every_word_must_start_a_word() -> None:
    assert _titles("donut") == ["Pie chart", "Concentric doughnut chart"]
    assert _titles("pie donut") == ["Pie chart"]
    assert _titles("pie milestone") == []
    assert _titles("onut") == []


def test_matches_in_the_title_come_first() -> None:
    plan = Template("Project plan", sample_gantt_state())
    assert _titles("proj", "en-US", plan) == ["Template: Project plan", "Gantt chart"]


def test_a_template_named_like_a_chart_is_found_beside_it() -> None:
    assert _titles("funnel", "en-US", Template("Funnel", sample_pie_state())) == [
        "Funnel",
        "Template: Funnel",
    ]


def test_the_english_name_finds_a_chart_in_every_language() -> None:
    assert _titles("waterfall", "de-DE") == ["Wasserfalldiagramm"]
    assert _titles("waterfall", "fr-FR")


def test_an_empty_search_shows_everything() -> None:
    everything = items((), "en-US")
    assert search(everything, "  ") == everything
    assert search(everything, "xyzzy") == ()


def test_the_last_inserted_entry_is_found_again() -> None:
    entries = [Item("a", "", "A", "pie"), Item("b", "", "B", "bar")]
    assert position(entries, "B") == 1
    assert position(entries, "gone") == 0
