# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""The sample presentation: a new, unsaved deck with a few charts and an agenda, to try
LibreCharts on. It is built like a deck of the command line, with the sample data of the gallery.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from librecharts.core import agenda as core_agenda
from librecharts.core.messages import text
from librecharts.core.model import Annotation, ChartKind, ChartState
from librecharts.lo import agenda, chart

_TITLE_SLIDE, _TITLE_ONLY = 0, 19  # com.sun.star.presentation page layouts
_TITLE_SHAPE = "com.sun.star.presentation.TitleTextShape"
_SUBTITLE_SHAPE = "com.sun.star.presentation.SubtitleShape"
_MARGIN = 500  # between the title and the chart, 1/100 mm

# The chart slides after the title slide: (message of the title, chart kind)
_CHARTS: tuple[tuple[str, ChartKind], ...] = (
    ("sample_column_title", "column"),
    ("sample_waterfall_title", "waterfall"),
    ("sample_gantt_title", "gantt"),
)


def open_sample(ctx: Any, locale: str) -> Any:
    """Build the sample presentation in a new window and return it."""
    desktop = ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
    # a window for the user, like a link's source (tests/test_lo_conventions.py)
    doc = desktop.loadComponentFromURL("private:factory/simpress", "_default", 0, ())
    pages = doc.getDrawPages()
    _title_slide(pages.getByIndex(0), locale)
    for index, (title, kind) in enumerate(_CHARTS, start=1):
        page = pages.insertNewByIndex(index - 1)  # inserts after the given index
        _chart_slide(doc, page, text(title, locale), _state(kind, locale))
    chapters = (
        core_agenda.Chapter(core_agenda.new_id(), text("sample_chapter_numbers", locale)),
        core_agenda.Chapter(core_agenda.new_id(), text("sample_chapter_plan", locale)),
    )
    dividers = ((chapters[0].id, 2), (chapters[1].id, 4))  # before the first and the Gantt chart
    agenda.build(
        doc,
        core_agenda.Agenda(chapters),
        core_agenda.planned_slides(1, dividers),
        locale,
    )
    doc.getCurrentController().setCurrentPage(pages.getByIndex(0))
    doc.setModified(False)  # nothing of the user's is lost by closing it
    return doc


def _state(kind: ChartKind, locale: str) -> ChartState:
    state = chart.new_state(kind, locale)
    if kind == "column":  # an arrow to see and to edit
        return replace(state, annotations=(Annotation("cagr", 0, 2),))
    return state


def _title_slide(page: Any, locale: str) -> None:
    page.Layout = _TITLE_SLIDE
    for shape, key in ((_TITLE_SHAPE, "sample_title"), (_SUBTITLE_SHAPE, "sample_subtitle")):
        found = _shape(page, shape)
        if found is not None:
            found.String = text(key, locale)


def _chart_slide(doc: Any, page: Any, title: str, state: ChartState) -> None:
    page.Layout = _TITLE_ONLY
    heading = _shape(page, _TITLE_SHAPE)
    box = None
    if heading is not None:
        heading.String = title
        left, width = heading.Position.X, heading.Size.Width
        top = heading.Position.Y + heading.Size.Height + _MARGIN
        box = left, top, width, page.Height - top - heading.Position.Y
    chart.insert_at(doc, page, state, box, undo_action=False)


def _shape(page: Any, kind: str) -> Any:
    for index in range(page.getCount()):
        shape = page.getByIndex(index)
        if shape.ShapeType == kind:
            return shape
    return None
