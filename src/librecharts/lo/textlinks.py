# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Text shapes that show a cell of a spreadsheet: find, store, write (ADR 0044).

The rules live in ``core/textlinks.py``, reading the sources in ``lo/links.py``. A linked shape is
found by its name like a chart, also inside groups; a copy gets its own link the first time an
update or a command touches it.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from librecharts.core import textlinks as core
from librecharts.core.messages import text
from librecharts.core.model import Link
from librecharts.core.state_io import StateError
from librecharts.core.textlinks import PREFIX, TextLink
from librecharts.lo import richtext, store, ui, undo

_GROUP = "com.sun.star.drawing.GroupShape"
_LINKABLE = {
    "com.sun.star.drawing.TextShape",
    "com.sun.star.drawing.CustomShape",
    "com.sun.star.drawing.RectangleShape",
    "com.sun.star.drawing.EllipseShape",
    "com.sun.star.presentation.TitleTextShape",
    "com.sun.star.presentation.SubtitleShape",
    "com.sun.star.presentation.OutlinerShape",
}
_OURS = "librecharts"  # the names of charts, their labels, elements, agenda lists, placeholders


@dataclass(slots=True)
class TextTarget:
    """A linked text shape; ``slide`` counts from 1, for messages."""

    shape: Any
    link_id: str
    stored: TextLink
    slide: int

    @property
    def link(self) -> Link:
        return self.stored.link


@dataclass(slots=True)
class Change:
    """What to do with a shape: show ``text`` (``None``: leave it) and store ``stored`` as its
    link (``None``: remove the link)."""

    shape: Any
    link_id: str
    stored: TextLink | None
    text: str | None = None


def find(doc: Any, *, claim: bool = True) -> list[TextTarget]:
    """Every linked text of ``doc`` in slide order.

    Copies get a link of their own and placeholders that lost their name in a PPTX get it back;
    with ``claim=False`` both are only recognised and nothing in ``doc`` changes.
    """
    ids = store.stored_ids(doc, PREFIX)
    if not ids:
        return []
    named: list[tuple[Any, int, str]] = []
    renamed: list[tuple[Any, int]] = []
    for shape, slide in _shapes(doc):
        name = str(shape.Name)
        if name.startswith(PREFIX):
            origin = store.origin_id(name[len(PREFIX) :], ids)
            if origin is not None:
                named.append((shape, slide, origin))
        elif core.lost_its_name(name):
            renamed.append((shape, slide))
    if renamed:
        owned = {origin for _, _, origin in named}
        lost = {i: stored for i in ids if i not in owned and (stored := _read(doc, i)) is not None}
        for index, link_id in core.adopted(lost, [str(s.String) for s, _ in renamed]).items():
            named.append((*renamed[index], link_id))
    if claim:
        with undo.recording_locked(doc):  # LibreOffice would record the new names
            return _targets(doc, named, claim)
    return _targets(doc, named, claim)


def _targets(doc: Any, named: list[tuple[Any, int, str]], claim: bool) -> list[TextTarget]:
    found: list[TextTarget] = []
    taken: set[str] = set()
    for shape, slide, origin in sorted(named, key=lambda entry: entry[1]):
        stored = _read(doc, origin)
        if stored is None:
            continue
        link_id, name = origin, str(shape.Name)
        if claim and (origin in taken or (name != PREFIX + origin and name.startswith(PREFIX))):
            link_id = new_id()
            write(doc, link_id, stored)
        if claim and name != PREFIX + link_id:
            shape.Name = PREFIX + link_id
        taken.add(link_id)
        found.append(TextTarget(shape, link_id, stored, slide))
    return found


def target_of(doc: Any, shape: Any, *, claim: bool = True) -> TextTarget | None:
    """The link of ``shape``, or ``None`` if it has none."""
    name = str(shape.Name)
    if not name.startswith(PREFIX) and not core.lost_its_name(name):  # spares reading every shape
        return None
    return next((found for found in find(doc, claim=claim) if found.shape == shape), None)


def _read(doc: Any, link_id: str) -> TextLink | None:
    raw = store.read_property(doc, PREFIX + link_id)
    try:
        return None if raw is None else core.from_json(raw)
    except StateError:
        return None


def _shapes(doc: Any) -> Iterator[tuple[Any, int]]:
    """Every shape that can hold a linked text, with its slide (from 1)."""
    pages = doc.getDrawPages()
    for index in range(pages.getCount()):
        for shape in _linkable_in(pages.getByIndex(index)):
            yield shape, index + 1


def _linkable_in(shapes: Any) -> Iterator[Any]:
    for index in range(shapes.getCount()):
        shape = shapes.getByIndex(index)
        kind = str(shape.ShapeType)
        if kind == _GROUP:
            if not str(shape.Name).startswith(_OURS):
                yield from _linkable_in(shape)
        elif kind in _LINKABLE:
            yield shape


# Selection.


def selected(controller: Any) -> list[Any]:
    """The selected shapes that can show a cell. While the user edits a text, this is its shape."""
    selection = controller.getSelection()
    if selection is None:
        return []
    if hasattr(selection, "ShapeType") or not hasattr(selection, "getCount"):
        shapes = [selection]
    else:
        shapes = [selection.getByIndex(index) for index in range(selection.getCount())]
    doc = controller.getModel()
    return [shape for shape in shapes if _can_link(doc, shape)]


def _can_link(doc: Any, shape: Any) -> bool:
    if str(getattr(shape, "ShapeType", "")) not in _LINKABLE:
        return False
    name = str(shape.Name)
    if name.startswith(_OURS) and not name.startswith(PREFIX):
        return False
    return _on_a_slide(doc, shape)


def _on_a_slide(doc: Any, shape: Any) -> bool:
    """Whether ``shape`` is on a slide, outside LibreCharts groups: on a master slide or a notes
    page no update would find it."""
    parent = shape.getParent()
    while parent is not None and str(getattr(parent, "ShapeType", "")) == _GROUP:
        if str(parent.Name).startswith(_OURS):
            return False
        parent = parent.getParent()
    pages = doc.getDrawPages()
    return any(pages.getByIndex(index) == parent for index in range(pages.getCount()))


# Changes.


def new_id() -> str:
    return store.new_chart_id()


def write(doc: Any, link_id: str, stored: TextLink) -> None:
    """Store a link without touching its shape."""
    store.write_property(doc, PREFIX + link_id, core.to_json(stored))


def apply(ctx: Any, doc: Any, changes: list[Change], title: str) -> None:
    """Carry out ``changes`` as one undo step."""
    if not changes:
        return
    _end_text_editing(ctx, doc)
    steps = [_Step(ctx, doc, change) for change in changes]
    with undo.recording_locked(doc):  # LibreOffice would record the new names
        for step, change in zip(steps, changes, strict=True):
            step.do(change.shape)

    def revert() -> None:
        for step in steps:
            step.revert()

    def redo() -> None:
        for step in steps:
            step.redo()

    undo.add_action(doc, title, undo=revert, redo=redo)


class _Step:
    """One change, with what it takes to undo and redo it.

    It never keeps the shape: the undo list would hold it longer than the document lives, and
    LibreOffice aborts when that is released. Undo finds the shape by its place, like redo: both
    run on the document as it was right after, or right before, the change.
    """

    def __init__(self, ctx: Any, doc: Any, change: Change) -> None:
        shape = change.shape
        self.doc, self.link_id = doc, change.link_id
        self.stored, self.text = change.stored, change.text
        self.property = PREFIX + change.link_id
        self.place = _place(doc, shape)
        self.name = str(shape.Name)
        self.raw = store.read_property(doc, self.property)
        self.empty = _is_empty_placeholder(shape)
        keep = change.text is None or self.empty
        self.before = None if keep else richtext.capture(shape)
        self.prompt = text("placeholder_prompt", ui.ui_locale(ctx)) if self.empty else ""

    def do(self, shape: Any) -> None:
        if self.text is not None:
            set_text(shape, self.text)
        shape.Name = self._name_after()
        if self.stored is None:
            store.remove_property(self.doc, self.property)
        else:
            write(self.doc, self.link_id, self.stored)

    def redo(self) -> None:
        shape = _at(self.doc, self.place, self.name)
        if shape is not None:
            self.do(shape)

    def revert(self) -> None:
        shape = _at(self.doc, self.place, self._name_after())
        if shape is None:
            return
        if self.before is not None:
            richtext.restore(self.doc, shape, self.before)
        elif self.empty:
            # LibreOffice keeps the prompt of an empty placeholder as its text, aborts if an empty
            # one is marked as such, and does not tell its own prompt. Reloading restores that.
            shape.setString(self.prompt)
            shape.IsEmptyPresentationObject = True
        shape.Name = self.name
        if self.raw is None:
            store.remove_property(self.doc, self.property)
        else:
            store.write_property(self.doc, self.property, self.raw)

    def _name_after(self) -> str:
        if self.stored is not None:
            return self.property
        return "" if self.raw is None else core.from_json(self.raw).name


def _place(doc: Any, shape: Any) -> tuple[int, ...]:
    """Where ``shape`` is: the index of its slide, then of each group around it and its own."""
    path: list[int] = []
    item, parent = shape, shape.getParent()
    while str(getattr(parent, "ShapeType", "")) == _GROUP:
        path.insert(0, _index(parent, item))
        item, parent = parent, parent.getParent()
    path.insert(0, _index(parent, item))
    return (_index(doc.getDrawPages(), parent), *path)


def _index(container: Any, item: Any) -> int:
    return next(i for i in range(container.getCount()) if container.getByIndex(i) == item)


def _at(doc: Any, place: tuple[int, ...], name: str) -> Any:
    """The shape at ``place`` if it is still the one called ``name``, else ``None``."""
    found = doc.getDrawPages()
    for index in place:
        if not hasattr(found, "getCount") or index >= found.getCount():
            return None
        found = found.getByIndex(index)
    return found if str(found.Name) == name else None


def set_text(shape: Any, value: str) -> None:
    """Replace the whole text of ``shape``, keeping the look of its first character.

    Writing over a text drops character attributes. Text inserted behind a character takes its
    attributes over, so the new text goes behind the first one, which is then removed.
    """
    if not str(shape.String) or _is_empty_placeholder(shape):
        shape.setString(value)
        return
    whole = shape.getText()
    cursor = whole.createTextCursor()
    cursor.gotoStart(False)
    cursor.goRight(1, False)
    cursor.gotoEnd(True)
    cursor.setString("")
    cursor = whole.createTextCursor()
    cursor.gotoEnd(False)
    whole.insertString(cursor, value, False)
    cursor = whole.createTextCursor()
    cursor.gotoStart(False)
    cursor.goRight(1, True)
    cursor.setString("")


def _is_empty_placeholder(shape: Any) -> bool:
    return bool(getattr(shape, "IsEmptyPresentationObject", False))


def _end_text_editing(ctx: Any, doc: Any) -> None:
    """While the user edits a text, LibreOffice discards what is written to its shape."""
    controller = doc.getCurrentController()
    if controller is not None:
        ui.uno_command(ctx, controller.getFrame(), ".uno:SelectObject")
