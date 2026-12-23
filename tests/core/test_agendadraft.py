"""What the agenda dialog changes before anything in the presentation does."""

import itertools
from dataclasses import replace

import pytest

from librecharts.core import agendadraft
from librecharts.core.agenda import MAIN, AgendaError, Chapter, Slide
from librecharts.core.agendadraft import Draft, Edit

A, B, C, D = (letter * 12 for letter in "abcd")


def chapter(chapter_id: str, level: int = 1, title: str = "") -> Chapter:
    return Chapter(chapter_id, title or chapter_id[0], level)


def draft(*chapters: Chapter, count: int = 10, **slides: object) -> Draft:
    """``chapters`` in a presentation of ``count`` slides with the main slide on page index 1 and
    dividers ``a=3`` on page index 3. A chapter can start on every other slide but the first."""
    pages = {"a": A, "b": B, "c": C, "d": D}
    dividers = [Slide(page, pages[key]) for key, page in slides.items() if isinstance(page, int)]
    ordered = tuple(sorted((Slide(1, MAIN), *dividers), key=lambda s: s.index))
    taken = {s.index for s in ordered}
    starts = tuple(index + 1 for index in range(1, count) if index not in taken)
    return Draft(chapters, ordered, starts)


def outline(found: Draft) -> str:
    return " ".join(("." if c.level > 1 else "") + c.title for c in found.chapters)


# 1: a (a.1), 2: b (b.1), 3: c
LIST = (chapter(A), chapter("1" * 12, 2), chapter(B), chapter("2" * 12, 2), chapter(C))


def ids():
    counter = itertools.count()
    return lambda: f"{next(counter):012d}"


def test_a_new_chapter_goes_behind_the_selected_one_on_its_level() -> None:
    start = draft(*LIST)

    behind_chapter, at = agendadraft.add(start, 0, "n", ids())
    assert (outline(behind_chapter), at) == ("a .1 n b .2 c", 2)

    behind_sub, at = agendadraft.add(start, 1, "n", ids())
    assert (outline(behind_sub), at) == ("a .1 .n b .2 c", 2)

    at_end, at = agendadraft.add(start, None, "n", ids())
    assert (outline(at_end), at) == ("a .1 b .2 c n", 5)


def test_a_chapter_moves_with_its_subchapters() -> None:
    start = draft(*LIST)

    up, at = agendadraft.move(start, 2, -1)
    assert (outline(up), at) == ("b .2 a .1 c", 0)

    down, at = agendadraft.move(start, 0, 1)
    assert (outline(down), at) == ("b .2 a .1 c", 2)

    assert agendadraft.move(start, 0, -1) == (start, 0)
    assert agendadraft.move(start, 4, 1) == (start, 4)


def test_a_subchapter_moves_by_one_line_and_the_first_line_is_a_chapter() -> None:
    start = draft(*LIST)

    down, at = agendadraft.move(start, 1, 1)
    assert (outline(down), at) == ("a b .1 .2 c", 2)

    up, at = agendadraft.move(start, 1, -1)
    assert (outline(up), at) == ("1 a b .2 c", 0)

    assert agendadraft.move(draft(chapter(A), chapter(B, 2)), 1, 1)[1] == 1


def test_levels_rename_and_delete() -> None:
    start = draft(*LIST)

    assert outline(agendadraft.set_level(start, 4, 2)) == "a .1 b .2 .c"
    assert outline(agendadraft.set_level(start, 0, 2)) == "a .1 b .2 c"
    assert outline(agendadraft.rename(start, 2, "B")) == "a .1 B .2 c"
    assert outline(agendadraft.delete(start, 0)) == "1 b .2 c"
    assert agendadraft.delete(start, 0).removed == frozenset()  # it had no divider


def test_dividers_are_placed_before_any_slide() -> None:
    start = draft(*LIST)

    placed = agendadraft.place(agendadraft.place(start, C, 8), A, 3)

    plan = agendadraft.planned(placed)
    assert agendadraft.dividers(placed) == {A: 3, C: 9}
    assert (plan.numbers[3], plan.numbers[8], plan.numbers[10]) == (4, 10, 12)
    assert agendadraft.result(placed) == Edit(LIST, (), ((C, 8), (A, 3)))
    assert agendadraft.place(start, A, 1) == start  # no chapter starts on the first slide
    assert agendadraft.place(start, A, 2) == start  # the agenda slide


def test_dividers_before_the_same_slide_stand_in_the_order_of_the_list() -> None:
    start = draft(*LIST)

    either = agendadraft.place(agendadraft.place(start, B, 5), A, 5)

    assert agendadraft.dividers(either) == {A: 5, B: 6}
    swapped, _ = agendadraft.move(either, 0, 1)  # the list changes, the dividers follow
    assert agendadraft.dividers(swapped) == {B: 5, A: 6}


def test_a_new_divider_goes_before_an_existing_one_of_a_later_chapter() -> None:
    start = draft(*LIST, c=4)  # chapter c starts before what is now slide 6

    placed = agendadraft.place(start, A, 6)

    assert agendadraft.dividers(placed) == {A: 5, C: 6}


def test_removing_and_moving_dividers_shifts_the_slides_behind() -> None:
    start = draft(*LIST, a=2, b=4)  # dividers are slides 3 and 5

    removed = agendadraft.unplace(start, A)
    assert agendadraft.dividers(removed) == {B: 4}
    assert agendadraft.planned(removed).numbers[10] == 9

    moved = agendadraft.place(start, A, 8)
    assert agendadraft.dividers(moved) == {B: 4, A: 7}
    assert (moved.removed, moved.placed) == ({A}, ((A, 8),))

    assert agendadraft.place(start, A, 4) == start  # it stands before that slide already
    assert agendadraft.unplace(agendadraft.place(draft(*LIST), C, 4), C) == draft(*LIST)
    assert agendadraft.unplace(start, C) == start


def test_a_divider_with_own_content_stays_as_a_slide() -> None:
    start = draft(*LIST, a=2, b=4)
    start = replace(start, own=frozenset({A}))

    removed = agendadraft.unplace(start, A)

    assert agendadraft.dividers(removed) == {B: 5}
    assert agendadraft.planned(removed).numbers[10] == 10
    assert agendadraft.place(start, A, 4) == start  # no copy before the very next slide

    gone = agendadraft.delete(start, 0)
    assert gone.removed == {A}
    assert agendadraft.dividers(gone) == {B: 5}


def test_without_an_agenda_the_main_slide_counts_too() -> None:
    start = Draft(LIST, (), starts=(3, 4, 5), main=2)

    placed = agendadraft.place(start, A, 3)

    assert agendadraft.planned(placed).slides == (Slide(2, MAIN), Slide(3, A))
    assert agendadraft.planned(placed).numbers == {3: 5, 4: 6, 5: 7}


def test_dividers_in_another_order_than_the_list_are_found() -> None:
    assert agendadraft.out_of_order(draft(*LIST, a=2, b=4, c=6)) == frozenset()
    assert agendadraft.out_of_order(draft(*LIST, a=6, b=2, c=4)) == {B, C}


def test_an_edit_replays_to_the_same_draft_and_survives_the_command_arguments() -> None:
    start = draft(*LIST, a=2, b=4)
    changed = agendadraft.delete(start, 4)
    changed = agendadraft.rename(changed, 0, "Märkte & Co = 100%")
    changed = agendadraft.place(agendadraft.place(changed, "1" * 12, 9), A, 9)

    edit = agendadraft.from_query(agendadraft.to_query(agendadraft.result(changed, show=A)))

    assert edit == agendadraft.result(changed, show=A)
    replayed = agendadraft.replay(start, edit, deleted=(C,))
    assert agendadraft.planned(replayed) == agendadraft.planned(changed)
    assert replayed.chapters == changed.chapters


def test_replay_reads_titles_as_the_agenda_slide_would() -> None:
    start = draft(chapter(A))
    edit = Edit((chapter(A, 2, "1. Market"), chapter(B, 1, "  ")))

    found = agendadraft.replay(start, edit).chapters

    assert [(c.title, c.level) for c in found] == [("Market", 1), ("", 1)]


@pytest.mark.parametrize(
    "query",
    [
        "",
        "edit=nonsense",
        "edit=[]",
        'edit={"chapters":[["a",1]]}',
        'edit={"chapters":[["a",1,"x"],["a",1,"y"]]}',
    ],
)
def test_broken_command_arguments_are_refused(query: str) -> None:
    with pytest.raises(AgendaError):
        agendadraft.from_query(query)
