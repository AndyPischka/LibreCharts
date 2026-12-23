"""What the agenda dialog changes, before anything in the presentation does (ADR 0022).

A :class:`Draft` holds the chapters and the agenda slides as they will be. The dialog edits it step
by step; what it hands over is an :class:`Edit`, which :func:`replay` applies to a draft of the
presentation again. Chapters are known by their id here, so a rename is never guessed.

Pure Python, no UNO.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import cast
from urllib.parse import parse_qs, urlencode

from librecharts.core.agenda import (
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
    """``slides`` are the agenda slides as they will be and ``current`` the page index the slide
    the user is on will have; ``None`` if no chapter can start there. ``own`` are the chapters
    whose dividers hold content of the user. ``placed`` got a divider before the current slide,
    in that order; the dividers of ``removed`` go from where they are now."""

    chapters: tuple[Chapter, ...]
    slides: tuple[Slide, ...]
    current: int | None = None
    own: frozenset[str] = frozenset()
    placed: tuple[str, ...] = ()
    removed: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class Edit:
    """What the dialog hands over: the chapters, and which dividers to remove and to place."""

    chapters: tuple[Chapter, ...]
    remove: tuple[str, ...] = ()
    place: tuple[str, ...] = ()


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


def place(draft: Draft, chapter_id: str) -> Draft:
    """A divider of the chapter before the current slide, instead of the one it has."""
    draft = unplace(draft, chapter_id)
    if draft.current is None:
        return draft
    return replace(
        draft,
        slides=with_slide(draft.slides, Slide(draft.current, chapter_id)),
        current=draft.current + 1,
        placed=(*draft.placed, chapter_id),
    )


def unplace(draft: Draft, chapter_id: str) -> Draft:
    """Without the chapter's divider. One with content of the user stays as a normal slide."""
    at = next((s.index for s in draft.slides if s.role == chapter_id), None)
    if at is None:
        return draft
    new = chapter_id in draft.placed
    kept = chapter_id in draft.own and not new
    current = draft.current
    if current is not None and not kept and at < current:
        current -= 1
    return replace(
        draft,
        slides=without_slides(draft.slides, {chapter_id}, {chapter_id} if kept else ()),
        current=current,
        placed=tuple(p for p in draft.placed if p != chapter_id),
        removed=draft.removed if new else draft.removed | {chapter_id},
    )


def dividers(draft: Draft) -> dict[str, int]:
    """The slide number (from 1) every divider will have, by chapter id."""
    return page_numbers(draft.slides)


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


def result(draft: Draft) -> Edit:
    """What turns the presentation's draft into ``draft``."""
    return Edit(draft.chapters, tuple(sorted(draft.removed)), draft.placed)


def replay(draft: Draft, edit: Edit, deleted: Sequence[str] = ()) -> Draft:
    """``draft`` after ``edit``; the dividers of the chapters ``deleted`` by it go too."""
    for chapter_id in (*deleted, *edit.remove):
        draft = unplace(draft, chapter_id)
    for chapter_id in edit.place:
        draft = place(draft, chapter_id)
    return _with_chapters(draft, [_titled(chapter) for chapter in edit.chapters])


def to_query(edit: Edit) -> str:
    """``edit`` as the arguments of ``org.librecharts:EditAgenda``."""
    data = {
        "chapters": [[c.id, c.level, c.title] for c in edit.chapters],
        "remove": list(edit.remove),
        "place": list(edit.place),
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
        place_ = tuple(str(i) for i in cast("list[object]", data.get("place", [])))
    except (KeyError, TypeError, ValueError) as exc:
        raise AgendaError(f"invalid agenda edit: {exc}") from exc
    if len({c.id for c in chapters}) != len(chapters):
        raise AgendaError("chapter ids must be unique")
    return Edit(chapters, remove, place_)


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
