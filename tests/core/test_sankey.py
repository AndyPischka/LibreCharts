"""The Sankey matrix parser: nodes and flows from the data sheet, and every validation rule."""

from __future__ import annotations

from collections.abc import Sequence

import pytest

from librecharts.core.datasheet import Cell, ChartData, Series, state_from_table
from librecharts.core.model import ChartState
from librecharts.core.sankey import (
    MAX_FLOWS,
    MAX_NODES,
    Flow,
    SankeyError,
    _cell,
    measured_view,
    parse,
    totals,
)

VALID = [
    ["Source \\ Target", "Coal", "Electricity", "Industry", "Households", "Losses"],
    ["Coal", None, 30, None, None, None],
    ["Electricity", None, None, 20, 10, None],
    ["Industry", None, None, None, None, 20],
    ["Households", None, None, None, None, 10],
    ["Losses", None, None, None, None, None],
]


def _state(table: Sequence[Sequence[Cell]]) -> ChartState:
    return state_from_table("sankey", "stacked", table)


def _key(table: Sequence[Sequence[Cell]]) -> str:
    with pytest.raises(SankeyError) as error:
        parse(_state(table))
    return error.value.key


def test_parse_reads_nodes_and_flows() -> None:
    data = parse(_state(VALID))
    assert data.nodes == ("Coal", "Electricity", "Industry", "Households", "Losses")
    assert data.flows == (
        Flow(0, 1, 30.0, 1, 2),
        Flow(1, 2, 20.0, 2, 3),
        Flow(1, 3, 10.0, 2, 4),
        Flow(2, 4, 20.0, 3, 5),
        Flow(3, 4, 10.0, 4, 5),
    )


def test_trailing_blank_rows_and_columns_are_trimmed() -> None:
    table = [[*row, None] for row in VALID] + [[None] * 7]
    assert parse(_state(table)) == parse(_state(VALID))


def test_a_formula_returning_empty_text_is_not_trimmed() -> None:
    table = [[*row, None] for row in VALID] + [['=""', *([None] * 6)]]
    assert _key(table) == "sankey_shape"


def test_a_non_square_matrix_is_refused() -> None:
    assert _key([row[:-1] for row in VALID]) == "sankey_shape"


def test_too_few_nodes_are_refused() -> None:
    assert _key([["Source \\ Target", "A"], ["A", None]]) == "sankey_shape"


def test_too_many_nodes_are_refused() -> None:
    count = MAX_NODES + 1
    names = [f"N{i}" for i in range(count)]
    table: list[list[Cell]] = [["Source \\ Target", *names]]
    for i, name in enumerate(names):
        row: list[Cell] = [name, *([None] * count)]
        if i + 1 < count:
            row[i + 2] = 1  # the chain N_i -> N_{i+1} touches every node, acyclic
        table.append(row)
    assert _key(table) == "sankey_too_many"


def test_an_empty_header_is_refused() -> None:
    table = [row[:] for row in VALID]
    table[0][2] = "  "
    assert _key(table) == "sankey_headers"


def test_a_duplicate_header_is_refused() -> None:
    table = [row[:] for row in VALID]
    table[0][2] = "Coal"
    table[1][0] = "Coal"
    assert _key(table) == "sankey_headers"


def test_mismatched_headers_are_refused() -> None:
    table = [row[:] for row in VALID]
    table[0][2], table[0][3] = table[0][3], table[0][2]
    with pytest.raises(SankeyError) as error:
        parse(_state(table))
    assert error.value.key == "sankey_header_mismatch"
    assert "Electricity" in error.value.detail
    assert "Industry" in error.value.detail


def test_a_negative_flow_is_refused() -> None:
    table = [row[:] for row in VALID]
    table[1][2] = -30
    with pytest.raises(SankeyError) as error:
        parse(_state(table))
    assert error.value.key == "sankey_negative"
    assert error.value.detail == "C2"


def test_text_in_a_flow_cell_is_refused() -> None:
    table = [row[:] for row in VALID]
    table[1][2] = "much"
    assert _key(table) == "sankey_not_a_number"


def test_a_positive_diagonal_cell_is_a_self_link() -> None:
    table = [row[:] for row in VALID]
    table[1][1] = 5
    with pytest.raises(SankeyError) as error:
        parse(_state(table))
    assert error.value.key == "sankey_self_link"
    assert error.value.detail == "Coal (B2)"


def test_a_zero_diagonal_cell_carries_no_flow() -> None:
    table = [row[:] for row in VALID]
    table[1][1] = 0
    assert len(parse(_state(table)).flows) == 5


def test_an_isolated_node_is_refused() -> None:
    names = ["Coal", "Electricity", "Industry", "Households", "Losses", "Unused"]
    flows = {(0, 1): 30, (1, 2): 20, (1, 3): 10, (2, 4): 20, (3, 4): 10}
    table: list[list[Cell]] = [["Source \\ Target", *names]]
    for i, name in enumerate(names):
        table.append([name, *[flows.get((i, j)) for j in range(len(names))]])
    with pytest.raises(SankeyError) as error:
        parse(_state(table))
    assert error.value.key == "sankey_isolated"
    assert error.value.detail == "Unused"


def test_a_cycle_is_refused_and_named() -> None:
    table = [
        ["Source \\ Target", "A", "B"],
        ["A", None, 1],
        ["B", 1, None],
    ]
    with pytest.raises(SankeyError) as error:
        parse(_state(table))
    assert error.value.key == "sankey_cycle"
    assert error.value.detail == "A -> B -> A"


def test_no_flows_are_refused() -> None:
    table = [["Source \\ Target", "A", "B"], ["A", None, None], ["B", None, None]]
    assert _key(table) == "sankey_empty"


def test_too_many_flows_are_refused() -> None:
    count = 21  # 21 * 20 / 2 = 210 flows, more than MAX_FLOWS
    names = [f"N{i}" for i in range(count)]
    table: list[list[Cell]] = [["Source \\ Target", *names]]
    for i, name in enumerate(names):
        table.append([name, *([1 if j > i else None for j in range(count)])])
    assert len([c for row in table[1:] for c in row[1:] if c == 1]) > MAX_FLOWS
    assert _key(table) == "sankey_too_many"


def test_the_error_message_formats_the_detail_in_both_languages() -> None:
    table = [row[:] for row in VALID]
    table[1][1] = 5
    with pytest.raises(SankeyError) as error:
        parse(_state(table))
    assert error.value.message("en") == "A Sankey node cannot flow to itself. Coal (B2)"
    assert error.value.message("de-DE") == (
        "Ein Sankey-Knoten kann nicht zu sich selbst fließen. Coal (B2)"
    )


def test_cell_addresses() -> None:
    assert _cell(0, 0) == "A1"
    assert _cell(1, 2) == "C2"
    assert _cell(0, 26) == "AA1"
    assert _cell(27, 27) == "AB28"


def test_totals_are_the_larger_of_flowing_in_and_out() -> None:
    data = parse(_state(VALID))
    assert totals(data) == (30.0, 30.0, 20.0, 10.0, 30.0)


def test_the_measured_view_is_one_series_of_node_totals() -> None:
    data = parse(_state(VALID))
    assert measured_view(data) == ChartData(
        ("Coal", "Electricity", "Industry", "Households", "Losses"),
        (Series("Total", (30.0, 30.0, 20.0, 10.0, 30.0)),),
    )


def test_the_deck_specification_round_trips_the_matrix() -> None:
    from librecharts.core import deck, deck_export

    state = _state(VALID)
    entry = deck_export.state_to_entry("flows", state)
    spec = deck.chart_spec(entry)
    assert spec.state.kind == "sankey"
    assert spec.state.cells == state.cells
    assert parse(spec.state) == parse(state)
