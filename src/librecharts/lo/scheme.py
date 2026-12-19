# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""The document-wide colour scheme, stored as a custom property (ADR 0016).

The scheme JSON lives in ``librecharts:scheme`` next to the per-chart states, so it survives saving
as ODP and PPTX like them. A document without the property uses the configured default or the
built-in "Default" scheme. This module only reads and writes; changing the scheme with one undo
step is :func:`librecharts.lo.chart.set_scheme`.
"""

from __future__ import annotations

from typing import Any

import uno

from librecharts.core import colorblind, style
from librecharts.core.model import ChartState
from librecharts.lo import render, store, ui

SETTINGS_PATH = "/org.librecharts.Settings"


def configured_default() -> style.Scheme:
    """The scheme for documents without their own: ``DefaultScheme`` from the extension config."""
    try:
        ctx = uno.getComponentContext()
        provider = ctx.getValueByName("/singletons/com.sun.star.configuration.theDefaultProvider")
        access = provider.createInstanceWithArguments(
            "com.sun.star.configuration.ConfigurationAccess",
            (ui.prop("nodepath", SETTINGS_PATH),),
        )
        return style.built_in(str(access.DefaultScheme)) or style.DEFAULT
    except Exception:
        return style.DEFAULT


def load(doc: Any, fallback: style.Scheme | None = None) -> style.Scheme:
    """The document's colour scheme; ``fallback`` (the configured default) if none is stored."""
    text = store.read_property(doc, store.SCHEME_PROPERTY)
    if text is None:
        return fallback if fallback is not None else configured_default()
    try:
        return style.scheme_from_json(text)
    except style.SchemeError:
        return fallback if fallback is not None else configured_default()


def stored(doc: Any) -> bool:
    """Whether the document carries its own scheme property."""
    return store.read_property(doc, store.SCHEME_PROPERTY) is not None


def save(doc: Any, scheme: style.Scheme) -> None:
    """Store ``scheme`` in the document (no redraw, no undo action)."""
    store.write_property(doc, store.SCHEME_PROPERTY, style.scheme_to_json(scheme))


def simulation(doc: Any) -> colorblind.Kind | None:
    """The colour-blindness simulation the charts of ``doc`` are drawn with, if any (ADR 0040)."""
    return colorblind.kind(store.read_property(doc, store.SIMULATION_PROPERTY) or "")


def save_simulation(doc: Any, kind: colorblind.Kind | None) -> None:
    """Store the simulation, or remove it with ``None`` (no redraw, no undo action)."""
    if kind is None:
        store.remove_property(doc, store.SIMULATION_PROPERTY)
    else:
        store.write_property(doc, store.SIMULATION_PROPERTY, kind)


def look(doc: Any, state: ChartState, fallback: style.Scheme | None = None) -> render.Look:
    """The colours and font to draw ``state`` with: document scheme (seen through the simulation, if
    one is on) plus its series colours."""
    colours = load(doc, fallback)
    simulated = simulation(doc)
    return render.Look(
        colours if simulated is None else colorblind.scheme(colours, simulated),
        state.colors,
        state.format.patterns,
        state.format.font_size,
    )
