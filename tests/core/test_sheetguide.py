"""What the data sheet says about itself (M38)."""

from dataclasses import replace

import pytest

from librecharts.core.datasheet import SAMPLES
from librecharts.core.messages import MESSAGES, text
from librecharts.core.model import ChartKind, TableSpec
from librecharts.core.sheetguide import guide

KINDS: tuple[ChartKind, ...] = tuple(SAMPLES)


@pytest.mark.parametrize("kind", KINDS)
def test_every_kind_has_a_hint_in_both_languages(kind: ChartKind) -> None:
    shown = guide(SAMPLES[kind]())
    assert set(MESSAGES[shown.hint]) == {"en", "de"}
    assert text(shown.hint, "en") != text(shown.hint, "de")


@pytest.mark.parametrize("kind", KINDS)
def test_the_headings_of_a_sample_are_its_first_row_and_column(kind: ChartKind) -> None:
    state = SAMPLES[kind]()
    shown = guide(state)
    assert shown.header_row
    assert shown.header_column
    assert 1 <= len(shown.widths) <= len(state.cells[0])


@pytest.mark.parametrize("kind", ["column", "bar"])
def test_floating_and_error_bars_say_that_rows_come_in_pairs(kind: ChartKind) -> None:
    state = SAMPLES[kind]()
    hints = {
        guide(state).hint,
        guide(replace(state, range=True, grouping="clustered")).hint,
        guide(replace(state, errors=True)).hint,
    }
    assert hints == {"guide_series", "guide_range", "guide_errors"}


def test_other_variants_have_their_own_hint() -> None:
    line, waterfall = SAMPLES["line"](), SAMPLES["waterfall"]()
    assert guide(replace(line, interpolate=True)).hint == "guide_interpolate"
    assert guide(replace(waterfall, stacked=True)).hint == "guide_waterfall_stacked"


def test_a_table_says_itself_what_its_headings_are() -> None:
    table = SAMPLES["table"]()
    shown = guide(replace(table, table=TableSpec(header=False, first_column=True)))
    assert (shown.header_row, shown.header_column) == (False, True)
    shown = guide(replace(table, table=TableSpec(header=True, first_column=False)))
    assert (shown.header_row, shown.header_column) == (True, False)


def test_the_table_hint_shows_the_markers_as_they_are_typed() -> None:
    assert "{harvey:75}" in text("guide_table", "en")
    assert "{spark:1,3,2}" in text("guide_table", "fr")
