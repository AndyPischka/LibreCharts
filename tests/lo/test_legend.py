# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Legends (ADR 0053): switching them, their look as shapes, and what a reload keeps."""

from helpers import (
    close,
    dispatch,
    first_page,
    new_impress,
    save_and_reload,
)

from librecharts.lo import store

PREFIX = "org.librecharts:"
ELLIPSE = "com.sun.star.drawing.EllipseShape"


def _chart(ctx, kind="InsertColumnChart"):
    doc = new_impress(ctx)
    dispatch(ctx, doc, PREFIX + kind)
    ((_, chart_id),) = store.find_charts(first_page(doc))
    doc.getCurrentController().select(store.find_charts(first_page(doc))[0][0])
    return doc, chart_id


def _stored_format(doc, chart_id):
    state = store.read_state(doc, chart_id)
    assert state is not None
    return state.format


def _format(ctx, doc, chart_id, query):
    dispatch(ctx, doc, f"{PREFIX}ChangeFormat?{query}")
    return _stored_format(doc, chart_id)


def _shapes(doc):
    """The shape type and text of every child of the chart, read in one pass."""
    ((group, _),) = store.find_charts(first_page(doc))
    found = []
    for i in range(group.getCount()):
        child = group.getByIndex(i)
        found.append((child.ShapeType, child.String))
    return found


def _texts(doc):
    return [text for _, text in _shapes(doc)]


def test_the_legend_is_switched_on_and_styled(ctx):
    doc, chart_id = _chart(ctx)
    try:
        assert _format(ctx, doc, chart_id, "show_legend=true").series_names == "legend"
        assert "Product A" in _texts(doc)
        _format(ctx, doc, chart_id, "legend_symbol=circle")
        assert [kind for kind, _ in _shapes(doc)].count(ELLIPSE) == 3  # one per series
        _format(ctx, doc, chart_id, "legend=inside_top_left")
        _format(ctx, doc, chart_id, "legend_frame=true")
        dispatch(ctx, doc, PREFIX + "LegendTitle?legend_title=Products")
        assert "Products" in _texts(doc)
        assert _format(ctx, doc, chart_id, "show_legend=false").series_names == "labels"
        assert [kind for kind, _ in _shapes(doc)].count(ELLIPSE) == 0
    finally:
        close(ctx, doc)


def test_the_look_of_a_legend_survives_odp_and_pptx(ctx):
    doc, chart_id = _chart(ctx)
    try:
        for query in ("show_legend=true", "legend=right", "legend_symbol=circle"):
            wanted = _format(ctx, doc, chart_id, query)
        for fmt in ("odp", "pptx"):
            reloaded = save_and_reload(ctx, doc, fmt)
            try:
                ((_, reloaded_id),) = store.find_charts(first_page(reloaded))
                assert _stored_format(reloaded, reloaded_id) == wanted, fmt
            finally:
                close(ctx, reloaded)
    finally:
        close(ctx, doc)


def test_a_waterfall_chart_gets_a_legend(ctx):
    doc, chart_id = _chart(ctx, "InsertWaterfallChart")
    try:
        _format(ctx, doc, chart_id, "show_legend=true")
        texts = _texts(doc)
        assert "Increase" in texts or "Zunahme" in texts, texts
    finally:
        close(ctx, doc)
