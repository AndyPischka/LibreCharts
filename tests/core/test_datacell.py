from dataclasses import replace

from librecharts.core.datacell import cell_of
from librecharts.core.datasheet import SAMPLES, sample_candlestick_state, state_from_table
from librecharts.core.model import LabelKey
from librecharts.core.primitives import Polygon, Rect, Text

PAIRS = state_from_table(
    "column",
    "clustered",
    [[None, "a", "b"], ["x from", 1, 2], ["x to", 3, 4], ["y from", 1, 2], ["y to", 3, 4]],
)


def _label(category: int, series: int | None = None) -> Text:
    return Text(0, 0, 1, 1, "1", "left", "value", key=LabelKey("value", category, series))


def test_a_segment_selects_its_series_and_category() -> None:
    assert cell_of(SAMPLES["column"](), None, (2, 1)) == (3, 2)
    assert cell_of(SAMPLES["bar"](), _label(0, 2), None) == (1, 3)
    assert cell_of(SAMPLES["butterfly"](), Rect(0, 0, 1, 1, 1, category=4), None) == (5, 2)


def test_a_stacked_segment_beats_the_pick_target_which_names_no_series() -> None:
    segment = Rect(0, 0, 1, 1, 1, category=2)
    assert cell_of(SAMPLES["column"](), segment, (2, None)) == (3, 2)


def test_a_whole_column_or_a_total_selects_its_header() -> None:
    assert cell_of(SAMPLES["column"](), None, (2, None)) == (3, 0)
    assert cell_of(SAMPLES["mekko"](), None, (1, 99)) == (2, 0)  # the combined Other segment


def test_waterfall_steps_select_their_value_row() -> None:
    state = SAMPLES["waterfall"]()
    assert cell_of(state, None, (3, None)) == (4, 1)
    stacked = replace(
        state_from_table(
            "waterfall", "stacked", [[None, "a"], ["p", 1], ["Total", None], ["q", 2]]
        ),
        stacked=True,
    )
    assert cell_of(stacked, _label(0, 1), None) == (1, 3)


def test_paired_rows_select_the_value_of_the_pair() -> None:
    assert cell_of(replace(PAIRS, range=True), None, (1, 1)) == (2, 4)
    assert cell_of(replace(PAIRS, errors=True), None, (1, 1)) == (2, 3)
    assert cell_of(replace(PAIRS, errors=True), None, (1, None)) == (2, 0)
    assert cell_of(sample_candlestick_state(), None, (2, 0)) == (3, 4)


def test_charts_with_a_row_per_point_select_the_value_in_that_row() -> None:
    assert cell_of(SAMPLES["scatter"](), None, (2, None)) == (2, 3)
    assert cell_of(SAMPLES["matrix"](), Rect(0, 0, 1, 1, 0, category=1), None) == (2, 2)
    assert cell_of(SAMPLES["bullet"](), Rect(0, 0, 1, 1, 0, category=2), None) == (1, 3)
    assert cell_of(SAMPLES["boxplot"](), Rect(0, 0, 1, 1, 0, category=0), None) == (3, 1)
    assert cell_of(SAMPLES["funnel"](), Rect(0, 0, 1, 1, 0, category=3), None) == (4, 1)


def test_sankey_flows_select_the_matrix_cell_and_nodes_their_name() -> None:
    state = SAMPLES["sankey"]()
    assert cell_of(state, _label(1, 0), None) == (2, 1)  # Coal -> Electricity
    assert cell_of(state, None, (2, None)) == (0, 3)


def test_an_area_selects_the_series_name() -> None:
    assert cell_of(SAMPLES["area"](), Polygon(((0, 0),), 1), None) == (0, 2)


def test_nothing_is_selected_where_nothing_fits() -> None:
    assert cell_of(SAMPLES["column"](), None, None) is None
    assert cell_of(SAMPLES["column"](), Rect(0, 0, 1, 1, 0), None) is None
    assert cell_of(SAMPLES["gantt"](), Rect(0, 0, 1, 1, 0, category=1), None) is None
    assert cell_of(SAMPLES["scatter"](), None, (99, None)) is None
    assert cell_of(SAMPLES["column"](), None, (99, 0)) is None
