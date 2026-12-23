# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""The sample presentation that new users start from."""

import time

from helpers import close, desktop, dispatch, new_impress, skip_on_headless_linux

from librecharts.lo import store


def _presentations(ctx):
    found = []
    components = desktop(ctx).getComponents().createEnumeration()
    while components.hasMoreElements():
        component = components.nextElement()
        if component.supportsService("com.sun.star.presentation.PresentationDocument"):
            found.append(component)
    return found


def test_the_sample_is_a_new_presentation_with_charts_and_an_agenda(ctx):
    skip_on_headless_linux("the sample opens in a window of its own")
    doc = new_impress(ctx)
    sample = None
    try:
        dispatch(ctx, doc, "org.librecharts:OpenSample")
        deadline = time.monotonic() + 30
        while sample is None:
            assert time.monotonic() < deadline, "the sample did not open"
            time.sleep(0.2)
            sample = next(
                (
                    other
                    for other in _presentations(ctx)
                    if other.RuntimeUID != doc.RuntimeUID
                    and store.read_property(other, store.AGENDA_PROPERTY) is not None
                    and not other.isModified()
                ),
                None,
            )
        pages = sample.getDrawPages()
        assert pages.getCount() == 7  # title, agenda, divider, two charts, divider, Gantt
        charts = [store.find_charts(pages.getByIndex(i)) for i in range(pages.getCount())]
        assert [i for i, found in enumerate(charts) if found] == [3, 4, 6]
        assert doc.getDrawPages().getCount() == 1  # the calling presentation is untouched
    finally:
        if sample is not None:
            close(ctx, sample)
        close(ctx, doc)
