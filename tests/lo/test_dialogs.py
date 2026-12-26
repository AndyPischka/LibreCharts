# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Every dialog can be built in every UI language, and its labels fit their controls.

Headless LibreOffice cannot run a dialog, so only what happens before ``execute`` is covered here.
"""

from helpers import close, new_impress

from librecharts.core import datasheet, style
from librecharts.core.model import Calendar, Format, MatrixSpec, Region, TableSpec
from librecharts.lo import (
    agendadialog,
    auditdialog,
    axisdialog,
    calendardialog,
    formatdialog,
    gallerydialog,
    linkdialog,
    listdialog,
    matrixdialog,
    regiondialog,
    tabledialog,
    textdialog,
    themedialog,
    trenddialog,
)

LOCALES = ("en", "de", "es", "fr", "it")
TEXTUAL = ("Button", "CheckBox", "RadioButton", "FixedText")


def _builders(ctx, frame, locale):
    """One call per dialog that returns it, not yet shown."""
    state = datasheet.sample_state()

    def link(title, range_label, hint):
        # check and read run only once the dialog is used
        purpose = linkdialog._Purpose(title, range_label, hint, max, max, False)
        return linkdialog._build(ctx, frame, locale, purpose)

    def text(title_key, label_key):
        return textdialog._build_text(ctx, frame, locale, title_key, label_key, "", 80)

    return (
        lambda: agendadialog._build(ctx, frame, locale)[0],
        lambda: auditdialog._build(ctx, frame, locale, ()),
        lambda: axisdialog._build_axes(ctx, frame, locale, Format()),
        lambda: axisdialog._build(
            ctx,
            frame,
            locale,
            manual=False,
            lower="",
            upper="",
            tallest="1",
            hint="break_hint",
        ),
        lambda: calendardialog._build(ctx, frame, locale, Calendar()),
        lambda: formatdialog._build_number(ctx, frame, locale, Format()),
        lambda: formatdialog._build_value_line(
            ctx, frame, locale, mode=None, manual=False, value=""
        ),
        lambda: formatdialog._build_secondary_axis(ctx, frame, locale, Format()),
        lambda: gallerydialog._build(ctx, frame, locale),
        lambda: link("link_title", "link_range", "link_hint"),
        lambda: link("link_text_title", "link_cell", "link_text_hint"),
        lambda: listdialog._build(ctx, frame, locale, "gallery_title", ()),
        lambda: matrixdialog._build(ctx, frame, locale, MatrixSpec()),
        lambda: regiondialog._build(
            ctx, frame, locale, state, Region(color=0), style.DEFAULT, grid=True
        ),
        lambda: tabledialog._build(ctx, frame, locale, TableSpec()),
        lambda: textdialog._build(ctx, frame, locale, ""),
        lambda: text("label_title", "label_text"),
        lambda: text("source_title", "source_label"),
        lambda: text("legend_title_title", "legend_title_label"),
        lambda: text("note_title", "note_label"),
        lambda: themedialog._build(ctx, frame, locale, style.DEFAULT),
        lambda: trenddialog._build(ctx, frame, locale, state, None),
    )


def _cut_labels(dialog):
    """The one-line labels of ``dialog`` that are wider than their control."""
    cut = []
    for control in dialog.getControls():
        model = control.getModel()
        kinds = (f"com.sun.star.awt.UnoControl{kind}Model" for kind in TEXTUAL)
        if not any(model.supportsService(kind) for kind in kinds):
            continue
        if not model.Label or getattr(model, "MultiLine", False):
            continue
        if control.getPreferredSize().Width > control.getPosSize().Width:
            cut.append(model.Label)
    return cut


def test_every_dialog_builds_and_shows_its_labels_in_full(ctx):
    doc = new_impress(ctx)
    try:
        frame = doc.getCurrentController().getFrame()
        cut = []
        for locale in LOCALES:
            for build in _builders(ctx, frame, locale):
                dialog = build()
                cut += [(locale, label) for label in _cut_labels(dialog)]
                dialog.dispose()
        assert not cut, ascii(cut)  # the console cannot print every label
    finally:
        close(ctx, doc)
