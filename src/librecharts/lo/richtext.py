# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Remember the text of a shape with its formatting, and write it back (undo of linked text).

LibreOffice does not record text written through the API for undo. The text is kept as plain
values: a copy in a shape that is on no slide would outlive its document in the undo list, and
LibreOffice aborts when such a shape is released after the document (ADR 0044).
"""

from __future__ import annotations

import contextlib
from dataclasses import dataclass
from typing import Any

import uno

_PARAGRAPH_BREAK, _LINE_BREAK = 0, 1  # com.sun.star.text.ControlCharacter
_DIRECT = uno.Enum("com.sun.star.beans.PropertyState", "DIRECT_VALUE")
_SHORT = 32_767  # the most steps a text cursor takes at once
_FIELD_SERVICES = ("com.sun.star.text.textfield.", "com.sun.star.text.TextField.")

_PARAGRAPH, _CHARACTER = ("Para", "Numbering"), ("Char",)

Values = tuple[tuple[str, Any], ...]


@dataclass(frozen=True, slots=True)
class _Field:
    """A text field such as the slide number: its service and properties."""

    service: str
    values: Values


@dataclass(frozen=True, slots=True)
class _Look:
    """Formatting: what is set directly, and the values that come from a style."""

    direct: Values
    inherited: Values


@dataclass(frozen=True, slots=True)
class _Portion:
    text: str
    look: _Look
    field: _Field | None


@dataclass(frozen=True, slots=True)
class _Paragraph:
    look: _Look
    portions: tuple[_Portion, ...]


def capture(shape: Any) -> tuple[_Paragraph, ...]:
    """The paragraphs of ``shape`` with their formatting."""
    _ = shape.String  # line breaks and fields just inserted read as empty before this
    return tuple(
        _Paragraph(
            _look(paragraph, _PARAGRAPH),
            tuple(
                _Portion(str(portion.String), _look(portion, _CHARACTER), _field(portion))
                for portion in _items(paragraph)
            ),
        )
        for paragraph in _items(shape.getText())
    )


def restore(doc: Any, shape: Any, paragraphs: tuple[_Paragraph, ...]) -> None:
    """Make :func:`capture`'s ``paragraphs`` the text of ``shape`` again.

    The formatting of the replaced text stays on the shape even when the text is emptied, and no
    reset removes it. What it would change is therefore set to the value it had, directly.
    """
    shape.setString("")
    whole = shape.getText()
    for index, paragraph in enumerate(paragraphs):
        if index:
            whole.insertControlCharacter(_end(whole), _PARAGRAPH_BREAK, False)
        for portion in paragraph.portions:
            _append(doc, whole, portion)
    # The look comes last: text takes over the look of the text it is appended to.
    left = _left_over(whole)
    cursor = whole.createTextCursor()
    cursor.gotoStart(False)
    for index, paragraph in enumerate(paragraphs):
        if index:
            _move(cursor, 1)
        _apply_look(cursor, paragraph.look, left)
        for portion in paragraph.portions:
            _move(cursor, _length(portion), select=True)
            _apply_look(cursor, portion.look, left)
            cursor.collapseToEnd()


def _append(doc: Any, whole: Any, portion: _Portion) -> None:
    if portion.field is not None:
        field = doc.createInstance(portion.field.service)
        _apply(field, portion.field.values)
        whole.insertTextContent(_end(whole), field, False)
    elif portion.text == "\n":
        whole.insertControlCharacter(_end(whole), _LINE_BREAK, False)
    elif portion.text:
        whole.insertString(_end(whole), portion.text, False)


def _length(portion: _Portion) -> int:
    """How many cursor steps ``portion`` takes: UTF-16 units, one for a field."""
    return 1 if portion.field is not None else len(portion.text.encode("utf-16-le")) // 2


def _move(cursor: Any, steps: int, select: bool = False) -> None:
    while steps > 0:
        cursor.goRight(min(steps, _SHORT), select)
        steps -= _SHORT


def _end(whole: Any) -> Any:
    cursor = whole.createTextCursor()
    cursor.gotoEnd(False)
    return cursor


def _items(container: Any) -> list[Any]:
    found: list[Any] = []
    items = container.createEnumeration()
    while items.hasMoreElements():
        found.append(items.nextElement())
    return found


def _look(source: Any, prefixes: tuple[str, ...]) -> _Look:
    names = tuple(
        str(item.Name)
        for item in source.getPropertySetInfo().getProperties()
        if str(item.Name).startswith(prefixes)
    )
    states = source.getPropertyStates(names)
    direct: list[tuple[str, Any]] = []
    inherited: list[tuple[str, Any]] = []
    for name, state in zip(names, states, strict=True):
        (direct if state == _DIRECT else inherited).append((name, source.getPropertyValue(name)))
    return _Look(tuple(direct), tuple(inherited))


def _left_over(whole: Any) -> set[str]:
    """The names of what is set directly somewhere in the text."""
    names: set[str] = set()
    for paragraph in _items(whole):
        names.update(name for name, _ in _look(paragraph, _PARAGRAPH).direct)
        for portion in _items(paragraph):
            names.update(name for name, _ in _look(portion, _CHARACTER).direct)
    return names


def _apply_look(cursor: Any, look: _Look, left: set[str]) -> None:
    _apply(cursor, tuple(item for item in look.inherited if item[0] in left))
    _apply(cursor, look.direct)


def _field(portion: Any) -> _Field | None:
    field = getattr(portion, "TextField", None)
    if field is None:
        return None
    services = [str(name) for name in field.getSupportedServiceNames()]
    service = next((name for name in services if name.startswith(_FIELD_SERVICES)), None)
    if service is None:
        return None
    names = [str(item.Name) for item in field.getPropertySetInfo().getProperties()]
    return _Field(service, tuple((name, field.getPropertyValue(name)) for name in names))


def _apply(target: Any, values: Values) -> None:
    for name, value in values:
        with contextlib.suppress(Exception):  # read-only, or void
            target.setPropertyValue(name, value)
