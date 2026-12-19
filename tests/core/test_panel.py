from dataclasses import replace
from pathlib import Path

from librecharts.core.datasheet import (
    sample_gantt_state,
    sample_mekko_state,
    sample_scatter_state,
    sample_state,
    sample_waterfall_state,
    state_from_table,
)
from librecharts.core.menu import PROTOCOL
from librecharts.core.model import Annotation, Calendar, Link
from librecharts.core.panel import content


def test_insert_buttons_are_always_enabled() -> None:
    panel = content(None, False, "en-US")
    assert [b.command for b in panel.insert] == [
        PROTOCOL + c
        for c in (
            "InsertColumnChart",
            "InsertBarChart",
            "InsertLineChart",
            "InsertAreaChart",
            "InsertWaterfallChart",
            "InsertMekkoChart",
            "InsertPieChart",
            "InsertScatterChart",
            "InsertButterflyChart",
            "InsertGanttChart",
            "InsertDumbbellChart",
            "InsertBulletChart",
            "InsertFunnelChart",
            "InsertBoxplotChart",
            "InsertTableChart",
            "InsertMatrixChart",
        )
    ]
    assert all(b.enabled for b in panel.insert)


def test_a_column_chart_offers_its_variants_and_the_sort_cycle() -> None:
    panel = content(sample_state(), True, "en-US")
    assert [b.command for b in panel.options] == [
        PROTOCOL + "ChangeChart?grouping=stacked",
        PROTOCOL + "ChangeChart?grouping=clustered",
        PROTOCOL + "ChangeChart?percent=true",
        PROTOCOL + "ChangeChart?pareto=true",
        PROTOCOL + "ChangeChart?range=true",
        PROTOCOL + "ChangeChart?range=false",
        PROTOCOL + "ChangeChart?errors=true",
        PROTOCOL + "ChangeChart?errors=false",
        PROTOCOL + "ChangeChart?sort=descending",
    ]
    # the current variants are shown but disabled
    assert [b.enabled for b in panel.options] == [
        False,
        True,
        True,
        True,
        True,
        False,
        True,
        False,
        True,
    ]


def test_a_line_chart_offers_error_bars_and_interpolation() -> None:
    line = state_from_table("line", "stacked", [[None, "2024"], ["Sales", 1]])
    panel = content(line, True, "en-US")
    assert [b.command for b in panel.options] == [
        PROTOCOL + "ChangeChart?errors=true",
        PROTOCOL + "ChangeChart?errors=false",
        PROTOCOL + "ChangeChart?interpolate=true",
        PROTOCOL + "ChangeChart?interpolate=false",
    ]
    # the current variants are shown but disabled
    assert [b.enabled for b in panel.options] == [True, False, True, False]


def test_a_100_percent_chart_says_so_and_disables_the_100_percent_button() -> None:
    panel = content(replace(sample_state(), percent=True), True, "en-US")
    assert panel.status.startswith("Column chart (100 %), ")
    assert [b.enabled for b in panel.options] == [True, True, False, True, True]


def test_a_gantt_chart_with_a_calendar_says_so_and_offers_working_days() -> None:
    panel = content(sample_gantt_state(), True, "en-US")
    assert panel.status == "Gantt chart, 9 rows"
    assert [b.command for b in panel.options][-3:] == [
        PROTOCOL + "ChangeChart?working=all",
        PROTOCOL + "ChangeChart?working=weekdays",
        PROTOCOL + "WorkingDays",
    ]
    assert [b.command for b in panel.edit] == [
        PROTOCOL + "EditData",
        PROTOCOL + "ImportGanttCsv",
        PROTOCOL + "ImportGanttProject",
        PROTOCOL + "ExportCsv",
        PROTOCOL + "SaveTemplate",
        PROTOCOL + "InsertTemplate",
        PROTOCOL + "ImportData",
        PROTOCOL + "InsertFromClipboard",
    ]
    linked = content(
        replace(
            sample_gantt_state(),
            link=Link(url="file:///x.ods", sheet="Sheet1", range="A1:B2"),
        ),
        True,
        "en-US",
    )
    assert [b.enabled for b in linked.edit] == [True, False, False, True, True, True, False, True]
    working = content(
        replace(sample_gantt_state(), calendar=Calendar((0, 1, 2, 3, 4))), True, "en-US"
    )
    assert working.status == "Gantt chart, 9 rows, working days"


def test_without_a_chart_everything_else_is_disabled() -> None:
    panel = content(None, False, "en-US")
    assert panel.status == "No chart selected."
    assert not any(
        b.enabled
        for b in (*panel.edit, *panel.add, panel.remove_all)
        if b.command not in (PROTOCOL + "InsertTemplate", PROTOCOL + "InsertFromClipboard")
    )
    assert panel.rows == ()


def test_orphaned_chart_says_so_and_cannot_be_edited() -> None:
    panel = content(None, True, "en-US")
    assert "not in this presentation" in panel.status
    assert not any(
        b.enabled
        for b in (*panel.edit, *panel.add)
        if b.command not in (PROTOCOL + "InsertTemplate", PROTOCOL + "InsertFromClipboard")
    )


def test_column_chart_enables_edit_and_annotations() -> None:
    state = sample_state()
    panel = content(state, True, "en-US")
    assert panel.status.startswith("Column chart, ")
    assert all(b.enabled for b in (*panel.edit, *panel.add))
    assert not panel.remove_all.enabled
    assert panel.rows == ()


def test_bar_and_waterfall_charts_can_be_annotated() -> None:
    bar = content(replace(sample_state(), kind="bar"), True, "en-US")
    assert all(b.enabled for b in bar.add)
    waterfall = {b.title: b.enabled for b in content(sample_waterfall_state(), True, "en-US").add}
    assert waterfall["Add difference arrow"]
    assert not waterfall["Add category gap"]
    assert not waterfall["Add group bracket"]


def test_a_percent_mekko_offers_the_difference_arrows_and_the_switch_to_units() -> None:
    panel = content(sample_mekko_state(), True, "en-US")
    assert panel.edit[0].enabled
    assert [b.title for b in panel.options] == ["Show with units"]
    assert panel.options[0].command == PROTOCOL + "ChangeChart?percent=false"
    assert all(b.enabled for b in panel.options)
    add = {b.title: b.enabled for b in panel.add}
    assert add["Add difference arrow"]  # percentage points between segment levels
    assert add["Add level difference"]
    assert not add["Add CAGR arrow"]
    assert not add["Add axis break"]
    assert not add["Add category gap"]


def test_a_units_mekko_says_so_and_offers_percent() -> None:
    panel = content(replace(sample_mekko_state(), percent=False), True, "en-US")
    assert panel.status.startswith("Marimekko chart (units), ")
    assert panel.options[0].command == PROTOCOL + "ChangeChart?percent=true"


def test_only_charts_with_options_get_an_options_button() -> None:
    assert content(sample_scatter_state(), True, "en-US").options == ()
    assert content(None, True, "en-US").options == ()
    assert content(None, False, "en-US").options == ()


def test_annotations_are_listed_with_their_remove_command() -> None:
    state = replace(
        sample_state(),
        annotations=(Annotation("difference", 0, 1), Annotation("axis_break", 0, 0)),
    )
    panel = content(state, True, "en-US")
    assert [r.remove for r in panel.rows] == [
        "RemoveAnnotation?index=0",
        "RemoveAnnotation?index=1",
    ]
    assert panel.rows[1].title == "Axis break (auto)"
    assert panel.remove_all.enabled


def test_annotations_that_are_not_drawn_are_not_listed() -> None:
    state = replace(sample_state(), annotations=(Annotation("difference", 0, 99),))
    assert content(state, True, "en-US").rows == ()


def test_texts_follow_the_locale() -> None:
    assert content(None, False, "de-DE").status == "Kein Diagramm ausgewählt."


def test_built_in_colour_schemes_are_translated() -> None:
    panel = content(None, False, "de-DE")
    assert panel.scheme == "Standard"
    assert [b.title for b in panel.schemes] == ["Standard", "Grau", "Hoher Kontrast"]
    # the commands keep the scheme's stored name, so the translation never reaches the document
    assert [b.command for b in panel.schemes] == [
        PROTOCOL + f"SetScheme?name={name}" for name in ("Default", "Grey", "High contrast")
    ]


def test_a_custom_colour_scheme_keeps_its_name() -> None:
    assert content(None, False, "de-DE", scheme_name="Acme").scheme == "Acme"


def test_line_and_area_charts_report_their_kind() -> None:
    line = state_from_table("line", "stacked", [[None, "2024", "2025"], ["Sales", 1, 2]])
    area = state_from_table("area", "stacked", [[None, "2024", "2025"], ["Sales", 1, 2]])
    assert content(line, True, "en-US").status == "Line chart, 2 categories"
    assert content(area, True, "en-US").status == "Area chart, 2 categories"
    assert content(replace(area, percent=True), True, "en-US").status == (
        "Area chart (100 %), 2 categories"
    )


def test_a_combination_chart_reports_its_lines() -> None:
    panel = content(replace(sample_state(), lines=(1,)), True, "en-US")
    assert panel.status.startswith("Column chart with lines, ")


def test_a_butterfly_chart_with_extra_series_says_so_in_a_sentence() -> None:
    state = state_from_table(
        "butterfly", "stacked", [[None, "2024"], ["Men", 1], ["Women", 2], ["Other", 3]]
    )
    assert content(state, True, "en-US").status.endswith(". Only the first two series are drawn.")


def test_line_and_area_charts_offer_only_their_annotation_buttons() -> None:
    area = state_from_table("area", "stacked", [[None, "2024"], ["Sales", 1]])
    enabled = {b.title: b.enabled for b in content(area, True, "en-US").add}
    assert enabled["Add value line..."]
    assert not enabled["Add difference arrow"]
    assert not enabled["Add axis break"]
    assert not enabled["Add category gap"]
    assert not enabled["Add group bracket"]
    line = state_from_table("line", "stacked", [[None, "2024"], ["Sales", 1]])
    line_enabled = {b.title: b.enabled for b in content(line, True, "en-US").add}
    assert line_enabled["Add difference arrow"]
    assert not line_enabled["Add category gap"]
    assert not line_enabled["Add group bracket"]


def test_a_chart_with_its_own_data_offers_a_link() -> None:
    panel = content(sample_state(), True, "en-US")
    assert panel.link_status == ""
    assert [(b.title, b.command, b.enabled) for b in panel.link] == [
        ("Link data...", PROTOCOL + "LinkData", True)
    ]
    assert not content(None, False, "en-US").link[0].enabled


def test_a_linked_chart_shows_its_source_and_the_link_commands() -> None:
    link = Link("file:///C:/Reports/Sales.xlsx", "Sheet1", "A1:D4", updated="2026-10-29T14:03")
    panel = content(replace(sample_state(), link=link), True, "de-DE")
    assert panel.edit[0].title == "Diagrammdaten anzeigen"
    assert panel.link_status == (
        "Verknüpft mit Sales.xlsx, Sheet1!A1:D4, aktualisiert 29.10.2026 14:03."
    )
    assert [b.command for b in panel.link] == [
        PROTOCOL + c for c in ("UpdateLink", "LinkData", "OpenSource", "RemoveLink")
    ]
    assert all(b.enabled for b in panel.link)


def test_update_all_links_is_always_offered() -> None:
    for panel in (content(None, False, "en-US"), content(sample_state(), True, "en-US")):
        assert panel.update_all.command == PROTOCOL + "UpdateAllLinks"
        assert panel.update_all.enabled


def test_element_and_arrange_buttons_follow_the_selection() -> None:
    none = content(None, False, "en-US")
    assert [b.enabled for b in none.elements] == [
        True,
        True,
        False,
        True,
        True,
        True,
        True,
        True,
    ]
    assert not any(b.enabled for b in none.arrange)

    two = content(None, False, "en-US", element_selected=True, shapes_selected=2)
    assert two.elements[2].enabled
    assert all(b.enabled for b in two.arrange)

    three = content(None, False, "en-US", shapes_selected=3)
    swap = [b for b in three.arrange if b.command.endswith("op=swap")]
    assert [b.enabled for b in swap] == [False]
    assert sum(b.enabled for b in three.arrange) == len(three.arrange) - 1


def test_the_two_pyramid_buttons_insert_upright_and_inverted() -> None:
    panel = content(None, False, "en-US")
    pyramids = [b for b in panel.elements if b.command.startswith(PROTOCOL + "InsertGraphic")]
    assert [b.command for b in pyramids] == [
        PROTOCOL + "InsertGraphic?kind=process",
        PROTOCOL + "InsertGraphic?kind=chevron",
        PROTOCOL + "InsertGraphic?kind=pyramid",
        PROTOCOL + "InsertGraphic?kind=pyramid&inverted=true",
    ]
    assert [b.icon for b in pyramids] == [
        "insert_process",
        "insert_chevron",
        "insert_pyramid",
        "insert_pyramid_inverted",
    ]


def test_element_and_arrange_buttons_have_icons() -> None:
    panel = content(None, False, "en-US")
    images = Path(__file__).parents[2] / "extension" / "images"
    buttons = (*panel.insert, *panel.elements, *panel.arrange)
    assert all(b.icon for b in buttons), [b.title for b in buttons if not b.icon]
    icons = [b.icon for b in buttons]
    assert len(set(icons)) == len(icons)
    for icon in icons:
        for size in (16, 26):
            assert (images / f"{icon}_{size}.png").is_file(), icon


def test_agenda_buttons_follow_the_agenda() -> None:
    commands = [PROTOCOL + c for c in ("InsertAgenda", "StartChapter", "UpdateAgenda")]
    none = content(None, False, "en-US")
    assert [b.command for b in none.agenda] == commands
    assert [b.enabled for b in none.agenda] == [True, False, False]

    content_slide = content(None, False, "de-DE", has_agenda=True)
    assert [b.title for b in content_slide.agenda] == [
        "Agenda einfügen",
        "Kapitel hier beginnen",
        "Agenda aktualisieren",
    ]
    # Start chapter is enabled on the agenda slide too: the panel does not learn of a slide
    # change (no selection or modify event), so the current slide is stale; the command refuses.
    assert [b.enabled for b in content_slide.agenda] == [True, True, True]


def test_the_document_section_checks_the_corporate_design_and_a_chart_exports_csv() -> None:
    panel = content(sample_state(), True, "en-US")
    assert [(b.title, b.command, b.enabled) for b in panel.design] == [
        ("Palette and font", PROTOCOL + "Theme", True),
        ("Alternative text for every element", PROTOCOL + "AltTextAll", True),
        ("Check corporate design...", PROTOCOL + "CheckDesign", True),
        ("Audit presentation...", PROTOCOL + "AuditDeck", True),
        ("Export deck specification...", PROTOCOL + "ExportDeckSpec", True),
    ]
    export = next(b for b in panel.edit if b.command == PROTOCOL + "ExportCsv")
    assert export.enabled
    assert not next(
        b for b in content(None, False, "en").edit if b.command.endswith("ExportCsv")
    ).enabled


def test_the_simulation_is_a_switch_with_the_current_kind_pressed() -> None:
    off = content(None, False, "en-US")
    assert [(b.title, b.command, b.enabled) for b in off.simulation] == [
        ("Off", PROTOCOL + "SimulateColorblind?kind=off", False),
        ("Deuteranopia", PROTOCOL + "SimulateColorblind?kind=deuteranopia", True),
        ("Protanopia", PROTOCOL + "SimulateColorblind?kind=protanopia", True),
        ("Tritanopia", PROTOCOL + "SimulateColorblind?kind=tritanopia", True),
    ]
    on = content(None, False, "en-US", simulation="protanopia")
    assert [b.enabled for b in on.simulation] == [True, True, False, True]


def test_a_mekko_panel_offers_combining_small_segments() -> None:
    panel = content(sample_mekko_state(), True, "en-US")
    buttons = {b.title: b for b in panel.format}
    assert buttons["Combine small segments..."].command == PROTOCOL + "CombineOther"
    assert buttons["Combine small segments..."].enabled
    other = content(sample_state(), True, "en-US")
    assert "Combine small segments..." not in {b.title for b in other.format}


def test_the_checkbox_shows_whether_a_new_chart_opens_its_data() -> None:
    on, off = content(None, False, "de"), content(None, False, "de", open_data=False)
    assert on.open_data.on
    assert not off.open_data.on
    assert on.open_data.title == "Daten nach dem Einfügen öffnen"
    assert on.open_data.command_off == "org.librecharts:OpenDataOnInsert?on=false"
    assert on.open_data.command_on == "org.librecharts:OpenDataOnInsert?on=true"
