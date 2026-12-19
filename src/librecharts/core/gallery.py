"""The chart gallery: every chart kind and template with a hint, and the search in them (M40).

``lo/gallerydialog.py`` shows it. A new chart kind needs the messages ``gallery_hint_<kind>`` and
``gallery_keywords_<kind>`` and a preview (``scripts/make_previews.py``).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from urllib.parse import quote

from librecharts.core.datasheet import SAMPLES
from librecharts.core.messages import text
from librecharts.core.model import ChartKind
from librecharts.core.templates import Template


@dataclass(frozen=True, slots=True)
class Item:
    """One entry: ``hint`` says when to use it, ``command`` inserts it, ``preview`` is the chart
    kind whose picture shows it, ``keywords`` are other names to find it by."""

    title: str
    hint: str
    command: str
    preview: ChartKind
    keywords: tuple[str, ...] = ()


def command_of(kind: ChartKind) -> str:
    """The command that inserts a chart of ``kind``."""
    return f"Insert{kind.capitalize()}Chart"


def template_command(name: str) -> str:
    """The command that inserts the template ``name``."""
    return f"InsertTemplate?name={quote(name, safe='')}"


def items(templates: Sequence[Template], locale: str) -> tuple[Item, ...]:
    """Every chart kind in the order of the menu, then the templates by name."""
    kinds = [
        Item(
            text(f"insert_{kind}", locale),
            text(f"gallery_hint_{kind}", locale),
            command_of(kind),
            kind,
            # the English title finds a chart in every language
            (text(f"insert_{kind}", "en"), *_split(text(f"gallery_keywords_{kind}", locale))),
        )
        for kind in SAMPLES
    ]
    own = [
        Item(
            text("gallery_template", locale, name=template.name),
            template.description or text("gallery_template_hint", locale),
            template_command(template.name),
            template.state.kind,
        )
        for template in sorted(templates, key=lambda t: _plain(t.name))
    ]
    return (*kinds, *own)


def search(entries: Sequence[Item], query: str) -> tuple[Item, ...]:
    """The entries in which every word of ``query`` starts a word, ignoring case and accents.

    Matches in the title come first, then those in the keywords, then those in the hint.
    """
    wanted = _words(query)
    ranked: list[tuple[int, Item]] = []
    for item in entries:
        places = (item.title, " ".join(item.keywords), item.hint)
        known: list[str] = []
        for rank, place in enumerate(places):
            known += _words(place)
            if all(any(word.startswith(part) for word in known) for part in wanted):
                ranked.append((rank, item))
                break
    return tuple(item for _, item in sorted(ranked, key=lambda found: found[0]))


def position(entries: Sequence[Item], command: str) -> int:
    """Where the entry with ``command`` is; the first one if there is none."""
    return next((i for i, item in enumerate(entries) if item.command == command), 0)


def _split(keywords: str) -> tuple[str, ...]:
    return tuple(word.strip() for word in keywords.split(",") if word.strip())


def _plain(value: str) -> str:
    """``value`` without case and accents."""
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def _words(value: str) -> list[str]:
    return re.findall(r"\w+", _plain(value))
