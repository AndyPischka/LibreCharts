"""The LibreCharts entries in the context menu of a selected chart (M4 plan, "Interaction").

Built as plain data, so its contents are tested without LibreOffice; ``lo/contextmenu.py`` turns
it into menu entries. Every entry dispatches an ``org.librecharts:`` command.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import get_args

from librecharts.core import annotations as notes
from librecharts.core import candlestick, elements, options, regions, style
from librecharts.core import format as formats
from librecharts.core import labels as core_labels
from librecharts.core.axis_break import describe
from librecharts.core.datasheet import ChartData
from librecharts.core.elements import Element
from librecharts.core.gantt import parse_gantt, to_date
from librecharts.core.layout import legend
from librecharts.core.layout.common import format_value
from librecharts.core.messages import text
from librecharts.core.model import (
    Annotation,
    AnnotationKind,
    ArrowStyle,
    ChartState,
    Format,
    LegendPosition,
)
from librecharts.core.picking import Target, supports, supports_style
from librecharts.core.sankey import SankeyError
from librecharts.core.sankey import parse as parse_sankey
from librecharts.core.scatter import parse_scatter
from librecharts.core.timescale import format_date

PROTOCOL = "org.librecharts:"


@dataclass(frozen=True, slots=True)
class MenuItem:
    """An entry: a command, a submenu (``children``), or a separator (no title)."""

    title: str = ""
    command: str = ""
    children: tuple[MenuItem, ...] = ()


SEPARATOR = MenuItem()


def arrow_menu(state: ChartState, target: Target, locale: str) -> MenuItem | None:
    """ "Arrow from here", for a right-click on the column (bar, point, segment) ``target``; the
    user then only picks where it ends. ``None`` if the chart has no arrows."""
    category, series = target
    start = f"&from={category}" + ("" if series is None else f"&from_series={series}")
    entries: tuple[tuple[AnnotationKind, ArrowStyle, str, str], ...] = (
        ("difference", "bracket", "menu_add_difference", "PickAnnotation?kind=difference"),
        (
            "difference",
            "level",
            "menu_add_level",
            "PickAnnotation?kind=difference&style=level",
        ),
        ("cagr", "bracket", "menu_add_cagr", "PickAnnotation?kind=cagr"),
    )
    children = tuple(
        _command(key, command + start, locale)
        for kind, style, key, command in entries
        if supports_style(state, kind, style)
    )
    return MenuItem(text("menu_arrow_from", locale), children=children) if children else None


def chart_menu(
    state: ChartState, locale: str, palette: tuple[int, ...] = style.PALETTE
) -> MenuItem:
    """The "LibreCharts" submenu for a chart with ``state`` and the document's scheme palette."""
    data = notes.measured(state)
    items = [_command("menu_show_data" if state.link else "menu_edit_data", "EditData", locale)]
    items += _link_items(state, locale)
    items.append(_command("menu_export_csv", "ExportCsv", locale))
    items.append(_command("menu_save_template", "SaveTemplate", locale))
    items.append(_command("menu_insert_template", "InsertTemplate", locale))
    if state.link is None and state.kind not in ("table", "matrix"):
        items.append(_command("menu_import_data", "ImportData", locale))
    if state.kind == "gantt" and state.link is None:
        items.append(
            MenuItem(
                text("menu_import", locale),
                children=(
                    _command("menu_import_csv", "ImportGanttCsv", locale),
                    _command("menu_import_project", "ImportGanttProject", locale),
                ),
            )
        )
    items += [
        _command(switch.title, switch.command, locale)
        for switch in options.variants(state)
        if not switch.current
    ]
    line_menu = _line_menu(state, data, locale)
    if line_menu.children:
        items.append(line_menu)
    if options.can_break_out(state):
        items.append(_break_out_menu(state, data, locale))
    colour_menu = _colour_menu(state, data, palette, locale)
    if colour_menu.children:
        items.append(colour_menu)
    sorts = tuple(
        _command(switch.title, switch.command, locale)
        for switch in options.sort_options(state)
        if not switch.current
    )
    if sorts:
        title = "menu_sort_segments" if state.kind == "pie" else "menu_sort"
        items.append(MenuItem(text(title, locale), children=sorts))
    if state.kind == "gantt":
        working = [
            _command(switch.title, switch.command, locale)
            for switch in options.calendar_options(state)
            if not switch.current
        ]
        working.append(_command("menu_working_custom", "WorkingDays", locale))
        items.append(MenuItem(text("menu_working_days", locale), children=tuple(working)))
        if state.link is None:
            items.append(_command("menu_move_dates", "MoveDates", locale))
    formats_menu = _format_menu(state, locale)
    if formats_menu.children:
        items.append(formats_menu)
    items += [
        SEPARATOR,
        _command("menu_copy_format", "CopyChartFormat", locale),
        _command("menu_apply_format", "ApplyChartFormat", locale),
    ]
    if core_labels.movable(state):
        items.append(_label_menu(state, locale))
    focus_menu = _focus_menu(state, data, locale)
    if focus_menu.children:
        items.append(focus_menu)
    items.append(_command("menu_source", "SetSource", locale))
    items.append(_notes_menu(state, locale))
    if state.scale_group is not None:
        items.append(_command("menu_remove_same_scale", "RemoveSameScale", locale))
    add_items: list[MenuItem] = []
    if supports(state, "difference"):
        add_items.append(_command("menu_add_difference", "PickAnnotation?kind=difference", locale))
        if supports_style(state, "difference", "level"):
            add_items.append(
                _command("menu_add_level", "PickAnnotation?kind=difference&style=level", locale)
            )
        if supports(state, "cagr"):
            add_items.append(_command("menu_add_cagr", "PickAnnotation?kind=cagr", locale))
    if supports(state, "category_gap"):
        add_items += [
            _command("menu_add_gap", "PickAnnotation?kind=gap", locale),
            _command("menu_add_group_bracket", "PickAnnotation?kind=bracket", locale),
        ]
    if supports(state, "axis_break"):
        add_items.append(_command("menu_add_break", "AxisBreak", locale))
    if supports(state, "value_line"):
        if state.kind == "gantt":
            add_items.append(_command("menu_add_date_line", "ValueLine", locale))
            add_items.append(_command("menu_add_today_line", "TodayLine", locale))
        else:
            add_items.append(_command("menu_add_value_line", "ValueLine", locale))
    if add_items:
        items.append(SEPARATOR)
        items += add_items
    if state.kind == "scatter":
        items.append(_region_menu(state, locale))
    shown = [
        (index, annotation)
        for index, annotation in enumerate(state.annotations)
        if notes.drawable(annotation, data, state.kind)
    ]
    dates = state.kind == "gantt"
    if shown:
        items.append(SEPARATOR)
        items += [
            MenuItem(
                annotation_title(annotation, data, locale, state.format, dates=dates),
                children=_actions(
                    index,
                    annotation,
                    locale,
                    dates=dates,
                    level=supports_style(state, "difference", "level"),
                ),
            )
            for index, annotation in shown
        ]
        items.append(_command("menu_remove_all", "RemoveAnnotations", locale))
    return MenuItem("LibreCharts", children=tuple(items))


GRID_COLUMNS = (2, 3, 4)  # the "Grid" entries of the Arrange commands


def element_menu(element: Element, locale: str) -> MenuItem:
    """The "LibreCharts" submenu for a selected Harvey ball or check mark: the other states."""
    if element.kind == "harvey":
        states = [
            MenuItem(
                text("menu_harvey", locale, level=str(level)),
                f"{PROTOCOL}SetElement?harvey={level}",
            )
            for level in elements.HARVEY_LEVELS
            if str(level) != element.value
        ]
    else:
        states = [
            MenuItem(text(f"menu_check_{symbol}", locale), f"{PROTOCOL}SetElement?check={symbol}")
            for symbol in elements.CHECK_SYMBOLS
            if symbol != element.value
        ]
    return MenuItem(
        "LibreCharts",
        children=(_command("menu_element_next", "SetElement?next=1", locale), *states),
    )


def text_menu(linked: bool, locale: str) -> MenuItem:
    """The "LibreCharts" submenu for a text shape: link it to a cell, or use its link (M33)."""
    if not linked:
        return MenuItem("LibreCharts", children=(_command("menu_link_text", "LinkText", locale),))
    return MenuItem(
        "LibreCharts",
        children=(
            _command("menu_update_link", "UpdateLink", locale),
            _command("menu_change_link", "LinkText", locale),
            _command("menu_open_source", "OpenSource", locale),
            _command("menu_remove_link", "RemoveLink", locale),
        ),
    )


def arrange_items(locale: str) -> tuple[MenuItem, ...]:
    """The commands that arrange the selected shapes (size, grid, distribute, align, swap)."""
    return (
        _command("menu_arrange_width", "Arrange?op=width", locale),
        _command("menu_arrange_height", "Arrange?op=height", locale),
        _command("menu_arrange_size", "Arrange?op=size", locale),
        *(
            MenuItem(
                text("menu_arrange_grid", locale, columns=str(columns)),
                f"{PROTOCOL}Arrange?op=grid&columns={columns}",
            )
            for columns in GRID_COLUMNS
        ),
        MenuItem(
            text("menu_arrange_distribute", locale),
            children=(
                _command(
                    "menu_distribute_h_gaps", "Arrange?op=distribute&axis=h&mode=gaps", locale
                ),
                _command(
                    "menu_distribute_h_centres", "Arrange?op=distribute&axis=h&mode=centres", locale
                ),
                _command(
                    "menu_distribute_v_gaps", "Arrange?op=distribute&axis=v&mode=gaps", locale
                ),
                _command(
                    "menu_distribute_v_centres", "Arrange?op=distribute&axis=v&mode=centres", locale
                ),
            ),
        ),
        MenuItem(
            text("menu_arrange_align", locale),
            children=tuple(
                _command(f"menu_align_{edge}", f"Arrange?op=align&edge={edge}", locale)
                for edge in ("left", "right", "top", "bottom", "hcenter", "vcenter")
            ),
        ),
        MenuItem(
            text("menu_arrange_slide", locale),
            children=tuple(
                _command(
                    f"menu_align_slide_{edge}",
                    f"Arrange?op=align-slide&edge={edge}",
                    locale,
                )
                for edge in ("left", "right", "top", "bottom", "hcenter", "vcenter")
            ),
        ),
        _command("menu_arrange_swap", "Arrange?op=swap", locale),
    )


def _command(key: str, command: str, locale: str) -> MenuItem:
    return MenuItem(text(key, locale), PROTOCOL + command)


def _link_items(state: ChartState, locale: str) -> list[MenuItem]:
    """ "Link data..." for a chart with its own data; "Update link" and a "Data link" submenu for
    a linked one (ADR 0020)."""
    if state.link is None:
        return [_command("menu_link_data", "LinkData", locale)]
    return [
        _command("menu_update_link", "UpdateLink", locale),
        MenuItem(
            text("menu_data_link", locale),
            children=(
                _command("menu_change_link", "LinkData", locale),
                _command("menu_open_source", "OpenSource", locale),
                _command("menu_remove_link", "RemoveLink", locale),
            ),
        ),
    ]


def _line_menu(state: ChartState, data: ChartData, locale: str) -> MenuItem:
    """The "Series as lines" submenu of a column chart: per series, line/column and axis."""
    entries: list[MenuItem] = []
    if options.can_draw_lines(state):
        for index, series in enumerate(data.series):
            is_line = index in state.lines
            entries.append(
                MenuItem(
                    text(
                        "menu_series_as_column" if is_line else "menu_series_as_line",
                        locale,
                        name=series.name,
                    ),
                    PROTOCOL + options.line_query(index, not is_line),
                )
            )
            if is_line:
                on_secondary = index in state.secondary
                entries.append(
                    MenuItem(
                        text(
                            "menu_primary_axis" if on_secondary else "menu_secondary_axis",
                            locale,
                            name=series.name,
                        ),
                        PROTOCOL + options.secondary_query(index, not on_secondary),
                    )
                )
    return MenuItem(text("menu_line_series", locale), children=tuple(entries))


def _region_menu(state: ChartState, locale: str) -> MenuItem:
    """The "Regions" submenu of a scatter chart: add, change and remove coloured areas (M35)."""
    entries = [_command("menu_add_region", "AddRegion", locale)]
    entries += [
        MenuItem(
            regions.title(region, index, locale),
            children=(
                _command("menu_change_region", f"EditRegion?index={index}", locale),
                _command("menu_remove", f"RemoveRegion?index={index}", locale),
            ),
        )
        for index, region in enumerate(state.regions[: regions.LISTED])
    ]
    if state.regions:
        entries.append(_command("menu_remove_regions", "RemoveRegions", locale))
    return MenuItem(text("menu_regions", locale), children=tuple(entries))


def _break_out_menu(state: ChartState, data: ChartData, locale: str) -> MenuItem:
    """The "Break out segment" submenu of a pie chart: one switch per series (M35)."""
    return MenuItem(
        text("menu_break_out", locale),
        children=tuple(
            MenuItem(
                ("✓ " if index in state.exploded else "") + series.name,
                PROTOCOL + options.explode_query(index, index not in state.exploded),
            )
            for index, series in enumerate(data.series)
        ),
    )


def _colour_menu(
    state: ChartState, data: ChartData, palette: tuple[int, ...], locale: str
) -> MenuItem:
    """The "Series colour" submenu: per series, its default colour and every palette entry."""
    if state.kind == "waterfall":  # its colours mean increase, decrease and total, not series
        return MenuItem(text("menu_series_color", locale))
    series_items: list[MenuItem] = []
    for index, name in enumerate(series_names(state, data, locale)):
        current = state.colors[index] if index < len(state.colors) else None
        entries: list[MenuItem] = []
        if current is not None:
            entries.append(
                MenuItem(
                    text("menu_color_default", locale),
                    PROTOCOL + options.color_query(index, None),
                )
            )
        entries += [
            MenuItem(
                text("menu_color", locale, index=str(entry + 1)),
                PROTOCOL + options.color_query(index, entry),
            )
            for entry in range(len(palette))
            if entry != current
        ]
        if entries:
            series_items.append(MenuItem(name, children=tuple(entries)))
    return MenuItem(text("menu_series_color", locale), children=tuple(series_items))


def series_names(state: ChartState, data: ChartData, locale: str) -> list[str]:
    """What gets its own colour: the series, on a scatter chart the groups, on a Gantt chart the
    phases (all bars, if there is no phase), on a candlestick chart rising and falling."""
    if state.kind == "scatter":
        return [name or f"{index + 1}" for index, name in enumerate(parse_scatter(state).groups)]
    if state.kind == "gantt":
        phases = parse_gantt(state).phases
        return [name or f"{index + 1}" for index, name in enumerate(phases)] or [
            text("menu_gantt_bars", locale)
        ]
    if state.candlestick:
        return list(candlestick.names(locale))
    if state.kind == "sankey":  # every node has its own colour
        try:
            return list(parse_sankey(state).nodes)
        except SankeyError:
            return []
    return [series.name for series in data.series]


def _label_menu(state: ChartState, locale: str) -> MenuItem:
    """The "Labels" submenu: move, hide, retitle and reset single labels (M22)."""
    entries = [
        _command("menu_move_labels", "MoveLabels", locale),
        _command("menu_hide_label", "SetLabel", locale),
        _command("menu_edit_label", "SetLabelText", locale),
        _command("menu_reset_label", "ResetLabel", locale),
    ]
    if state.labels:
        entries.insert(1, _command("menu_reset_labels", "ResetLabels", locale))
    return MenuItem(text("menu_labels", locale), children=tuple(entries))


def _focus_menu(state: ChartState, data: ChartData, locale: str) -> MenuItem:
    """The "Focus" submenu: series and categories to emphasise, plus clearing (M22)."""
    focus = state.focus
    entries: list[MenuItem] = []
    for index, name in enumerate(series_names(state, data, locale)):
        selected = focus is not None and index in focus.series
        entries.append(
            MenuItem(
                ("✓ " if selected else "") + text("menu_focus_series", locale, name=name),
                PROTOCOL
                + f"ChangeChart?focus=series&index={index}&on={'false' if selected else 'true'}",
            )
        )
    # the categories of a Sankey chart are its nodes again, listed above as series
    if len(data.categories) <= 12 and state.kind != "sankey":
        for index, name in enumerate(data.categories):
            selected = focus is not None and index in focus.categories
            entries.append(
                MenuItem(
                    ("✓ " if selected else "") + text("menu_focus_category", locale, name=name),
                    PROTOCOL
                    + "ChangeChart?focus=category"
                    + f"&index={index}&on={'false' if selected else 'true'}",
                )
            )
    if focus is not None:
        entries.append(_command("menu_focus_clear", "ChangeChart?focus=none", locale))
    return MenuItem(text("menu_focus", locale), children=tuple(entries))


def _notes_menu(state: ChartState, locale: str) -> MenuItem:
    """The "Notes" submenu: add a callout, remove one (M22)."""
    entries = [_command("menu_add_note", "AddNote", locale)]
    entries += [
        _command("menu_remove_note", f"RemoveNote?index={index}", locale)
        for index in range(len(state.notes))
    ]
    return MenuItem(text("menu_notes", locale), children=tuple(entries))


def _legend_menu(state: ChartState, locale: str) -> MenuItem:
    """The "Legend" submenu: show or hide it, its position and its title."""
    on = legend.shown(state)
    items = [
        _command(
            "menu_hide_legend" if on else "menu_show_legend",
            f"ChangeFormat?show_legend={'false' if on else 'true'}",
            locale,
        )
    ]
    if on:
        items += [
            MenuItem(
                ("\u2713 " if state.format.legend == position else "")
                + text(f"menu_legend_{position}", locale),
                PROTOCOL + f"ChangeFormat?legend={position}",
            )
            for position in get_args(LegendPosition)
        ]
        items.append(_command("menu_legend_title", "LegendTitle", locale))
    return MenuItem(text("menu_legend", locale), children=tuple(items))


def _format_menu(state: ChartState, locale: str) -> MenuItem:
    """The "Format" submenu: axis/gridline toggles, series names, number format."""
    switches = formats.format_options(state)
    entries = [
        _command(switch.title, switch.command, locale)
        for switch in switches
        if not switch.current and not switch.title.startswith("menu_series_")
    ]
    series = tuple(
        _command(switch.title, switch.command, locale)
        for switch in switches
        if switch.title.startswith("menu_series_") and not switch.current
    )
    if series:
        entries.append(MenuItem(text("menu_series_names", locale), children=series))
    # a chart with series names offers "Show legend" among them, so the submenu appears with it on
    if (
        formats.supports(state, "legend")
        and legend.entries(state)
        and (legend.shown(state) or not formats.supports(state, "series_names"))
    ):
        entries.append(_legend_menu(state, locale))
    if formats.supports(state, "font_size"):
        sizes = (None, 8.0, 10.0, 12.0, 14.0, 16.0, 20.0, 24.0)
        entries.append(
            MenuItem(
                text("menu_font_size", locale),
                children=tuple(
                    MenuItem(
                        ("✓ " if state.format.font_size == size else "")
                        + text(
                            "menu_font_auto" if size is None else "menu_font_value",
                            locale,
                            size="" if size is None else f"{size:g}",
                        ),
                        PROTOCOL
                        + f"ChangeFormat?font_size={'auto' if size is None else f'{size:g}'}",
                    )
                    for size in sizes
                ),
            )
        )
    if formats.supports(state, "number_format"):
        entries.append(_command("menu_number_format", "NumberFormat", locale))
    if state.kind == "mekko":
        entries.append(_command("menu_combine_other", "CombineOther", locale))
    if state.kind == "table":
        entries.append(_command("table_options_title", "TableOptions", locale))
    if state.kind == "matrix":
        entries.append(_command("matrix_options_title", "MatrixOptions", locale))
    if formats.supports(state, "axis_min"):
        entries.append(_command("menu_axis_dialog", "Axes", locale))
    if formats.supports(state, "secondary_min"):
        entries.append(_command("menu_secondary_axis_dialog", "SecondaryAxis", locale))
    if state.kind in ("line", "scatter", "column") and not (state.percent or state.candlestick):
        names = series_names(state, notes.measured(state), locale)
        trend_items: list[MenuItem] = [
            MenuItem(
                text("menu_add_trendline_for", locale, name=name),
                PROTOCOL + f"AddTrendline?series={index}",
            )
            for index, name in enumerate(names)
            if all(trend.series != index for trend in state.trends)
        ]
        trend_items += [
            MenuItem(
                text("menu_remove_trendline_for", locale, name=names[trend.series]),
                PROTOCOL + f"RemoveTrendline?series={trend.series}",
            )
            for trend in state.trends
            if trend.series < len(names)
        ]
        entries.append(MenuItem(text("menu_trendlines", locale), children=tuple(trend_items)))
    return MenuItem(text("menu_format", locale), children=tuple(entries))


def annotation_title(
    annotation: Annotation,
    data: ChartData,
    locale: str,
    fmt: Format | None = None,
    *,
    dates: bool = False,
) -> str:
    """The label of an annotation in menus and the sidebar, e.g. "Difference 2023 to 2025".

    ``dates``: the chart is a Gantt chart, whose value lines are date lines.
    """
    if annotation.kind == "axis_break":
        return text("menu_axis_break", locale, range=describe(annotation))
    if annotation.kind == "value_line" and dates:
        day = None if annotation.value is None else to_date(annotation.value)
        language = (fmt or Format()).language
        value = (
            text("menu_value_line_average", locale) if day is None else format_date(day, language)
        )
        return text("menu_date_line", locale, value=value)
    if annotation.kind == "value_line":
        # the same priority as value_line.resolved(): an explicit value wins over the statistic
        if annotation.value is not None:
            value = format_value(annotation.value, fmt)
        elif annotation.value_line_mode == "median":
            value = text("menu_value_line_median", locale)
        else:
            value = text("menu_value_line_average", locale)
        return text("menu_value_line", locale, value=value)
    if annotation.kind == "category_gap":
        return text(
            "menu_gap",
            locale,
            start=data.categories[annotation.start],
            end=data.categories[annotation.end],
        )
    if annotation.kind == "group_bracket":
        return annotation.text or text(
            "menu_group_bracket",
            locale,
            start=data.categories[annotation.start],
            end=data.categories[annotation.end],
        )
    if annotation.series is not None and annotation.series_end not in (None, annotation.series):
        return text(
            "menu_between",
            locale,
            start=data.series[annotation.series].name,
            end=data.series[annotation.series_end].name,
        )
    key = (
        f"menu_{annotation.style}" if annotation.kind == "difference" else f"menu_{annotation.kind}"
    )
    title = text(
        key,
        locale,
        start=data.categories[annotation.start],
        end=data.categories[annotation.end],
    )
    if annotation.series is not None:
        title += f" ({data.series[annotation.series].name})"
    return title


def _actions(
    index: int,
    annotation: Annotation,
    locale: str,
    *,
    dates: bool = False,
    level: bool = True,
) -> tuple[MenuItem, ...]:
    """The actions of one listed annotation; ``level`` offers the bracket/level style toggle."""
    change = f"ChangeAnnotation?index={index}&"
    actions: list[MenuItem] = []
    if annotation.kind == "axis_break":
        actions.append(_command("menu_change_break", "EditAxisBreak", locale))
    if annotation.kind == "value_line":
        key = "menu_change_date_line" if dates else "menu_change_value_line"
        actions.append(_command(key, f"EditValueLine?index={index}", locale))
    if annotation.kind == "group_bracket":
        actions.append(_command("menu_change_text", f"EditBracketText?index={index}", locale))
    if annotation.kind == "difference":
        if annotation.label == "percent":
            actions.append(_command("menu_show_absolute", change + "label=absolute", locale))
        else:
            actions.append(_command("menu_show_percent", change + "label=percent", locale))
        if level:
            if annotation.style == "bracket":
                actions.append(_command("menu_as_level", change + "style=level", locale))
            else:
                actions.append(_command("menu_as_bracket", change + "style=bracket", locale))
    actions.append(_command("menu_remove", f"RemoveAnnotation?index={index}", locale))
    return tuple(actions)
