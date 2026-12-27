"""The agenda: its chapters, the slides that show them and what a command changes (ADR 0022).

An agenda is a *main slide* listing the chapters and, before every chapter, a *divider*: a slide
with the same list and that chapter highlighted. Impress has no slide ids that survive PPTX and
cannot move slides through the API, so:

- agenda slides are found by the name of their list shape: ``librecharts-agenda`` on the main
  slide, ``librecharts-agenda:<chapter id>`` on a divider (only exact names; a slide the user
  duplicates gets a renamed copy and is left alone);
- a divider is where its chapter starts; LibreCharts never moves slides, the user moves a chapter
  with its divider in the slide sorter;
- the titles are edited on the main slide, one paragraph per chapter, and stored with their
  chapter ids as JSON in the document property ``librecharts:agenda``;
- there are two levels: a line that starts with a tab or is numbered ``N.M`` is a subchapter of
  the chapter above it. A divider lists the subchapters of its own chapter only;
- behind each title the lists show the slide number of its chapter's divider, written by every
  command and when the presentation is saved (``1<tab>Title<tab>5``); the number is a link to
  that slide.

Pure Python, no UNO: ``lo/agenda.py`` finds the agenda slides, asks this module what to change
and carries it out.
"""

from __future__ import annotations

import difflib
import json
import re
import uuid
from bisect import bisect_left
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import cast

from librecharts.core import style

MAIN_NAME = "librecharts-agenda"
MAIN = ""  # the role of the main slide; a divider's role is its chapter id
AGENDA_VERSION = 2  # 2 added the level of subchapters
PLACEHOLDERS = 3  # chapters of a new agenda
MUTED_SHARE = 0.5  # how far the other chapters on a divider fade towards the background
MIN_CONTRAST = 3.0  # WCAG contrast ratio for large text; a weaker palette colour is no accent
RENAMED = 0.6  # similarity of two titles that makes one a rename of the other, wherever it is

_ID = re.compile(r"[0-9a-f]{12}")
_DIVIDER = re.compile(re.escape(MAIN_NAME) + r":(?P<id>[0-9a-f]{12})")
# The number LibreCharts writes in front of a title ("1<tab>", "1.2<tab>"), or one typed as "1."
# or "1)". "2.5 million" stays a title.
_NUMBER = re.compile(r"(?P<sub>\d+\.\d+)(?:[.)]?\t|[.)]\s)\s*|\d+[.)]?\t\s*|\d+[.)]\s+")
# The page number LibreCharts writes behind a title ("<tab>5").
_PAGE = re.compile(r"\t\s*(?P<number>\d+)$")


class AgendaError(ValueError):
    """The stored agenda is malformed or from a newer LibreCharts, or a command cannot run."""


@dataclass(frozen=True, slots=True)
class Chapter:
    id: str
    title: str
    level: int = 1  # 2: a subchapter


@dataclass(frozen=True, slots=True)
class Entry:
    """A title as the main list shows it, with its level."""

    title: str
    level: int = 1


@dataclass(frozen=True, slots=True)
class Agenda:
    """The chapters in the order of the main slide's list."""

    chapters: tuple[Chapter, ...] = ()

    def ids(self) -> tuple[str, ...]:
        return tuple(chapter.id for chapter in self.chapters)


@dataclass(frozen=True, slots=True)
class Slide:
    """An agenda slide: its page index in the presentation and its role (``MAIN`` or the id of
    the chapter it starts)."""

    index: int
    role: str


@dataclass(frozen=True, slots=True)
class Outcome:
    """The agenda and its slides (ascending by index) after a command."""

    agenda: Agenda
    slides: tuple[Slide, ...]


@dataclass(frozen=True, slots=True)
class Line:
    """One paragraph of an agenda list."""

    text: str
    color: int
    bold: bool = False
    level: int = 1


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def shape_name(role: str) -> str:
    """The name of the list shape of an agenda slide with ``role``."""
    return MAIN_NAME if role == MAIN else f"{MAIN_NAME}:{role}"


def role(name: str) -> str | None:
    """``MAIN`` for the main slide's list, the chapter id for a divider's, else ``None``."""
    if name == MAIN_NAME:
        return MAIN
    match = _DIVIDER.fullmatch(name)
    return None if match is None else match["id"]


def entry(paragraph: str, indented: bool = False) -> Entry | None:
    """The title and level of one line of the main list, without the number in front and the page
    number behind; ``None`` for an empty line.

    A line is a subchapter if it starts with a tab or blank, or is numbered ``N.M``. A line
    without a number is one too if its paragraph is ``indented`` like one: a new line after a
    subchapter stays on its level.
    """
    title = paragraph.strip()
    number = _NUMBER.match(title)
    if number is not None:
        title = title[number.end() :].strip()
    title = _PAGE.sub("", title).strip()
    if not title:
        return None
    sub = paragraph[:1].isspace() or (indented if number is None else number["sub"] is not None)
    return Entry(title, 2 if sub else 1)


def parse_entries(text: str) -> tuple[Entry, ...]:
    """The chapters in the text of the main slide's list, one per non-empty line. The first one
    has no chapter above it and is never a subchapter."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return levelled(found for line in lines if (found := entry(line)) is not None)


def levelled(entries: Iterable[Entry]) -> tuple[Entry, ...]:
    """``entries`` with the first one a chapter."""
    found = tuple(entries)
    return (Entry(found[0].title), *found[1:]) if found else ()


def parse_titles(text: str) -> tuple[str, ...]:
    """The titles of :func:`parse_entries`."""
    return tuple(found.title for found in parse_entries(text))


def page_behind(line: str) -> int | None:
    """The page number LibreCharts wrote behind the title of ``line``, if there is one."""
    found = _PAGE.search(line.rstrip())
    return None if found is None else int(found["number"])


def chapter_pages(
    agenda: Agenda, lines: Sequence[str], pages: Mapping[str, int]
) -> dict[int, int | None]:
    """The page every line of an agenda list should show, by line index: that of its chapter's
    divider, ``None`` without one. A line belongs to the chapter with its number and title; a line
    that was typed or changed since the last update belongs to none and is left out."""
    known = {
        (number, chapter.title): chapter.id
        for number, chapter in zip(numbers(agenda), agenda.chapters, strict=True)
    }
    found: dict[int, int | None] = {}
    for index, line in enumerate(lines):
        number = line.partition("\t")[0].strip().rstrip(".)")
        entry_ = entry(line)
        if entry_ is not None and (chapter_id := known.get((number, entry_.title))) is not None:
            found[index] = pages.get(chapter_id)
    return found


def numbers(agenda: Agenda) -> tuple[str, ...]:
    """The number of every chapter: "1", "1.1", "1.2", "2"."""
    found: list[str] = []
    main = sub = 0
    for chapter in agenda.chapters:
        if chapter.level == 1:
            main, sub = main + 1, 0
            found.append(str(main))
        else:
            sub += 1
            found.append(f"{main}.{sub}")
    return tuple(found)


def parents(agenda: Agenda) -> dict[str, str]:
    """The chapter (level 1) every chapter id belongs to; a chapter belongs to itself."""
    found: dict[str, str] = {}
    main = ""
    for chapter in agenda.chapters:
        if chapter.level == 1 or not main:
            main = chapter.id
        found[chapter.id] = main
    return found


def reconcile(
    agenda: Agenda,
    titles: Sequence[str],
    make_id: Callable[[], str] = new_id,
    levels: Sequence[int] = (),
) -> Agenda:
    """The chapters after the main slide's list was edited to ``titles`` on ``levels`` (1 where
    none is given).

    A title that is still there keeps its chapter, also if it moved. A new title is a renamed
    chapter only if it stands between the same kept chapters as that one, or reads much like it;
    where several could be it, the most similar one wins. Other titles are new chapters, and
    chapters left over were deleted.
    """
    wanted = tuple(levels) or (1,) * len(titles)
    matched = _match(agenda.chapters, titles)
    return Agenda(
        tuple(
            Chapter(
                agenda.chapters[matched[j]].id if j in matched else make_id(),
                title,
                wanted[j] if j else 1,
            )
            for j, title in enumerate(titles)
        )
    )


def _match(chapters: Sequence[Chapter], titles: Sequence[str]) -> dict[int, int]:
    """The index in ``chapters`` of every title (by its index) that keeps a chapter."""
    matched: dict[int, int] = {}
    free = list(range(len(chapters)))
    for j, title in enumerate(titles):
        found = next((i for i in free if chapters[i].title == title), None)
        if found is not None:
            matched[j] = found
            free.remove(found)
    kept = set(matched.values())
    new_anchors = [chapters[matched[j]].id if j in matched else None for j in range(len(titles))]
    old_anchors = [c.id if i in kept else None for i, c in enumerate(chapters)]
    candidates: list[tuple[bool, float, int, int, int]] = []
    for j, title in enumerate(titles):
        if j in matched:
            continue
        for i in free:
            elsewhere = _gap(new_anchors, j) != _gap(old_anchors, i)
            likeness = difflib.SequenceMatcher(
                None, chapters[i].title.casefold(), title.casefold()
            ).ratio()
            if not elsewhere or likeness >= RENAMED:
                candidates.append((elsewhere, -likeness, abs(i - j), j, i))
    taken: set[int] = set()
    for _, _, _, j, i in sorted(candidates):
        if j not in matched and i not in taken:
            matched[j] = i
            taken.add(i)
    return matched


def _gap(anchors: Sequence[str | None], index: int) -> tuple[str | None, str | None]:
    """The kept chapters before and after ``index``."""
    before = next((a for a in reversed(anchors[:index]) if a is not None), None)
    after = next((a for a in anchors[index + 1 :] if a is not None), None)
    return before, after


def insert_agenda(
    agenda: Agenda | None,
    slides: Sequence[Slide],
    index: int,
    placeholders: Sequence[str],
    make_id: Callable[[], str] = new_id,
) -> Outcome:
    """The command "Insert agenda" after the slide at page ``index``: a main slide listing the
    stored chapters (whose main slide was deleted) or new chapters titled ``placeholders``."""
    if any(slide.role == MAIN for slide in slides):
        raise AgendaError("the presentation already has an agenda")
    if agenda is None or not agenda.chapters:
        agenda = Agenda(tuple(Chapter(make_id(), title) for title in placeholders))
    return Outcome(agenda, with_slide(slides, Slide(index + 1, MAIN)))


def update(
    agenda: Agenda,
    titles: Sequence[str],
    slides: Sequence[Slide],
    make_id: Callable[[], str] = new_id,
    keep: Collection[str] = (),
    levels: Sequence[int] = (),
) -> Outcome:
    """The command "Update agenda": the chapters of ``titles``; the dividers of deleted chapters go.

    A deleted divider in ``keep`` (the user put something on it) stays as a normal slide: it is no
    agenda slide any more, and no slide moves up for it. Dividers of chapters the stored agenda
    does not know (e.g. it was lost) stay as they are.
    """
    if not titles:
        raise AgendaError("an agenda needs at least one chapter")
    updated = reconcile(agenda, titles, make_id, levels)
    deleted = set(agenda.ids()) - set(updated.ids())
    return Outcome(updated, without_slides(slides, deleted, keep))


def start_chapter(
    agenda: Agenda,
    titles: Sequence[str],
    slides: Sequence[Slide],
    index: int,
    title: str,
    make_id: Callable[[], str] = new_id,
    keep: Collection[str] = (),
    levels: Sequence[int] = (),
) -> tuple[Outcome, str]:
    """The command "Start chapter here" on the slide at page ``index``, which is no agenda slide:
    the update, then a divider before that slide. Returns the outcome and the divider's chapter.

    The divider starts the entry listed after the one of the previous divider (the first, if
    there is none), a chapter or a subchapter. If that entry has a divider already, the next
    chapter is taken instead; if that one has a divider too, a new chapter ``title`` is inserted
    before it.
    """
    updated = update(agenda, titles, slides, make_id, keep, levels)
    roles = {slide.role for slide in updated.slides}
    removed = (s for s in slides if s.role not in roles and s.role not in keep)
    at = index - sum(1 for s in removed if s.index < index)
    if at < 1:
        raise AgendaError("a chapter cannot start on the first slide")
    ids = updated.agenda.ids()
    previous = [slide.role for slide in updated.slides if slide.index < at and slide.role in ids]
    chapters = list(updated.agenda.chapters)
    position = ids.index(previous[-1]) + 1 if previous else 0
    if position < len(chapters) and chapters[position].id in roles:  # taken: the next chapter
        position = next(
            (i for i in range(position, len(chapters)) if chapters[i].level == 1), len(chapters)
        )
    if position < len(chapters) and chapters[position].id not in roles:
        chapter_id = chapters[position].id
    else:
        chapter_id = make_id()
        chapters.insert(position, Chapter(chapter_id, title))
    outcome = Outcome(Agenda(tuple(chapters)), with_slide(updated.slides, Slide(at, chapter_id)))
    return outcome, chapter_id


def changes(
    current: Sequence[Slide], target: Sequence[Slide], moved: Collection[str] = ()
) -> tuple[tuple[int, ...], tuple[Slide, ...]]:
    """What turns the agenda slides ``current`` into ``target``: the page indices to remove
    (descending, so each stays valid) and the slides to insert (ascending, each at its index).
    A role in both keeps its slide where it is, unless it is in ``moved``."""
    wanted = {slide.role for slide in target}.difference(moved)
    present = {slide.role for slide in current}.difference(moved)
    remove = sorted((s.index for s in current if s.role not in wanted), reverse=True)
    insert = sorted((s for s in target if s.role not in present), key=lambda s: s.index)
    return tuple(remove), tuple(insert)


def planned_slides(after: int, dividers: Sequence[tuple[str, int]]) -> tuple[Slide, ...]:
    """The agenda slides of a presentation that gets its agenda at once: the main slide behind
    slide ``after`` (from 1) and, for every (chapter id, slide number) of ``dividers``, a divider
    before that slide. Both count the slides as they are without the agenda; the numbers must not
    decrease and lie behind ``after``."""
    found = [Slide(after, MAIN)]
    found += [
        Slide(number + behind, chapter_id) for behind, (chapter_id, number) in enumerate(dividers)
    ]
    return tuple(found)


def page_numbers(slides: Sequence[Slide]) -> dict[str, int]:
    """The slide number (counted from 1) of every divider by its chapter id."""
    return {slide.role: slide.index + 1 for slide in slides if slide.role != MAIN}


def lines(
    agenda: Agenda,
    scheme: style.Scheme,
    current: str = MAIN,
    pages: Mapping[str, int] | None = None,
) -> tuple[Line, ...]:
    """The numbered list of the main slide, or of the divider of chapter ``current``. A chapter in
    ``pages`` ends with its page number behind a tab.

    A divider lists all chapters, but subchapters only of the current one. The current entry is
    bold in the accent colour, the chapter of a current subchapter plain, the others muted.
    """
    pages = pages or {}
    parent = parents(agenda)
    highlight, muted = accent(scheme), style.mix(scheme.text, scheme.background, MUTED_SHARE)
    found: list[Line] = []
    for number, chapter in zip(numbers(agenda), agenda.chapters, strict=True):
        if current != MAIN and chapter.level > 1 and parent[chapter.id] != parent.get(current):
            continue
        page = pages.get(chapter.id)
        entry = f"{number}\t{chapter.title}" + ("" if page is None else f"\t{page}")
        if current == MAIN or chapter.id == parent.get(current) != current:
            found.append(Line(entry, scheme.text, level=chapter.level))
        elif chapter.id == current:
            found.append(Line(entry, highlight, True, chapter.level))
        else:
            found.append(Line(entry, muted, level=chapter.level))
    return tuple(found)


def accent(scheme: style.Scheme) -> int:
    """The palette colour that stands out most against the background; the text colour if none
    is readable as large text."""
    best = max(scheme.palette, key=lambda colour: _contrast(colour, scheme.background))
    return best if _contrast(best, scheme.background) >= MIN_CONTRAST else scheme.text


def _contrast(first: int, second: int) -> float:
    darker, lighter = sorted((style.luminance(first), style.luminance(second)))
    return (lighter + 0.05) / (darker + 0.05)


def with_slide(slides: Sequence[Slide], new: Slide) -> tuple[Slide, ...]:
    """``slides`` after inserting ``new`` at its index: the slides from there on move down."""
    moved = [Slide(s.index + 1, s.role) if s.index >= new.index else s for s in slides]
    return tuple(sorted((*moved, new), key=lambda s: s.index))


def without_slides(
    slides: Sequence[Slide], roles: set[str], keep: Collection[str]
) -> tuple[Slide, ...]:
    """The agenda slides without those of ``roles``; the slides after a removed one move up,
    which the ones in ``keep`` are not."""
    removed = sorted(s.index for s in slides if s.role in roles and s.role not in keep)
    return tuple(
        Slide(s.index - bisect_left(removed, s.index), s.role)
        for s in sorted(slides, key=lambda s: s.index)
        if s.role not in roles
    )


def to_json(agenda: Agenda) -> str:
    """Serialize ``agenda`` for the document property."""
    return json.dumps(
        {
            "v": AGENDA_VERSION,
            "chapters": [{"id": c.id, "title": c.title, "level": c.level} for c in agenda.chapters],
        },
        separators=(",", ":"),
        ensure_ascii=False,
    )


def from_json(text: str) -> Agenda:
    """Parse an agenda written by :func:`to_json`; ``AgendaError`` if it is malformed or newer."""
    try:
        raw: object = json.loads(text)
    except ValueError as exc:
        raise AgendaError(f"invalid JSON: {exc}") from exc
    if not isinstance(raw, dict):
        raise AgendaError("an agenda must be a JSON object")
    data = cast("dict[str, object]", raw)
    version = data.get("v")
    if isinstance(version, bool) or not isinstance(version, int) or version < 1:
        raise AgendaError("missing or invalid agenda version 'v'")
    if version > AGENDA_VERSION:
        raise AgendaError(
            f"agenda saved by a newer LibreCharts (version {version}, supported {AGENDA_VERSION})"
        )
    items = data.get("chapters")
    if not isinstance(items, list):
        raise AgendaError("the chapters must be a list")
    chapters: list[Chapter] = []
    for item in cast("list[object]", items):
        if not isinstance(item, dict):
            raise AgendaError("a chapter must be a JSON object")
        fields = cast("dict[str, object]", item)
        chapter_id, title = fields.get("id"), fields.get("title")
        if not isinstance(chapter_id, str) or _ID.fullmatch(chapter_id) is None:
            raise AgendaError(f"invalid chapter id: {chapter_id!r}")
        if not isinstance(title, str):
            raise AgendaError("a chapter title must be a string")
        level = fields.get("level") if version > 1 else 1
        if isinstance(level, bool) or level not in (1, 2):
            raise AgendaError(f"invalid chapter level: {level!r}")
        chapters.append(Chapter(chapter_id, title, int(cast("int", level))))
    if len({c.id for c in chapters}) != len(chapters):
        raise AgendaError("chapter ids must be unique")
    return Agenda(tuple(chapters))
