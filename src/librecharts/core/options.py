"""Chart options: switches the user can change after inserting a chart (ADRs 0012, 0013).

Column and bar charts switch between stacked, clustered and 100 %, between floating (from/to)
bars and bars from the baseline, and between error bars and none, and sort their categories by
value (a butterfly chart sorts too, a Gantt chart by start date, a pie chart its segments). A pie
chart switches between pie, doughnut, gauge and concentric rings and breaks out single segments
(M35). Area charts switch between stacked and 100 %. A
Marimekko chart switches between percent and units. A waterfall chart switches between vertical
and horizontal and between a single and a stacked running total. A line chart switches error bars
on and off and bridges empty values with straight lines instead of gaps (M32). On a column chart,
single series can be drawn as lines, optionally on a secondary axis. A Gantt chart switches between
all days and Monday to Friday as its working days (M17); the dialog behind *Custom...* sets other
weekdays and holidays. A Mekko chart combines its small series into an *Other* segment below a
share threshold (M34).

Switching the layout variant clears the labels the user moved; sorting and colours keep them.

The sidebar offers the column and bar variants as one list and switches them with ``variant=``,
which also drops what the new variant forbids (M37). A candlestick chart (M35) is only offered
for a column chart whose first rows are open, high, low and close values.

Every switch is one ``ChangeChart`` command with a single argument, so each click is one undo step.
The switches ``line=<index>``, ``secondary=<index>`` and ``explode=<index>`` carry ``on=true`` or
``on=false`` along with the series index.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from urllib.parse import parse_qs

from librecharts.core import candlestick, focus
from librecharts.core.model import ChartState, Grouping, SortOrder
from librecharts.core.other import parse_threshold

SORTABLE = frozenset({"column", "bar", "butterfly", "gantt", "pie", "dumbbell"})
# the values of ``variant=`` for column and bar charts, in the order the UI lists them
VARIANTS = ("stacked", "clustered", "percent", "floating", "pareto", "candlestick")


@dataclass(frozen=True, slots=True)
class Switch:
    """One choice in the UI: its title key, its command, and whether it is the current value."""

    title: str
    command: str
    current: bool = False


def variants(state: ChartState) -> tuple[Switch, ...]:
    """The layout variants of a chart, the current one included (for marking it)."""
    if state.kind == "mekko":
        return (
            Switch("menu_mekko_percent", "ChangeChart?percent=true", state.percent),
            Switch("menu_mekko_units", "ChangeChart?percent=false", not state.percent),
        )
    if state.kind == "pie":
        return (
            Switch(
                "menu_pie",
                "ChangeChart?doughnut=false",
                not (state.doughnut or state.gauge or state.concentric),
            ),
            Switch("menu_doughnut", "ChangeChart?doughnut=true", state.doughnut),
            Switch("menu_gauge", "ChangeChart?gauge=true", state.gauge),
            Switch("menu_concentric", "ChangeChart?concentric=true", state.concentric),
        )
    if state.kind == "area":
        return (
            Switch("menu_stacked", "ChangeChart?grouping=stacked", not state.percent),
            Switch("menu_percent", "ChangeChart?percent=true", state.percent),
        )
    if state.kind == "waterfall":
        return (
            Switch("menu_waterfall_vertical", "ChangeChart?horizontal=false", not state.horizontal),
            Switch("menu_waterfall_horizontal", "ChangeChart?horizontal=true", state.horizontal),
            Switch("menu_waterfall_single", "ChangeChart?stacked=false", not state.stacked),
            Switch("menu_waterfall_stacked", "ChangeChart?stacked=true", state.stacked),
        )
    if state.kind == "line":
        return (
            Switch("menu_error_bars", "ChangeChart?errors=true", state.errors),
            Switch("menu_no_error_bars", "ChangeChart?errors=false", not state.errors),
            Switch("menu_interpolate", "ChangeChart?interpolate=true", state.interpolate),
            Switch("menu_no_interpolate", "ChangeChart?interpolate=false", not state.interpolate),
        )
    if state.kind == "dumbbell":
        return (
            Switch("menu_dumbbell_horizontal", "ChangeChart?horizontal=true", state.horizontal),
            Switch("menu_dumbbell_vertical", "ChangeChart?horizontal=false", not state.horizontal),
        )
    if state.kind not in ("column", "bar"):
        return ()
    if state.candlestick:
        return (
            Switch("menu_candlestick", "ChangeChart?variant=candlestick", True),
            Switch("menu_clustered", "ChangeChart?variant=clustered"),
            Switch("menu_floating", "ChangeChart?variant=floating"),
        )
    if state.range:  # floating bars are always clustered and draw from their from level
        return (Switch("menu_baseline", "ChangeChart?range=false", True),)
    clustered = state.grouping == "clustered"
    typical = (
        []
        if state.pareto
        else [
            Switch(
                "menu_stacked",
                "ChangeChart?grouping=stacked",
                not clustered and not state.percent,
            ),
            Switch("menu_clustered", "ChangeChart?grouping=clustered", clustered),
            Switch("menu_percent", "ChangeChart?percent=true", state.percent),
        ]
    )
    switches = [
        *typical,
        Switch(
            "menu_pareto_off" if state.pareto else "menu_pareto",
            f"ChangeChart?pareto={'false' if state.pareto else 'true'}",
            state.pareto,
        ),
    ]
    if not state.pareto and not state.percent:
        switches += [
            Switch("menu_floating", "ChangeChart?range=true", state.range),
            Switch("menu_baseline", "ChangeChart?range=false", not state.range),
            Switch("menu_error_bars", "ChangeChart?errors=true", state.errors),
            Switch("menu_no_error_bars", "ChangeChart?errors=false", not state.errors),
        ]
    if "candlestick" in offered(state):
        switches.append(Switch("menu_candlestick", "ChangeChart?variant=candlestick"))
    return tuple(switches)


def calendar_options(state: ChartState) -> tuple[Switch, ...]:
    """The quick working-day choices of a Gantt chart, the current one included (M17)."""
    if state.kind != "gantt":
        return ()
    return (
        Switch(
            "menu_working_all",
            "ChangeChart?working=all",
            state.calendar.working_days == (0, 1, 2, 3, 4, 5, 6),
        ),
        Switch(
            "menu_working_weekdays",
            "ChangeChart?working=weekdays",
            state.calendar.working_days == (0, 1, 2, 3, 4),
        ),
    )


def _sortable(state: ChartState) -> bool:
    return state.kind in SORTABLE and not state.candlestick


def sort_options(state: ChartState) -> tuple[Switch, ...]:
    """The sort orders of a sortable chart, the current one included."""
    if not _sortable(state):
        return ()
    if state.kind == "gantt":
        return (
            Switch("menu_sort_none", "ChangeChart?sort=none", state.sort == "none"),
            Switch("menu_sort_start", "ChangeChart?sort=ascending", state.sort == "ascending"),
        )
    return (
        Switch("menu_sort_none", "ChangeChart?sort=none", state.sort == "none"),
        Switch(
            "menu_sort_descending",
            "ChangeChart?sort=descending",
            state.sort == "descending",
        ),
        Switch("menu_sort_ascending", "ChangeChart?sort=ascending", state.sort == "ascending"),
    )


def sort_toggle(state: ChartState) -> Switch | None:
    """The next sort order in the cycle none -> descending -> ascending -> none.

    A Gantt chart toggles between data sheet order and start date order.
    """
    if not _sortable(state):
        return None
    if state.kind == "gantt":
        if state.sort == "none":
            return Switch("menu_sort_start", "ChangeChart?sort=ascending")
        return Switch("menu_sort_none", "ChangeChart?sort=none")
    following: dict[SortOrder, SortOrder] = {
        "none": "descending",
        "descending": "ascending",
        "ascending": "none",
    }
    order = following[state.sort]
    return Switch(f"menu_sort_{order}", f"ChangeChart?sort={order}")


def can_draw_lines(state: ChartState) -> bool:
    """Whether the chart can show series as lines: a column chart, neither 100 % nor candlestick."""
    return state.kind == "column" and not state.percent and not state.candlestick


def line_query(index: int, on: bool) -> str:
    """The command that draws series ``index`` as a line (or as a column again)."""
    return f"ChangeChart?line={index}&on={'true' if on else 'false'}"


def secondary_query(index: int, on: bool) -> str:
    """The command that moves line series ``index`` to the right-hand axis (or back)."""
    return f"ChangeChart?secondary={index}&on={'true' if on else 'false'}"


def can_break_out(state: ChartState) -> bool:
    """Whether segments can be broken out: of a pie chart, but not of its concentric rings."""
    return state.kind == "pie" and not state.concentric


def explode_query(index: int, on: bool) -> str:
    """The command that breaks the segments of series ``index`` out of their pies (or back)."""
    return f"ChangeChart?explode={index}&on={'true' if on else 'false'}"


def color_query(index: int, palette: int | None) -> str:
    """The command that gives series ``index`` a palette entry, or its default colour."""
    entry = "default" if palette is None else str(palette)
    return f"ChangeChart?color={index}&palette={entry}"


def changed(state: ChartState, query: str) -> ChartState:
    """``state`` with the option in ``query`` (``grouping=clustered``) applied.

    One option per call; the line switches also take ``on=true`` or ``on=false``. Raises
    ``ValueError`` for missing, unknown or invalid arguments and for options the chart kind does
    not have.
    """
    args = {key: values[-1] for key, values in parse_qs(query, strict_parsing=True).items()}
    if "focus" in args or set(args) == {"clear"}:
        return focus.changed(state, query)
    if len(args) == 1:
        key, value = next(iter(args.items()))
    elif set(args) == {"line", "on"}:
        key, value = "line", args["line"]
    elif set(args) == {"secondary", "on"}:
        key, value = "secondary", args["secondary"]
    elif set(args) == {"explode", "on"}:
        key, value = "explode", args["explode"]
    elif set(args) == {"color", "palette"}:
        key, value = "color", args["color"]
    else:
        raise ValueError(f"expected exactly one chart option, got {sorted(args)}")
    if key == "variant":
        return _variant(state, _named(state, value))
    if key == "grouping":
        return _variant(state, _grouping(state, value))
    if key == "percent":
        return _variant(state, _percent(state, value))
    if key in ("doughnut", "gauge", "concentric"):
        return _variant(state, _pie_variant(state, key, value))
    if key == "explode":
        return _explode(state, value, args.get("on", "true"))
    if key == "pareto":
        return _variant(state, _pareto(state, value))
    if key in ("range", "errors", "horizontal", "stacked", "interpolate"):
        return _flag(state, key, value)
    if key == "working":
        return _working(state, value)
    if key == "sort":
        return _sort(state, value)
    if key == "other_threshold":
        return _other_threshold(state, value)
    if key in ("line", "secondary"):
        return _variant(state, _line(state, key, value, args.get("on", "true")))
    if key == "color":
        if "palette" not in args:
            raise ValueError("a series colour needs a palette entry")
        return _color(state, value, args["palette"])
    raise ValueError(f"unknown chart option: {key!r}")


def _variant(before: ChartState, after: ChartState) -> ChartState:
    """``after``, without the moved labels if it is another layout variant than ``before``.

    Places chosen in a stacked chart mean nothing in a clustered one (ADR 0023). Choosing the
    variant the chart already has keeps them.
    """
    if replace(after, labels=before.labels) == before:
        return after
    return replace(after, labels=())


def variant_of(state: ChartState) -> str:
    """The name of a column or bar chart's variant, as ``variant=`` takes it."""
    if state.candlestick:
        return "candlestick"
    if state.pareto:
        return "pareto"
    if state.range:
        return "floating"
    if state.percent:
        return "percent"
    return state.grouping


def can_be_pareto(state: ChartState) -> bool:
    """A Pareto chart ranks exactly one series."""
    return state.pareto or len(state.cells) <= 2


def offered(state: ChartState) -> list[str]:
    """The variants of a column or bar chart that its data allow, as ``variant=`` takes them."""
    allowed = {"pareto": can_be_pareto(state), "candlestick": False}
    if state.kind == "column":
        allowed["candlestick"] = state.candlestick or candlestick.possible(state)
    return [name for name in VARIANTS if allowed.get(name, True)]


def _named(state: ChartState, value: str) -> ChartState:
    """A column or bar chart switched to the variant ``value``: grouping, percent, floating and
    Pareto together, without the options that variant forbids."""
    if state.kind not in ("column", "bar"):
        raise ValueError(f"a {state.kind} chart has no variant option")
    if value not in VARIANTS:
        raise ValueError(f"variant must be one of {', '.join(VARIANTS)}, not {value!r}")
    if value == variant_of(state):
        return state
    if value == "candlestick" and value not in offered(state):
        raise ValueError("a candlestick chart needs open, high, low and close rows")
    state = replace(state, candlestick=False)
    if value == "candlestick":
        return replace(
            state,
            grouping="clustered",
            percent=False,
            range=False,
            pareto=False,
            errors=False,
            lines=(),
            secondary=(),
            trends=(),
            sort="none",
            candlestick=True,
        )
    if value == "pareto":
        return _pareto(state, "true")
    if value == "percent":
        return replace(
            state,
            grouping="stacked",
            percent=True,
            range=False,
            pareto=False,
            errors=False,
            lines=(),
            secondary=(),
            trends=(),
        )
    if value == "floating":
        return replace(
            state,
            grouping="clustered",
            percent=False,
            range=True,
            pareto=False,
            errors=False,
            lines=(),
            secondary=(),
        )
    grouping: Grouping = "clustered" if value == "clustered" else "stacked"
    return replace(state, grouping=grouping, percent=False, range=False, pareto=False)


def _grouping(state: ChartState, value: str) -> ChartState:
    if state.kind not in ("column", "bar", "area"):
        raise ValueError(f"a {state.kind} chart has no grouping option")
    if value not in ("stacked", "clustered"):
        raise ValueError(f"grouping must be stacked or clustered, not {value!r}")
    if state.kind == "area" and value == "clustered":
        raise ValueError("an area chart is always stacked")
    grouping: Grouping = "clustered" if value == "clustered" else "stacked"
    # Choosing a layout leaves the 100 % variant.
    return replace(state, grouping=grouping, percent=False, candlestick=False)


def _percent(state: ChartState, value: str) -> ChartState:
    enabled = {"true": True, "false": False}.get(value)
    if enabled is None:
        raise ValueError(f"percent must be true or false, not {value!r}")
    if state.kind == "mekko":
        return replace(state, percent=enabled)
    if state.kind not in ("column", "bar", "area"):
        raise ValueError(f"a {state.kind} chart has no percent option")
    if not enabled:
        return replace(state, percent=False)
    # 100 % works from every variant: a clustered chart becomes stacked first. Line series have no
    # meaning in a 100 % chart, so they fall back to columns.
    return replace(
        state, grouping="stacked", percent=True, lines=(), secondary=(), candlestick=False
    )


def _pie_variant(state: ChartState, key: str, value: str) -> ChartState:
    """A pie chart as doughnut, gauge or concentric rings; switched off it is a plain pie."""
    enabled = {"true": True, "false": False}.get(value)
    if enabled is None:
        raise ValueError(f"{key} must be true or false, not {value!r}")
    if state.kind != "pie":
        raise ValueError(f"a {state.kind} chart has no {key} option")
    flags = {name: enabled and name == key for name in ("doughnut", "gauge", "concentric")}
    return replace(state, **flags)  # type: ignore[arg-type]


def _explode(state: ChartState, index_text: str, on_text: str) -> ChartState:
    """Break the segments of one series out of their pies, or put them back."""
    if not can_break_out(state):
        raise ValueError("this chart has no segments to break out")
    index, on = _series_switch(state, index_text, on_text)
    exploded = [i for i in state.exploded if i != index]
    if on:
        exploded.append(index)
    return replace(state, exploded=tuple(sorted(exploded)))


def _series_switch(state: ChartState, index_text: str, on_text: str) -> tuple[int, bool]:
    """The series index and the on/off value of a switch for one series."""
    on = {"true": True, "false": False}.get(on_text)
    if on is None:
        raise ValueError(f"on must be true or false, not {on_text!r}")
    try:
        index = int(index_text)
    except ValueError:
        raise ValueError(f"series index must be a number, not {index_text!r}") from None
    if not 0 <= index < len(state.values) - 1:
        raise ValueError(f"no series with index {index}")
    return index, on


def _pareto(state: ChartState, value: str) -> ChartState:
    enabled = {"true": True, "false": False}.get(value)
    if enabled is None:
        raise ValueError(f"pareto must be true or false, not {value!r}")
    if state.kind not in ("column", "bar"):
        raise ValueError(f"a {state.kind} chart has no Pareto option")
    if enabled:
        return replace(
            state,
            pareto=True,
            grouping="clustered",
            percent=False,
            range=False,
            errors=False,
            lines=(),
            secondary=(),
            candlestick=False,
        )
    return replace(state, pareto=False)


def _flag(state: ChartState, key: str, value: str) -> ChartState:
    """Switch a boolean variant on or off (``range=true``); invalid combinations raise."""
    enabled = {"true": True, "false": False}.get(value)
    if enabled is None:
        raise ValueError(f"{key} must be true or false, not {value!r}")
    allowed = {
        "range": ("column", "bar"),
        "errors": ("column", "bar", "line"),
        "horizontal": ("waterfall", "dumbbell"),
        "stacked": ("waterfall",),
        "interpolate": ("line",),
    }
    if state.kind not in allowed[key]:
        raise ValueError(f"a {state.kind} chart has no {key} option")
    after = replace(state, **{key: enabled})  # type: ignore[arg-type]
    if key in ("errors", "interpolate"):
        return after  # they add or bridge points but never move the labels
    return _variant(state, after)


def _working(state: ChartState, value: str) -> ChartState:
    """Switch a Gantt chart between all days and Monday to Friday, keeping its holidays."""
    if state.kind != "gantt":
        raise ValueError(f"a {state.kind} chart has no working-days option")
    if value == "all":
        days = (0, 1, 2, 3, 4, 5, 6)
    elif value == "weekdays":
        days = (0, 1, 2, 3, 4)
    else:
        raise ValueError(f"working must be all or weekdays, not {value!r}")
    return replace(state, calendar=replace(state.calendar, working_days=days))


def _sort(state: ChartState, value: str) -> ChartState:
    if not _sortable(state):
        raise ValueError(f"a {state.kind} chart cannot be sorted")
    if value not in ("none", "descending", "ascending"):
        raise ValueError(f"sort must be none, descending or ascending, not {value!r}")
    if state.kind == "gantt" and value == "descending":
        raise ValueError("a Gantt chart sorts by ascending start date only")
    sort: SortOrder = (
        "descending" if value == "descending" else ("ascending" if value == "ascending" else "none")
    )
    return replace(state, sort=sort)


def _other_threshold(state: ChartState, value: str) -> ChartState:
    """Combine the series below a share of their column into an *Other* series (M34).

    ``value`` is the threshold in percent; 0 turns the combining off. The moved labels stay:
    their keys name data sheet indices, which the combining never changes.
    """
    if state.kind != "mekko":
        raise ValueError(f"a {state.kind} chart cannot combine small segments")
    return replace(state, other_threshold=parse_threshold(value))


def _line(state: ChartState, key: str, index_text: str, on_text: str) -> ChartState:
    """Draw one series as a line (``line``) or move it to the secondary axis (``secondary``)."""
    if state.kind != "column":
        raise ValueError(f"a {state.kind} chart cannot draw series as lines")
    if state.percent:
        raise ValueError("a 100 % chart cannot draw series as lines")
    index, on = _series_switch(state, index_text, on_text)
    lines = set(state.lines)
    secondary = set(state.secondary)
    if key == "line":
        if on:
            lines.add(index)
        else:  # a series that stops being a line leaves the secondary axis too
            lines.discard(index)
            secondary.discard(index)
    elif on:  # the secondary axis always carries a line
        lines.add(index)
        secondary.add(index)
    else:
        secondary.discard(index)
    return replace(state, lines=tuple(sorted(lines)), secondary=tuple(sorted(secondary)))


def _color(state: ChartState, index_text: str, palette_text: str) -> ChartState:
    """Give one series another palette entry, or its default colour (``palette=default``)."""
    try:
        index = int(index_text)
    except ValueError:
        raise ValueError(f"series index must be a number, not {index_text!r}") from None
    if not 0 <= index < len(state.values) - 1:
        raise ValueError(f"no series with index {index}")
    if palette_text == "default":
        palette: int | None = None
    else:
        try:
            palette = int(palette_text)
        except ValueError:
            raise ValueError(
                f"palette must be a number or 'default', not {palette_text!r}"
            ) from None
        if palette < 0:
            raise ValueError("palette entries must not be negative")
    colors = list(state.colors)
    colors.extend([None] * (index + 1 - len(colors)))
    colors[index] = palette
    return replace(state, colors=tuple(colors))
