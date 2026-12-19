"""Linked text: a text shape shows one cell of an external spreadsheet (M33, ADR 0044).

The shape is named ``librecharts-text:<id>``; its link is JSON in the document property of the same
name, like a chart's state (ADR 0004). LibreOffice does not write the names of title and outline
placeholders to PPTX, so the text of the last update is stored too: :func:`adopted` finds such a
placeholder again by it.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import cast

from librecharts.core import links
from librecharts.core.messages import text
from librecharts.core.model import Link
from librecharts.core.state_io import StateError, link_from_raw, link_to_raw

PREFIX = "librecharts-text:"
VERSION = 1
_RENAMED = re.compile(r"PlaceHolder \d+")  # what LibreOffice names placeholders in a PPTX


@dataclass(frozen=True, slots=True)
class TextLink:
    """The link of a text shape, the ``shown`` text of its last update, and the ``name`` the shape
    had before, which it gets back when the link is removed."""

    link: Link
    shown: str = ""
    name: str = ""


def to_json(stored: TextLink) -> str:
    return json.dumps(
        {
            "v": VERSION,
            "link": link_to_raw(stored.link),
            "shown": stored.shown,
            "name": stored.name,
        },
        ensure_ascii=False,
    )


def from_json(raw: str) -> TextLink:
    """Raises ``StateError`` if ``raw`` is malformed or from a newer LibreCharts."""
    try:
        data: object = json.loads(raw)
    except ValueError as exc:
        raise StateError("a text link is not valid JSON") from exc
    if not isinstance(data, dict):
        raise StateError("a text link must be an object")
    fields = cast("dict[str, object]", data)
    if fields.get("v") != VERSION:
        raise StateError(f"unsupported text link version {fields.get('v')!r}")
    shown, name = fields.get("shown"), fields.get("name")
    if not isinstance(shown, str) or not isinstance(name, str):
        raise StateError("the text and name of a text link must be strings")
    try:
        link = link_from_raw(fields.get("link"))
    except ValueError as exc:  # StateError, or a link without a URL or range
        raise StateError(str(exc)) from exc
    if link is None:
        raise StateError("a text link needs a link")
    return TextLink(link, shown, name)


def lost_its_name(name: str) -> bool:
    """Whether ``name`` is one that LibreOffice gave a placeholder when saving as PPTX."""
    return _RENAMED.fullmatch(name) is not None


def adopted(lost: Mapping[str, TextLink], texts: Sequence[str]) -> dict[int, str]:
    """Which link belongs to which placeholder that lost its name: index in ``texts`` -> link id.

    ``lost`` are the links no shape is named after, ``texts`` what the placeholders say now. A
    placeholder is recognised by the text of the last update. Where that leaves a choice (the same
    text twice), nothing is adopted unless every candidate link shows the same cell.
    """
    found: dict[int, str] = {}
    for shown in {stored.shown for stored in lost.values()}:
        ids = [link_id for link_id, stored in lost.items() if stored.shown == shown]
        places = [index for index, said in enumerate(texts) if said == shown]
        cells = {(lost[i].link.url, lost[i].link.sheet, lost[i].link.range) for i in ids}
        if shown and len(ids) == len(places) and len(cells) == 1:
            found.update(zip(places, ids, strict=True))
    return found


def problem(shown: str, error: int) -> str | None:
    """The message key if a cell cannot become a shape's text, else ``None``: an error value would
    reach the audience, and an empty text would make the shape vanish."""
    if error:
        return "link_cell_error"
    return None if shown.strip() else "link_cell_empty"


def status(stored: TextLink | None, selected: bool, locale: str) -> str:
    """The sidebar's line about the selected text shape."""
    if stored is not None:
        return links.status(stored.link, locale)
    return text("text_link_ready" if selected else "text_link_none", locale)
