"""What the agenda dialog changes, before anything in the presentation does (ADR 0022).

A :class:`Draft` holds the chapters and which dividers go or come; where every slide ends up is
worked out from that (:func:`planned`). The dialog edits the draft step by step; what it hands over
is an :class:`Edit`, which :func:`replay` applies to a draft of the presentation again. Chapters are
known by their id here, so a rename is never guessed. Slides are named by their number as the
presentation has them now.

Pure Python, no UNO.
"""

from __future__ import annotations

import json
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import cast
from urllib.parse import parse_qs, urlencode

from librecharts.core.agenda import (
    MAIN,
    AgendaError,
    Chapter,
    Slide,
    entry,
    new_id,
    page_numbers,
    with_slide,
    without_slides,
)


@dataclass(frozen=True, slots=True)
class Draft:
    """``slides`` are the agenda slides of the presentation now and ``starts`` the numbers of the
    slides a chapter can start on. ``current`` is the slide the user is on. ``main`` is the slide
    a new main slide goes behind, ``None`` if there is one already. ``own`` are the chapters whose
    dividers hold content of the user. ``placed`` are (chapter, slide number) for new dividers;
    those of ``removed`` go from where they are now."""

    chapters: tuple[Chapter, ...]
    slides: tuple[Slide, ...]
    starts: tuple[int, ...] = ()
    current: int | None = None
    main: int | None = None
    own: frozenset[str] = frozenset()
    placed: tuple[tuple[str, int], ...] = ()
    removed: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class Edit:
    """What the dialog hands over: the chapters, which dividers to remove and to place, and the
    chapter whose divider to show afterwards."""

    chapters: tuple[Chapter, ...]
    remove: tuple[str, ...] = ()
    place: tuple[tuple[str, int], ...] = ()
    show: str = ""


@dataclass(frozen=True, slots=True)
class Plan:
    """The presentation after a draft: its agenda slides, and the new number of every slide of
    ``Draft.starts``."""

    slides: tuple[Slide, ...]
    numbers: Mapping[int, int]


def add(
    draft: Draft, index: int | None, title: str, make_id: Callable[[], str] = new_id
) -> tuple[Draft, int]:
    """A new chapter behind the one at ``index`` (at the end if ``None``), on its level; behind a
    chapter its subchapters come first. Returns the draft and where the new chapter is."""
    if index is None:
        at, level = len(draft.chapters), 1
    else:
        level = draft.chapters[index].level
        at = _end(draft.chapters, index) if level == 1 else index + 1
    chapters = list(draft.chapters)
    chapters.insert(at, Chapter(make_id(), title, level))
    return _with_chapters(draft, chapters), at


def rename(draft: Draft, index: int, title: str) -> Draft:
    chapters = list(draft.chapters)
    chapters[index] = replace(chapters[index], title=title)
    return _with_chapters(draft, chapters)


def delete(draft: Draft, index: int) -> Draft:
    """Without the chapter at ``index`` and its divider. Its subchapters stay."""
    draft = unplace(draft, draft.chapters[index].id)
    return _with_chapters(draft, [c for i, c in enumerate(draft.chapters) if i != index])


def move(draft: Draft, index: int, step: int) -> tuple[Draft, int]:
    """The chapter at ``index`` one up (``step`` -1) or down (1). A chapter takes its subchapters
    along and passes the whole chapter next to it; a subchapter moves by one line. Returns the
    draft and where the chapter is now; nothing changes at the end of the list."""
    chapters = list(draft.chapters)
    if chapters[index].level > 1:
        other = index + step
        if not 0 <= other < len(chapters):
            return draft, index
        chapters[index], chapters[other] = chapters[other], chapters[index]
        return _with_chapters(draft, chapters), other
    end = _end(chapters, index)
    block = chapters[index:end]
    if step < 0:
        start = next((i for i in range(index - 1, -1, -1) if chapters[i].level == 1), None)
        if start is None:
            return draft, index
        chapters[start:end] = [*block, *chapters[start:index]]
        return _with_chapters(draft, chapters), start
    if end == len(chapters):
        return draft, index
    behind = chapters[end : _end(chapters, end)]
    chapters[index : end + len(behind)] = [*behind, *block]
    return _with_chapters(draft, chapters), index + len(behind)


def set_level(draft: Draft, index: int, level: int) -> Draft:
    """Make the chapter at ``index`` a chapter (1) or a subchapter (2); the first is a chapter."""
    chapters = list(draft.chapters)
    chapters[index] = replace(chapters[index], level=level)
    return _with_chapters(draft, chapters)


def place(draft: Draft, chapter_id: str, before: int) -> Draft:
    """A divider of the chapter before the slide that is now number ``before``, instead of the one
    it has. Nothing changes if it stands there already."""
    if before not in draft.starts:
        return draft
    wanted = replace(
        unplace(draft, chapter_id),
        placed=(*_without(draft.placed, chapter_id), (chapter_id, before)),
    )
    # compared as plain slides: a divider with content must not be copied onto its own place
    if planned(replace(wanted, own=frozenset())) == planned(replace(draft, own=frozenset())):
        return draft
    return wanted


def unplace(draft: Draft, chapter_id: str) -> Draft:
    """Without the chapter's divider. One with content of the user stays as a normal slide."""
    existing = any(slide.role == chapter_id for slide in draft.slides)
    return replace(
        draft,
        placed=_without(draft.placed, chapter_id),
        removed=draft.removed | {chapter_id} if existing else draft.removed,
    )


def planned(draft: Draft) -> Plan:
    """Where the agenda slides and the slides of ``starts`` are after ``draft``.

    Dividers placed before the same slide stand in the order of the list, also between the ones
    that are there already.
    """
    gone = sorted(s.index for s in draft.slides if s.role in draft.removed - draft.own)
    slides = without_slides(draft.slides, set(draft.removed), draft.removed & draft.own)
    order = {chapter.id: position for position, chapter in enumerate(draft.chapters)}
    new = [(number - 1, order[i], i) for i, number in draft.placed if i in order]
    if draft.main is not None:
        new.append((draft.main, -1, MAIN))  # behind slide ``main`` is before index ``main``
    inserted: list[int] = []  # the index every new slide goes before, as the slides are now
    for before, position, role_ in sorted(new):
        at = before - bisect_left(gone, before) + len(inserted)
        roles = {s.index: s.role for s in slides}
        while roles.get(at - 1) is not None and order.get(roles[at - 1], -1) > position >= 0:
            at -= 1
        slides = with_slide(slides, Slide(at, role_))
        inserted.append(before)
    numbers = {
        number: number - bisect_left(gone, number - 1) + bisect_right(inserted, number - 1)
        for number in draft.starts
    }
    return Plan(slides, numbers)


def dividers(draft: Draft) -> dict[str, int]:
    """The slide number (from 1) every divider will have, by chapter id."""
    return page_numbers(planned(draft).slides)


def out_of_order(draft: Draft) -> frozenset[str]:
    """The chapters whose divider stands before that of a chapter listed above them."""
    pages = dividers(draft)
    found: set[str] = set()
    behind = 0
    for chapter in draft.chapters:
        page = pages.get(chapter.id)
        if page is None:
            continue
        if page < behind:
            found.add(chapter.id)
        behind = max(behind, page)
    return frozenset(found)


def result(draft: Draft, show: str = "") -> Edit:
    """What turns the presentation's draft into ``draft``."""
    return Edit(draft.chapters, tuple(sorted(draft.removed)), draft.placed, show)


def replay(draft: Draft, edit: Edit, deleted: Sequence[str] = ()) -> Draft:
    """``draft`` after ``edit``; the dividers of the chapters ``deleted`` by it go too."""
    for chapter_id in (*deleted, *edit.remove):
        draft = unplace(draft, chapter_id)
    draft = _with_chapters(draft, [_titled(chapter) for chapter in edit.chapters])
    for chapter_id, before in edit.place:
        draft = place(draft, chapter_id, before)
    return draft


def to_query(edit: Edit) -> str:
    """``edit`` as the arguments of ``org.librecharts:EditAgenda``."""
    data = {
        "chapters": [[c.id, c.level, c.title] for c in edit.chapters],
        "remove": list(edit.remove),
        "place": [list(item) for item in edit.place],
        "show": edit.show,
    }
    return urlencode({"edit": json.dumps(data, separators=(",", ":"), ensure_ascii=False)})


def from_query(query: str) -> Edit:
    """Parse :func:`to_query`; ``AgendaError`` if it is malformed."""
    try:
        data = cast("dict[str, object]", json.loads(parse_qs(query)["edit"][0]))
        chapters = tuple(
            Chapter(str(chapter_id), str(title), 2 if level == 2 else 1)
            for chapter_id, level, title in cast("list[list[object]]", data["chapters"])
        )
        remove = tuple(str(i) for i in cast("list[object]", data.get("remove", [])))
        place_ = tuple(
            (str(chapter_id), int(cast("int", number)))
            for chapter_id, number in cast("list[list[object]]", data.get("place", []))
        )
        show = str(data.get("show", ""))
    except (KeyError, TypeError, ValueError) as exc:
        raise AgendaError(f"invalid agenda edit: {exc}") from exc
    if len({c.id for c in chapters}) != len(chapters):
        raise AgendaError("chapter ids must be unique")
    return Edit(chapters, remove, place_, show)


def _without(placed: tuple[tuple[str, int], ...], chapter_id: str) -> tuple[tuple[str, int], ...]:
    return tuple(item for item in placed if item[0] != chapter_id)


def _end(chapters: Sequence[Chapter], index: int) -> int:
    """Where the chapter at ``index`` ends, its subchapters included."""
    return next(
        (i for i in range(index + 1, len(chapters)) if chapters[i].level == 1), len(chapters)
    )


def _titled(chapter: Chapter) -> Chapter:
    """``chapter`` titled as the agenda slide would read it: without a number in front."""
    read = entry(chapter.title)
    return replace(chapter, title="" if read is None else read.title)


def _with_chapters(draft: Draft, chapters: Sequence[Chapter]) -> Draft:
    """``draft`` with ``chapters``, the first of which is never a subchapter."""
    found = tuple(chapters)
    if found and found[0].level != 1:
        found = (replace(found[0], level=1), *found[1:])
    return replace(draft, chapters=found)
