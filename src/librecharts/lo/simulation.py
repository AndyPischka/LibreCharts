# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""The colour-blindness simulation: a way to look at the charts, not a colour scheme (ADR 0040).

The kind is a document property of its own, so the scheme stays what the user chose. While it is
on, an info bar says so and offers to end it, also after the presentation was saved and reopened.
"""

from __future__ import annotations

from typing import Any

import uno

from librecharts.core.colorblind import Kind
from librecharts.core.messages import text
from librecharts.lo import chart, scheme, ui, undo

INFOBAR = "org.librecharts.simulation"
END = "org.librecharts:SimulateColorblind?kind=off"
_WARNING = 2  # com.sun.star.frame.InfobarType.WARNING


def switch(ctx: Any, doc: Any, kind: Kind | None) -> None:
    """Draw every chart with ``kind``, or in its real colours (``None``): one undo step."""
    previous = scheme.simulation(doc)
    if kind == previous:
        return

    def apply(wanted: Kind | None) -> None:
        scheme.save_simulation(doc, wanted)
        chart.redraw_all(doc)
        _show_when_ready(ctx, doc)

    apply(kind)
    undo.add_action(
        doc,
        "Change LibreCharts colour-blindness simulation",
        undo=lambda: apply(previous),
        redo=lambda: apply(kind),
    )


def remind(ctx: Any, doc: Any) -> None:
    """Show the info bar of a presentation that was saved with the simulation on."""
    if scheme.simulation(doc) is not None:
        _show_when_ready(ctx, doc)


def _show_when_ready(ctx: Any, doc: Any) -> None:
    ui.when_ready(ctx, f"simulation:{doc.RuntimeUID}", lambda: show(ctx, doc))


def show(ctx: Any, doc: Any) -> bool:
    """Bring the info bar in line with the simulation of ``doc``; whether it is now right."""
    controller = doc.getCurrentController()
    kind = scheme.simulation(doc)
    if controller.hasInfobar(INFOBAR):
        controller.removeInfobar(INFOBAR)
    if kind is None or not controller.getFrame().getContainerWindow().isVisible():
        return True
    locale = ui.ui_locale(ctx)
    button = uno.createUnoStruct(
        "com.sun.star.beans.StringPair", text("simulation_end", locale), END
    )
    controller.appendInfobar(
        INFOBAR,
        text("menu_colorblind", locale),
        text("simulation_active", locale, kind=text(f"menu_{kind}", locale)),
        _WARNING,
        (button,),
        True,
    )
    return bool(controller.hasInfobar(INFOBAR))
