import pytest

from librecharts.core.annotations import drawable
from librecharts.core.datasheet import ChartData, Series
from librecharts.core.model import Annotation
from librecharts.core.other import (
    Combined,
    fill_index,
    identity_index,
    parse_threshold,
    remap_annotations,
    with_other,
)


def data(*series: tuple[str, tuple[float | None, ...]]) -> ChartData:
    return ChartData(("A", "B"), tuple(Series(n, v) for n, v in series))


def test_no_threshold_keeps_the_data_unchanged() -> None:
    chart = data(("S1", (90.0, 80.0)), ("S2", (10.0, 20.0)))
    combined = with_other(chart, None, "Other")
    assert combined.data is chart
    assert combined.series_map == (0, 1)
    assert combined.other is None
    assert combined.raw_count == 2
    assert with_other(chart, 0.0, "Other").data is chart


def test_a_series_below_the_threshold_in_every_column_is_combined() -> None:
    chart = data(("S1", (90.0, 80.0)), ("S2", (10.0, 20.0)), ("S3", (5.0, 1.0)))
    combined = with_other(chart, 10.0, "Other")
    assert [s.name for s in combined.data.series] == ["S1", "S2", "Other"]
    assert combined.data.series[-1].values == (5.0, 1.0)
    assert combined.series_map == (0, 1, None)
    assert combined.other == 2
    assert combined.raw_count == 3


def test_a_series_at_the_threshold_stays() -> None:
    chart = data(("S1", (90.0, 80.0)), ("S2", (10.0, 20.0)))
    combined = with_other(chart, 10.0, "Other")
    assert [s.name for s in combined.data.series] == ["S1", "S2"]
    assert combined.other is None


def test_a_series_above_the_threshold_in_one_column_stays() -> None:
    chart = data(("S1", (90.0, 50.0)), ("S2", (10.0, 50.0)))
    combined = with_other(chart, 10.0, "Other")
    assert [s.name for s in combined.data.series] == ["S1", "S2"]
    assert combined.other is None


def test_several_series_combine_into_one_other_series() -> None:
    chart = data(
        ("S1", (80.0, 80.0)),
        ("S2", (9.0, 9.0)),
        ("S3", (5.0, 5.0)),
        ("S4", (6.0, 6.0)),
    )
    combined = with_other(chart, 10.0, "Other")
    assert [s.name for s in combined.data.series] == ["S1", "Other"]
    assert combined.data.series[-1].values == (20.0, 20.0)
    assert combined.series_map == (0, None)


def test_other_sums_only_the_present_values_per_column() -> None:
    chart = data(("S1", (90.0, 90.0)), ("S2", (5.0, None)), ("S3", (None, 5.0)))
    combined = with_other(chart, 10.0, "Other")
    assert combined.data.series[-1].values == (5.0, 5.0)


def test_other_is_none_where_no_combined_series_has_a_value() -> None:
    chart = data(("S1", (90.0, 50.0)), ("S2", (5.0, None)), ("S3", (5.0, 50.0)))
    combined = with_other(chart, 6.0, "Other")
    assert [s.name for s in combined.data.series] == ["S1", "S3", "Other"]
    assert combined.data.series[-1].values == (5.0, None)


def test_an_empty_series_is_not_combined() -> None:
    chart = data(("S1", (100.0, 100.0)), ("S2", (None, None)))
    combined = with_other(chart, 10.0, "Other")
    assert [s.name for s in combined.data.series] == ["S1", "S2"]
    assert combined.other is None


def test_nothing_qualifies_below_a_small_threshold() -> None:
    chart = data(("S1", (60.0, 60.0)), ("S2", (40.0, 40.0)))
    combined = with_other(chart, 5.0, "Other")
    assert combined.data is chart
    assert combined.other is None


def test_the_threshold_applies_to_the_share_of_the_column() -> None:
    # S2 is 10 % of column A but 50 % of column B: it stays, whatever the column sums are.
    chart = data(("S1", (90.0, 10.0)), ("S2", (10.0, 10.0)))
    combined = with_other(chart, 20.0, "Other")
    assert [s.name for s in combined.data.series] == ["S1", "S2"]


def test_identity_and_fill_indices() -> None:
    chart = data(("S1", (90.0, 90.0)), ("S2", (10.0, 10.0)))
    combined = with_other(chart, 15.0, "Other")
    assert identity_index(combined, 0) == 0
    assert identity_index(combined, 1) == 2  # the synthetic index of Other
    assert fill_index(combined, 0) == 0
    assert fill_index(combined, 1) is None


def test_annotations_of_surviving_series_move_to_their_displayed_index() -> None:
    chart = data(("S1", (5.0, 5.0)), ("S2", (45.0, 45.0)), ("S3", (50.0, 50.0)))
    combined = with_other(chart, 10.0, "Other")
    annotations = (
        Annotation("difference", 0, 1, series=1),
        Annotation("difference", 0, 1, series=0),
        Annotation("cagr", 0, 1, series=2, series_end=1),
    )
    assert remap_annotations(annotations, combined) == (
        Annotation("difference", 0, 1, series=0),
        Annotation("cagr", 0, 1, series=1, series_end=0),
    )


def test_an_arrow_to_a_combined_series_is_left_out_and_returns_with_the_threshold() -> None:
    chart = data(("S1", (90.0, 90.0)), ("S2", (10.0, 10.0)))
    arrow = Annotation("difference", 0, 1, series=1)
    combined = with_other(chart, 15.0, "Other")
    assert remap_annotations((arrow,), combined) == ()
    # the stored annotation is untouched, so a lower threshold draws it again
    assert remap_annotations((arrow,), with_other(chart, 5.0, "Other")) == (arrow,)


def test_an_arrow_to_other_uses_the_synthetic_index() -> None:
    chart = data(("S1", (90.0, 90.0)), ("S2", (10.0, 10.0)))
    combined = with_other(chart, 15.0, "Other")
    arrow = Annotation("difference", 0, 1, series=2)  # raw_count: the synthetic Other index
    assert remap_annotations((arrow,), combined) == (Annotation("difference", 0, 1, series=1),)
    # without an Other series the synthetic index dangles past the data, and drawable()
    # rejects it like any dangling index after a data sheet edit
    shown = remap_annotations((arrow,), with_other(chart, 5.0, "Other"))
    assert shown == (arrow,)
    assert not drawable(shown[0], chart, "mekko")


def test_dangling_and_seriesless_annotations_pass_through() -> None:
    chart = data(("S1", (90.0, 90.0)), ("S2", (10.0, 10.0)))
    combined = with_other(chart, 15.0, "Other")
    annotations = (
        Annotation("difference", 0, 1),
        Annotation("difference", 0, 1, series=7),
        Annotation("value_line", 0, 0, value=3.0),
    )
    assert remap_annotations(annotations, combined) == annotations


def test_nothing_combined_passes_the_annotations_through() -> None:
    chart = data(("S1", (90.0, 90.0)), ("S2", (10.0, 10.0)))
    combined = with_other(chart, 5.0, "Other")
    annotations = (Annotation("difference", 0, 1, series=1),)
    assert remap_annotations(annotations, combined) == annotations


@pytest.mark.parametrize(
    ("text", "expected"),
    [("5", 5.0), ("2,5", 2.5), ("0", None), ("100", 100.0), (" 7 ", 7.0)],
)
def test_parse_threshold_accepts_numbers(text: str, expected: float | None) -> None:
    assert parse_threshold(text) == expected


@pytest.mark.parametrize("text", ["", "abc", "-1", "101", "nan", "inf", "1e999"])
def test_parse_threshold_rejects_bad_input(text: str) -> None:
    with pytest.raises(ValueError, match=r"not a number|out of range"):
        parse_threshold(text)


def test_combined_is_frozen() -> None:
    combined = Combined(ChartData(("A",), ()), (), None, 0)
    with pytest.raises(AttributeError):
        combined.other = 1  # type: ignore[misc]
