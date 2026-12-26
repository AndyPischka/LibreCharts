"""The content of the LibreCharts sidebar panels (``lo/sidebar.py`` draws them).

Plain data, so what a panel offers for which selection is tested without LibreOffice. Each panel is
a tuple of collapsible sections with controls. A state is shown as a state (a list or a checkbox),
an action as a button. Every command is an ``org.librecharts:`` command, the same ones the menu and
toolbar use; ``panel:`` commands only change what the panel itself shows (ADR 0046).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import get_args

from librecharts.core import annotations as notes
from librecharts.core import (
    colorblind,
    gallery,
    links,
    options,
    regions,
    shortcuts,
    style,
    textlinks,
)
from librecharts.core import format as formats
from librecharts.core import labels as core_labels
from librecharts.core.alttext import kind_key
from librecharts.core.calendar import active as calendar_active
from librecharts.core.datasheet import SAMPLES
from librecharts.core.layout import legend
from librecharts.core.menu import (
    GRID_COLUMNS,
    PROTOCOL,
    annotation_title,
    arrange_items,
    series_names,
)
from librecharts.core.messages import text
from librecharts.core.model import (
    ArrowStyle,
    ChartState,
    Format,
    LegendAlign,
    LegendPosition,
    LegendSymbol,
)
from librecharts.core.picking import supports_style
from librecharts.core.sankey import SankeyError
from librecharts.core.sankey import parse as parse_sankey

LOCAL = "panel:"  # commands the panel carries out itself
# the sections a new user sees closed
DEFAULT_COLLAPSED = ("data", "axes", "labels")

_CHAPTER_WIDTH = 28  # characters of a chapter title the sidebar shows; longer ones are cut
_CHAPTER_ROWS = 8  # chapters the sidebar's list shows before it scrolls
_HERE = "▸"  # marks the chapter of the current slide
_FONT_SIZES = (None, 8.0, 10.0, 12.0, 14.0, 16.0, 20.0, 24.0)
_LEGEND = get_args(LegendPosition)
_ALIGNS = get_args(LegendAlign)
_SYMBOLS = get_args(LegendSymbol)
_SERIES_NAMES = ("none", "labels", "legend")
_VARIANT_TITLES = {
    "stacked": "menu_stacked",
    "clustered": "menu_clustered",
    "percent": "menu_percent",
    "floating": "menu_floating",
    "pareto": "menu_pareto",
    "candlestick": "menu_candlestick",
}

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
class Label:
    """A line of text, ``lines`` high."""

    key: str
    text: str
    lines: int = 1


@dataclass(frozen=True, slots=True)
class Button:
    """An action. ``icon`` is the file name stem in ``extension/images`` (16 px variant); in an
    :class:`Entry` it is ``change`` or ``remove``. ``shortcut`` is the key that does the same."""

    title: str
    command: str
    icon: str = ""
    enabled: bool = True
    shortcut: str = ""

    @property
    def key(self) -> str:
        return self.command


@dataclass(frozen=True, slots=True)
class Icons:
    """Icon-only buttons side by side, wrapping into rows; the title is the tooltip."""

    key: str
    buttons: tuple[Button, ...]


@dataclass(frozen=True, slots=True)
class Flow:
    """Text buttons side by side, as many per row as fit."""

    key: str
    buttons: tuple[Button, ...]


@dataclass(frozen=True, slots=True)
class Option:
    """One entry of a :class:`Choice` and the command that chooses it."""

    title: str
    command: str


@dataclass(frozen=True, slots=True)
class Choice:
    """A list of states; ``current`` is the position of the present one, if it is listed. With
    ``rows`` the list shows that many entries, else it drops down."""

    key: str
    title: str
    options: tuple[Option, ...]
    current: int | None
    enabled: bool = True
    rows: int = 0


@dataclass(frozen=True, slots=True)
class Toggle:
    """A checkbox: whether it is ``on`` and the commands that switch it."""

    key: str
    title: str
    on: bool
    command_on: str
    command_off: str
    enabled: bool = True


@dataclass(frozen=True, slots=True)
class Swatch:
    """One colour to choose."""

    title: str
    command: str
    rgb: int
    current: bool = False


@dataclass(frozen=True, slots=True)
class Swatches:
    """The colours of a palette as a grid of squares."""

    key: str
    title: str
    colours: tuple[Swatch, ...]


@dataclass(frozen=True, slots=True)
class Entry:
    """An annotation or note of the chart with the actions on it."""

    key: str
    title: str
    actions: tuple[Button, ...]


Control = Label | Button | Icons | Flow | Choice | Toggle | Swatches | Entry


@dataclass(frozen=True, slots=True)
class Section:
    """A titled group of controls; a ``collapsed`` one shows its title only."""

    key: str
    title: str
    controls: tuple[Control, ...]
    collapsed: bool = False


@dataclass(frozen=True, slots=True)
class Panel:
    """What both sidebar panels show: the *charts* panel and the *presentation* panel."""

    charts: tuple[Section, ...]
    presentation: tuple[Section, ...]

    def section(self, key: str) -> Section | None:
        return next((s for s in (*self.charts, *self.presentation) if s.key == key), None)

    def find(self, key: str) -> Control | None:
        """The control with ``key``; a button's key is its command."""
        return next(
            (
                control
                for section in (*self.charts, *self.presentation)
                for control in section.controls
                if control.key == key
            ),
            None,
        )


@dataclass(frozen=True, slots=True)
class Context:
    """What a panel depends on besides the selected chart.

    ``scheme_name`` and ``palette`` are the document's current colour scheme.
    ``element_selected`` is whether a Harvey ball or check mark is selected and ``shapes_selected``
    how many shapes are. ``has_agenda`` is whether the presentation has an agenda, ``chapters``
    its (id, number, title, slide number of the divider or ``None``) and ``chapter`` the one
    picked in the list. ``simulation``
    is the colour-blindness simulation the charts are drawn with. ``text_selected`` is whether a
    single text shape is selected and ``text_link`` its link to a cell, if it has one.
    ``open_data`` is the setting that a new chart opens its data sheet. ``series`` and
    ``template`` are what the user picked in the panel's lists, ``collapsed`` the stored section
    states (see :func:`is_collapsed`).
    """

    scheme_name: str = style.DEFAULT.name
    palette: tuple[int, ...] = style.PALETTE
    element_selected: bool = False
    shapes_selected: int = 0
    has_agenda: bool = False
    chapters: tuple[tuple[str, str, str, int | None], ...] = ()
    chapter: str = ""
    slide: int = 0  # the number of the current slide, counted from 1; 0 if unknown
    templates: tuple[str, ...] = ()
    simulation: colorblind.Kind | None = None
    text_selected: bool = False
    text_link: textlinks.TextLink | None = None
    open_data: bool = True
    series: int = 0
    template: int = 0
    collapsed: tuple[str, ...] = DEFAULT_COLLAPSED


def is_collapsed(stored: tuple[str, ...], key: str, chart_selected: bool) -> bool:
    """Whether section ``key`` is shown closed.

    ``stored`` lists the closed sections. *Insert* also closes by itself while a chart is selected,
    unless the user opened it, which is stored as ``insert+``.
    """
    if key in stored:
        return True
    return key == "insert" and chart_selected and "insert+" not in stored


def toggled(stored: tuple[str, ...], key: str, collapse: bool) -> tuple[str, ...]:
    """``stored`` after the user closed or opened section ``key``."""
    kept = tuple(entry for entry in stored if entry not in (key, f"{key}+"))
    return (*kept, key if collapse else f"{key}+")


def structure(sections: tuple[Section, ...]) -> tuple[object, ...]:
    """Which controls a panel has, without their values: equal structures update in place."""
    return tuple(
        (section.key, section.collapsed, tuple(_shape(control) for control in section.controls))
        for section in sections
    )


def _shape(control: Control) -> tuple[object, ...]:
    head = (type(control).__name__, control.key)
    if isinstance(control, Icons | Flow):
        return (*head, tuple(button.key for button in control.buttons))
    if isinstance(control, Swatches):
        return (*head, len(control.colours))
    if isinstance(control, Entry):
        return (*head, tuple(button.icon for button in control.actions))
    if isinstance(control, Label):
        return (*head, control.lines)
    if isinstance(control, Choice):
        return (*head, control.rows)
    return head


_Section = Callable[..., Section]


def flow_columns(widest: int, count: int, available: int, gap: int) -> int:
    """How many of ``count`` buttons of equal width go side by side if each needs ``widest``.

    At least one: a button that is wider than ``available`` gets a row of its own.
    """
    return max(1, min(count, (available + gap) // (widest + gap)))


def content(
    state: ChartState | None,
    selected: bool,
    locale: str,
    context: Context | None = None,
) -> Panel:
    """The panels for a selection: ``selected`` is whether a LibreCharts chart is selected and
    ``state`` its stored state (``None`` if the chart is orphaned or nothing is selected)."""
    context = context or Context()

    def section(key: str, title: str, *controls: Control) -> Section:
        collapsed = is_collapsed(context.collapsed, key, selected)
        return Section(key, text(title, locale), controls, collapsed)

    charts = [_insert(locale, context, section), _chart(state, selected, locale, section)]
    if state is not None:
        charts += [
            _data(state, locale, section),
            _format(state, locale, section),
            _legend(state, locale, section),
            _axes(state, locale, section),
            _series(state, locale, context, section),
            _labels(state, locale, section),
            _annotations(state, locale, section),
            _regions(state, locale, section),
        ]
    presentation = [
        section(
            "elements",
            "panel_elements",
            Icons("elements", _elements(locale, context.element_selected)),
        ),
        section("arrange", "panel_arrange", Icons("arrange", _arrange(locale, context))),
        section("agenda", "panel_agenda", *_agenda(locale, context)),
        section(
            "text_link",
            "panel_text_link",
            Label(
                "text_link_status",
                textlinks.status(context.text_link, context.text_selected, locale),
                3,
            ),
            Flow(
                "text_link",
                _link(context.text_link is not None, context.text_selected, locale, "LinkText"),
            ),
        ),
        _document(locale, context, section),
    ]
    if context.templates:
        presentation.append(_templates(locale, context, section))
    return Panel(tuple(s for s in charts if s.controls), tuple(presentation))


def _insert(locale: str, context: Context, section: _Section) -> Section:
    buttons = tuple(
        _button(
            f"insert_{kind}",
            gallery.command_of(kind),
            "insert" if kind == "column" else f"insert_{kind}",
            locale,
        )
        for kind in SAMPLES
    )
    return section(
        "insert",
        "panel_insert",
        _button("menu_insert_gallery", "InsertChart", "insert_gallery", locale),
        Icons("insert", buttons),
        Toggle(
            "open_data",
            text("panel_open_data", locale),
            context.open_data,
            PROTOCOL + "OpenDataOnInsert?on=true",
            PROTOCOL + "OpenDataOnInsert?on=false",
        ),
        _button("menu_insert_template", "InsertTemplate", "", locale),
        _button("menu_insert_from_clipboard", "InsertFromClipboard", "", locale),
        _button("menu_open_sample", "OpenSample", "", locale),
    )


def _chart(state: ChartState | None, selected: bool, locale: str, section: _Section) -> Section:
    if state is None:
        status = text("status_orphaned" if selected else "status_none", locale)
        return section("chart", "panel_chart", Label("status", status, 2))
    data = notes.measured(state)
    kind = kind_key(state)
    status_key = "status_chart"
    if kind == "gantt":
        status_key = "status_gantt_calendar" if calendar_active(state.calendar) else "status_gantt"
    status = text(
        status_key, locale, kind=text(f"kind_{kind}", locale), count=str(len(data.categories))
    )
    if kind == "sankey":
        try:
            parse_sankey(state)
        except SankeyError as error:  # the chart still shows its last valid drawing
            status = error.message(locale)
    if kind == "butterfly" and len(data.series) > 2:
        status += ". " + text("status_butterfly_extra", locale)
    linked = state.link is not None
    return section(
        "chart",
        "panel_chart",
        Label("status", status, 3 if kind == "sankey" else 2),
        _button("menu_show_data" if linked else "menu_edit_data", "EditData", "edit", locale),
        *_kind_controls(state, locale),
    )


def _kind_controls(state: ChartState, locale: str) -> tuple[Control, ...]:
    """The variant and sort lists and the switches of the chart's kind."""
    found: list[Control] = []
    kind = state.kind
    if kind in ("column", "bar"):
        names = options.offered(state)
        found.append(
            Choice(
                "variant",
                text("panel_variant", locale),
                tuple(
                    Option(text(_VARIANT_TITLES[n], locale), f"{PROTOCOL}ChangeChart?variant={n}")
                    for n in names
                ),
                names.index(options.variant_of(state)),
            )
        )
    elif kind in ("mekko", "pie", "area"):
        found.append(_choice("variant", "panel_variant", options.variants(state), locale))
    if kind in ("column", "bar", "line"):
        allowed = kind == "line" or not (
            state.pareto or state.percent or state.range or state.candlestick
        )
        found.append(
            _flag("errors", "panel_errors", state.errors, locale, allowed and not state.lines)
        )
    if kind == "line":
        found.append(_flag("interpolate", "panel_interpolate", state.interpolate, locale))
    if kind in ("waterfall", "dumbbell"):
        found.append(_flag("horizontal", "panel_horizontal", state.horizontal, locale))
    if kind == "waterfall":
        found.append(_flag("stacked", "panel_running_total", state.stacked, locale))
    sorts = options.sort_options(state)
    if sorts:
        found.append(_choice("sort", "panel_sort", sorts, locale))
    if kind == "gantt":
        quick = options.calendar_options(state)
        found.append(
            Choice(
                "working",
                text("panel_working", locale),
                (
                    *(Option(text(s.title, locale), PROTOCOL + s.command) for s in quick),
                    Option(text("menu_working_custom", locale), PROTOCOL + "WorkingDays"),
                ),
                _current(quick),
            )
        )
        found.append(_button("menu_move_dates", "MoveDates", "", locale, state.link is None))
    return tuple(found)


def _data(state: ChartState, locale: str, section: _Section) -> Section:
    linked = state.link is not None
    controls: list[Control] = []
    if state.link is not None:
        controls.append(Label("link_status", links.status(state.link, locale), 3))
    controls.append(Flow("link", _link(linked, True, locale)))
    if state.kind == "gantt":
        controls += [
            _button("menu_import_csv", "ImportGanttCsv", "", locale, not linked),
            _button("menu_import_project", "ImportGanttProject", "", locale, not linked),
        ]
    controls += [
        _button("menu_import_data", "ImportData", "", locale, not linked),
        _button("menu_export_csv", "ExportCsv", "", locale),
        _button("menu_save_template", "SaveTemplate", "", locale),
    ]
    return section("data", "panel_data", *controls)


def _format(state: ChartState, locale: str, section: _Section) -> Section:
    controls: list[Control] = []
    fmt = state.format
    sizes: list[Option] = []
    for size in _FONT_SIZES:
        value = "auto" if size is None else f"{size:g}"
        title = (
            text("menu_font_auto", locale)
            if size is None
            else text("menu_font_value", locale, size=value)
        )
        sizes.append(Option(title, f"{PROTOCOL}ChangeFormat?font_size={value}"))
    controls.append(
        Choice(
            "font_size",
            text("panel_font_size", locale),
            tuple(sizes),
            _FONT_SIZES.index(fmt.font_size) if fmt.font_size in _FONT_SIZES else None,
        )
    )
    if formats.supports(state, "number_format"):
        controls.append(_button("menu_number_format", "NumberFormat", "", locale))
    if formats.supports(state, "markers"):
        controls.append(_format_flag("markers", "panel_markers", fmt.markers, locale))
    if formats.supports(state, "flow_values"):
        controls.append(_format_flag("flow_values", "panel_flow_values", fmt.flow_values, locale))
    controls.append(_format_flag("patterns", "panel_patterns", fmt.patterns, locale))
    if state.kind == "mekko":
        controls.append(_button("menu_combine_other", "CombineOther", "", locale))
    if state.kind == "table":
        controls.append(_button("table_options_title", "TableOptions", "", locale))
    if state.kind == "matrix":
        controls.append(_button("matrix_options_title", "MatrixOptions", "", locale))
    controls += [
        _button("menu_copy_format", "CopyChartFormat", "", locale),
        _button("menu_apply_format", "ApplyChartFormat", "", locale),
    ]
    return section("format", "panel_format", *controls)


def _legend(state: ChartState, locale: str, section: _Section) -> Section:
    """Everything about the legend and the series names; its look only while it is shown."""
    fmt = state.format
    controls: list[Control] = []
    if formats.supports(state, "legend") and legend.entries(state):
        on = legend.shown(state)
        query = f"{PROTOCOL}ChangeFormat?show_legend="
        controls.append(
            Toggle(
                "show_legend",
                text("panel_show_legend", locale),
                on,
                query + "true",
                query + "false",
            )
        )
        if formats.supports(state, "series_names") and not state.candlestick:
            controls.append(
                _format_choice(
                    "series_names",
                    "panel_series_names",
                    _SERIES_NAMES,
                    "menu_series_",
                    fmt.series_names,
                    locale,
                )
            )
        if on:
            controls += _legend_look(fmt, locale)
    return section("legend", "panel_legend_section", *controls)


def _legend_look(fmt: Format, locale: str) -> tuple[Control, ...]:
    return (
        _format_choice("legend", "panel_legend", _LEGEND, "menu_legend_", fmt.legend, locale),
        _format_choice(
            "legend_align",
            "panel_legend_align",
            _ALIGNS,
            "legend_align_",
            fmt.legend_align,
            locale,
            not legend.inside(fmt),  # a corner has no alignment
        ),
        _format_choice(
            "legend_symbol",
            "panel_legend_symbol",
            _SYMBOLS,
            "legend_symbol_",
            fmt.legend_symbol,
            locale,
        ),
        _format_flag("legend_reverse", "panel_legend_reverse", fmt.legend_reverse, locale),
        _format_flag("legend_frame", "panel_legend_frame", fmt.legend_frame, locale),
        _button("menu_legend_title", "LegendTitle", "", locale),
    )


def _format_choice(
    key: str,
    title: str,
    values: tuple[str, ...],
    prefix: str,
    current: str,
    locale: str,
    enabled: bool = True,
) -> Choice:
    """A list for a ``ChangeFormat`` option whose entries are the messages ``prefix`` + value."""
    return Choice(
        key,
        text(title, locale),
        tuple(
            Option(text(prefix + value, locale), f"{PROTOCOL}ChangeFormat?{key}={value}")
            for value in values
        ),
        values.index(current),
        enabled,
    )


def _axes(state: ChartState, locale: str, section: _Section) -> Section:
    controls: list[Control] = []
    fmt = state.format
    if formats.supports(state, "axis"):
        controls.append(_format_flag("axis", "panel_axis", fmt.axis, locale))
    if formats.supports(state, "gridlines"):
        # gridlines need an axis, which these always have
        drawn = fmt.axis or state.candlestick or state.kind in ("scatter", "gantt")
        controls.append(_format_flag("gridlines", "panel_gridlines", fmt.gridlines, locale, drawn))
    if formats.supports(state, "axis_min"):
        controls.append(_button("menu_axis_dialog", "Axes", "", locale))
    if formats.supports(state, "secondary_min"):
        controls.append(_button("menu_secondary_axis_dialog", "SecondaryAxis", "", locale))
    if state.scale_group is not None:
        controls.append(_button("menu_remove_same_scale", "RemoveSameScale", "", locale))
    return section("axes", "panel_axes", *controls)


def _series(state: ChartState, locale: str, context: Context, section: _Section) -> Section:
    """One list of series (or groups, or phases) and everything that belongs to the picked one."""
    names: list[str] = []
    if state.kind not in ("table", "matrix"):
        names = series_names(state, notes.measured(state), locale)
    if not names:
        return section("series", "panel_series")
    index = min(max(context.series, 0), len(names) - 1)
    rows = len(state.values) - 1  # series options count data sheet rows
    controls: list[Control] = [
        Choice(
            "series",
            text("panel_series", locale),
            tuple(Option(name, f"{LOCAL}series={i}") for i, name in enumerate(names)),
            index,
        )
    ]
    # a waterfall chart's colours mean increase, decrease and total, not series
    if state.kind != "waterfall" and index < rows:
        controls.append(_swatches(state, index, context.palette, locale))
    if state.kind == "column":
        allowed = (
            options.can_draw_lines(state)
            and not (state.errors or state.range or state.pareto)
            and index < rows
        )
        controls += [
            Toggle(
                "as_line",
                text("panel_as_line", locale),
                index in state.lines,
                PROTOCOL + options.line_query(index, True),
                PROTOCOL + options.line_query(index, False),
                allowed,
            ),
            Toggle(
                "secondary",
                text("panel_secondary", locale),
                index in state.secondary,
                PROTOCOL + options.secondary_query(index, True),
                PROTOCOL + options.secondary_query(index, False),
                allowed,
            ),
        ]
    if state.kind == "pie":
        controls.append(
            Toggle(
                "explode",
                text("panel_break_out", locale),
                index in state.exploded,
                PROTOCOL + options.explode_query(index, True),
                PROTOCOL + options.explode_query(index, False),
                options.can_break_out(state) and index < rows,
            )
        )
    focused = state.focus is not None and index in state.focus.series
    query = f"{PROTOCOL}ChangeChart?focus=series&index={index}&on="
    controls.append(
        Toggle("focus", text("panel_focus", locale), focused, query + "true", query + "false")
    )
    if state.kind in ("line", "scatter", "column"):
        possible = not (state.percent or state.candlestick) and index < rows
        controls += [
            Toggle(
                "trendline",
                text("panel_trendline", locale),
                any(item.series == index for item in state.trends),
                f"{PROTOCOL}AddTrendline?series={index}",
                f"{PROTOCOL}RemoveTrendline?series={index}",
                possible,
            ),
            _button("panel_trend_options", f"EditTrendline?series={index}", "", locale, possible),
        ]
    if state.focus is not None:
        controls.append(_button("menu_focus_clear", "ClearFocus", "", locale))
    return section("series", "panel_series", *controls)


def _swatches(state: ChartState, index: int, palette: tuple[int, ...], locale: str) -> Swatches:
    default = index % len(palette)
    override = state.colors[index] if index < len(state.colors) else None
    current = default if override is None else override % len(palette)
    return Swatches(
        "colour",
        text("panel_color", locale),
        tuple(
            Swatch(
                text("menu_color", locale, index=str(entry + 1)),
                PROTOCOL + options.color_query(index, None if entry == default else entry),
                rgb,
                entry == current,
            )
            for entry, rgb in enumerate(palette)
        ),
    )


def _labels(state: ChartState, locale: str, section: _Section) -> Section:
    controls: list[Control] = []
    if core_labels.movable(state):
        controls += [
            _button("menu_move_labels", "MoveLabels", "", locale),
            _button("menu_hide_label", "SetLabel", "", locale),
            _button("menu_edit_label", "SetLabelText", "", locale),
            _button("menu_reset_label", "ResetLabel", "", locale),
        ]
        if state.labels:
            controls.append(_button("menu_reset_labels", "ResetLabels", "", locale))
    controls += [
        _button("menu_source", "SetSource", "", locale),
        _button("menu_add_note", "AddNote", "", locale),
    ]
    controls += [
        Entry(
            f"note:{index}",
            text("panel_note", locale, text=note.text),
            (_button("menu_remove_note", f"RemoveNote?index={index}", "remove", locale),),
        )
        for index, note in enumerate(state.notes)
    ]
    return section("labels", "panel_labels", *controls)


def _annotations(state: ChartState, locale: str, section: _Section) -> Section:
    data = notes.measured(state)
    gantt = state.kind == "gantt"

    def add(key: str, command: str, icon: str, kind: str, style: ArrowStyle = "bracket") -> Button:
        enabled = supports_style(state, kind, style)  # pyright: ignore[reportArgumentType]
        return _button(key, command, icon, locale, enabled)

    buttons = [
        add("menu_add_difference", "PickAnnotation?kind=difference", "difference", "difference"),
        add(
            "menu_add_level",
            "PickAnnotation?kind=difference&style=level",
            "level",
            "difference",
            "level",
        ),
        add("menu_add_cagr", "PickAnnotation?kind=cagr", "cagr", "cagr"),
        add("menu_add_gap", "PickAnnotation?kind=gap", "gap", "category_gap"),
        add("menu_add_group_bracket", "PickAnnotation?kind=bracket", "bracket", "group_bracket"),
        add("menu_add_break", "AxisBreak", "axis_break", "axis_break"),
        add(
            "menu_add_date_line" if gantt else "menu_add_value_line",
            "ValueLine",
            "value_line",
            "value_line",
        ),
    ]
    if gantt:
        buttons.append(_button("menu_add_today_line", "TodayLine", "today_line", locale))
    entries: list[Control] = []
    for index, annotation in enumerate(state.annotations):
        if not notes.drawable(annotation, data, state.kind):
            continue
        change = {
            "value_line": (
                "menu_change_date_line" if gantt else "menu_change_value_line",
                f"EditValueLine?index={index}",
            ),
            "group_bracket": ("menu_change_text", f"EditBracketText?index={index}"),
            "axis_break": ("menu_change_break", "EditAxisBreak"),
        }.get(annotation.kind)
        actions = [_button(change[0], change[1], "change", locale)] if change else []
        actions.append(_button("menu_remove", f"RemoveAnnotation?index={index}", "remove", locale))
        entries.append(
            Entry(
                f"annotation:{index}",
                annotation_title(annotation, data, locale, state.format, dates=gantt),
                tuple(actions),
            )
        )
    listed: list[Control] = entries or [
        Label("no_annotations", text("panel_no_annotations", locale))
    ]
    return section(
        "annotations",
        "panel_annotations",
        Icons("add", tuple(buttons)),
        *listed,
        _button("menu_remove_all", "RemoveAnnotations", "", locale, bool(entries)),
    )


def _regions(state: ChartState, locale: str, section: _Section) -> Section:
    """The coloured areas of a scatter chart (M35)."""
    if state.kind != "scatter":
        return section("regions", "menu_regions")
    entries = [
        Entry(
            f"region:{index}",
            regions.title(region, index, locale),
            (
                _button("menu_change_region", f"EditRegion?index={index}", "change", locale),
                _button("menu_remove", f"RemoveRegion?index={index}", "remove", locale),
            ),
        )
        for index, region in enumerate(state.regions[: regions.LISTED])
    ]
    return section(
        "regions",
        "menu_regions",
        _button("menu_add_region", "AddRegion", "", locale),
        *entries,
        _button("menu_remove_regions", "RemoveRegions", "", locale, bool(entries)),
    )


def _elements(locale: str, element_selected: bool) -> tuple[Button, ...]:
    return (
        _button("insert_harvey", "InsertElement?harvey=50", "insert_harvey", locale),
        _button("insert_check", "InsertElement?check=tick", "insert_check", locale),
        _button("menu_element_next", "SetElement?next=1", "element_next", locale, element_selected),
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
    )


def _arrange(locale: str, context: Context) -> tuple[Button, ...]:
    count = context.shapes_selected
    return tuple(
        Button(
            item.title,
            item.command,
            _ARRANGE_ICONS.get(item.command.removeprefix(PROTOCOL + "Arrange?op="), ""),
            count >= 2 and (count == 2 or not item.command.endswith("op=swap")),
        )
        for item in (
            leaf
            for entry in arrange_items(locale)
            for leaf in ((entry,) if entry.command else entry.children)
        )
    )


def _agenda(locale: str, context: Context) -> tuple[Control, ...]:
    """The commands, and the chapters as a list: picking one goes to its divider, the buttons
    below go there again or place the divider that is missing."""
    commands = Flow("agenda", _agenda_buttons(locale, context.has_agenda))
    if not context.chapters:
        return (commands,)
    # the chapter the current slide belongs to: the one whose divider came last before it
    reached = [(s, i) for i, _, _, s in context.chapters if s is not None and s <= context.slide]
    here = max(reached)[1] if reached else None
    options: list[Option] = []
    for chapter_id, number, title, slide in context.chapters:
        if len(title) > _CHAPTER_WIDTH:
            title = title[: _CHAPTER_WIDTH - 1].rstrip() + "…"
        key = "agenda_chapter_open" if slide is None else "agenda_chapter_line"
        label = text(key, locale, number=number, title=title, slide=str(slide))
        if chapter_id == here:
            label = f"{_HERE} {label}"
        options.append(Option(label, f"{LOCAL}chapter={chapter_id}"))
    ids = [chapter_id for chapter_id, *_ in context.chapters]
    if context.chapter in ids:
        current = ids.index(context.chapter)
    else:  # ready for the next divider to place
        current = next((i for i, c in enumerate(context.chapters) if c[3] is None), 0)
    slide = context.chapters[current][3]
    listed = Choice(
        "agenda_chapter",
        text("panel_chapters", locale),
        tuple(options),
        current,
        rows=min(len(options), _CHAPTER_ROWS),
    )
    actions = Flow(
        "agenda_selected",
        (
            Button(text("agenda_go_to", locale), f"{LOCAL}go_to_chapter", "", slide is not None),
            Button(
                text("agenda_start_selected", locale), f"{LOCAL}start_chapter", "", slide is None
            ),
        ),
    )
    return (commands, listed, actions)


def _agenda_buttons(locale: str, has_agenda: bool) -> tuple[Button, ...]:
    return (
        # always enabled: after its main slide was deleted, an agenda is inserted again
        _button("menu_insert_agenda", "InsertAgenda", "", locale),
        _button("menu_edit_agenda", "EditAgenda", "", locale),
        # enabled with an agenda; the command refuses with a message on an agenda slide
        _button("menu_start_chapter", "StartChapter", "", locale, has_agenda),
        _button("menu_update_agenda", "UpdateAgenda", "", locale, has_agenda),
    )


def _document(locale: str, context: Context, section: _Section) -> Section:
    names = [scheme.name for scheme in style.BUILT_INS]
    schemes = [
        Option(scheme_title(name, locale), f"{PROTOCOL}SetScheme?name={name}") for name in names
    ]
    if context.scheme_name not in names:  # a loaded scheme is shown, but cannot be chosen again
        names.append(context.scheme_name)
        schemes.append(Option(context.scheme_name, ""))
    kinds = (None, *colorblind.KINDS)
    return section(
        "document",
        "panel_document",
        _button("menu_update_all_links", "UpdateAllLinks", "", locale),
        Choice(
            "scheme",
            text("panel_scheme", locale),
            tuple(schemes),
            names.index(context.scheme_name),
        ),
        Flow(
            "scheme_files",
            (
                _button("panel_scheme_load", "LoadScheme", "", locale),
                _button("panel_scheme_save", "SaveScheme", "", locale),
            ),
        ),
        _button("theme_title", "Theme", "", locale),
        _button("alt_text_all", "AltTextAll", "", locale),
        _button("menu_check_design", "CheckDesign", "", locale),
        _button("menu_audit", "AuditDeck", "", locale),
        _button("menu_export_spec", "ExportDeckSpec", "", locale),
        Choice(
            "simulation",
            text("menu_colorblind", locale),
            tuple(
                Option(
                    text(f"menu_{kind}" if kind else "simulation_off", locale),
                    f"{PROTOCOL}SimulateColorblind?kind={kind or 'off'}",
                )
                for kind in kinds
            ),
            kinds.index(context.simulation),
        ),
    )


def _templates(locale: str, context: Context, section: _Section) -> Section:
    names = context.templates
    index = min(max(context.template, 0), len(names) - 1)
    return section(
        "templates",
        "panel_templates",
        Choice(
            "template",
            text("panel_template", locale),
            tuple(Option(name, f"{LOCAL}template={i}") for i, name in enumerate(names)),
            index,
        ),
        _button("panel_insert_button", gallery.template_command(names[index]), "", locale),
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


def _current(switches: tuple[options.Switch, ...]) -> int | None:
    return next((i for i, switch in enumerate(switches) if switch.current), None)


def _choice(key: str, title: str, switches: tuple[options.Switch, ...], locale: str) -> Choice:
    return Choice(
        key,
        text(title, locale),
        tuple(Option(text(s.title, locale), PROTOCOL + s.command) for s in switches),
        _current(switches),
    )


def _flag(key: str, title: str, on: bool, locale: str, enabled: bool = True) -> Toggle:
    """A checkbox for a boolean ``ChangeChart`` option."""
    query = f"{PROTOCOL}ChangeChart?{key}="
    return Toggle(key, text(title, locale), on, query + "true", query + "false", enabled)


def _format_flag(key: str, title: str, on: bool, locale: str, enabled: bool = True) -> Toggle:
    """A checkbox for a boolean ``ChangeFormat`` option."""
    query = f"{PROTOCOL}ChangeFormat?{key}="
    return Toggle(key, text(title, locale), on, query + "true", query + "false", enabled)


def _button(key: str, command: str, icon: str, locale: str, enabled: bool = True) -> Button:
    return Button(
        text(key, locale), PROTOCOL + command, icon, enabled, shortcuts.label(command, locale)
    )
