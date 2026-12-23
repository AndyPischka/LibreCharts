from dataclasses import replace

from librecharts.core import annotations as notes
from librecharts.core import style
from librecharts.core.datasheet import (
    SAMPLES,
    sample_gantt_state,
    sample_mekko_state,
    sample_pie_state,
    sample_sankey_state,
    sample_state,
    sample_waterfall_state,
    state_from_table,
)
from librecharts.core.menu import (
    PROTOCOL,
    SEPARATOR,
    MenuItem,
    annotation_title,
    arrow_menu,
    chart_menu,
)
from librecharts.core.model import Annotation, Format, LabelKey, LabelOffset, Link

FORMAT_STATE = Format(axis=True, gridlines=True, series_names="labels")

EDIT = MenuItem("Edit chart data", PROTOCOL + "EditData")
LINK = MenuItem("Link data...", PROTOCOL + "LinkData")
EXPORT = MenuItem("Export chart data as CSV...", PROTOCOL + "ExportCsv")
TEMPLATES = (
    MenuItem("Save chart as template...", PROTOCOL + "SaveTemplate"),
    MenuItem("Insert from template", PROTOCOL + "InsertTemplate"),
    MenuItem("Import data...", PROTOCOL + "ImportData"),
)
PATTERNS = MenuItem("Show patterns", PROTOCOL + "ChangeFormat?patterns=true")
VARIANTS = (
    MenuItem("Show clustered", PROTOCOL + "ChangeChart?grouping=clustered"),
    MenuItem("Show as 100 %", PROTOCOL + "ChangeChart?percent=true"),
    MenuItem("Show as Pareto chart", PROTOCOL + "ChangeChart?pareto=true"),
    MenuItem("Floating bars", PROTOCOL + "ChangeChart?range=true"),
    MenuItem("Error bars", PROTOCOL + "ChangeChart?errors=true"),
)
WATERFALL_VARIANTS = (
    MenuItem("Horizontal", PROTOCOL + "ChangeChart?horizontal=true"),
    MenuItem("Stacked", PROTOCOL + "ChangeChart?stacked=true"),
)
LINES = MenuItem(
    "Series as lines",
    children=(
        MenuItem("Product A as line", PROTOCOL + "ChangeChart?line=0&on=true"),
        MenuItem("Product B as line", PROTOCOL + "ChangeChart?line=1&on=true"),
        MenuItem("Product C as line", PROTOCOL + "ChangeChart?line=2&on=true"),
    ),
)
SORT = MenuItem(
    "Sort categories",
    children=(
        MenuItem("Descending", PROTOCOL + "ChangeChart?sort=descending"),
        MenuItem("Ascending", PROTOCOL + "ChangeChart?sort=ascending"),
    ),
)
SERIES = MenuItem(
    "Series labels",
    children=(
        MenuItem("Show series labels", PROTOCOL + "ChangeFormat?series_names=labels"),
        MenuItem("Show legend", PROTOCOL + "ChangeFormat?series_names=legend"),
    ),
)
NUMBER_FORMAT = MenuItem("Number format...", PROTOCOL + "NumberFormat")
COMBINE_OTHER = MenuItem("Combine small segments...", PROTOCOL + "CombineOther")
FONT_SIZE = MenuItem(
    "Font size",
    children=(
        MenuItem("✓ Automatic (scheme)", PROTOCOL + "ChangeFormat?font_size=auto"),
        MenuItem("8 pt", PROTOCOL + "ChangeFormat?font_size=8"),
        MenuItem("10 pt", PROTOCOL + "ChangeFormat?font_size=10"),
        MenuItem("12 pt", PROTOCOL + "ChangeFormat?font_size=12"),
        MenuItem("14 pt", PROTOCOL + "ChangeFormat?font_size=14"),
        MenuItem("16 pt", PROTOCOL + "ChangeFormat?font_size=16"),
        MenuItem("20 pt", PROTOCOL + "ChangeFormat?font_size=20"),
        MenuItem("24 pt", PROTOCOL + "ChangeFormat?font_size=24"),
    ),
)
AXES = MenuItem("Axes...", PROTOCOL + "Axes")
TRENDS = MenuItem(
    "Trendlines",
    children=tuple(
        MenuItem(f"Add trendline: {name}", PROTOCOL + f"AddTrendline?series={index}")
        for index, name in enumerate(s.name for s in notes.measured(sample_state()).series)
    ),
)
FORMAT = MenuItem(
    "Format",
    children=(
        MenuItem("Show value axis", PROTOCOL + "ChangeFormat?axis=true"),
        PATTERNS,
        SERIES,
        FONT_SIZE,
        NUMBER_FORMAT,
        AXES,
        TRENDS,
    ),
)
FORMAT_BAR = MenuItem(
    "Format",
    children=(
        MenuItem("Show value axis", PROTOCOL + "ChangeFormat?axis=true"),
        PATTERNS,
        SERIES,
        FONT_SIZE,
        NUMBER_FORMAT,
        AXES,
    ),
)
FORMAT_MEKKO = MenuItem(
    "Format", children=(PATTERNS, SERIES, FONT_SIZE, NUMBER_FORMAT, COMBINE_OTHER, AXES)
)
FORMAT_WATERFALL = MenuItem(
    "Format",
    children=(
        MenuItem("Show value axis", PROTOCOL + "ChangeFormat?axis=true"),
        PATTERNS,
        MenuItem(
            "Legend",
            children=(MenuItem("Show legend", PROTOCOL + "ChangeFormat?show_legend=true"),),
        ),
        FONT_SIZE,
        NUMBER_FORMAT,
        AXES,
    ),
)
ARROWS = (
    MenuItem("Add difference arrow", PROTOCOL + "PickAnnotation?kind=difference"),
    MenuItem("Add level difference", PROTOCOL + "PickAnnotation?kind=difference&style=level"),
    MenuItem("Add CAGR arrow", PROTOCOL + "PickAnnotation?kind=cagr"),
)
GAPS = (
    MenuItem("Add category gap", PROTOCOL + "PickAnnotation?kind=gap"),
    MenuItem("Add group bracket", PROTOCOL + "PickAnnotation?kind=bracket"),
)
ADD = (
    SEPARATOR,
    *ARROWS,
    *GAPS,
    MenuItem("Add axis break", PROTOCOL + "AxisBreak"),
    MenuItem("Add value line...", PROTOCOL + "ValueLine"),
)
ADD_WATERFALL = (
    SEPARATOR,
    *ARROWS,
    MenuItem("Add axis break", PROTOCOL + "AxisBreak"),
    MenuItem("Add value line...", PROTOCOL + "ValueLine"),
)
LABELS = MenuItem(
    "Labels",
    children=(
        MenuItem("Move labels", PROTOCOL + "MoveLabels"),
        MenuItem("Hide label...", PROTOCOL + "SetLabel"),
        MenuItem("Change label text...", PROTOCOL + "SetLabelText"),
        MenuItem("Reset label...", PROTOCOL + "ResetLabel"),
    ),
)


def focus_menu(series: tuple[str, ...], categories: tuple[str, ...]) -> MenuItem:
    return MenuItem(
        "Focus",
        children=tuple(
            MenuItem(
                f"Series: {name}",
                PROTOCOL + f"ChangeChart?focus=series&index={index}&on=true",
            )
            for index, name in enumerate(series)
        )
        + tuple(
            MenuItem(
                f"Category: {name}",
                PROTOCOL + f"ChangeChart?focus=category&index={index}&on=true",
            )
            for index, name in enumerate(categories)
        ),
    )


SOURCE = MenuItem("Source...", PROTOCOL + "SetSource")
NOTES = MenuItem("Notes", children=(MenuItem("Add note...", PROTOCOL + "AddNote"),))
SERIES_NAMES = ("Product A", "Product B", "Product C")
YEARS = ("2023", "2024", "2025")


def format_tools(focus: MenuItem) -> tuple[MenuItem, ...]:
    return (
        SEPARATOR,
        MenuItem("Copy chart format", PROTOCOL + "CopyChartFormat"),
        MenuItem("Apply chart format", PROTOCOL + "ApplyChartFormat"),
        LABELS,
        focus,
        SOURCE,
        NOTES,
    )


def colour_menu(*names: str) -> MenuItem:
    """The "Series colour" submenu with every palette entry per series."""
    return MenuItem(
        "Series colour",
        children=tuple(
            MenuItem(
                name,
                children=tuple(
                    MenuItem(
                        f"Colour {index}",
                        PROTOCOL + f"ChangeChart?color={series}&palette={index - 1}",
                    )
                    for index in range(1, len(style.PALETTE) + 1)
                ),
            )
            for series, name in enumerate(names)
        ),
    )


def commands(item: MenuItem) -> list[str]:
    return [child.command for child in item.children]


def test_column_chart_without_annotations_offers_data_variants_sort_format_and_arrows() -> None:
    assert chart_menu(sample_state(), "en-US") == MenuItem(
        "LibreCharts",
        children=(
            EDIT,
            LINK,
            EXPORT,
            *TEMPLATES,
            *VARIANTS,
            LINES,
            colour_menu("Product A", "Product B", "Product C"),
            SORT,
            FORMAT,
            *format_tools(focus_menu(SERIES_NAMES, YEARS)),
            *ADD,
        ),
    )


def test_bar_charts_offer_the_same_variants_and_annotations() -> None:
    assert chart_menu(replace(sample_state(), kind="bar"), "en-US").children == (
        EDIT,
        LINK,
        EXPORT,
        *TEMPLATES,
        *VARIANTS,
        colour_menu("Product A", "Product B", "Product C"),
        SORT,
        FORMAT_BAR,
        *format_tools(focus_menu(SERIES_NAMES, YEARS)),
        *ADD,
    )


def test_clustered_charts_offer_the_other_variants() -> None:
    state = replace(sample_state(), grouping="clustered")
    titles = [item.title for item in chart_menu(state, "en-US").children]
    assert "Show clustered" not in titles
    assert "Show stacked" in titles
    assert "Show as 100 %" in titles


def test_a_100_percent_chart_offers_no_annotations() -> None:
    state = replace(sample_state(), percent=True)
    titles = [item.title for item in chart_menu(state, "en-US").children]
    assert "Add difference arrow" not in titles
    assert "Show stacked" in titles
    assert "Show clustered" in titles


def test_the_current_sort_order_is_not_offered_again() -> None:
    state = replace(sample_state(), sort="descending")
    sort = next(
        item for item in chart_menu(state, "en-US").children if item.title == "Sort categories"
    )
    assert [item.title for item in sort.children] == ["Data sheet order", "Ascending"]
    assert commands(sort) == [
        PROTOCOL + "ChangeChart?sort=none",
        PROTOCOL + "ChangeChart?sort=ascending",
    ]


def test_waterfall_charts_offer_horizontal_and_stacked_but_no_sort() -> None:
    assert chart_menu(sample_waterfall_state(), "en-US").children == (
        EDIT,
        LINK,
        EXPORT,
        *TEMPLATES,
        *WATERFALL_VARIANTS,
        FORMAT_WATERFALL,
        *format_tools(
            focus_menu(
                ("Level",),
                ("Start", "Growth", "New markets", "Costs", "Currency", "End"),
            )
        ),
        *ADD_WATERFALL,
    )


def test_waterfall_annotations_are_titled_with_the_step_names() -> None:
    state = replace(sample_waterfall_state(), annotations=(Annotation("difference", 0, 5),))
    titles = [child.title for child in chart_menu(state, "en-US").children]
    assert "Difference Start → End" in titles


def test_a_percent_mekko_offers_the_data_the_switch_to_units_and_the_format() -> None:
    units = MenuItem("Show with units", PROTOCOL + "ChangeChart?percent=false")
    add = (
        SEPARATOR,
        MenuItem("Add difference arrow", PROTOCOL + "PickAnnotation?kind=difference"),
        MenuItem("Add level difference", PROTOCOL + "PickAnnotation?kind=difference&style=level"),
    )
    assert chart_menu(sample_mekko_state(), "en-US").children == (
        EDIT,
        LINK,
        EXPORT,
        *TEMPLATES,
        units,
        colour_menu("Product A", "Product B", "Product C"),
        FORMAT_MEKKO,
        *format_tools(focus_menu(SERIES_NAMES, ("Europe", "Americas", "Asia", "Other"))),
        *add,
    )


def test_a_units_mekko_also_offers_the_cagr_arrow() -> None:
    state = replace(sample_mekko_state(), percent=False)
    titles = [item.title for item in chart_menu(state, "en-US").children]
    assert "Add CAGR arrow" in titles
    assert "Add axis break" not in titles


def test_a_units_mekko_offers_the_switch_back_to_percent_and_an_axis() -> None:
    state = replace(sample_mekko_state(), percent=False)
    percent = MenuItem("Als 100 % anzeigen", PROTOCOL + "ChangeChart?percent=true")
    edit = MenuItem("Diagrammdaten bearbeiten", EDIT.command)
    link = MenuItem("Daten verknüpfen...", LINK.command)
    items = chart_menu(state, "de-DE").children
    format_menu = next(item for item in items if item.title == "Format")
    export = MenuItem("Diagrammdaten als CSV exportieren...", EXPORT.command)
    templates = (
        MenuItem("Diagramm als Vorlage speichern...", PROTOCOL + "SaveTemplate"),
        MenuItem("Aus Vorlage einfügen", PROTOCOL + "InsertTemplate"),
        MenuItem("Daten importieren...", PROTOCOL + "ImportData"),
    )
    assert items[:7] == (edit, link, export, *templates, percent)
    assert format_menu.title == "Format"
    assert "Wertachse anzeigen" in [child.title for child in format_menu.children]


def test_the_format_menu_hides_what_the_chart_already_shows() -> None:
    state = replace(sample_state(), format=FORMAT_STATE)
    format_menu = next(
        item for item in chart_menu(state, "en-US").children if item.title == "Format"
    )
    assert [child.title for child in format_menu.children] == [
        "Hide value axis",
        "Hide gridlines",
        "Show patterns",
        "Series labels",
        "Font size",
        "Number format...",
        "Axes...",
        "Trendlines",
    ]
    assert commands(format_menu)[0] == PROTOCOL + "ChangeFormat?axis=false"
    assert commands(format_menu)[1] == PROTOCOL + "ChangeFormat?gridlines=false"


def test_series_labels_and_legend_are_mutually_exclusive() -> None:
    state = replace(sample_state(), format=FORMAT_STATE)
    series = next(
        child
        for item in chart_menu(state, "en-US").children
        if item.title == "Format"
        for child in item.children
        if child.title == "Series labels"
    )
    assert [child.title for child in series.children] == ["Hide series labels", "Show legend"]
    assert all(
        child.command != PROTOCOL + "ChangeFormat?series_names=labels" for child in series.children
    )


def test_annotations_are_listed_with_their_actions_and_remove_all() -> None:
    state = replace(
        sample_state(),
        annotations=(
            Annotation("difference", 0, 2),
            Annotation("cagr", 0, 1, series=1),
            Annotation("difference", 2, 1, style="level", label="absolute"),
            Annotation("axis_break", 0, 0, lower=10.0, upper=50.0),
            Annotation("category_gap", 1, 2),
            Annotation("group_bracket", 0, 1, text="Phase 1"),
            Annotation("difference", 0, 0, series=1, series_end=2),
        ),
    )
    items = chart_menu(state, "en-US").children
    annotation_items = [
        item
        for item in items
        if item.children
        and item.title
        not in (
            "Series as lines",
            "Series colour",
            "Sort categories",
            "Format",
            "Labels",
            "Focus",
            "Notes",
        )
    ]
    assert [item.title for item in annotation_items] == [
        "Difference 2023 → 2025",
        "CAGR 2023 → 2024 (Product B)",
        "Level difference 2025 → 2024",
        "Axis break (10-50)",
        "Gap between 2024 and 2025",
        "Phase 1",
        "Difference Product B vs. Product C",
    ]
    difference, cagr, level, axis_break, gap, bracket, between = annotation_items
    assert commands(difference) == [
        PROTOCOL + "ChangeAnnotation?index=0&label=absolute",
        PROTOCOL + "ChangeAnnotation?index=0&style=level",
        PROTOCOL + "RemoveAnnotation?index=0",
    ]
    assert commands(cagr) == [PROTOCOL + "RemoveAnnotation?index=1"]
    assert commands(level) == [
        PROTOCOL + "ChangeAnnotation?index=2&label=percent",
        PROTOCOL + "ChangeAnnotation?index=2&style=bracket",
        PROTOCOL + "RemoveAnnotation?index=2",
    ]
    assert commands(axis_break) == [
        PROTOCOL + "EditAxisBreak",
        PROTOCOL + "RemoveAnnotation?index=3",
    ]
    assert commands(gap) == [PROTOCOL + "RemoveAnnotation?index=4"]
    assert commands(bracket) == [
        PROTOCOL + "EditBracketText?index=5",
        PROTOCOL + "RemoveAnnotation?index=5",
    ]
    assert commands(between) == [
        PROTOCOL + "ChangeAnnotation?index=6&label=absolute",
        PROTOCOL + "ChangeAnnotation?index=6&style=level",
        PROTOCOL + "RemoveAnnotation?index=6",
    ]
    assert items[-1].command == PROTOCOL + "RemoveAnnotations"


def test_a_sankey_menu_offers_difference_arrows_but_no_level() -> None:
    state = replace(sample_sankey_state(), annotations=(Annotation("difference", 0, 2),))
    items = chart_menu(state, "en-US").children
    offered = [item.command for item in items if item.command]
    assert PROTOCOL + "PickAnnotation?kind=difference" in offered
    assert PROTOCOL + "PickAnnotation?kind=difference&style=level" not in offered
    listed = [item for item in items if item.title == "Difference Coal → Industry"]
    assert len(listed) == 1
    assert commands(listed[0]) == [
        PROTOCOL + "ChangeAnnotation?index=0&label=absolute",
        PROTOCOL + "RemoveAnnotation?index=0",
    ]  # no style toggle: a Sankey draws every difference as a bracket (ADR 0052)


def test_hidden_annotations_are_not_listed_but_keep_their_index() -> None:
    state = replace(
        sample_state(),
        annotations=(Annotation("difference", 0, 9), Annotation("difference", 0, 1)),
    )
    listed = [
        item
        for item in chart_menu(state, "en-US").children
        if item.children
        and item.title
        not in (
            "Series as lines",
            "Series colour",
            "Sort categories",
            "Format",
            "Labels",
            "Focus",
            "Notes",
        )
    ]
    assert len(listed) == 1
    assert commands(listed[0])[-1] == PROTOCOL + "RemoveAnnotation?index=1"


def test_menu_is_translated() -> None:
    state = replace(sample_state(), annotations=(Annotation("difference", 0, 1),))
    titles = [item.title for item in chart_menu(state, "de-DE").children]
    assert "Diagrammdaten bearbeiten" in titles
    assert "Differenz 2023 → 2024" in titles
    assert "Kategorien sortieren" in titles
    assert "Format" in titles


def test_a_value_line_is_named_after_its_value_or_statistic() -> None:
    data = notes.measured(sample_state())
    assert annotation_title(Annotation("value_line", 0, 0, value=42.0), data, "en-US") == (
        "Value line (42)"
    )
    assert annotation_title(Annotation("value_line", 0, 0), data, "en-US") == "Value line (average)"
    median = Annotation("value_line", 0, 0, value_line_mode="median")
    assert annotation_title(median, data, "en-US") == "Value line (median)"
    assert annotation_title(median, data, "de-DE") == "Wertlinie (Median)"
    # an explicit value wins over the mode, as in value_line.resolved()
    both = Annotation("value_line", 0, 0, value=42.0, value_line_mode="median")
    assert annotation_title(both, data, "en-US") == "Value line (42)"


def test_a_line_chart_menu_offers_interpolation() -> None:
    line = state_from_table("line", "stacked", [[None, "2024"], ["Sales", 10]])
    titles = [item.title for item in chart_menu(line, "en-US").children]
    assert "Interpolate missing values" in titles  # the current variant (gaps) is not shown
    bridged = replace(line, interpolate=True)
    bridged_titles = [item.title for item in chart_menu(bridged, "en-US").children]
    assert "No interpolation" in bridged_titles
    assert "Interpolate missing values" not in bridged_titles


def test_the_line_submenu_toggles_each_series_and_its_axis() -> None:
    state = replace(sample_state(), lines=(1,), secondary=(1,))
    lines = next(
        item for item in chart_menu(state, "en-US").children if item.title == "Series as lines"
    )
    assert [item.title for item in lines.children] == [
        "Product A as line",
        "Product B as column",
        "Product B on primary axis",
        "Product C as line",
    ]
    assert [item.command for item in lines.children] == [
        PROTOCOL + "ChangeChart?line=0&on=true",
        PROTOCOL + "ChangeChart?line=1&on=false",
        PROTOCOL + "ChangeChart?secondary=1&on=false",
        PROTOCOL + "ChangeChart?line=2&on=true",
    ]


def test_a_line_on_the_primary_axis_offers_the_secondary_one() -> None:
    state = replace(sample_state(), lines=(0,))
    lines = next(
        item for item in chart_menu(state, "en-US").children if item.title == "Series as lines"
    )
    assert "Product A on secondary axis" in [item.title for item in lines.children]
    assert [item.command for item in lines.children][1] == PROTOCOL + (
        "ChangeChart?secondary=0&on=true"
    )


def test_bar_and_100_percent_charts_have_no_line_submenu() -> None:
    for state in (
        replace(sample_state(), kind="bar"),
        replace(sample_state(), percent=True),
    ):
        titles = [item.title for item in chart_menu(state, "de-DE").children]
        assert "Reihen als Linien" not in titles


def test_line_and_area_charts_offer_their_own_annotations() -> None:
    line = state_from_table("line", "stacked", [[None, "2024"], ["Sales", 10]])
    area = state_from_table("area", "stacked", [[None, "2024"], ["Sales", 10]])
    line_titles = [item.title for item in chart_menu(line, "en-US").children]
    area_titles = [item.title for item in chart_menu(area, "en-US").children]
    assert "Add difference arrow" in line_titles
    assert "Add difference arrow" not in area_titles
    assert "Add value line..." in area_titles
    line_format = next(
        item for item in chart_menu(line, "en-US").children if item.title == "Format"
    )
    assert "Hide point markers" in [item.title for item in line_format.children]


def test_a_linked_chart_shows_its_data_and_offers_update_and_the_link_commands() -> None:
    state = replace(sample_state(), link=Link("file:///C:/x.xlsx", "Sheet1", "A1:D4"))
    items = chart_menu(state, "en-US").children
    assert items[:3] == (
        MenuItem("Show chart data", PROTOCOL + "EditData"),
        MenuItem("Update link", PROTOCOL + "UpdateLink"),
        MenuItem(
            "Data link",
            children=(
                MenuItem("Change link...", PROTOCOL + "LinkData"),
                MenuItem("Open source file", PROTOCOL + "OpenSource"),
                MenuItem("Remove link", PROTOCOL + "RemoveLink"),
            ),
        ),
    )
    assert LINK not in items


def test_a_harvey_ball_menu_offers_next_and_the_other_levels() -> None:
    from librecharts.core.elements import Element
    from librecharts.core.menu import element_menu

    menu = element_menu(Element.harvey(50), "en-US")
    assert [c.command for c in menu.children] == [
        PROTOCOL + "SetElement?next=1",
        PROTOCOL + "SetElement?harvey=0",
        PROTOCOL + "SetElement?harvey=25",
        PROTOCOL + "SetElement?harvey=75",
        PROTOCOL + "SetElement?harvey=100",
    ]


def test_a_check_mark_menu_offers_the_other_symbols() -> None:
    from librecharts.core.elements import Element
    from librecharts.core.menu import element_menu

    menu = element_menu(Element.check("tick"), "de-DE")
    assert [c.command for c in menu.children[1:]] == [
        PROTOCOL + "SetElement?check=cross",
        PROTOCOL + "SetElement?check=empty",
    ]


def labels_of(state) -> MenuItem:
    return next(item for item in chart_menu(state, "en").children if item.title == "Labels")


def test_moved_labels_can_be_reset() -> None:
    plain = labels_of(sample_state())
    assert "ResetLabels" not in [item.command.removeprefix(PROTOCOL) for item in plain.children]
    moved = replace(sample_state(), labels=(LabelOffset(LabelKey("total", 0), 0.0, -500.0),))
    commands = [item.command.removeprefix(PROTOCOL) for item in labels_of(moved).children]
    assert commands.index("MoveLabels") + 1 == commands.index("ResetLabels")
    german_labels = next(
        item for item in chart_menu(moved, "de").children if item.title == "Beschriftungen"
    )
    german = {item.command.removeprefix(PROTOCOL): item.title for item in german_labels.children}
    assert german["MoveLabels"] == "Beschriftungen verschieben"
    assert german["ResetLabels"] == "Beschriftungen zurücksetzen"


def test_a_gantt_chart_has_no_movable_labels() -> None:
    moved = replace(sample_gantt_state(), labels=(LabelOffset(LabelKey("total", 0), 0.0, 1.0),))
    commands = [item.command.removeprefix(PROTOCOL) for item in chart_menu(moved, "en").children]
    assert "MoveLabels" not in commands
    assert "ResetLabels" not in commands


def test_a_gantt_chart_offers_import() -> None:
    menu = chart_menu(sample_gantt_state(), "en")
    import_menu = next(item for item in menu.children if item.title == "Import")
    assert [item.title for item in import_menu.children] == [
        "From CSV...",
        "From ProjectLibre...",
    ]
    assert commands(import_menu) == [
        PROTOCOL + "ImportGanttCsv",
        PROTOCOL + "ImportGanttProject",
    ]


def test_a_linked_gantt_chart_offers_no_import() -> None:
    linked = replace(
        sample_gantt_state(),
        link=Link(url="file:///x.ods", sheet="Sheet1", range="A1:B2"),
    )
    assert "Import" not in [item.title for item in chart_menu(linked, "en").children]


def test_a_gantt_chart_offers_working_days() -> None:
    menu = chart_menu(sample_gantt_state(), "en")
    working = next(item for item in menu.children if item.title == "Working days")
    assert [item.title for item in working.children] == ["Monday to Friday", "Custom..."]
    assert commands(working) == [
        PROTOCOL + "ChangeChart?working=weekdays",
        PROTOCOL + "WorkingDays",
    ]
    german = next(
        item
        for item in chart_menu(sample_gantt_state(), "de").children
        if item.title == "Arbeitstage"
    )
    assert [item.title for item in german.children] == [
        "Montag bis Freitag",
        "Benutzerdefiniert...",
    ]


def test_a_pie_chart_offers_segment_sorting() -> None:
    menu = chart_menu(sample_pie_state(), "en-US")
    sort = next(item for item in menu.children if item.title == "Sort segments")
    assert [item.title for item in sort.children] == ["Descending", "Ascending"]
    assert commands(sort) == [
        PROTOCOL + "ChangeChart?sort=descending",
        PROTOCOL + "ChangeChart?sort=ascending",
    ]


def test_arrow_from_here_starts_the_pick_at_the_clicked_column() -> None:
    menu = arrow_menu(sample_state(), (1, None), "en")
    assert menu is not None
    assert menu.title == "Arrow from here"
    assert [child.command for child in menu.children] == [
        "org.librecharts:PickAnnotation?kind=difference&from=1",
        "org.librecharts:PickAnnotation?kind=difference&style=level&from=1",
        "org.librecharts:PickAnnotation?kind=cagr&from=1",
    ]


def test_arrow_from_here_names_the_series_of_a_bar_and_only_offers_what_the_chart_has() -> None:
    menu = arrow_menu(SAMPLES["pie"](), (0, 2), "en")
    assert menu is not None
    assert all(child.command.endswith("&from=0&from_series=2") for child in menu.children)
    assert arrow_menu(SAMPLES["gantt"](), (0, None), "en") is None
