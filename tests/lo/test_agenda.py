# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""The agenda in a real LibreOffice: main slide, dividers, update and undo (ADR 0022)."""

import tempfile
from pathlib import Path

import uno
from helpers import close, dispatch, new_impress, save_and_reload, uno_command

from librecharts.core import agenda as core
from librecharts.core import agendadraft, style
from librecharts.core.messages import text
from librecharts.lo import agenda, agendadialog, ui

INSERT = "org.librecharts:InsertAgenda"
START = "org.librecharts:StartChapter"
UPDATE = "org.librecharts:UpdateAgenda"


def _deck(ctx, count):
    """A hidden presentation of ``count`` slides, each with a text box "Slide <n>"."""
    doc = new_impress(ctx)
    pages = doc.getDrawPages()
    while pages.getCount() < count:
        pages.insertNewByIndex(pages.getCount() - 1)
    for index in range(count):
        page = pages.getByIndex(index)
        box = doc.createInstance("com.sun.star.drawing.TextShape")
        page.add(box)
        box.String = f"Slide {index + 1}"
    return doc


def _go(doc, label):
    """Make the slide ``label`` ("Slide 3", "agenda") the current one."""
    index = _outline(doc).index(label)
    doc.getCurrentController().setCurrentPage(doc.getDrawPages().getByIndex(index))


def _outline(doc):
    """Every slide in order: "Slide <n>", "agenda" or "divider <highlighted title>"."""
    pages = doc.getDrawPages()
    outline = []
    for index in range(pages.getCount()):
        page = pages.getByIndex(index)
        entry = "?"
        for i in range(page.getCount()):
            shape = page.getByIndex(i)
            role = core.role(shape.Name)
            if role == core.MAIN:
                entry = "agenda"
                break
            if role is not None:
                entry = "divider " + _highlighted(shape)
                break
            if shape.String.startswith("Slide "):
                entry = shape.String
        outline.append(entry)
    return outline


def _page_shapes(page):
    return [page.getByIndex(i) for i in range(page.getCount())]


def _shapes(doc):
    pages = doc.getDrawPages()
    return [s for i in range(pages.getCount()) for s in _page_shapes(pages.getByIndex(i))]


def _first_paragraph(shape):
    return shape.getText().createEnumeration().nextElement()


def _list(doc, role=core.MAIN):
    """The list shape of the agenda slide with ``role``."""
    pages = doc.getDrawPages()
    for index in range(pages.getCount()):
        page = pages.getByIndex(index)
        for i in range(page.getCount()):
            shape = page.getByIndex(i)
            if core.role(shape.Name) == role:
                return shape
    raise AssertionError(f"no agenda list {role!r}")


def _paragraphs(shape):
    """(text, bold, colour) of every paragraph of a list, read from its first text portion:
    after reloading, the paragraph itself reports its style."""
    found = []
    enumeration = shape.getText().createEnumeration()
    while enumeration.hasMoreElements():
        paragraph = enumeration.nextElement()
        portion = paragraph.createEnumeration().nextElement()
        found.append((paragraph.getString(), portion.CharWeight > 100, portion.CharColor))
    return found


def _highlighted(shape):
    bold = [line for line, is_bold, _ in _paragraphs(shape) if is_bold]
    return ",".join(core.parse_titles("\n".join(bold)))


def _titles(doc):
    return core.parse_titles(_list(doc).String)


def _undo_depth(doc):
    return len(doc.getUndoManager().getAllUndoActionTitles())


def _with_two_chapters(ctx):
    """Slides 1-5, the agenda after slide 1, chapters starting at slides 2 and 4."""
    doc = _deck(ctx, 5)
    _go(doc, "Slide 1")
    dispatch(ctx, doc, INSERT)
    _go(doc, "Slide 2")
    dispatch(ctx, doc, START)
    _go(doc, "Slide 4")
    dispatch(ctx, doc, START)
    return doc


def test_insert_agenda_adds_a_main_slide_after_the_current_one_in_one_undo_step(ctx):
    doc = _deck(ctx, 3)
    try:
        _go(doc, "Slide 1")
        depth = _undo_depth(doc)

        dispatch(ctx, doc, INSERT)

        assert _outline(doc) == ["Slide 1", "agenda", "Slide 2", "Slide 3"]
        current = doc.getCurrentController().getCurrentPage()
        assert agenda.role_of_page(current) == core.MAIN
        locale = ui.ui_locale(ctx)
        placeholders = [text("agenda_placeholder", locale, number=str(n)) for n in (1, 2, 3)]
        assert [line for line, _, _ in _paragraphs(_list(doc))] == [
            f"{n}\t{title}" for n, title in enumerate(placeholders, 1)
        ]
        titles = [current.getByIndex(i).String for i in range(current.getCount())]
        assert text("agenda_title", locale) in titles
        assert agenda.stored(doc)
        assert _undo_depth(doc) == depth + 1

        uno_command(ctx, doc, ".uno:Undo")
        assert _outline(doc) == ["Slide 1", "Slide 2", "Slide 3"]
        assert not agenda.stored(doc)

        uno_command(ctx, doc, ".uno:Redo")
        assert _outline(doc) == ["Slide 1", "agenda", "Slide 2", "Slide 3"]
        assert _titles(doc) == tuple(placeholders)
    finally:
        close(ctx, doc)


def test_dividers_start_the_chapters_and_highlight_them(ctx):
    doc = _with_two_chapters(ctx)
    try:
        first, second, third = _titles(doc)
        assert _outline(doc) == [
            "Slide 1",
            "agenda",
            f"divider {first}",
            "Slide 2",
            "Slide 3",
            f"divider {second}",
            "Slide 4",
            "Slide 5",
        ]
        current = doc.getCurrentController().getCurrentPage()
        role = agenda.role_of_page(current)
        assert role not in (None, core.MAIN)
        assert role is not None

        lines = _paragraphs(_list(doc, role))
        muted = style.mix(style.TEXT_COLOR, style.WHITE, core.MUTED_SHARE)
        assert lines == [
            (f"1\t{first}\t3", False, muted),
            (f"2\t{second}\t6", True, core.accent(style.DEFAULT)),
            (f"3\t{third}", False, muted),
        ]
        main, divider = _list(doc), _list(doc, role)
        assert (divider.Position.X, divider.Position.Y) == (main.Position.X, main.Position.Y)
        assert (divider.Size.Width, divider.Size.Height) == (main.Size.Width, main.Size.Height)
        paragraph = divider.getText().createEnumeration().nextElement()
        right = paragraph.ParaTabStops[-1]
        width = divider.Size.Width - divider.TextLeftDistance - divider.TextRightDistance
        assert (right.Alignment.value, right.Position) == ("RIGHT", width - agenda.INDENT)
        assert current.Layout == agenda.TITLE_ONLY
        assert text("agenda_title", ui.ui_locale(ctx)) in [
            current.getByIndex(i).String for i in range(current.getCount())
        ]

        depth = _undo_depth(doc)
        uno_command(ctx, doc, ".uno:Undo")
        assert _outline(doc)[5] == "Slide 4"
        assert _undo_depth(doc) == depth - 1
    finally:
        close(ctx, doc)


def test_update_follows_the_edited_main_list_in_one_undo_step(ctx):
    doc = _with_two_chapters(ctx)
    try:
        third = _titles(doc)[2]
        edited = f"Intro\n{third}"
        _list(doc).String = edited  # renames chapter 1, deletes chapter 2
        depth = _undo_depth(doc)

        dispatch(ctx, doc, UPDATE)

        assert _outline(doc) == [
            "Slide 1",
            "agenda",
            "divider Intro",
            "Slide 2",
            "Slide 3",
            "Slide 4",
            "Slide 5",
        ]
        assert [line for line, _, _ in _paragraphs(_list(doc))] == ["1\tIntro\t3", f"2\t{third}"]
        assert _undo_depth(doc) == depth + 1

        uno_command(ctx, doc, ".uno:Undo")
        assert _outline(doc)[5].startswith("divider ")
        assert _outline(doc)[6] == "Slide 4"
        assert _list(doc).String == edited

        uno_command(ctx, doc, ".uno:Redo")
        assert "Slide 4" in _outline(doc)
        assert _outline(doc)[5] == "Slide 4"
        assert _titles(doc) == ("Intro", third)
    finally:
        close(ctx, doc)


def test_update_keeps_the_formatting_of_the_main_list_and_the_dividers_take_it(ctx):
    doc = _with_two_chapters(ctx)
    try:
        shape = _list(doc)
        cursor = shape.getText().createTextCursorByRange(_first_paragraph(shape))
        cursor.CharColor = 0x0000AA
        cursor.CharPosture = uno.Enum("com.sun.star.awt.FontSlant", "ITALIC")
        cursor.ParaBottomMargin = 800
        titles = _titles(doc)

        dispatch(ctx, doc, UPDATE)

        paragraph = _first_paragraph(_list(doc))
        portion = paragraph.createEnumeration().nextElement()
        assert (portion.CharColor, portion.CharPosture.value) == (0x0000AA, "ITALIC")
        assert paragraph.ParaBottomMargin == 800
        assert _titles(doc) == titles
        assert _list(doc).TextFitToSize.value == "AUTOFIT"
        divider = next(s for s in _shapes(doc) if core.role(s.Name) not in (None, core.MAIN))
        muted = style.mix(0x0000AA, style.WHITE, core.MUTED_SHARE)
        assert muted in [color for _, _, color in _paragraphs(divider)]
        assert _first_paragraph(divider).ParaBottomMargin == 800
    finally:
        close(ctx, doc)


def test_a_line_that_starts_with_a_tab_becomes_a_subchapter(ctx):
    doc = _with_two_chapters(ctx)
    try:
        first, second, third = _titles(doc)
        _list(doc).String = f"{first}\n\tDetail\n{second}\n{third}"

        dispatch(ctx, doc, UPDATE)

        shape = _list(doc)
        assert [line for line, _, _ in _paragraphs(shape)] == [
            f"1\t{first}\t3",
            "1.1\tDetail",
            f"2\t{second}\t6",
            f"3\t{third}",
        ]
        margins = []
        enumeration = shape.getText().createEnumeration()
        while enumeration.hasMoreElements():
            margins.append(enumeration.nextElement().ParaLeftMargin)
        assert margins[1] > margins[0] == margins[2]
        # the subchapter shows on the divider of its own chapter only
        first_divider, second_divider = (
            next(s for s in _page_shapes(doc.getDrawPages().getByIndex(i)) if core.role(s.Name))
            for i in (2, 5)
        )
        assert "1.1\tDetail" in first_divider.String
        assert "Detail" not in second_divider.String

        dispatch(ctx, doc, UPDATE)  # the written list reads back the same
        assert [line for line, _, _ in _paragraphs(_list(doc))][1] == "1.1\tDetail"
    finally:
        close(ctx, doc)


def test_start_chapter_here_starts_the_subchapter_listed_next(ctx):
    doc = _with_two_chapters(ctx)  # Slide 1, agenda, divider, 2, 3, divider, 4, 5
    try:
        first, second, third = _titles(doc)
        _list(doc).String = f"{first}\n\tDetail\n{second}\n{third}"
        _go(doc, "Slide 3")

        dispatch(ctx, doc, START)

        assert _outline(doc)[2:7] == [
            f"divider {first}",
            "Slide 2",
            "divider Detail",
            "Slide 3",
            f"divider {second}",
        ]
        assert len(_titles(doc)) == 4  # no new chapter
    finally:
        close(ctx, doc)


def test_a_divider_with_own_content_stays_when_its_chapter_goes(ctx):
    doc = _with_two_chapters(ctx)
    try:
        divider = doc.getDrawPages().getByIndex(5)  # the second chapter's divider
        box = doc.createInstance("com.sun.star.drawing.TextShape")
        divider.add(box)
        box.String = "Own note"
        first, _, third = _titles(doc)
        _list(doc).String = f"{first}\n{third}"

        dispatch(ctx, doc, UPDATE)

        pages = doc.getDrawPages()
        assert pages.getCount() == 8  # nothing removed
        assert [s.String for s in _page_shapes(pages.getByIndex(5))].count("Own note") == 1
        assert not any(core.role(s.Name) for s in _page_shapes(pages.getByIndex(5)))

        uno_command(ctx, doc, ".uno:Undo")
        assert doc.getDrawPages().getCount() == 8
        restored = _page_shapes(doc.getDrawPages().getByIndex(5))
        assert any(core.role(s.Name) for s in restored)
        assert "Own note" in [s.String for s in restored]

        uno_command(ctx, doc, ".uno:Redo")
        assert not any(core.role(s.Name) for s in _page_shapes(doc.getDrawPages().getByIndex(5)))
    finally:
        close(ctx, doc)


def test_a_chapter_started_between_two_others_is_new(ctx):
    doc = _with_two_chapters(ctx)
    try:
        _go(doc, "Slide 3")
        dispatch(ctx, doc, START)

        titles = _titles(doc)
        assert len(titles) == 4
        assert titles[1] == text("agenda_new_chapter", ui.ui_locale(ctx))
        assert _outline(doc) == [
            "Slide 1",
            "agenda",
            f"divider {titles[0]}",
            "Slide 2",
            f"divider {titles[1]}",
            "Slide 3",
            f"divider {titles[2]}",
            "Slide 4",
            "Slide 5",
        ]
        # the divider of the third chapter moved one slide down, its page number with it
        assert [line for line, _, _ in _paragraphs(_list(doc))] == [
            f"1\t{titles[0]}\t3",
            f"2\t{titles[1]}\t5",
            f"3\t{titles[2]}\t7",
            f"4\t{titles[3]}",
        ]
    finally:
        close(ctx, doc)


def _links(shape):
    """(number, target) of every link in a list."""
    found = []
    paragraphs = shape.getText().createEnumeration()
    while paragraphs.hasMoreElements():
        portions = paragraphs.nextElement().createEnumeration()
        while portions.hasMoreElements():
            portion = portions.nextElement()
            if portion.TextPortionType == "TextField":
                found.append((portion.TextField.Representation, portion.TextField.URL))
    return found


def _target(doc, number):
    return "#" + doc.getDrawPages().getByIndex(number - 1).Name


def test_page_numbers_are_links_to_the_dividers_and_follow_on_save(ctx):
    doc = _with_two_chapters(ctx)
    try:
        assert _links(_list(doc)) == [("3", _target(doc, 3)), ("6", _target(doc, 6))]
        shape = _list(doc)  # the numbers end at the right edge of the content, without an inset
        first_line = _first_paragraph(shape)
        end = first_line.ParaLeftMargin + first_line.ParaTabStops[-1].Position
        assert abs(shape.TextLeftDistance + end - shape.Size.Width) <= 2
        assert shape.TextRightDistance == 0
        dispatch(ctx, doc, UPDATE)  # writing again must not eat into the titles
        dispatch(ctx, doc, UPDATE)
        first, second, third = _titles(doc)
        assert _list(doc).String == f"1\t{first}\t3\n2\t{second}\t6\n3\t{third}"
        divider = next(s for s in _page_shapes(doc.getDrawPages().getByIndex(2)) if s.Name)
        assert [number for number, _ in _links(divider)] == ["3", "6"]

        doc.getDrawPages().insertNewByIndex(0)  # the dividers move one slide down
        _list(doc).String = _list(doc).String + "\nTyped, not updated"
        depth = _undo_depth(doc)
        again = save_and_reload(ctx, doc, "odp")
        try:
            for saved in (doc, again):
                lines = [line for line, _, _ in _paragraphs(_list(saved))]
                assert lines == [
                    f"1\t{first}\t4",
                    f"2\t{second}\t7",
                    f"3\t{third}",
                    "Typed, not updated",
                ]
                assert _links(_list(saved)) == [("4", _target(saved, 4)), ("7", _target(saved, 7))]
            assert _undo_depth(doc) == depth
        finally:
            close(ctx, again)

        path = Path(tempfile.mkdtemp(prefix="librecharts_")) / "saved.odp"
        url = uno.systemPathToFileUrl(str(path))
        doc.storeAsURL(url, ())  # "Save as", then "Save" with the dividers one slide down
        doc.getDrawPages().insertNewByIndex(0)
        doc.store()
        assert [number for number, _ in _links(_list(doc))] == ["5", "8"]
        assert not doc.isModified()  # the refresh is part of what was saved
    finally:
        close(ctx, doc)


def test_the_page_number_of_a_subchapter_ends_where_those_of_the_chapters_do(ctx):
    doc = _with_two_chapters(ctx)
    try:
        (a, _, one), (b, _, two), (c, _, three) = _stored(doc)
        for level in (2, 1):
            _edit(ctx, doc, [(a, 1, one), (b, level, two), (c, 1, three)])
            paragraphs = _list(doc).getText().createEnumeration()
            paragraphs.nextElement()
            second = paragraphs.nextElement()
            # LibreOffice shortens the tab by the first line's indent unless the margin makes up
            indent = second.ParaLeftMargin + second.ParaFirstLineIndent
            assert second.ParaRightMargin == (-indent if level == 2 else 0)
    finally:
        close(ctx, doc)


def _edit(ctx, doc, chapters, remove=(), place=()):
    """What the dialog does on OK: ``chapters`` are (id, level, title)."""
    edit = agendadraft.Edit(
        tuple(core.Chapter(i, title, level) for i, level, title in chapters), remove, place
    )
    dispatch(ctx, doc, "org.librecharts:EditAgenda?" + agendadraft.to_query(edit))


def _stored(doc):
    return [(c[0], 1 if "." not in c[1] else 2, c[2]) for c in agenda.chapters(doc)]


def test_the_dialog_inserts_an_agenda_in_one_undo_step(ctx):
    doc = _deck(ctx, 3)
    try:
        _go(doc, "Slide 1")
        depth = _undo_depth(doc)

        _edit(ctx, doc, [("a" * 12, 1, "Market"), ("b" * 12, 2, "Rivals")])

        assert _outline(doc) == ["Slide 1", "agenda", "Slide 2", "Slide 3"]
        assert _list(doc).String == "1\tMarket\n1.1\tRivals"
        assert _undo_depth(doc) == depth + 1
        uno_command(ctx, doc, ".uno:Undo")
        assert _outline(doc) == ["Slide 1", "Slide 2", "Slide 3"]
    finally:
        close(ctx, doc)


def test_the_dialog_renames_reorders_and_places_dividers(ctx):
    doc = _with_two_chapters(ctx)  # Slide 1, agenda, divider, 2, 3, divider, 4, 5
    try:
        first, second, third = _stored(doc)
        characters = _list(doc).getText().createTextCursorByRange(_first_paragraph(_list(doc)))
        characters.CharPosture = uno.Enum("com.sun.star.awt.FontSlant", "ITALIC")
        _go(doc, "Slide 3")
        before, listed, depth = _outline(doc), _list(doc).String, _undo_depth(doc)

        # rename the first, swap the other two, a divider for the third before "Slide 3",
        # none for the second any more
        renamed = (first[0], 1, "Ausblick")
        _edit(ctx, doc, [renamed, third, second], remove=(second[0],), place=((third[0], 5),))

        names = ["Ausblick", third[2], second[2]]
        assert _titles(doc) == tuple(names)
        assert _outline(doc) == [
            "Slide 1",
            "agenda",
            "divider Ausblick",
            "Slide 2",
            f"divider {third[2]}",
            "Slide 3",
            "Slide 4",
            "Slide 5",
        ]
        assert [number for number, _ in _links(_list(doc))] == ["3", "5"]
        assert _first_paragraph(_list(doc)).createEnumeration().nextElement().CharPosture.value == (
            "ITALIC"
        )
        assert _undo_depth(doc) == depth + 1
        after = _outline(doc)

        uno_command(ctx, doc, ".uno:Undo")
        assert (_outline(doc), _list(doc).String) == (before, listed)
        uno_command(ctx, doc, ".uno:Redo")
        assert _outline(doc) == after
    finally:
        close(ctx, doc)


def test_moving_a_divider_with_own_content_leaves_the_slide_and_undo_brings_it_back(ctx):
    doc = _with_two_chapters(ctx)
    try:
        divider = doc.getDrawPages().getByIndex(2)
        note = doc.createInstance("com.sun.star.drawing.TextShape")
        divider.add(note)
        note.String = "Mine"
        first = _stored(doc)[0]
        _go(doc, "Slide 3")
        before = _outline(doc)

        _edit(ctx, doc, _stored(doc), remove=(first[0],), place=((first[0], 5),))

        outline = _outline(doc)
        assert outline[4:6] == [f"divider {first[2]}", "Slide 3"]
        assert outline[2] == "?"  # a normal slide with the user's text
        assert "Mine" in [s.String for s in _page_shapes(doc.getDrawPages().getByIndex(2))]

        uno_command(ctx, doc, ".uno:Undo")
        assert _outline(doc) == before
        uno_command(ctx, doc, ".uno:Redo")
        assert _outline(doc) == outline
    finally:
        close(ctx, doc)


def test_a_chapter_without_a_divider_can_start_on_any_slide(ctx):
    doc = _with_two_chapters(ctx)
    try:
        third = _stored(doc)[2]
        _go(doc, "Slide 5")

        dispatch(ctx, doc, f"{START}?id={third[0]}")

        assert _outline(doc)[-2:] == [f"divider {third[2]}", "Slide 5"]
        current = doc.getCurrentController().getCurrentPage()
        assert agenda.role_of_page(current) == third[0]
        assert [c[3] for c in agenda.chapters(doc)] == [3, 6, 8]
    finally:
        close(ctx, doc)


def _click(session, name):
    """The event a click on the button ``name`` sends; ``press`` would skip how it is told apart."""
    event = uno.createUnoStruct("com.sun.star.awt.ActionEvent")
    event.Source = session.dialog.getControl(name)
    session.actionPerformed(event)


def test_the_dialog_places_dividers_before_any_slide(ctx):
    doc = _with_two_chapters(ctx)  # Slide 1, agenda, divider, 2, 3, divider, 4, 5
    try:
        controller = doc.getCurrentController()
        _go(doc, "Slide 3")
        start = agenda.draft(doc, controller, ui.ui_locale(ctx))
        assert (start.starts, start.current) == ((4, 5, 7, 8), 5)
        titles = agenda.slide_titles(doc, start.starts)
        assert titles[8] == "Slide 5"
        session = agendadialog.Session(ctx, controller.getFrame(), start, titles)
        try:
            control = session.dialog.getControl
            enabled = lambda name: session.dialog.getModel().getByName(name).Enabled  # noqa: E731
            assert (enabled("place"), enabled("remove"), enabled("up")) == (True, True, False)

            _click(session, "new")  # behind the first chapter
            control("title").setText("Added")
            session.textChanged(None)  # not sent for a text set by code
            _click(session, "to_subchapter")
            assert control("slide").getSelectedItem().endswith("Slide 3")  # the current slide
            control("slide").selectItemPos(3, True)  # "Slide 5"
            session.itemStateChanged(None)
            _click(session, "place")
            assert [session.data.getCellData(1, row).strip() for row in range(4)][1] == "Added"
            assert session.data.getCellData(0, 1) == "1.1"
            assert session.data.getCellData(2, 1) != "-"
            assert session.dialog.getModel().getByName("hint").Label  # out of order now

            control("title").setText("")
            session.textChanged(None)
            _click(session, "ok")
            unfinished = session.outcome  # a chapter needs a title, so the dialog stays open
            assert unfinished is None
            control("title").setText("Added")
            session.textChanged(None)
            session.open(3)  # "Chapter 3" has no divider to go to
            assert getattr(session, "outcome", None) is None
            session.open(1)  # applies and goes to the new one
            change: agendadraft.Edit | None = getattr(session, "outcome", None)
        finally:
            session.dialog.dispose()
        assert change is not None
        assert [(c.title, c.level) for c in change.chapters][1] == ("Added", 2)
        assert change.place == ((change.chapters[1].id, 8),)
        assert (change.remove, change.show) == ((), change.chapters[1].id)

        dispatch(ctx, doc, "org.librecharts:EditAgenda?" + agendadraft.to_query(change))

        assert _outline(doc)[-2:] == ["divider Added", "Slide 5"]
        assert agenda.role_of_page(controller.getCurrentPage()) == change.chapters[1].id
    finally:
        close(ctx, doc)


def test_the_dialog_lays_its_controls_out_for_its_size(ctx):
    doc = _with_two_chapters(ctx)
    try:
        controller = doc.getCurrentController()
        start = agenda.draft(doc, controller, ui.ui_locale(ctx))
        session = agendadialog.Session(ctx, controller.getFrame(), start, {})
        try:
            model = session.dialog.getModel()
            assert model.Sizeable

            def layout():
                names = ("rows", "new", "title", "ok")
                found = (model.getByName(name) for name in names)
                return [(c.PositionX, c.PositionY, c.Width, c.Height) for c in found]

            def resize(wider, higher):
                size = session.dialog.getPosSize()
                event = uno.createUnoStruct("com.sun.star.awt.WindowEvent")
                event.Width, event.Height = size.Width + wider, size.Height + higher
                session.windowResized(event)

            smallest = layout()
            resize(200, 100)
            rows, new, title, ok = layout()
            wider = rows[2] - smallest[0][2]
            higher = rows[3] - smallest[0][3]
            assert wider > higher > 0
            assert new == (smallest[1][0] + wider, *smallest[1][1:])
            assert title[1:3] == (smallest[2][1] + higher, smallest[2][2] + wider)
            assert ok[:2] == (smallest[3][0] + wider, smallest[3][1] + higher)

            resize(-100, -100)  # smaller than the smallest: nothing moves over anything
            assert layout() == smallest
        finally:
            session.dialog.dispose()
    finally:
        close(ctx, doc)


def test_a_new_agenda_takes_dividers_for_the_slides_behind_it(ctx):
    doc = _deck(ctx, 4)
    try:
        _go(doc, "Slide 1")
        start = agenda.draft(doc, doc.getCurrentController(), ui.ui_locale(ctx))
        assert (start.main, start.starts) == (1, (2, 3, 4))
        first, second = start.chapters[:2]

        _edit(
            ctx,
            doc,
            [(first.id, 1, "Market"), (second.id, 1, "Outlook")],
            place=((first.id, 2), (second.id, 4)),
        )

        assert _outline(doc) == [
            "Slide 1",
            "agenda",
            "divider Market",
            "Slide 2",
            "Slide 3",
            "divider Outlook",
            "Slide 4",
        ]
        dispatch(ctx, doc, f"org.librecharts:ShowChapter?id={second.id}")
        current = doc.getCurrentController().getCurrentPage()
        assert agenda.role_of_page(current) == second.id
        uno_command(ctx, doc, ".uno:Undo")
        assert _outline(doc) == ["Slide 1", "Slide 2", "Slide 3", "Slide 4"]
    finally:
        close(ctx, doc)


def test_commands_that_cannot_run_change_nothing(ctx):
    doc = _deck(ctx, 3)
    try:
        _go(doc, "Slide 2")
        dispatch(ctx, doc, START)  # no agenda yet
        dispatch(ctx, doc, UPDATE)
        assert _outline(doc) == ["Slide 1", "Slide 2", "Slide 3"]

        dispatch(ctx, doc, INSERT)
        _go(doc, "Slide 2")
        dispatch(ctx, doc, INSERT)  # a second agenda
        _go(doc, "agenda")
        dispatch(ctx, doc, START)  # on the agenda slide
        _go(doc, "Slide 1")
        dispatch(ctx, doc, START)  # on the first slide
        _list(doc).String = "\n"
        dispatch(ctx, doc, UPDATE)  # no chapters
        assert _outline(doc) == ["Slide 1", "Slide 2", "agenda", "Slide 3"]
    finally:
        close(ctx, doc)


def test_the_agenda_survives_odp_and_pptx(ctx):
    doc = _with_two_chapters(ctx)
    try:
        before = _outline(doc)
        for fmt in ("odp", "pptx"):
            again = save_and_reload(ctx, doc, fmt)
            try:
                assert _outline(again) == before, (fmt, _outline(again), before)
                assert agenda.stored(again), fmt
                assert [number for number, _ in _links(_list(again))] == ["3", "6"], fmt
                titles = _titles(again)
                _list(again).String = "\n".join(("Renamed", *titles[1:]))

                dispatch(ctx, again, UPDATE)

                assert _outline(again)[2] == "divider Renamed", (fmt, _outline(again))
                assert _outline(again)[5] == f"divider {titles[1]}", fmt
            finally:
                close(ctx, again)
    finally:
        close(ctx, doc)
