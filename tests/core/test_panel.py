from dataclasses import replace
from pathlib import Path

import pytest

from librecharts.core import format as formats
from librecharts.core import options, style
from librecharts.core.datasheet import (
    SAMPLES,
    sample_candlestick_state,
    sample_gantt_state,
    sample_mekko_state,
    sample_sankey_state,
    sample_scatter_state,
    sample_state,
    sample_waterfall_state,
    state_from_table,
)
from librecharts.core.gallery import command_of
from librecharts.core.menu import PROTOCOL
from librecharts.core.model import (
    Annotation,
    Calendar,
    ChartKind,
    ChartState,
    Link,
    Note,
    Trend,
)
from librecharts.core.panel import (
    DEFAULT_COLLAPSED,
    Choice,
    Context,
    Flow,
    Swatches,
    Toggle,
    content,
    flow_columns,
    is_collapsed,
    structure,
    toggled,
)
from tests.core.panel_views import buttons, choice, commands, entries, every_command, label, toggle


def _series_table(kind: ChartKind) -> ChartState:
    return state_from_table(
        kind, "stacked", [[None, "2024", "2025"], ["Sales", 1, 2], ["Costs", 3, 4]]
    )


def _states() -> list[ChartState]:
    column = sample_state()
    return [
        column,
        replace(column, kind="bar"),
        replace(column, percent=True),
        replace(column, lines=(1,), secondary=(1,)),
        replace(column, errors=True),
        replace(column, range=True, grouping="clustered"),
        _series_table("line"),
        _series_table("area"),
        _series_table("butterfly"),
        _series_table("dumbbell"),
        state_from_table("pie", "stacked", [[None, "2024"], ["Sales", 1]]),
        sample_waterfall_state(),
        sample_mekko_state(),
        sample_scatter_state(),
        sample_gantt_state(),
    ]


def _run(state: ChartState, command: str) -> ChartState | None:
    """The state after a ``ChangeChart`` or ``ChangeFormat`` command; ``None`` for others."""
    name, _, query = command.removeprefix(PROTOCOL).partition("?")
    if name == "ChangeChart":
        return options.changed(state, query)
    if name == "ChangeFormat":
        return replace(state, format=formats.settled(state, state.format, query))
    return None


def _ids(state: ChartState) -> str:
    return state.kind


@pytest.mark.parametrize("state", _states(), ids=_ids)
def test_every_command_the_panel_offers_is_valid(state: ChartState) -> None:
    panel = content(state, True, "en-US")
    for section in panel.charts:
        for control in section.controls:
            if isinstance(control, Toggle) and not control.enabled:
                continue
            for command in commands(control):
                _run(state, command)  # raises ValueError for an option the chart rejects


@pytest.mark.parametrize("state", _states(), ids=_ids)
def test_a_list_shows_the_state_its_command_leads_to(state: ChartState) -> None:
    for section in content(state, True, "en-US").charts:
        for control in section.controls:
            if not isinstance(control, Choice):
                continue
            for position, option in enumerate(control.options):
                after = _run(state, option.command)
                if after is not None:
                    shown = choice(content(after, True, "en-US"), control.key)
                    assert shown.options[shown.current or 0].command == option.command
                    assert shown.current is not None, (control.key, position)


@pytest.mark.parametrize("state", _states(), ids=_ids)
def test_a_new_value_keeps_the_structure(state: ChartState) -> None:
    before = content(state, True, "en-US").charts
    changed = replace(state, format=replace(state.format, patterns=not state.format.patterns))
    assert structure(content(changed, True, "en-US").charts) == structure(before)


def test_every_pair_of_variants_gives_a_valid_chart() -> None:
    one = state_from_table("column", "stacked", [[None, "2024", "2025"], ["Sales", 1, 2]])
    prices = replace(sample_candlestick_state(), candlestick=False)
    pairs = [
        (state, first, second)
        for state in (one, prices)
        for first in options.offered(state)
        for second in options.offered(state)
    ]
    assert {first for _, first, _ in pairs} == set(options.VARIANTS)
    for state, first, second in pairs:
        start = options.changed(state, f"variant={first}")
        after = options.changed(start, f"variant={second}")
        assert options.variant_of(after) == second


def test_a_variant_drops_what_it_forbids_in_one_step() -> None:
    state = replace(sample_state(), lines=(1,), secondary=(1,), trends=(Trend(0),))
    percent = options.changed(state, "variant=percent")
    assert (percent.lines, percent.secondary, percent.trends) == ((), (), ())
    assert options.changed(replace(sample_state(), errors=True), "variant=floating").range


def test_pareto_is_offered_for_a_single_series_only() -> None:
    several = choice(content(sample_state(), True, "en-US"), "variant")
    assert "Show as Pareto chart" not in [o.title for o in several.options]
    one = state_from_table("column", "stacked", [[None, "2024", "2025"], ["Sales", 1, 2]])
    single = choice(content(one, True, "en-US"), "variant")
    assert "Show as Pareto chart" in [o.title for o in single.options]


def test_insert_buttons_are_always_enabled() -> None:
    panel = content(None, False, "en-US")
    first = buttons(panel, "insert")[0]
    assert first.command == PROTOCOL + "InsertChart"
    assert first.shortcut
    icons = panel.find("insert")
    assert icons is not None
    assert commands(icons) == [PROTOCOL + command_of(kind) for kind in SAMPLES]
    assert all(b.enabled for b in buttons(panel, "insert"))


def test_without_a_chart_only_insert_and_the_status_are_shown() -> None:
    panel = content(None, False, "en-US")
    assert [s.key for s in panel.charts] == ["insert", "chart"]
    assert label(panel, "status") == "No chart selected."
    orphaned = content(None, True, "en-US")
    assert "not in this presentation" in label(orphaned, "status")
    assert [s.key for s in orphaned.charts] == ["insert", "chart"]
    assert label(content(None, False, "de-DE"), "status") == "Kein Diagramm ausgewählt."


def test_a_chart_has_all_its_sections() -> None:
    panel = content(sample_state(), True, "en-US")
    assert [s.key for s in panel.charts] == [
        "insert", "chart", "data", "format", "legend", "axes", "series", "labels",
        "annotations",
    ]  # fmt: skip
    pie = content(state_from_table("pie", "stacked", [[None, "a"], ["S", 1]]), True, "en-US")
    assert pie.section("axes") is None
    table = state_from_table("table", "stacked", [[None, "a"], ["S", 1]])
    assert content(table, True, "en-US").section("series") is None


def test_the_variant_and_sort_order_are_lists() -> None:
    panel = content(sample_state(), True, "en-US")
    variant = choice(panel, "variant")
    assert variant.options[variant.current or 0].command.endswith("variant=stacked")
    sort = choice(panel, "sort")
    assert [o.command.removeprefix(PROTOCOL + "ChangeChart?") for o in sort.options] == [
        "sort=none",
        "sort=descending",
        "sort=ascending",
    ]
    assert sort.current == 0


def test_a_switch_the_variant_rules_out_is_shown_disabled() -> None:
    assert toggle(content(sample_state(), True, "en-US"), "errors").enabled
    percent = content(replace(sample_state(), percent=True), True, "en-US")
    assert label(percent, "status").startswith("Column chart (100 %), ")
    assert not toggle(percent, "errors").enabled
    assert not toggle(percent, "as_line").enabled
    assert not toggle(percent, "trendline").enabled


def test_custom_working_days_have_no_current_entry() -> None:
    panel = content(sample_gantt_state(), True, "en-US")
    assert choice(panel, "working").current == 0
    custom = replace(sample_gantt_state(), calendar=Calendar((0, 1, 2)))
    working = choice(content(custom, True, "en-US"), "working")
    assert working.current is None
    assert working.options[-1].command == PROTOCOL + "WorkingDays"


def test_the_series_list_serves_all_series_options() -> None:
    state = replace(sample_state(), lines=(1,), trends=(Trend(1),))
    panel = content(state, True, "en-US", Context(series=1))
    assert choice(panel, "series").current == 1
    assert toggle(panel, "as_line").on
    assert toggle(panel, "trendline").on
    assert toggle(panel, "trendline").command_off == PROTOCOL + "RemoveTrendline?series=1"
    assert not toggle(content(state, True, "en-US"), "as_line").on
    assert PROTOCOL + "EditTrendline?series=1" in every_command(panel)
    # a pick that the chart no longer has falls back to the last series
    assert choice(content(state, True, "en-US", Context(series=99)), "series").current == (
        len(choice(panel, "series").options) - 1
    )


def test_the_swatches_show_the_colour_of_the_series() -> None:
    panel = content(replace(sample_state(), colors=(None, 3)), True, "en-US", Context(series=1))
    swatches = panel.find("colour")
    assert isinstance(swatches, Swatches)
    assert [c.current for c in swatches.colours] == [i == 3 for i in range(len(style.PALETTE))]
    assert swatches.colours[1].command.endswith("color=1&palette=default")
    assert swatches.colours[2].command.endswith("color=1&palette=2")
    assert content(sample_waterfall_state(), True, "en-US").find("colour") is None


def test_focus_can_be_cleared() -> None:
    state = options.changed(sample_state(), "focus=series&index=0&on=true")
    panel = content(state, True, "en-US")
    assert toggle(panel, "focus").on
    assert PROTOCOL + "ClearFocus" in every_command(panel)


def test_annotations_are_listed_with_their_actions() -> None:
    state = replace(
        sample_state(),
        annotations=(Annotation("difference", 0, 1), Annotation("axis_break", 0, 0)),
    )
    listed = entries(content(state, True, "en-US"))
    assert [[a.command.removeprefix(PROTOCOL) for a in e.actions] for e in listed] == [
        ["RemoveAnnotation?index=0"],
        ["EditAxisBreak", "RemoveAnnotation?index=1"],
    ]
    assert listed[1].title == "Axis break (auto)"


def test_annotations_that_are_not_drawn_are_not_listed() -> None:
    state = replace(sample_state(), annotations=(Annotation("difference", 0, 99),))
    panel = content(state, True, "en-US")
    assert entries(panel) == []
    assert label(panel, "no_annotations")


def test_notes_are_listed_in_the_labels_section() -> None:
    state = replace(sample_state(), notes=(Note("Look here", 0.5, 0.5),))
    note = content(state, True, "en-US").find("note:0")
    assert note is not None
    assert PROTOCOL + "RemoveNote?index=0" in commands(note)


def test_only_annotations_the_chart_supports_are_enabled() -> None:
    def enabled(state: ChartState) -> dict[str, bool]:
        return {b.title: b.enabled for b in buttons(content(state, True, "en-US"), "annotations")}

    waterfall = enabled(sample_waterfall_state())
    assert waterfall["Add difference arrow"]
    assert not waterfall["Add category gap"]
    mekko = enabled(sample_mekko_state())
    assert mekko["Add level difference"]
    assert not mekko["Add CAGR arrow"]
    area = enabled(_series_table("area"))
    assert area["Add value line..."]
    assert not area["Add difference arrow"]
    sankey = enabled(sample_sankey_state())
    assert sankey["Add difference arrow"]
    assert not sankey["Add level difference"]  # no stacked series (ADR 0052)
    assert not sankey["Add CAGR arrow"]


def test_a_sankey_arrow_is_listed_with_its_node_names() -> None:
    state = replace(sample_sankey_state(), annotations=(Annotation("difference", 0, 2),))
    listed = entries(content(state, True, "en-US"))
    assert [e.title for e in listed] == ["Difference Coal → Industry"]
    assert [a.command.removeprefix(PROTOCOL) for a in listed[0].actions] == [
        "RemoveAnnotation?index=0"
    ]


def test_a_linked_chart_shows_its_source_and_cannot_import() -> None:
    link = Link("file:///C:/Reports/Sales.xlsx", "Sheet1", "A1:D4", updated="2026-10-29T14:03")
    panel = content(replace(sample_state(), link=link), True, "de-DE")
    assert label(panel, "link_status") == (
        "Verknüpft mit Sales.xlsx, Sheet1!A1:D4, aktualisiert 29.10.2026 14:03."
    )
    found = {b.command.removeprefix(PROTOCOL): b for b in buttons(panel, "data")}
    assert set(found) >= {"UpdateLink", "LinkData", "OpenSource", "RemoveLink"}
    assert not found["ImportData"].enabled
    own = buttons(content(sample_state(), True, "en"), "data")
    assert own[0].command == PROTOCOL + "LinkData"


def test_element_and_arrange_buttons_follow_the_selection() -> None:
    none = content(None, False, "en-US")
    assert [b.enabled for b in buttons(none, "elements")].count(False) == 1
    assert not any(b.enabled for b in buttons(none, "arrange"))
    two = content(None, False, "en-US", Context(element_selected=True, shapes_selected=2))
    assert all(b.enabled for b in (*buttons(two, "elements"), *buttons(two, "arrange")))
    three = buttons(content(None, False, "en-US", Context(shapes_selected=3)), "arrange")
    assert [b.enabled for b in three if b.command.endswith("op=swap")] == [False]
    assert sum(b.enabled for b in three) == len(three) - 1


def test_element_and_arrange_buttons_have_icons() -> None:
    panel = content(None, False, "en-US")
    images = Path(__file__).parents[2] / "extension" / "images"
    found = [
        *(b for b in buttons(panel, "insert") if b.command.endswith("Chart")),
        *buttons(panel, "elements"),
        *buttons(panel, "arrange"),
    ]
    icons = [b.icon for b in found]
    assert all(icons)
    assert len(set(icons)) == len(icons)
    for icon in icons:
        for size in (16, 26):
            assert (images / f"{icon}_{size}.png").is_file(), icon


def test_agenda_buttons_follow_the_agenda() -> None:
    assert [b.enabled for b in buttons(content(None, False, "en-US"), "agenda")] == [
        True,
        True,
        False,
        False,
    ]
    german = buttons(content(None, False, "de-DE", Context(has_agenda=True)), "agenda")
    assert [b.title for b in german] == [
        "Agenda einfügen",
        "Agenda bearbeiten...",
        "Kapitel hier beginnen",
        "Agenda aktualisieren",
    ]
    assert all(b.enabled for b in german)


def test_the_agenda_section_lists_the_chapters_and_offers_the_missing_divider() -> None:
    chapters = (
        ("a" * 12, "1", "Markt", 3),
        ("b" * 12, "1.1", "Ein Wettbewerber mit einem sehr langen Namen", None),
    )

    def shown(chapter: str = "") -> tuple[Choice, list[bool]]:
        context = Context(has_agenda=True, chapters=chapters, chapter=chapter)
        panel = content(None, False, "de-DE", context)
        listed, actions = panel.find("agenda_chapter"), panel.find("agenda_selected")
        assert isinstance(listed, Choice)
        assert isinstance(actions, Flow)
        assert [b.command for b in actions.buttons] == [
            "panel:go_to_chapter",
            "panel:start_chapter",
        ]
        return listed, [b.enabled for b in actions.buttons]

    listed, enabled = shown()
    assert [o.title for o in listed.options] == [
        "1  Markt · Folie 3",
        "1.1  Ein Wettbewerber mit einem… · ohne Trennfolie",
    ]
    assert listed.options[0].command == f"panel:chapter={'a' * 12}"
    assert (listed.current, listed.rows, enabled) == (1, 2, [False, True])  # the missing one

    listed, enabled = shown("a" * 12)
    assert (listed.current, enabled) == (0, [True, False])


def test_scheme_simulation_and_templates_are_lists() -> None:
    panel = content(None, False, "de-DE")
    scheme = choice(panel, "scheme")
    assert [o.title for o in scheme.options] == ["Standard", "Grau", "Hoher Kontrast"]
    assert scheme.current == 0
    # the commands keep the scheme's stored name, so the translation never reaches the document
    assert [o.command for o in scheme.options] == [
        PROTOCOL + f"SetScheme?name={name}" for name in ("Default", "Grey", "High contrast")
    ]
    custom = choice(content(None, False, "de-DE", Context(scheme_name="Acme")), "scheme")
    assert custom.options[custom.current or 0].title == "Acme"
    assert choice(panel, "simulation").current == 0
    on = content(None, False, "en", Context(simulation="protanopia", templates=("A", "B")))
    assert choice(on, "simulation").current == 2
    assert panel.section("templates") is None
    assert [o.title for o in choice(on, "template").options] == ["A", "B"]
    assert PROTOCOL + "InsertTemplate?name=A" in every_command(on)
    second = content(None, False, "en", Context(templates=("A", "B"), template=1))
    assert PROTOCOL + "InsertTemplate?name=B" in every_command(second)


def test_the_checkbox_shows_whether_a_new_chart_opens_its_data() -> None:
    on = toggle(content(None, False, "de"), "open_data")
    off = toggle(content(None, False, "de", Context(open_data=False)), "open_data")
    assert on.on
    assert not off.on
    assert on.title == "Daten nach dem Einfügen öffnen"
    assert on.command_off == PROTOCOL + "OpenDataOnInsert?on=false"


def test_sections_start_closed_and_insert_closes_for_a_selected_chart() -> None:
    def closed(panel_selected: bool, stored: tuple[str, ...] = DEFAULT_COLLAPSED) -> list[str]:
        state = sample_state() if panel_selected else None
        panel = content(state, panel_selected, "en", Context(collapsed=stored))
        return [s.key for s in panel.charts if s.collapsed]

    assert closed(False) == []
    assert closed(True) == ["insert", "data", "axes", "labels"]
    opened = toggled(DEFAULT_COLLAPSED, "insert", False)
    assert closed(True, opened) == ["data", "axes", "labels"]
    shut = toggled(opened, "insert", True)
    assert is_collapsed(shut, "insert", False)
    assert "insert+" not in shut
    assert "data" not in toggled(DEFAULT_COLLAPSED, "data", False)


def test_a_mekko_panel_offers_percent_units_and_combining() -> None:
    panel = content(sample_mekko_state(), True, "en-US")
    assert [o.title for o in choice(panel, "variant").options] == [
        "Show as 100 %",
        "Show with units",
    ]
    assert PROTOCOL + "CombineOther" in every_command(panel)
    assert PROTOCOL + "CombineOther" not in every_command(content(sample_state(), True, "en"))


def test_the_chapter_of_the_current_slide_is_marked() -> None:
    chapters = (
        ("a" * 12, "1", "Markt", 3),
        ("b" * 12, "2", "Strategie", 7),
        ("c" * 12, "3", "Umsetzung", None),
    )

    def marked(slide: int) -> list[bool]:
        context = Context(has_agenda=True, chapters=chapters, slide=slide)
        listed = content(None, False, "de-DE", context).presentation
        found = next(
            control
            for section in listed
            for control in section.controls
            if isinstance(control, Choice) and control.key == "agenda_chapter"
        )
        assert isinstance(found, Choice)
        return [option.title.startswith("▸") for option in found.options]

    assert marked(1) == [False, False, False]  # before the first divider
    assert marked(3) == [True, False, False]
    assert marked(6) == [True, False, False]
    assert marked(9) == [False, True, False]


def test_flow_buttons_share_a_row_only_if_every_label_fits():
    assert flow_columns(100, 4, 448, 4) == 4
    assert flow_columns(140, 4, 448, 4) == 3
    assert flow_columns(140, 2, 448, 4) == 2  # no more columns than buttons
    assert flow_columns(500, 4, 448, 4) == 1  # too wide for any row: one per row
