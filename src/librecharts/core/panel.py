"""The content of the LibreCharts sidebar panel (``lo/sidebar.py`` draws it).

Plain data, so what the panel offers for which selection is tested without LibreOffice. Every
button dispatches an ``org.librecharts:`` command, the same ones the menu and toolbar use.
"""

from __future__ import annotations

from dataclasses import dataclass

from librecharts.core import annotations as notes
from librecharts.core import colorblind, links, options, style, textlinks
from librecharts.core import format as formats
from librecharts.core import labels as core_labels
from librecharts.core.alttext import kind_key
from librecharts.core.calendar import active as calendar_active
from librecharts.core.menu import GRID_COLUMNS, PROTOCOL, annotation_title, arrange_items
from librecharts.core.messages import text
from librecharts.core.model import AnnotationKind, ChartState
from librecharts.core.picking import supports

_ARRANGE_ICONS = {  # by the ``op`` of the Arrange command
    "width": "arrange_width",
    "height": "arrange_height",
    "size": "arrange_size",
    "swap": "arrange_swap",
    **{f"grid&columns={columns}": f"arrange_grid_{columns}" for columns in GRID_COLUMNS},
    **{
        f"distribute&axis={axis}&mode={mode}": f"arrange_distribute_{axis}_{mode}"
        for axis in ("h", "v")
        for mode in ("gaps", "centres")
    },
    **{
        f"align&edge={edge}": f"arrange_align_{edge}"
        for edge in ("left", "right", "top", "bottom", "hcenter", "vcenter")
    },
    **{
        f"align-slide&edge={edge}": f"arrange_align_slide_{edge}"
        for edge in ("left", "right", "top", "bottom", "hcenter", "vcenter")
    },
}

_SCHEME_KEYS = {  # built-in schemes are shown under a translated name
    style.DEFAULT.name: "scheme_default",
    style.GREY.name: "scheme_grey",
    style.HIGH_CONTRAST.name: "scheme_high_contrast",
}


def scheme_title(name: str, locale: str) -> str:
    """A scheme's name for the UI: built-in schemes are translated, others keep their name."""
    key = _SCHEME_KEYS.get(name)
    return text(key, locale) if key else name


@dataclass(frozen=True, slots=True)
class Button:
    """A panel button: ``icon`` is the file name stem in ``extension/images`` (16 px variant)."""

    title: str
    command: str
    icon: str
    enabled: bool = True


@dataclass(frozen=True, slots=True)
class Toggle:
    """A checkbox: whether it is ``on`` and the commands that switch it."""

    title: str
    on: bool
    command_on: str
    command_off: str


@dataclass(frozen=True, slots=True)
class Row:
    """An annotation of the selected chart, with the command that removes it."""

    title: str
    remove: str


@dataclass(frozen=True, slots=True)
class Panel:
    """What both sidebar panels show. The charts panel: insert (``open_data``: whether that opens
    the data sheet), selected chart (``status``, edit, data link with ``link_status``,
    ``options``, ``format``), annotations (``add``, ``rows``, ``remove_all``). The presentation
    panel: ``elements``, ``arrange``, ``agenda``, the selected text's data link (``text_link``
    with ``text_link_status``), document (``update_all``, ``schemes``, ``scheme``, ``templates``,
    ``design``: the corporate design check)."""

    insert: tuple[Button, ...]
    open_data: Toggle
    status: str
    edit: tuple[Button, ...]
    link_status: str
    link: tuple[Button, ...]
    options: tuple[Button, ...]
    format: tuple[Button, ...]
    add: tuple[Button, ...]
    rows: tuple[Row, ...]
    remove_all: Button
    update_all: Button
    schemes: tuple[Button, ...] = ()
    scheme_files: tuple[Button, ...] = ()
    scheme: str = ""
    elements: tuple[Button, ...] = ()
    arrange: tuple[Button, ...] = ()
    agenda: tuple[Button, ...] = ()
    design: tuple[Button, ...] = ()
    templates: tuple[Button, ...] = ()
    simulation: tuple[Button, ...] = ()
    text_link_status: str = ""
    text_link: tuple[Button, ...] = ()


def content(
    state: ChartState | None,
    selected: bool,
    locale: str,
    scheme_name: str = style.DEFAULT.name,
    element_selected: bool = False,
    shapes_selected: int = 0,
    has_agenda: bool = False,
    templates: tuple[str, ...] = (),
    simulation: colorblind.Kind | None = None,
    text_selected: bool = False,
    text_link: textlinks.TextLink | None = None,
    open_data: bool = True,
) -> Panel:
    """The panel for a selection: ``selected`` is whether a LibreCharts chart is selected and
    ``state`` its stored state (``None`` if the chart is orphaned or nothing is selected).

    ``scheme_name`` is the document's current colour scheme, for the Document section.
    ``element_selected`` is whether a Harvey ball or check mark is selected and ``shapes_selected``
    how many shapes are, for the Elements and Arrange sections. ``has_agenda`` is whether the
    presentation has an agenda, for the Agenda section. ``simulation`` is the colour-blindness
    simulation the charts are drawn with. ``text_selected`` is whether a single text shape is
    selected and ``text_link`` its link to a cell, if it has one. ``open_data`` is the setting
    that a new chart opens its data sheet.
    """
    usable = selected and state is not None
    gantt = state is not None and state.kind == "gantt"
    linked = state is not None and state.link is not None
    rows: tuple[Row, ...] = ()
    if state is None:
        status = text("status_orphaned" if selected else "status_none", locale)
    else:
        data = notes.measured(state)
        kind = kind_key(state)
        status_key = "status_chart"
        if kind == "gantt":
            status_key = (
                "status_gantt_calendar" if calendar_active(state.calendar) else "status_gantt"
            )
        status = text(
            status_key,
            locale,
            kind=text(f"kind_{kind}", locale),
            count=str(len(data.categories)),
        )
        if kind == "butterfly" and len(data.series) > 2:
            status += ". " + text("status_butterfly_extra", locale)
        rows = tuple(
            Row(
                annotation_title(
                    annotation, data, locale, state.format, dates=state.kind == "gantt"
                ),
                f"RemoveAnnotation?index={index}",
            )
            for index, annotation in enumerate(state.annotations)
            if notes.drawable(annotation, data, state.kind)
        )
    return Panel(
        insert=(
            _button("insert_column", "InsertColumnChart", "insert", locale),
            _button("insert_bar", "InsertBarChart", "insert_bar", locale),
            _button("insert_line", "InsertLineChart", "insert_line", locale),
            _button("insert_area", "InsertAreaChart", "insert_area", locale),
            _button("insert_waterfall", "InsertWaterfallChart", "insert_waterfall", locale),
            _button("insert_mekko", "InsertMekkoChart", "insert_mekko", locale),
            _button("insert_pie", "InsertPieChart", "insert_pie", locale),
            _button("insert_scatter", "InsertScatterChart", "insert_scatter", locale),
            _button("insert_butterfly", "InsertButterflyChart", "insert_butterfly", locale),
            _button("insert_gantt", "InsertGanttChart", "insert_gantt", locale),
            _button("insert_dumbbell", "InsertDumbbellChart", "insert_dumbbell", locale),
            _button("insert_bullet", "InsertBulletChart", "insert_bullet", locale),
            _button("insert_funnel", "InsertFunnelChart", "insert_funnel", locale),
            _button("insert_boxplot", "InsertBoxplotChart", "insert_boxplot", locale),
            _button("insert_table", "InsertTableChart", "insert_table", locale),
            _button("insert_matrix", "InsertMatrixChart", "insert_matrix", locale),
        ),
        open_data=Toggle(
            text("panel_open_data", locale),
            open_data,
            PROTOCOL + "OpenDataOnInsert?on=true",
            PROTOCOL + "OpenDataOnInsert?on=false",
        ),
        status=status,
        edit=(
            _button(
                "menu_show_data" if linked else "menu_edit_data", "EditData", "edit", locale, usable
            ),
            *(
                (
                    _button("menu_import_csv", "ImportGanttCsv", "", locale, usable and not linked),
                    _button(
                        "menu_import_project",
                        "ImportGanttProject",
                        "",
                        locale,
                        usable and not linked,
                    ),
                )
                if gantt
                else ()
            ),
            _button("menu_export_csv", "ExportCsv", "", locale, usable),
            _button("menu_save_template", "SaveTemplate", "", locale, usable),
            _button("menu_insert_template", "InsertTemplate", "", locale),
            _button("menu_import_data", "ImportData", "", locale, usable and not linked),
            _button("menu_insert_from_clipboard", "InsertFromClipboard", "", locale),
        ),
        link_status=links.status(state.link, locale) if state and state.link else "",
        link=_link(linked, usable, locale),
        text_link_status=textlinks.status(text_link, text_selected, locale),
        text_link=_link(text_link is not None, text_selected, locale, "LinkText"),
        options=_options(state, usable, locale),
        format=_format(state, usable, locale),
        add=(
            _button(
                "menu_add_difference",
                "PickAnnotation?kind=difference",
                "difference",
                locale,
                _can_annotate(state, usable, "difference"),
            ),
            _button(
                "menu_add_level",
                "PickAnnotation?kind=difference&style=level",
                "level",
                locale,
                _can_annotate(state, usable, "difference"),
            ),
            _button(
                "menu_add_cagr",
                "PickAnnotation?kind=cagr",
                "cagr",
                locale,
                _can_annotate(state, usable, "cagr"),
            ),
            _button(
                "menu_add_gap",
                "PickAnnotation?kind=gap",
                "gap",
                locale,
                _can_annotate(state, usable, "category_gap"),
            ),
            _button(
                "menu_add_group_bracket",
                "PickAnnotation?kind=bracket",
                "bracket",
                locale,
                _can_annotate(state, usable, "group_bracket"),
            ),
            _button(
                "menu_add_break",
                "AxisBreak",
                "axis_break",
                locale,
                _can_annotate(state, usable, "axis_break"),
            ),
            _button(
                "menu_add_date_line" if gantt else "menu_add_value_line",
                "ValueLine",
                "value_line",
                locale,
                _can_annotate(state, usable, "value_line"),
            ),
            *(
                (_button("menu_add_today_line", "TodayLine", "today_line", locale, usable),)
                if gantt
                else ()
            ),
        ),
        rows=rows,
        remove_all=_button("menu_remove_all", "RemoveAnnotations", "", locale, bool(rows)),
        update_all=_button("menu_update_all_links", "UpdateAllLinks", "", locale),
        schemes=tuple(
            _button(
                "",
                f"SetScheme?name={scheme.name}",
                "",
                locale,
                scheme.name != scheme_name,
                title=scheme_title(scheme.name, locale),
            )
            for scheme in style.BUILT_INS
        ),
        scheme_files=(
            _button("panel_scheme_load", "LoadScheme", "", locale),
            _button("panel_scheme_save", "SaveScheme", "", locale),
        ),
        scheme=scheme_title(scheme_name, locale),
        elements=(
            _button("insert_harvey", "InsertElement?harvey=50", "insert_harvey", locale),
            _button("insert_check", "InsertElement?check=tick", "insert_check", locale),
            _button(
                "menu_element_next", "SetElement?next=1", "element_next", locale, element_selected
            ),
            _button("menu_insert_process", "InsertGraphic?kind=process", "insert_process", locale),
            _button("menu_insert_chevron", "InsertGraphic?kind=chevron", "insert_chevron", locale),
            _button("menu_insert_pyramid", "InsertGraphic?kind=pyramid", "insert_pyramid", locale),
            _button(
                "menu_insert_pyramid_inverted",
                "InsertGraphic?kind=pyramid&inverted=true",
                "insert_pyramid_inverted",
                locale,
            ),
            _button("insert_icon", "InsertIcon", "insert_icon", locale),
        ),
        arrange=tuple(
            Button(
                item.title,
                item.command,
                _ARRANGE_ICONS.get(item.command.removeprefix(PROTOCOL + "Arrange?op="), ""),
                shapes_selected >= 2
                and (shapes_selected == 2 or not item.command.endswith("op=swap")),
            )
            for item in (
                leaf
                for entry in arrange_items(locale)
                for leaf in ((entry,) if entry.command else entry.children)
            )
        ),
        agenda=(
            # always enabled: after its main slide was deleted, an agenda is inserted again
            _button("menu_insert_agenda", "InsertAgenda", "", locale),
            # The panel learns of a slide change only from a selection or modify event; switching
            # slides fires neither, so the current slide here is stale. Enabled with an agenda;
            # the command refuses with a message on an agenda slide.
            _button("menu_start_chapter", "StartChapter", "", locale, has_agenda),
            _button("menu_update_agenda", "UpdateAgenda", "", locale, has_agenda),
        ),
        design=(
            _button("theme_title", "Theme", "", locale),
            _button("alt_text_all", "AltTextAll", "", locale),
            _button("menu_check_design", "CheckDesign", "", locale),
            _button("menu_audit", "AuditDeck", "", locale),
            _button("menu_export_spec", "ExportDeckSpec", "", locale),
        ),
        simulation=tuple(  # the current one is pressed, like the current scheme
            _button(
                f"menu_{kind}" if kind else "simulation_off",
                f"SimulateColorblind?kind={kind or 'off'}",
                "",
                locale,
                kind != simulation,
            )
            for kind in (None, *colorblind.KINDS)
        ),
        templates=tuple(
            _button("", f"InsertTemplate?name={name}", "", locale, title=name) for name in templates
        ),
    )


def _link(linked: bool, usable: bool, locale: str, command: str = "LinkData") -> tuple[Button, ...]:
    if not linked:
        key = "menu_link_text" if command == "LinkText" else "menu_link_data"
        return (_button(key, command, "", locale, usable),)
    return (
        _button("menu_update_link", "UpdateLink", "", locale, usable),
        _button("menu_change_link", command, "", locale, usable),
        _button("menu_open_source", "OpenSource", "", locale, usable),
        _button("menu_remove_link", "RemoveLink", "", locale, usable),
    )


def _options(state: ChartState | None, usable: bool, locale: str) -> tuple[Button, ...]:
    if state is None:
        return ()
    variants = options.variants(state)
    if state.kind == "mekko":  # the Mekko keeps a single toggle button
        variants = tuple(switch for switch in variants if not switch.current)
    buttons = tuple(
        _button(switch.title, switch.command, "", locale, usable and not switch.current)
        for switch in variants
    )
    toggle = options.sort_toggle(state)
    if toggle is not None:
        buttons += (_button(toggle.title, toggle.command, "", locale, usable),)
    if state.kind == "gantt":
        buttons += tuple(
            _button(switch.title, switch.command, "", locale, usable and not switch.current)
            for switch in options.calendar_options(state)
        )
        buttons += (_button("menu_working_days", "WorkingDays", "", locale, usable),)
    return buttons


def _format(state: ChartState | None, usable: bool, locale: str) -> tuple[Button, ...]:
    if state is None:
        return ()
    buttons = tuple(
        _button(switch.title, switch.command, "", locale, usable)
        for switch in formats.format_options(state)
        if not switch.current
    )
    buttons += (
        _button("menu_copy_format", "CopyChartFormat", "", locale),
        _button("menu_apply_format", "ApplyChartFormat", "", locale),
    )
    if state.scale_group is not None:
        buttons += (_button("menu_remove_same_scale", "RemoveSameScale", "", locale, usable),)
    if core_labels.movable(state):
        buttons += (_button("menu_move_labels", "MoveLabels", "", locale, usable),)
        buttons += (
            _button("menu_hide_label", "SetLabel", "", locale, usable),
            _button("menu_edit_label", "SetLabelText", "", locale, usable),
            _button("menu_reset_label", "ResetLabel", "", locale, usable),
        )
        if state.labels:
            buttons += (_button("menu_reset_labels", "ResetLabels", "", locale, usable),)
    buttons += (
        _button("menu_source", "SetSource", "", locale, usable),
        _button("menu_add_note", "AddNote", "", locale, usable),
    )
    if state.focus is not None:
        buttons += (_button("menu_focus_clear", "ClearFocus", "", locale, usable),)
    if formats.supports(state, "number_format"):
        buttons += (_button("menu_number_format", "NumberFormat", "", locale, usable),)
    if state.kind == "mekko":
        buttons += (_button("menu_combine_other", "CombineOther", "", locale, usable),)
    if state.kind == "table":
        buttons += (_button("table_options_title", "TableOptions", "", locale, usable),)
    if state.kind == "matrix":
        buttons += (_button("matrix_options_title", "MatrixOptions", "", locale, usable),)
    return buttons


def _can_annotate(state: ChartState | None, usable: bool, kind: AnnotationKind) -> bool:
    return usable and state is not None and supports(state, kind)


def _button(
    key: str,
    command: str,
    icon: str,
    locale: str,
    enabled: bool = True,
    *,
    title: str | None = None,
) -> Button:
    return Button(text(key, locale) if title is None else title, PROTOCOL + command, icon, enabled)
