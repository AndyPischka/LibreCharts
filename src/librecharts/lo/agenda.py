# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""The agenda of a presentation: its main slide, dividers and their lists (ADR 0022).

``core/agenda.py`` decides what a command changes; this module finds the agenda slides, inserts
and removes slides and writes the lists. The main list is the template for the look: a command
rewrites only its numbers where it can, and the dividers take its font and colour. LibreOffice
shrinks a list that would not fit. The page numbers are links to the dividers; they are brought
up to date when the presentation is saved (``watch``).

LibreOffice records neither slides inserted through the API nor, with recording locked, removed
ones. So every command is one explicit undo action that re-applies the agenda as it was before or
after the command (``_State``). It matches slides by their role, never by page objects, which do
not come back once a slide is removed.
"""

from __future__ import annotations

import traceback
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any

import uno
import unohelper
from com.sun.star.awt import Point, Size
from com.sun.star.document import XDocumentEventListener
from com.sun.star.style import TabStop

from librecharts.core import agenda as core
from librecharts.core import agendadraft, style
from librecharts.core.agenda import MAIN, Agenda, AgendaError, Line, Slide
from librecharts.core.agendadraft import Draft, Edit
from librecharts.core.messages import text
from librecharts.lo import scheme, store, undo

TITLE_ONLY = 19  # the slide layout "Title Only" (property Layout)
TITLE_SHAPE = "com.sun.star.presentation.TitleTextShape"
NOTES_SHAPE = "com.sun.star.presentation.NotesShape"
AUTOMATIC = -1  # com.sun.star.util.Color: black or white, whatever can be read
FONT_SIZE = 20.0  # pt, the list of a new agenda
GAP = 600  # 1/100 mm between the title and the list of a new agenda
INDENT = 1000  # 1/100 mm, the titles hang behind their numbers
SUB_NUMBER = 1400  # 1/100 mm for "1.1"; subchapters start under the titles of the chapters
SPACING = 250  # 1/100 mm below every chapter
BOLD = 150.0  # com.sun.star.awt.FontWeight.BOLD
NORMAL = 100.0  # com.sun.star.awt.FontWeight.NORMAL

_TOP = uno.Enum("com.sun.star.drawing.TextVerticalAdjust", "TOP")
_LEFT = uno.Enum("com.sun.star.style.TabAlign", "LEFT")
_RIGHT = uno.Enum("com.sun.star.style.TabAlign", "RIGHT")
_SAVING = ("OnSave", "OnSaveAs", "OnCopyTo")  # sent before the document is written
_AUTOFIT = uno.Enum("com.sun.star.drawing.TextFitToSizeType", "AUTOFIT")  # shrink on overflow
_SOLID = uno.Enum("com.sun.star.drawing.FillStyle", "SOLID")
# What the user may have set on a paragraph of the main list and a rewrite keeps.
_LOOK = (
    "CharFontName",
    "CharHeight",
    "CharColor",
    "CharWeight",
    "CharPosture",
    "CharUnderline",
    "ParaBottomMargin",
)


class Refused(Exception):
    """A command cannot run; ``key`` is the message that tells the user why."""

    def __init__(self, key: str) -> None:
        super().__init__(key)
        self.key = key


@dataclass(frozen=True, slots=True)
class _Font:
    """What every divider takes from the main list."""

    name: str
    size: float
    color: int
    spacing: int  # below every chapter


@dataclass(frozen=True, slots=True)
class _State:
    """The agenda before or after a command: the stored chapters (``None``: no property), the
    agenda slides, and the main list as the user left it (``None``: written from the chapters).

    A divider with content of the user stays when its chapter loses it: bringing the presentation
    to this state takes the list from the slides of ``drop`` and gives it back to those of
    ``fill``, instead of removing and inserting them. The dividers of ``moved`` go where ``slides``
    has them. ``renames`` are (new, old) titles, so that a renamed chapter keeps its look."""

    agenda: Agenda | None
    slides: tuple[Slide, ...]
    main_text: tuple[str, ...] | None = None
    main_levels: tuple[int, ...] = ()  # the level of every paragraph of ``main_text``
    drop: frozenset[str] = frozenset()
    fill: frozenset[str] = frozenset()
    moved: frozenset[str] = frozenset()
    renames: tuple[tuple[str, str], ...] = ()


def role_of_page(page: Any) -> str | None:
    """``MAIN`` or the chapter id if ``page`` is an agenda slide, else ``None``."""
    for i in range(page.getCount()):
        role = core.role(_name(page.getByIndex(i)))
        if role is not None:
            return role
    return None


# Watched presentations by RuntimeUID.
_watchers: dict[str, _Watcher] = {}


def watch(doc: Any) -> None:
    """Bring the page numbers of ``doc``'s agenda up to date whenever it is saved (idempotent)."""
    key = str(doc.RuntimeUID)
    if key not in _watchers:
        _watchers[key] = _Watcher(key)
        doc.addDocumentEventListener(_watchers[key])


class _Watcher(unohelper.Base, XDocumentEventListener):
    def __init__(self, key: str) -> None:
        self.key = key

    def documentEventOccured(self, event: Any) -> None:  # the API's spelling
        try:
            if event.EventName in _SAVING:
                refresh(event.Source)
            elif event.EventName == "OnUnload":
                _watchers.pop(self.key, None)
        except Exception:
            # Never let an exception escape into LibreOffice's notification loop.
            traceback.print_exc()

    def disposing(self, event: Any) -> None:
        _watchers.pop(self.key, None)


def refresh(doc: Any) -> None:
    """Write the dividers' current slide numbers and links into the lists, and nothing else: what
    was typed since the last update waits for the next one. No undo step."""
    agenda = _read(doc)
    found = _find(doc)
    if agenda is None or MAIN not in found:
        return
    pages = core.page_numbers(_slides(found))
    with undo.recording_locked(doc):
        for _, _, shape in found.values():
            _renumber(doc, shape, agenda, pages)


def _renumber(doc: Any, shape: Any, agenda: Agenda, pages: dict[str, int]) -> None:
    body = shape.getText()
    paragraphs = _paragraphs(shape)
    lines = [str(paragraph.getString()) for paragraph in paragraphs]
    for index, page in core.chapter_pages(agenda, lines, pages).items():
        paragraph = paragraphs[index]
        if core.page_behind(lines[index]) == page and _linked(doc, paragraph, page):
            continue
        _unlink(body, paragraph)
        _, _, behind = _parts(str(paragraph.getString()))
        cursor = body.createTextCursorByRange(paragraph.getEnd())
        cursor.goLeft(len(behind), True)
        cursor.setString("" if page is None else f"\t{page}")
        _link_line(doc, body, paragraph)


def stored(doc: Any) -> bool:
    """Whether the presentation has an agenda; reads the property only (for the sidebar)."""
    return store.read_property(doc, store.AGENDA_PROPERTY) is not None


def insert(doc: Any, controller: Any, locale: str) -> None:
    """Insert the main agenda slide after the current slide and show it; one undo step."""
    watch(doc)
    found = _find(doc)
    if MAIN in found:
        raise Refused("agenda_exists")
    before = _State(_read(doc), _slides(found))
    placeholders = [
        text("agenda_placeholder", locale, number=str(number))
        for number in range(1, core.PLACEHOLDERS + 1)
    ]
    index = _index(doc, controller.getCurrentPage())
    outcome = core.insert_agenda(before.agenda, before.slides, index, placeholders)
    _run(doc, "Insert LibreCharts agenda", before, _State(outcome.agenda, outcome.slides), locale)
    controller.setCurrentPage(_find(doc)[MAIN][1])


def start_chapter(doc: Any, controller: Any, locale: str) -> int:
    """Insert a divider before the current slide and show it; one undo step.

    The divider starts the next chapter, or a new one (``core.start_chapter``). Returns how many
    dividers of deleted chapters stayed as normal slides.
    """
    found = _find(doc)
    if MAIN not in found:
        raise Refused("agenda_missing")
    page = controller.getCurrentPage()
    if role_of_page(page) is not None:
        raise Refused("agenda_on_agenda_slide")
    before, entries = _edited(doc, found)
    own = _with_own_content(found)
    try:
        outcome, chapter = core.start_chapter(
            before.agenda or Agenda(),
            [entry.title for entry in entries],
            before.slides,
            _index(doc, page),
            text("agenda_new_chapter", locale),
            keep=own,
            levels=[entry.level for entry in entries],
        )
    except AgendaError:
        raise Refused("agenda_first_slide") from None
    kept = _deleted(before, outcome.agenda) & own
    after = _State(outcome.agenda, outcome.slides, drop=kept)
    _run(doc, "Start LibreCharts chapter", replace(before, fill=kept), after, locale)
    controller.setCurrentPage(_find(doc)[chapter][1])
    return len(kept)


def update(doc: Any, locale: str) -> int:
    """Take the chapters from the main slide's list and rewrite every divider; dividers of deleted
    chapters are removed, unless the user put something on them. One undo step. Returns how many
    stayed as normal slides."""
    found = _find(doc)
    if MAIN not in found:
        raise Refused("agenda_missing")
    before, entries = _edited(doc, found)
    own = _with_own_content(found)
    outcome = core.update(
        before.agenda or Agenda(),
        [entry.title for entry in entries],
        before.slides,
        keep=own,
        levels=[entry.level for entry in entries],
    )
    kept = _deleted(before, outcome.agenda) & own
    after = _State(outcome.agenda, outcome.slides, drop=kept)
    _run(doc, "Update LibreCharts agenda", replace(before, fill=kept), after, locale)
    return len(kept)


def draft(doc: Any, controller: Any, locale: str) -> Draft:
    """What the agenda dialog starts from: the chapters as the main list names them now (without
    an agenda the stored ones or placeholders) and where the dividers are."""
    return _draft(doc, controller, locale)[1]


def slide_titles(doc: Any, numbers: Sequence[int]) -> dict[int, str]:
    """The first line of the title of the slides ``numbers`` (from 1), else of their first text;
    empty without any."""
    pages = doc.getDrawPages()
    return {number: _slide_title(pages.getByIndex(number - 1)) for number in numbers}


def _slide_title(page: Any) -> str:
    shapes = [page.getByIndex(i) for i in range(page.getCount())]
    title = _title(page)
    for shape in ([title] if title is not None else []) + shapes:
        if getattr(shape, "IsEmptyPresentationObject", False) or not hasattr(shape, "String"):
            continue
        lines = str(shape.String).strip().splitlines()
        if lines:
            return lines[0]
    return ""


def edit(doc: Any, controller: Any, locale: str, change: Edit) -> int:
    """Apply what the dialog changed, one undo step; without a main slide it is inserted after the
    current one. Returns how many dividers stayed as normal slides."""
    before, start = _draft(doc, controller, locale)
    deleted = sorted(set((before.agenda or Agenda()).ids()) - {c.id for c in change.chapters})
    wanted = agendadraft.replay(start, change, deleted)
    if not wanted.chapters or not all(chapter.title for chapter in wanted.chapters):
        raise Refused("agenda_empty")
    agenda = Agenda(wanted.chapters)
    kept = wanted.removed & wanted.own
    changed = wanted.placed or wanted.removed or wanted.main is not None
    if changed or agenda != before.agenda:  # else nothing to do, so no undo step either
        moved = wanted.removed.intersection(chapter_id for chapter_id, _ in wanted.placed)
        typed = {chapter.id: chapter.title for chapter in start.chapters}
        renames = tuple(
            (chapter.title, typed[chapter.id])
            for chapter in agenda.chapters
            if typed.get(chapter.id, chapter.title) != chapter.title
        )
        slides = agendadraft.planned(wanted).slides
        after = _State(agenda, slides, drop=kept, moved=moved, renames=renames)
        back = tuple((old, new) for new, old in renames)
        undone = replace(before, fill=kept, moved=moved, renames=back)
        _run(doc, "Edit LibreCharts agenda", undone, after, locale)
        if wanted.main is not None:
            controller.setCurrentPage(_find(doc)[MAIN][1])
    show(doc, controller, change.show)
    return len(kept) if changed else 0


def show(doc: Any, controller: Any, chapter_id: str) -> None:
    """Go to the divider of the chapter ``chapter_id``, if it has one."""
    found = _find(doc) if chapter_id else {}
    if chapter_id in found:
        controller.setCurrentPage(found[chapter_id][1])


def start_chapter_of(doc: Any, controller: Any, locale: str, chapter_id: str) -> int:
    """Insert the divider of the chapter ``chapter_id`` before the current slide and show it."""
    if MAIN not in _find(doc):
        raise Refused("agenda_missing")
    page = controller.getCurrentPage()
    if role_of_page(page) is not None:
        raise Refused("agenda_on_agenda_slide")
    number = _index(doc, page) + 1
    if number < 2:
        raise Refused("agenda_first_slide")
    start = draft(doc, controller, locale)
    if chapter_id not in (chapter.id for chapter in start.chapters):
        return 0  # the sidebar was behind: the chapter is gone
    change = Edit(start.chapters, place=((chapter_id, number),), show=chapter_id)
    return edit(doc, controller, locale, change)


def build(doc: Any, agenda: Agenda, slides: tuple[Slide, ...], locale: str) -> None:
    """Give a presentation without an agenda the one of a deck specification (no undo step)."""
    _apply(doc, _State(agenda, slides), locale)


def chapters(doc: Any) -> tuple[tuple[str, str, str, int | None], ...]:
    """(id, number, title, slide number of its divider) of every stored chapter; empty without a
    readable agenda."""
    try:
        agenda = _read(doc)
    except Refused:
        return ()
    if agenda is None:
        return ()
    pages = core.page_numbers(_slides(_find(doc)))
    return tuple(
        (chapter.id, number, chapter.title, pages.get(chapter.id))
        for number, chapter in zip(core.numbers(agenda), agenda.chapters, strict=True)
    )


def _draft(doc: Any, controller: Any, locale: str) -> tuple[_State, Draft]:
    """The state of the presentation before the dialog, and what the dialog starts from."""
    found = _find(doc)
    own = _with_own_content(found)
    current = _index(doc, controller.getCurrentPage()) + 1
    pages = doc.getDrawPages()
    agenda_slides = {index + 1 for index, _, _ in found.values()}
    main: int | None = None
    if MAIN in found:
        before, entries = _edited(doc, found)
        typed = core.reconcile(
            before.agenda or Agenda(),
            [entry.title for entry in entries],
            levels=[entry.level for entry in entries],
        )
    else:
        before = _State(_read(doc), _slides(found))
        main = current
        typed = before.agenda or Agenda()
        if not typed.chapters:
            typed = Agenda(
                tuple(
                    core.Chapter(core.new_id(), text("agenda_placeholder", locale, number=str(n)))
                    for n in range(1, core.PLACEHOLDERS + 1)
                )
            )
    # a chapter starts on a content slide, not the first one and behind a main slide to come
    first = 2 if main is None else main + 1
    starts = tuple(n for n in range(first, pages.getCount() + 1) if n not in agenda_slides)
    start = Draft(typed.chapters, before.slides, starts, current, main, own)
    for chapter_id in sorted(_deleted(before, typed)):  # deleted by typing: the divider goes
        start = agendadraft.unplace(start, chapter_id)
    return before, start


def _deleted(before: _State, after: Agenda) -> frozenset[str]:
    return frozenset((before.agenda or Agenda()).ids()) - set(after.ids())


def _with_own_content(found: dict[str, tuple[int, Any, Any]]) -> frozenset[str]:
    """The chapters whose dividers hold more than LibreCharts put there."""
    return frozenset(
        role for role, (_, page, _) in found.items() if role != MAIN and _has_own_content(page)
    )


def _has_own_content(page: Any) -> bool:
    """Whether the divider holds a shape besides its title and list, or speaker notes."""
    for i in range(page.getCount()):
        shape = page.getByIndex(i)
        ours = core.role(_name(shape)) is not None or shape.ShapeType == TITLE_SHAPE
        if not ours and not getattr(shape, "IsEmptyPresentationObject", False):
            return True
    notes = page.getNotesPage()
    for i in range(notes.getCount()):
        shape = notes.getByIndex(i)
        typed = shape.ShapeType == NOTES_SHAPE and not shape.IsEmptyPresentationObject
        if typed and str(shape.String).strip():
            return True
    return False


def _edited(
    doc: Any, found: dict[str, tuple[int, Any, Any]]
) -> tuple[_State, tuple[core.Entry, ...]]:
    """The state of an existing agenda before a command and the chapters on its main slide."""
    typed: list[str] = []
    levels: list[int] = []
    entries: list[core.Entry] = []
    for paragraph in _paragraphs(found[MAIN][2]):
        line = str(paragraph.getString())
        entry = core.entry(line, paragraph.ParaLeftMargin > INDENT)
        typed.append(line)
        levels.append(1 if entry is None else entry.level)
        if entry is not None:
            entries.append(entry)
    if not entries:
        raise Refused("agenda_empty")
    before = _State(_read(doc), _slides(found), tuple(typed), tuple(levels))
    return before, core.levelled(entries)


def _run(doc: Any, title: str, before: _State, after: _State, locale: str) -> None:
    watch(doc)
    _apply(doc, after, locale)
    undo.add_action(
        doc,
        title,
        undo=lambda: _apply(doc, before, locale),
        redo=lambda: _apply(doc, after, locale),
    )


def _apply(doc: Any, state: _State, locale: str) -> None:
    """Bring the property, the agenda slides and their lists to ``state``."""
    with undo.recording_locked(doc):
        if state.agenda is None:
            store.remove_property(doc, store.AGENDA_PROPERTY)
        else:
            store.write_property(doc, store.AGENDA_PROPERTY, core.to_json(state.agenda))
        pages = doc.getDrawPages()
        remove, insert = core.changes(_slides(_find(doc)), state.slides, state.moved)
        for index in remove:
            page = pages.getByIndex(index)
            if role_of_page(page) in state.drop:
                _drop_list(page)
            else:
                pages.remove(page)
        new_roles: set[str] = set()
        for slide in insert:
            if slide.role in state.fill:  # the slide is still there, only its list is gone
                _new_list(doc, pages.getByIndex(slide.index), slide.role)
                continue
            page = pages.insertNewByIndex(slide.index - 1)  # inserts after the given index
            new_roles.add(slide.role)
            if slide.role == MAIN:
                _new_main(doc, page, locale)
            else:
                _new_list(doc, page, slide.role)
        if state.agenda is not None:
            _draw(doc, state, new_roles)


def _new_main(doc: Any, page: Any, locale: str) -> None:
    """A title and an empty list below it on the new main slide ``page``, in the body text font
    and colour of its master."""
    page.Layout = TITLE_ONLY
    shape = _new_list(doc, page, MAIN)
    title = _title(page)
    if title is not None:
        title.String = text("agenda_title", locale)
        left, top = title.Position.X, title.Position.Y + title.Size.Height + GAP
        width, height = title.Size.Width, page.Height - top - title.Position.Y
    else:  # a master without a title placeholder
        left = top = GAP
        width, height = page.Width - 2 * GAP, page.Height - 2 * GAP
    shape.Position = Point(left, top)
    shape.Size = Size(width, max(height, GAP))
    families = doc.getStyleFamilies()
    master = page.MasterPage.Name
    if families.hasByName(master) and families.getByName(master).hasByName("outline1"):
        outline = families.getByName(master).getByName("outline1")
        shape.CharFontName = outline.CharFontName
        shape.CharColor = outline.CharColor
    shape.CharHeight = FONT_SIZE


def _new_list(doc: Any, page: Any, role: str) -> Any:
    shape = doc.createInstance("com.sun.star.drawing.TextShape")
    page.add(shape)
    shape.Name = core.shape_name(role)
    shape.TextAutoGrowHeight = False
    shape.TextVerticalAdjust = _TOP
    return shape


def _drop_list(page: Any) -> None:
    for i in range(page.getCount()):
        shape = page.getByIndex(i)
        if core.role(_name(shape)) is not None:
            page.remove(shape)
            return


def _draw(doc: Any, state: _State, new_roles: set[str]) -> None:
    """Write the lists of the main slide and the dividers of ``state`` with the dividers' current
    slide numbers; new dividers take the master and layout of the main slide, every divider its
    title, list position, font and colour."""
    found = _find(doc)
    if MAIN not in found or state.agenda is None:
        return
    _, main_page, main_list = found[MAIN]
    colours = scheme.load(doc)
    pages = core.page_numbers(_slides(found))
    if state.main_text is None:
        written = core.lines(state.agenda, colours, pages=pages)
        texts = [line.text for line in written]
        _write_main(doc, main_list, texts, [line.level for line in written], state.renames)
    else:
        _write_main(doc, main_list, state.main_text, state.main_levels)
    font = _font(main_list)
    background = _background(main_page, colours.background)
    color = style.text_color(background) if font.color == AUTOMATIC else font.color
    colours = replace(colours, text=color, background=background)
    title = _title(main_page)
    for chapter_id in state.agenda.ids():
        if chapter_id not in found:
            continue
        _, page, shape = found[chapter_id]
        if chapter_id in new_roles:
            page.MasterPage = main_page.MasterPage
            page.Layout = main_page.Layout
        divider_title = _title(page)
        if title is not None and divider_title is not None:
            divider_title.String = title.String
        shape.Position = main_list.Position
        shape.Size = main_list.Size
        _write_divider(doc, shape, core.lines(state.agenda, colours, chapter_id, pages), font)


def _write_main(
    doc: Any,
    shape: Any,
    lines: Sequence[str],
    levels: Sequence[int],
    renames: Sequence[tuple[str, str]] = (),
) -> None:
    """Write ``lines`` into the main list without losing what the user formatted.

    Where the titles stay the same paragraphs only what stands around them changes. Otherwise the
    list is written anew and every title keeps the look of its old paragraph.
    """
    body = shape.getText()
    for paragraph in _paragraphs(shape):
        _unlink(body, paragraph)  # a link counts as one character, its number does not
    paragraphs = _paragraphs(shape)
    old = [_parts(str(paragraph.getString())) for paragraph in paragraphs]
    new = [_parts(line) for line in lines]
    if [parts[1] for parts in old] == [parts[1] for parts in new]:
        for paragraph, (before, _, behind), wanted in zip(paragraphs, old, new, strict=True):
            if behind != wanted[2]:  # the end first: the positions before it stay valid
                cursor = body.createTextCursorByRange(paragraph.getEnd())
                cursor.goLeft(len(behind), True)
                cursor.setString(wanted[2])
            if before != wanted[0]:
                cursor = body.createTextCursorByRange(paragraph.getStart())
                cursor.goRight(len(before), True)
                cursor.setString(wanted[0])
    else:
        looks = {parts[1]: _look(p) for p, parts in zip(paragraphs, old, strict=True) if parts[1]}
        plain = next(iter(looks.values()), None)
        looks.update({new: looks[old] for new, old in renames if old in looks})
        if plain is None:  # a new list
            plain = {**(_look(paragraphs[0]) if paragraphs else {}), "ParaBottomMargin": SPACING}
        shape.String = "\n".join(lines)
        for paragraph, (_, title, _) in zip(_paragraphs(shape), new, strict=False):
            cursor = body.createTextCursorByRange(paragraph)
            for name, value in looks.get(title, plain).items():
                cursor.setPropertyValue(name, value)
    _lay_out(shape, levels)
    _link(doc, shape)


def _parts(line: str) -> tuple[str, str, str]:
    """``line`` as what stands before its title (the number), the title, and what stands behind
    it (the page number)."""
    titles = core.parse_titles(line)
    if not titles:
        return "", "", line
    title = titles[0]
    start = line.rfind(title) if line.endswith(title) else line.find(title + "\t")
    start = max(start, 0)
    return line[:start], title, line[start + len(title) :]


def _write_divider(doc: Any, shape: Any, lines: tuple[Line, ...], font: _Font) -> None:
    shape.String = "\n".join(line.text for line in lines)
    body = shape.getText()
    for paragraph, line in zip(_paragraphs(shape), lines, strict=False):
        # Character attributes through a cursor: set on the paragraph, they lose against the
        # attributes of its text, which the new text took over from a reloaded document.
        characters = body.createTextCursorByRange(paragraph)
        characters.CharFontName = font.name
        characters.CharHeight = font.size
        characters.CharColor = line.color
        characters.CharWeight = BOLD if line.bold else NORMAL
        paragraph.ParaBottomMargin = font.spacing
    _lay_out(shape, [line.level for line in lines])
    _link(doc, shape)


def _link(doc: Any, shape: Any) -> None:
    """Make the page number behind every line a link to that divider."""
    body = shape.getText()
    for paragraph in _paragraphs(shape):
        _link_line(doc, body, paragraph)


def _link_line(doc: Any, body: Any, paragraph: Any) -> None:
    number = core.page_behind(str(paragraph.getString()))
    page = _divider(doc, number)
    if page is None:
        return
    digits = str(number)
    cursor = body.createTextCursorByRange(paragraph.getEnd())
    cursor.goLeft(len(digits), True)
    field = doc.createInstance("com.sun.star.text.TextField.URL")
    field.Representation = digits
    field.URL = f"#{page.Name}"
    body.insertTextContent(cursor, field, True)


def _divider(doc: Any, number: int | None) -> Any:
    """The divider on slide ``number`` (from 1), or ``None``."""
    pages = doc.getDrawPages()
    if number is None or not 0 < number <= pages.getCount():
        return None
    page = pages.getByIndex(number - 1)
    return None if role_of_page(page) in (None, MAIN) else page


def _links(paragraph: Any) -> list[Any]:
    """The page-number links of ``paragraph``: ours are numbers that point into the document."""
    found: list[Any] = []
    portions = paragraph.createEnumeration()
    while portions.hasMoreElements():
        portion = portions.nextElement()
        if portion.TextPortionType == "TextField":
            field = portion.TextField
            url = str(getattr(field, "URL", ""))
            if url.startswith("#") and str(field.Representation).isdigit():
                found.append(field)
    return found


def _linked(doc: Any, paragraph: Any, number: int | None) -> bool:
    """Whether ``paragraph`` has the link it should have for slide ``number``."""
    page = _divider(doc, number)
    wanted = [] if page is None else [f"#{page.Name}"]
    return [str(field.URL) for field in _links(paragraph)] == wanted


def _unlink(body: Any, paragraph: Any) -> None:
    """Remove the page-number links of ``paragraph``, their numbers included."""
    for field in _links(paragraph):
        body.removeTextContent(field)


def _lay_out(shape: Any, levels: Sequence[int]) -> None:
    """The hanging numbers, the page numbers flush right, and shrinking on overflow."""
    shape.TextFitToSize = _AUTOFIT
    shape.TextRightDistance = 0  # the page numbers end where the slide's content ends
    # Tab positions count from the paragraph's left margin: the title at the margin, the page
    # number flush right. Without the first stop the title jumps to the next default tab.
    width = shape.Size.Width - shape.TextLeftDistance
    for paragraph, level in zip(_paragraphs(shape), levels, strict=False):
        margin, number = (INDENT, INDENT) if level == 1 else (INDENT + SUB_NUMBER, SUB_NUMBER)
        paragraph.ParaLeftMargin = margin
        paragraph.ParaFirstLineIndent = -number
        # LibreOffice cuts a right tab stop short by the indent of the first line, which would
        # pull the page number of a subchapter to the left; the right margin gives that back.
        paragraph.ParaRightMargin = number - margin if level > 1 else 0
        paragraph.ParaTabStops = (
            _tab_stop(0, _LEFT),
            _tab_stop(max(width - margin, 0), _RIGHT),
        )


def _tab_stop(position: int, alignment: Any) -> Any:
    stop = TabStop()
    stop.Position = position
    stop.Alignment = alignment
    stop.DecimalChar = "."
    stop.FillChar = " "
    return stop


def _first_portion(paragraph: Any) -> Any:
    """Read the look from here: after reloading, a paragraph reports its style's font."""
    portions = paragraph.createEnumeration()
    return portions.nextElement() if portions.hasMoreElements() else paragraph


def _look(paragraph: Any) -> dict[str, Any]:
    portion = _first_portion(paragraph)
    return {name: portion.getPropertyValue(name) for name in _LOOK}


def _font(shape: Any) -> _Font:
    """The font at the start of the list, which every divider takes over."""
    paragraphs = _paragraphs(shape)
    first = _first_portion(paragraphs[0]) if paragraphs else shape
    return _Font(
        str(first.CharFontName),
        float(first.CharHeight),
        int(first.CharColor),
        int(first.ParaBottomMargin),
    )


def _background(page: Any, fallback: int) -> int:
    """The solid background colour of ``page`` or its master; ``fallback`` if there is none."""
    for owner in (page, page.MasterPage):
        background = getattr(owner, "Background", None)
        if background is not None and background.FillStyle == _SOLID:
            return int(background.FillColor)
    return fallback


def _paragraphs(shape: Any) -> list[Any]:
    paragraphs: list[Any] = []
    enumeration = shape.getText().createEnumeration()
    while enumeration.hasMoreElements():
        paragraphs.append(enumeration.nextElement())
    return paragraphs


def _title(page: Any) -> Any:
    """The title placeholder of ``page``, or ``None``."""
    for i in range(page.getCount()):
        shape = page.getByIndex(i)
        if shape.ShapeType == TITLE_SHAPE:
            return shape
    return None


def _find(doc: Any) -> dict[str, tuple[int, Any, Any]]:
    """The agenda slides by role: page index, page and list shape (the first slide of a role)."""
    pages = doc.getDrawPages()
    found: dict[str, tuple[int, Any, Any]] = {}
    for index in range(pages.getCount()):
        page = pages.getByIndex(index)
        for i in range(page.getCount()):
            shape = page.getByIndex(i)
            role = core.role(_name(shape))
            if role is not None:
                found.setdefault(role, (index, page, shape))
                break
    return found


def _slides(found: dict[str, tuple[int, Any, Any]]) -> tuple[Slide, ...]:
    slides = (Slide(index, role) for role, (index, _, _) in found.items())
    return tuple(sorted(slides, key=lambda slide: slide.index))


def _index(doc: Any, page: Any) -> int:
    pages = doc.getDrawPages()
    return next(i for i in range(pages.getCount()) if pages.getByIndex(i) == page)


def _read(doc: Any) -> Agenda | None:
    """The stored agenda; ``None`` if there is none or it cannot be read."""
    stored_text = store.read_property(doc, store.AGENDA_PROPERTY)
    if stored_text is None:
        return None
    try:
        return core.from_json(stored_text)
    except AgendaError:
        return None


def _name(shape: Any) -> str:
    return str(getattr(shape, "Name", ""))
