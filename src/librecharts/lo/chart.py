"""Chart operations on a presentation: insert and redraw. Entry points for extension/entry.py.

Every operation is exactly one entry in the document's undo list (see lo/undo.py).
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from librecharts.core import alttext, annotations, style
from librecharts.core.datasheet import SAMPLES, VARIANT_SAMPLES
from librecharts.core.format import default_format
from librecharts.core.layout.chart import layout_chart
from librecharts.core.model import Annotation, ChartState
from librecharts.core.placement import centred
from librecharts.core.state_io import StateError
from librecharts.lo import render, samescale, scheme, store, undo

INSERT_TITLE = "Insert LibreCharts chart"  # in the undo list; lo/resize.py looks for the name


def new_state(kind: str, locale: str = "") -> ChartState:
    """What a chart inserted from the menu starts with: sample data and the kind's default format.

    ``kind`` is a chart kind or a variant of the gallery (``VARIANT_SAMPLES``).
    ``locale`` (e.g. ``de-DE``) sets the decimal separator and the language of magnitude suffixes.
    """
    state = {**SAMPLES, **VARIANT_SAMPLES}[kind]()
    fmt = default_format(state.kind, state.grouping, locale)
    if state.candlestick:  # nothing else says what its two colours mean
        fmt = replace(fmt, series_names="legend")
    return replace(state, format=fmt)


def insert_at(
    doc: Any,
    page: Any,
    state: ChartState,
    box: tuple[int, int, int, int] | None = None,
    *,
    undo_action: bool = True,
) -> Any:
    """Insert ``state`` on ``page`` at ``box`` (x, y, width, height), centred if ``None``.

    The state keeps its own format: the deck builder and the macro API bring one from their
    specification (M18, ADR 0028). ``undo_action`` is off for a template that is built and saved
    without anyone looking at its undo list.
    """
    if box is None:
        middle = centred(page.Width, page.Height)
        box = middle.x, middle.y, middle.width, middle.height
    x, y, width, height = box
    primitives = layout_chart(state, width, height)
    look = scheme.look(doc, state)

    with undo.recording_locked(doc):
        group = render.render_group(doc, page, primitives, x, y, width, height, look)
        chart_id = store.new_chart_id()
        group.Name = store.anchor_name(chart_id)
        render.describe(group, alttext.title(state), alttext.description(state))
    # The state stays in the document after an undo; unused states are cleaned up separately.
    store.write_state(doc, chart_id, state)
    if undo_action:
        undo.add_action(
            doc,
            INSERT_TITLE,
            undo=lambda: page.remove(group),
            redo=lambda: page.add(group),
        )
    return group


def redraw(doc: Any, group: Any, state: ChartState) -> None:
    """Store ``state`` for the chart in ``group`` and redraw it at the group's current size.

    Charts of the same same-scale group are redrawn too, because their shared scale may change:
    still one undo step.
    """
    chart_id = store.chart_id_of(group)
    if chart_id is None:
        raise ValueError("shape is not a LibreCharts chart")
    previous = store.read_state(doc, chart_id)

    samescale.apply_states(doc, {chart_id: state})
    if previous is not None:
        undo.add_action(
            doc,
            "Update LibreCharts chart",
            undo=lambda: samescale.apply_states(doc, {chart_id: previous}),
            redo=lambda: samescale.apply_states(doc, {chart_id: state}),
        )


def apply_changes(doc: Any, changes: dict[Any, ChartState]) -> None:
    """Redraw several charts (keyed by their group shape) with new states as one undo step."""
    updates: dict[str, ChartState] = {}
    previous: dict[str, ChartState] = {}
    for group, state in changes.items():
        chart_id = store.chart_id_of(group)
        if chart_id is None:
            continue
        try:
            before = store.read_state(doc, chart_id)
        except StateError:
            before = None
        updates[chart_id] = state
        if before is not None:
            previous[chart_id] = before
    if not updates:
        return
    samescale.apply_states(doc, updates)
    undo.add_action(
        doc,
        "Update LibreCharts charts",
        undo=lambda: samescale.apply_states(doc, previous),
        redo=lambda: samescale.apply_states(doc, updates),
    )


def add_annotation(doc: Any, group: Any, annotation: Annotation) -> None:
    """Add ``annotation`` to the chart in ``group`` and redraw it: one undo step.

    A new axis break replaces the chart's old one.
    """
    chart_id = store.chart_id_of(group)
    state = store.read_state(doc, chart_id) if chart_id else None
    if state is None:
        raise ValueError("chart has no stored state")
    redraw(doc, group, replace(state, annotations=annotations.added(state.annotations, annotation)))


def fit_to_size(doc: Any, group: Any) -> bool:
    """Re-lay out the chart in ``group`` for the group's current size; ``True`` if anything moved.

    Used after the user resized the chart (its frame). Shapes are moved in place and no undo action
    is added:
    LibreOffice's own undo of the resize restores them. Charts without readable state are left
    as they are, and so are groups shrunk below the minimum layout size.
    """
    chart_id = store.resolve(doc, group)
    if chart_id is None:
        return False
    try:
        state = store.read_state(doc, chart_id)
        if state is None:
            return False
        _, _, width, height = render.layout_box(group)
        length = samescale.group_length_per_unit(doc, chart_id, state)
        primitives = layout_chart(state, width, height, length)
        look = scheme.look(doc, state)
        changed = render.sync_geometry(group, primitives, look) == "updated"
        # The whole group shares one scale: a resize of one chart re-lays out the others too.
        for peer, peer_state in samescale.peers(doc, chart_id, state):
            _, _, peer_width, peer_height = render.layout_box(peer)
            peer_primitives = layout_chart(peer_state, peer_width, peer_height, length)
            if render.sync_geometry(peer, peer_primitives, scheme.look(doc, peer_state)) == (
                "updated"
            ):
                changed = True
    except ValueError:  # StateError, or the group is too small to lay out
        return False
    # No undo lock needed: LibreOffice does not record geometry changes made through the API.
    # "mismatch" means the children are being replaced right now (e.g. a redraw in progress);
    # leave them alone, the layout structure itself does not depend on the size.
    return changed


def set_scheme(doc: Any, new: style.Scheme) -> bool:
    """Make ``new`` the document's colour scheme and redraw every chart: one undo step.

    Returns ``False`` if the document already uses that scheme.
    """
    previous = scheme.load(doc)
    if previous == new:
        return False
    apply_scheme(doc, new)
    undo.add_action(
        doc,
        "Change LibreCharts colour scheme",
        undo=lambda: apply_scheme(doc, previous),
        redo=lambda: apply_scheme(doc, new),
    )
    return True


def apply_scheme(doc: Any, new: style.Scheme) -> None:
    """Store ``new`` as the document's scheme and redraw every chart; the caller adds the undo
    action (``set_scheme``, the corporate design check)."""
    scheme.save(doc, new)
    redraw_all(doc)


def redraw_all(doc: Any) -> None:
    """Redraw every chart from its stored state, after the document's colours changed."""
    states: dict[str, ChartState] = {}
    for _, chart_id in store.all_charts(doc):
        try:
            state = store.read_state(doc, chart_id)
        except StateError:
            continue
        if state is not None:
            states[chart_id] = state
    samescale.apply_states(doc, states)
