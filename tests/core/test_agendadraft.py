"""What the agenda dialog changes before anything in the presentation does."""

import itertools

import pytest

from librecharts.core import agendadraft
from librecharts.core.agenda import MAIN, AgendaError, Chapter, Slide
from librecharts.core.agendadraft import Draft, Edit

A, B, C, D = (letter * 12 for letter in "abcd")


def chapter(chapter_id: str, level: int = 1, title: str = "") -> Chapter:
    return Chapter(chapter_id, title or chapter_id[0], level)


def draft(*chapters: Chapter, current: int | None = None, **slides: object) -> Draft:
    """``chapters`` behind a main slide at page 1, with dividers ``a=3`` at page 3."""
    pages = {"a": A, "b": B, "c": C, "d": D}
    dividers = [Slide(page, pages[key]) for key, page in slides.items() if isinstance(page, int)]
    ordered = tuple(sorted((Slide(1, MAIN), *dividers), key=lambda s: s.index))
    return Draft(chapters, ordered, current)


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


def test_a_divider_is_placed_before_the_current_slide() -> None:
    start = draft(*LIST, current=4)

    placed = agendadraft.place(agendadraft.place(start, A), B)

    assert agendadraft.dividers(placed) == {A: 5, B: 6}
    assert placed.current == 6
    assert placed.placed == (A, B)
    assert agendadraft.result(placed) == Edit(LIST, (), (A, B))
    assert agendadraft.place(draft(*LIST), A) == draft(*LIST)  # no slide to start on


def test_removing_and_moving_dividers_shifts_the_slides_behind() -> None:
    start = draft(*LIST, current=6, a=2, b=4)

    removed = agendadraft.unplace(start, A)
    assert agendadraft.dividers(removed) == {B: 4}
    assert (removed.current, removed.removed) == (5, {A})

    moved = agendadraft.place(start, A)
    assert agendadraft.dividers(moved) == {B: 4, A: 6}
    assert (moved.current, moved.removed, moved.placed) == (6, {A}, (A,))

    taken_back = agendadraft.unplace(agendadraft.place(draft(*LIST, current=4), C), C)
    assert taken_back == draft(*LIST, current=4)
    assert agendadraft.unplace(start, C) == start


def test_a_divider_with_own_content_stays_as_a_slide() -> None:
    start = draft(*LIST, current=6, a=2, b=4)
    start = Draft(start.chapters, start.slides, start.current, own=frozenset({A}))

    removed = agendadraft.unplace(start, A)

    assert agendadraft.dividers(removed) == {B: 5}
    assert removed.current == 6

    gone = agendadraft.delete(start, 0)
    assert gone.removed == {A}
    assert agendadraft.dividers(gone) == {B: 5}


def test_dividers_in_another_order_than_the_list_are_found() -> None:
    assert agendadraft.out_of_order(draft(*LIST, a=2, b=4, c=6)) == frozenset()
    assert agendadraft.out_of_order(draft(*LIST, a=6, b=2, c=4)) == {B, C}


def test_an_edit_replays_to_the_same_draft_and_survives_the_command_arguments() -> None:
    start = draft(*LIST, current=6, a=2, b=4)
    changed = agendadraft.delete(start, 4)
    changed = agendadraft.rename(changed, 0, "Märkte & Co = 100%")
    changed = agendadraft.place(agendadraft.place(changed, "1" * 12), A)

    edit = agendadraft.from_query(agendadraft.to_query(agendadraft.result(changed)))

    assert edit == agendadraft.result(changed)
    assert agendadraft.replay(start, edit, deleted=(C,)) == changed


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
