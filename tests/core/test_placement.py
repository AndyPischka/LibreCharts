"""Where a new chart goes (M38)."""

import pytest

from librecharts.core.datasheet import SAMPLES
from librecharts.core.model import ChartKind
from librecharts.core.placement import Box, Slot, centred, place

WIDE = (28000, 15750)
SLIDES = [WIDE, (28000, 21000), (21000, 29700)]  # 16:9, 4:3, portrait


def _slot(index: int, x: int, y: int, width: int, height: int, selected: bool = False) -> Slot:
    return Slot(index, Box(x, y, width, height), selected)


def test_without_placeholders_a_chart_goes_to_the_middle() -> None:
    placed = place(*WIDE, (), ())
    assert placed.placeholder is None
    assert placed.box == centred(*WIDE) == Box(5600, 3150, 16800, 9450)


def test_the_largest_placeholder_is_taken() -> None:
    slots = [_slot(1, 0, 0, 5000, 5000), _slot(4, 9000, 0, 9000, 9000)]
    placed = place(*WIDE, slots, ())
    assert placed.placeholder == 4
    assert placed.box == slots[1].box


def test_a_selected_placeholder_comes_before_a_larger_one() -> None:
    slots = [_slot(1, 0, 0, 5000, 5000, selected=True), _slot(4, 9000, 0, 9000, 9000)]
    assert place(*WIDE, slots, ()).placeholder == 1


def test_of_equal_placeholders_the_upper_then_the_left_one_is_taken() -> None:
    lower, right, left = (
        _slot(1, 0, 9000, 6000, 5000),
        _slot(2, 9000, 1000, 6000, 5000),
        _slot(3, 0, 1000, 6000, 5000),
    )
    assert place(*WIDE, (lower, right, left), ()).placeholder == 3
    assert place(*WIDE, (lower, right), ()).placeholder == 2


@pytest.mark.parametrize("size", [(3999, 9000), (9000, 2999)])
def test_a_placeholder_too_small_for_a_chart_is_left_alone(size: tuple[int, int]) -> None:
    placed = place(*WIDE, (_slot(1, 0, 0, *size, selected=True),), ())
    assert placed.placeholder is None
    assert placed.box == centred(*WIDE)


def test_charts_inserted_in_a_row_do_not_hide_each_other() -> None:
    charts: list[Box] = []
    for _ in range(3):
        charts.append(place(*WIDE, (), charts).box)
    middle = centred(*WIDE)
    assert [(c.x - middle.x, c.y - middle.y) for c in charts] == [(0, 0), (500, 500), (1000, 1000)]


def test_a_chart_elsewhere_does_not_move_the_new_one() -> None:
    middle = centred(*WIDE)
    chart = Box(middle.x + 201, middle.y, middle.width, middle.height)
    assert place(*WIDE, (), (chart,)).box == middle
    assert place(*WIDE, (), (Box(middle.x + 200, middle.y, 1, 1),)).box != middle


@pytest.mark.parametrize("slide", SLIDES)
def test_many_charts_never_leave_the_slide(slide: tuple[int, int]) -> None:
    charts: list[Box] = []
    for _ in range(20):
        box = place(*slide, (), charts).box
        assert 0 <= box.x <= slide[0] - box.width
        assert 0 <= box.y <= slide[1] - box.height
        charts.append(box)
    assert charts[-1] == charts[-2]  # it stays at the last position


@pytest.mark.parametrize("kind", ChartKind.__args__)  # type: ignore[attr-defined]
def test_every_kind_has_a_sample(kind: ChartKind) -> None:
    assert SAMPLES[kind]().kind == kind
