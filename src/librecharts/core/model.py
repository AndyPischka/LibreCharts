"""Chart state: the persisted, UNO-free description of one chart."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from datetime import date
from typing import Literal, get_args

SCHEMA_VERSION = 30
MAX_REGIONS = 100  # of one scatter chart

ChartKind = Literal[
    "column",
    "bar",
    "waterfall",
    "mekko",
    "line",
    "area",
    "pie",
    "scatter",
    "butterfly",
    "gantt",
    "dumbbell",
    "bullet",
    "funnel",
    "boxplot",
    "table",
    "matrix",
    "sankey",
]
Grouping = Literal["stacked", "clustered"]
SortOrder = Literal["none", "descending", "ascending"]
AnnotationKind = Literal[
    "difference", "cagr", "axis_break", "value_line", "category_gap", "group_bracket"
]
ArrowStyle = Literal["bracket", "level"]
LabelMode = Literal["percent", "absolute"]
SeriesNames = Literal["none", "labels", "legend"]
LegendPosition = Literal[
    "top",
    "right",
    "bottom",
    "left",
    "inside_top_left",  # in a corner of the plot, over it
    "inside_top_right",
    "inside_bottom_left",
    "inside_bottom_right",
]
LegendAlign = Literal["start", "center", "end"]  # left/top, middle, right/bottom
LegendSymbol = Literal["square", "circle", "line"]
AxisScale = Literal["linear", "log"]
Magnitude = Literal[0, 3, 6, 9]
Separator = Literal[".", ","]
LabelRole = Literal["value", "total"]
ValueLineMode = Literal["average", "median"]

AXIS_ANNOTATIONS = frozenset({"axis_break", "value_line"})


@dataclass(frozen=True, slots=True)
class Format:
    """How a chart shows values, axes and series names (ADR 0014).

    ``decimals`` is ``None`` for the automatic rule ("integers plain, at most two decimals").
    ``magnitude`` divides every value by a power of ten before formatting (3: thousands, 6:
    millions, 9: billions); ``unit`` is appended after it. ``separator`` and ``language`` are
    stored per chart, so a German deck keeps its decimal comma and German magnitude suffixes on an
    English machine. Format is the unit "copy chart format" copies between charts.
    """

    axis: bool = False
    gridlines: bool = False  # only drawn together with ``axis``
    series_names: SeriesNames = "none"
    decimals: int | None = None
    magnitude: Magnitude = 0
    unit: str = ""
    separator: Separator = "."
    language: str = "en"
    markers: bool = True  # point markers on line series
    patterns: bool = False  # hatch fills and dashed lines beside the colours (M20, ADR 0030)
    font_size: float | None = None  # per-chart override of the scheme font size (M22)
    legend: LegendPosition = "top"  # where the legend of ``series_names == "legend"`` sits
    axis_min: float | None = None  # manual primary value-axis bounds (M23)
    axis_max: float | None = None
    axis_step: float | None = None
    axis_scale: AxisScale = "linear"
    axis_title: str = ""
    category_axis_title: str = ""
    flow_values: bool = True  # the value of each flow on its ribbon (Sankey)
    legend_align: LegendAlign = "start"  # of a legend beside the plot (ADR 0053)
    legend_symbol: LegendSymbol = "square"
    legend_reverse: bool = False
    legend_frame: bool = False
    legend_title: str = ""
    secondary_min: float | None = None  # manual bounds of the secondary value axis
    secondary_max: float | None = None
    secondary_step: float | None = None
    secondary_title: str = ""
    # With its own number format the secondary axis and its series ignore ``decimals``,
    # ``magnitude`` and ``unit`` above and use the three below.
    secondary_own_format: bool = False
    secondary_decimals: int | None = None
    secondary_magnitude: Magnitude = 0
    secondary_unit: str = ""

    def on_secondary_axis(self) -> Format:
        """The number format of the secondary axis and of the values of its series."""
        if not self.secondary_own_format:
            return self
        return replace(
            self,
            decimals=self.secondary_decimals,
            magnitude=self.secondary_magnitude,
            unit=self.secondary_unit,
        )

    def __post_init__(self) -> None:
        if self.series_names not in get_args(SeriesNames):
            raise ValueError(f"unknown series name mode: {self.series_names!r}")
        if self.legend not in get_args(LegendPosition):
            raise ValueError(f"unknown legend position: {self.legend!r}")
        if self.legend_align not in get_args(LegendAlign):
            raise ValueError(f"unknown legend alignment: {self.legend_align!r}")
        if self.legend_symbol not in get_args(LegendSymbol):
            raise ValueError(f"unknown legend symbol: {self.legend_symbol!r}")
        for name in ("legend_reverse", "legend_frame"):
            if not isinstance(getattr(self, name), bool):
                raise ValueError(f"{name} must be true or false")
        if len(self.legend_title) > 80:
            raise ValueError("legend_title must be at most 80 characters")
        if self.font_size is not None and (
            not math.isfinite(self.font_size) or not 4.0 <= self.font_size <= 72.0
        ):
            raise ValueError("the font size must be None or between 4 and 72 points")
        if not isinstance(self.markers, bool):  # pyright: ignore
            raise ValueError("markers must be true or false")
        if not isinstance(self.flow_values, bool):  # pyright: ignore
            raise ValueError("flow_values must be true or false")
        if not isinstance(self.patterns, bool):  # pyright: ignore
            raise ValueError("patterns must be true or false")
        if not isinstance(self.axis, bool):  # pyright: ignore
            raise ValueError("axis must be true or false")
        if not isinstance(self.gridlines, bool):  # pyright: ignore
            raise ValueError("gridlines must be true or false")
        if self.decimals is not None and not 0 <= self.decimals <= 4:
            raise ValueError("decimals must be None or between 0 and 4")
        if self.magnitude not in (0, 3, 6, 9):
            raise ValueError("magnitude must be 0, 3, 6 or 9")
        if len(self.unit) > 10:
            raise ValueError("the unit must be at most 10 characters")
        if self.separator not in (".", ","):
            raise ValueError(f"unknown decimal separator: {self.separator!r}")
        if len(self.language) != 2 or not self.language.isalpha():
            raise ValueError(f"language must be a two-letter code, not {self.language!r}")
        if self.axis_scale not in get_args(AxisScale):
            raise ValueError(f"unknown axis scale: {self.axis_scale!r}")
        for name in ("axis_min", "axis_max", "axis_step"):
            value = getattr(self, name)
            if value is not None and not math.isfinite(value):
                raise ValueError(f"{name} must be None or a finite number")
        if self.axis_step is not None and self.axis_step <= 0:
            raise ValueError("the axis step must be positive")
        if (
            self.axis_min is not None
            and self.axis_max is not None
            and self.axis_min >= self.axis_max
        ):
            raise ValueError("the axis minimum must be below its maximum")
        if self.axis_scale == "log" and self.axis_min is not None and self.axis_min <= 0:
            raise ValueError("a logarithmic axis needs a positive minimum")
        for name in ("axis_title", "category_axis_title", "secondary_title"):
            if len(getattr(self, name)) > 80:
                raise ValueError(f"{name} must be at most 80 characters")
        self._check_secondary()

    def _check_secondary(self) -> None:
        for name in ("secondary_min", "secondary_max", "secondary_step"):
            value = getattr(self, name)
            if value is not None and not math.isfinite(value):
                raise ValueError(f"{name} must be None or a finite number")
        if self.secondary_step is not None and self.secondary_step <= 0:
            raise ValueError("the secondary axis step must be positive")
        if (
            self.secondary_min is not None
            and self.secondary_max is not None
            and self.secondary_min >= self.secondary_max
        ):
            raise ValueError("the secondary axis minimum must be below its maximum")
        if not isinstance(self.secondary_own_format, bool):  # pyright: ignore
            raise ValueError("secondary_own_format must be true or false")
        if self.secondary_decimals is not None and not 0 <= self.secondary_decimals <= 4:
            raise ValueError("secondary_decimals must be None or between 0 and 4")
        if self.secondary_magnitude not in (0, 3, 6, 9):
            raise ValueError("secondary_magnitude must be 0, 3, 6 or 9")
        if len(self.secondary_unit) > 10:
            raise ValueError("the secondary unit must be at most 10 characters")


@dataclass(frozen=True, slots=True)
class Calendar:
    """The working days of a Gantt chart (M17).

    ``working_days`` are weekday numbers, Monday = 0. ``holidays`` are single days off. The default
    (every day working, no holidays) keeps the time scale linear, as before M17. Any other calendar
    hides its non-working days: they take no width on the time scale.
    """

    working_days: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 6)
    holidays: tuple[date, ...] = ()

    def __post_init__(self) -> None:
        if not self.working_days:
            raise ValueError("a calendar needs at least one working day")
        if len(set(self.working_days)) != len(self.working_days):
            raise ValueError("working days must be unique")
        if any(day < 0 or day > 6 for day in self.working_days):
            raise ValueError("working days are weekday numbers from 0 (Monday) to 6 (Sunday)")
        if len(set(self.holidays)) != len(self.holidays):
            raise ValueError("a holiday can only be listed once")
        object.__setattr__(self, "working_days", tuple(sorted(self.working_days)))
        object.__setattr__(self, "holidays", tuple(sorted(self.holidays)))


@dataclass(frozen=True, slots=True)
class Annotation:
    """An arrow, axis break, value line, category gap or group bracket on a chart.

    ``start`` and ``end`` are category indices. ``series`` is ``None`` for a column total and a
    series index for one bar of a clustered chart; ``series_end`` is the series the *end* value
    comes from: ``None`` means the same series as ``series`` (M14: a between-series arrow has a
    different ``series_end``). ``style`` and ``label`` only matter for difference arrows.
    Indices are not checked against the data: after a data sheet edit an annotation may point
    past the last category, it is then not drawn.

    An axis break and a value line belong to the whole axis, not to a category (``start == end ==
    0`` by convention). ``lower`` and ``upper`` are the values an axis break removes from the
    scale; both ``None`` means automatic (see ``core/axis_break.py``). A value line's ``value`` is
    the horizontal/vertical level it marks; ``None`` means a statistic of the measured data: the
    average by default, the median with ``value_line_mode="median"`` (M32, see
    ``core/value_line.py``).

    A ``category_gap`` opens between the adjacent categories ``start`` and ``end``
    (``end == start + 1``); it is drawn only while they stay adjacent in display order. A
    ``group_bracket`` spans the categories ``start..end`` and carries its label in ``text``
    (empty: no label). Both belong to whole categories, not to one series.
    """

    kind: AnnotationKind
    start: int
    end: int
    series: int | None = None
    style: ArrowStyle = "bracket"
    label: LabelMode = "percent"
    lower: float | None = None
    upper: float | None = None
    value: float | None = None
    series_end: int | None = None
    text: str = ""
    value_line_mode: ValueLineMode | None = None  # only a value line; None means the average

    def __post_init__(self) -> None:
        if self.kind not in get_args(AnnotationKind):
            raise ValueError(f"unknown annotation kind: {self.kind!r}")
        if self.style not in get_args(ArrowStyle):
            raise ValueError(f"unknown arrow style: {self.style!r}")
        if self.label not in get_args(LabelMode):
            raise ValueError(f"unknown label mode: {self.label!r}")
        if (
            min(
                self.start,
                self.end,
                0 if self.series is None else self.series,
                0 if self.series_end is None else self.series_end,
            )
            < 0
        ):
            raise ValueError("annotation indices must not be negative")
        if self.series is None and self.series_end is not None:
            raise ValueError("only an arrow with a start series can have an end series")
        if self.kind in AXIS_ANNOTATIONS:
            if self.start != 0 or self.end != 0:
                raise ValueError("this annotation belongs to the axis, not to categories")
            if self.series is not None:
                raise ValueError("this annotation belongs to the whole axis, not to one series")
        elif self.kind == "category_gap":
            if self.series is not None:
                raise ValueError("a category gap belongs to the whole category, not to one series")
            if self.end != self.start + 1:
                raise ValueError("a category gap opens between two adjacent categories")
        elif self.kind == "group_bracket":
            if self.series is not None:
                raise ValueError("a group bracket spans whole categories, not one series")
            if self.end <= self.start:
                raise ValueError("a group bracket spans at least two categories")
        elif self.end == self.start and (
            self.series is None or self.series_end in (None, self.series)
        ):
            raise ValueError("an arrow needs two different categories or two different series")
        if (self.lower is None) != (self.upper is None):
            raise ValueError("an axis break needs both values or neither")
        if self.lower is not None and self.upper is not None:
            if self.kind != "axis_break":
                raise ValueError("only an axis break has a value range")
            if not (math.isfinite(self.lower) and math.isfinite(self.upper)):
                raise ValueError("the range of an axis break must be finite")
            if not 0 <= self.lower < self.upper:
                raise ValueError("an axis break needs 0 <= lower < upper")
        if self.value is not None:
            if self.kind != "value_line":
                raise ValueError("only a value line has a value")
            if not math.isfinite(self.value):
                raise ValueError("the value of a value line must be finite")
        if self.value_line_mode is not None:
            if self.value_line_mode not in get_args(ValueLineMode):
                raise ValueError(f"unknown value line mode: {self.value_line_mode!r}")
            if self.kind != "value_line":
                raise ValueError("only a value line has a mode")
            if self.value_line_mode == "average":
                object.__setattr__(self, "value_line_mode", None)  # the default, not stored
        if self.text and self.kind != "group_bracket":
            raise ValueError("only a group bracket has a text")
        if len(self.text) > 80:
            raise ValueError("the bracket label must be at most 80 characters")


@dataclass(frozen=True, slots=True)
class LabelKey:
    """Names a movable label by its role and data sheet indices, independently of size and order.

    ``category`` and ``series`` are indices into ``ChartData`` (``series`` is ``None`` where a
    label belongs to a category or row alone: a total, a waterfall step, a scatter point). The role
    keeps a total apart from a value label that has the same indices.
    """

    role: LabelRole
    category: int
    series: int | None = None

    def __post_init__(self) -> None:
        if self.role not in get_args(LabelRole):
            raise ValueError(f"unknown label role: {self.role!r}")
        if min(self.category, 0 if self.series is None else self.series) < 0:
            raise ValueError("label indices must not be negative")


@dataclass(frozen=True, slots=True)
class LabelOffset:
    """How the user changed one label: its offset, visibility and custom text (ADR 0023, M22).

    ``dx`` and ``dy`` move the label's centre from where the layout puts it, in 1/100 mm.
    Absolute: not scaled when the chart is resized, like font sizes. ``hidden`` hides the label,
    ``text`` replaces its text (empty: keep the layout's text). At most one record per label.
    """

    key: LabelKey
    dx: float = 0.0
    dy: float = 0.0
    hidden: bool = False
    text: str = ""

    def __post_init__(self) -> None:
        if not (math.isfinite(self.dx) and math.isfinite(self.dy)):
            raise ValueError("a label offset must be finite")
        if not isinstance(self.hidden, bool):  # pyright: ignore
            raise ValueError("a hidden label flag must be true or false")
        if len(self.text) > 80:
            raise ValueError("a label text must be at most 80 characters")


@dataclass(frozen=True, slots=True)
class Focus:
    """The series and categories a chart emphasises (M22).

    A data point stays at full colour when its series is in ``series`` **or** its category is in
    ``categories``; everything else is muted. Either set may be empty, but not both. Indices refer
    to the data sheet, like annotations and label keys, so a dangling index is ignored.
    """

    series: tuple[int, ...] = ()
    categories: tuple[int, ...] = ()

    def __post_init__(self) -> None:
        if not self.series and not self.categories:
            raise ValueError("a focus needs at least one series or category")
        if len(set(self.series)) != len(self.series) or len(set(self.categories)) != len(
            self.categories
        ):
            raise ValueError("focus indices must be unique")
        if any(index < 0 for index in (*self.series, *self.categories)):
            raise ValueError("focus indices must not be negative")

    def shown(self, series: int | None, category: int | None) -> bool:
        """Whether a point of ``series`` and ``category`` stays at full colour."""
        if series is not None and series in self.series:
            return True
        return category is not None and category in self.categories


@dataclass(frozen=True, slots=True)
class Note:
    """A free callout text anchored at fractions of the chart's layout box (M22).

    ``x`` and ``y`` are in 0..1 from the top-left. The text is drawn left-aligned from that point.
    """

    text: str
    x: float
    y: float

    def __post_init__(self) -> None:
        if not self.text.strip():
            raise ValueError("a note needs a text")
        if len(self.text) > 200:
            raise ValueError("a note must be at most 200 characters")
        if not (math.isfinite(self.x) and math.isfinite(self.y)):
            raise ValueError("a note position must be finite")
        if not 0.0 <= self.x <= 1.0 or not 0.0 <= self.y <= 1.0:
            raise ValueError("a note position must be between 0 and 1")


@dataclass(frozen=True, slots=True)
class TableSpec:
    """How a table chart draws its cell grid (M25)."""

    header: bool = True
    first_column: bool = True
    zebra: bool = False
    borders: bool = True
    heatmap: bool = False
    widths: tuple[float, ...] = ()
    row_height: float | None = None

    def __post_init__(self) -> None:
        if any(width <= 0 or not math.isfinite(width) for width in self.widths):
            raise ValueError("column widths must be positive")
        if self.row_height is not None and (
            self.row_height <= 0 or not math.isfinite(self.row_height)
        ):
            raise ValueError("the row height must be positive")


@dataclass(frozen=True, slots=True)
class MatrixSpec:
    """The labels, titles and split lines of a 2x2 matrix (M25)."""

    x_title: str = ""
    y_title: str = ""
    x_low: str = ""
    x_high: str = ""
    y_low: str = ""
    y_high: str = ""
    quadrants: tuple[str, str, str, str] = ("", "", "", "")
    x_split: float | None = None
    y_split: float | None = None
    bubbles: bool = False
    labels: bool = True

    def __post_init__(self) -> None:
        if len(self.quadrants) != 4:
            raise ValueError("a matrix has four quadrant labels")
        for value in (
            self.x_title,
            self.y_title,
            self.x_low,
            self.x_high,
            self.y_low,
            self.y_high,
            *self.quadrants,
        ):
            if len(value) > 40:
                raise ValueError("matrix labels must be at most 40 characters")
        for value in (self.x_split, self.y_split):
            if value is not None and not math.isfinite(value):
                raise ValueError("matrix splits must be finite")


TrendKind = Literal["linear", "exponential"]


@dataclass(frozen=True, slots=True)
class Trend:
    """A trendline of one series (M23).

    ``kind`` is a straight line or a straight line in log-y space. ``forecast`` extends the line
    that many categories (or x units on a scatter chart) beyond the last actual point. ``show_r2``
    puts the coefficient of determination next to the line, ``show_equation`` the fitted equation.
    """

    series: int
    kind: TrendKind = "linear"
    forecast: int = 0
    show_r2: bool = True
    show_equation: bool = False

    def __post_init__(self) -> None:
        if self.kind not in get_args(TrendKind):
            raise ValueError(f"unknown trend kind: {self.kind!r}")
        if self.series < 0:
            raise ValueError("a trend series index must not be negative")
        if self.forecast < 0:
            raise ValueError("a forecast must not be negative")
        if not isinstance(self.show_r2, bool):  # pyright: ignore
            raise ValueError("show_r2 must be true or false")
        if not isinstance(self.show_equation, bool):  # pyright: ignore
            raise ValueError("show_equation must be true or false")


@dataclass(frozen=True, slots=True)
class Region:
    """A coloured area behind the points of a scatter chart, in data coordinates (M35).

    An edge of ``None`` reaches to the edge of the plot. ``color`` is a palette entry, drawn as a
    light tint; ``text`` is shown in the top left corner.
    """

    x1: float | None = None
    x2: float | None = None
    y1: float | None = None
    y2: float | None = None
    color: int = 0
    text: str = ""

    def __post_init__(self) -> None:
        for value in (self.x1, self.x2, self.y1, self.y2):
            if value is not None and not math.isfinite(value):
                raise ValueError("the edges of a region must be finite")
        for low, high in ((self.x1, self.x2), (self.y1, self.y2)):
            if low is not None and high is not None and low >= high:
                raise ValueError("a region must end after it starts")
        if isinstance(self.color, bool) or self.color < 0:
            raise ValueError("the colour of a region must be a palette entry")
        if len(self.text) > 80:
            raise ValueError("the text of a region must be at most 80 characters")


@dataclass(frozen=True, slots=True)
class Link:
    """Where a linked chart takes its data from: a range of an external spreadsheet (ADR 0020).

    ``url`` is the source's absolute URL; ``relative`` the same file relative to the presentation
    (empty if the two have no common root or the presentation was never saved), so a folder with
    deck and workbook can be moved. ``sheet`` and ``range`` name an address such as ``B2:F6``;
    an empty ``sheet`` makes ``range`` the name of a named range. ``updated`` is the local time of
    the last update (display only) and ``modified`` the source's modification time read then,
    which tells whether the source changed since. Neither is ever used by the layout.
    """

    url: str
    sheet: str
    range: str
    relative: str = ""
    updated: str = ""
    modified: str = ""
    auto: bool = False  # update from the source when the presentation opens (M28)

    def __post_init__(self) -> None:
        if not self.url.strip():
            raise ValueError("a data link needs the URL of its source")
        if not self.range.strip():
            raise ValueError("a data link needs a range or a name")
        if not isinstance(self.auto, bool):  # pyright: ignore
            raise ValueError("a data link's auto flag must be true or false")


@dataclass(frozen=True, slots=True)
class ChartState:
    """Everything needed to redraw and re-edit a chart.

    ``cells`` holds the raw data sheet contents as Calc returns them (numbers, text and formulas
    such as ``=B2*2``). ``values`` holds the evaluated numbers the chart is drawn from, ``None``
    where a cell is empty or not numeric. Both grids are rectangular and have the same shape.

    ``percent`` draws a 100 % chart: a Mekko with every column 100 % high, or a stacked column,
    bar or area chart whose segments show shares of their column. ``sort`` reorders the categories
    of a column or bar chart for display only, without touching the data sheet. Neither has a
    meaning for the other chart kinds, where they keep their defaults. ``format`` holds axis,
    number and series-name options.

    ``lines`` holds the series of a column chart that are drawn as lines instead of columns;
    ``secondary`` is the subset of them on the right-hand axis. Series indices are data sheet rows,
    like annotation indices: after a data edit a dangling index is ignored.

    ``colors`` overrides the palette entry of single series (``None``: the default entry of that
    series), indexed like annotation series indices: after a data edit a dangling index is ignored.
    ``scale_group`` ties charts together so that they draw the same value with the same length
    (ADR 0017); ``None`` is the chart's own scale.

    ``doughnut`` turns a pie chart into a doughnut chart (ADR 0018), ``gauge`` into half doughnuts
    and ``concentric`` into one doughnut with a ring per category (M35, ADR 0049); at most one of
    them is set. ``exploded`` holds the series whose segments are broken out of their pie; rings
    ignore it. ``regions`` are the coloured areas behind the points of a scatter chart, the later
    ones on top (M35). A pie chart draws one pie per
    category; a scatter chart reads its data sheet by column position (``core/scatter.py``) and a
    butterfly chart draws the first two series as mirrored bars. A Gantt chart reads its data sheet
    by column position too (``core/gantt.py``); its only sort order besides ``"none"`` is
    ``"ascending"``, by start date. ``grouping`` has no meaning for these four and stays
    ``"stacked"``. ``calendar`` hides the non-working days of a Gantt chart (M17); the default keeps
    every day, so existing charts draw as before.

    ``link`` takes the data from an external spreadsheet instead of the data sheet (ADR 0020). The
    fetched values are stored in ``cells`` and ``values`` like data sheet values, so the chart draws
    without its source.

    ``labels`` holds the offsets of value labels and totals the user moved by hand, at most one per
    label, together with labels hidden or given a custom text (M22). Like annotation indices they
    refer to data sheet indices: sorting never touches them, and an offset whose label is gone stays
    stored and unused.

    ``focus`` mutes everything that is not part of the message, ``source`` is a chart-level source
    line and ``notes`` are free callouts (M22).

    ``range`` draws floating (from/to) bars on a column or bar chart: the series rows come in pairs,
    an even row is the from level and the odd row below it the to level of one bar. ``errors`` draws
    error bars on a column, bar or line chart: the row below each series row holds its error
    magnitude. Neither combines with a 100 % chart or with the other. ``horizontal`` turns a
    waterfall chart on its side and ``stacked`` stacks the step rows of several series in one column
    per category; both are waterfall only.

    ``candlestick`` draws the first four data rows of a column chart as open, high, low and close
    values (M35, ``core/candlestick.py``); it combines with no other variant.

    ``interpolate`` bridges empty values of a line chart with a straight line instead of splitting
    the series into several lines (M32); it has no meaning for the other chart kinds.

    ``other_threshold`` combines the series of a Mekko chart whose share of their column is below
    this percentage in every column into one *Other* series, drawn in the scheme's neutral colour
    (M34, ``core/other.py``). It is a display option like ``sort``: the data sheet keeps every
    series. ``None`` (the default) draws every series, so existing charts are unchanged.
    """

    kind: ChartKind
    grouping: Grouping
    cells: tuple[tuple[str, ...], ...]
    values: tuple[tuple[float | None, ...], ...]
    annotations: tuple[Annotation, ...] = ()
    percent: bool = False
    sort: SortOrder = "none"
    format: Format = Format()
    calendar: Calendar = Calendar()
    lines: tuple[int, ...] = ()
    secondary: tuple[int, ...] = ()
    colors: tuple[int | None, ...] = ()
    scale_group: str | None = None
    doughnut: bool = False
    link: Link | None = None
    labels: tuple[LabelOffset, ...] = ()
    range: bool = False
    errors: bool = False
    horizontal: bool = False
    stacked: bool = False
    focus: Focus | None = None
    notes: tuple[Note, ...] = ()
    source: str = ""
    trends: tuple[Trend, ...] = ()
    pareto: bool = False
    table: TableSpec | None = None
    matrix: MatrixSpec | None = None
    interpolate: bool = False
    other_threshold: float | None = None
    gauge: bool = False
    concentric: bool = False
    exploded: tuple[int, ...] = ()
    regions: tuple[Region, ...] = ()
    candlestick: bool = False
    version: int = SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.kind not in get_args(ChartKind):
            raise ValueError(f"unknown chart kind: {self.kind!r}")
        if self.grouping not in get_args(Grouping):
            raise ValueError(f"unknown grouping: {self.grouping!r}")
        if self.sort not in get_args(SortOrder):
            raise ValueError(f"unknown sort order: {self.sort!r}")
        if self.percent and not (
            self.kind == "mekko"
            or (self.kind in ("column", "bar", "area") and self.grouping == "stacked")
        ):
            raise ValueError(
                "only a Marimekko chart or a stacked column, bar or area chart can be a "
                "percent chart"
            )
        if self.kind in ("line", "area") and self.grouping != "stacked":
            raise ValueError(f"a {self.kind} chart is always stacked")
        if self.sort != "none" and self.kind not in (
            "column",
            "bar",
            "butterfly",
            "gantt",
            "pie",
            "dumbbell",
        ):
            raise ValueError(f"a {self.kind} chart cannot be sorted")
        if self.kind == "gantt" and self.sort == "descending":
            raise ValueError("a Gantt chart sorts by ascending start date only")
        if self.doughnut and self.kind != "pie":
            raise ValueError("only a pie chart can be a doughnut chart")
        if (self.gauge or self.concentric or self.exploded) and self.kind != "pie":
            raise ValueError("only a pie chart can be a gauge, have rings or break out segments")
        if self.regions and self.kind != "scatter":
            raise ValueError("only a scatter chart has regions")
        if len(self.regions) > MAX_REGIONS:
            raise ValueError(f"a chart has at most {MAX_REGIONS} regions")
        if self.doughnut + self.gauge + self.concentric > 1:
            raise ValueError("a pie chart is either a doughnut, a gauge or concentric rings")
        if len(set(self.exploded)) != len(self.exploded) or any(i < 0 for i in self.exploded):
            raise ValueError("the series of broken out segments must be unique and not negative")
        if self.range and self.kind not in ("column", "bar"):
            raise ValueError(f"a {self.kind} chart has no floating bars")
        if self.range and self.percent:
            raise ValueError("a 100 % chart cannot have floating bars")
        if self.range and self.errors:
            raise ValueError("floating bars and error bars cannot be combined")
        if self.range and self.lines:
            raise ValueError("a chart with floating bars cannot draw series as lines")
        if self.errors and self.kind not in ("column", "bar", "line"):
            raise ValueError(f"a {self.kind} chart has no error bars")
        if self.errors and self.percent:
            raise ValueError("a 100 % chart cannot have error bars")
        if self.errors and self.lines:
            raise ValueError("a chart with error bars cannot draw series as lines")
        if self.horizontal and self.kind not in ("waterfall", "dumbbell"):
            raise ValueError("only a waterfall or dumbbell chart can be horizontal")
        if self.stacked and self.kind != "waterfall":
            raise ValueError("only a waterfall chart can be stacked")
        if (self.lines or self.secondary) and self.kind != "column":
            raise ValueError("only a column chart can draw series as lines")
        if self.lines and self.percent:
            raise ValueError("a 100 % chart cannot draw series as lines")
        if len(set(self.lines)) != len(self.lines) or len(set(self.secondary)) != len(
            self.secondary
        ):
            raise ValueError("series indices must be unique")
        if any(index < 0 for index in (*self.lines, *self.secondary)):
            raise ValueError("series indices must not be negative")
        if not set(self.secondary) <= set(self.lines):
            raise ValueError("the series on the secondary axis must be lines")
        if any(colour is not None and colour < 0 for colour in self.colors):
            raise ValueError("palette indices must not be negative")
        if self.scale_group is not None and not self.scale_group.strip():
            raise ValueError("a scale group needs a non-empty id")
        if len(self.cells) != len(self.values):
            raise ValueError("cells and values must have the same number of rows")
        widths = {len(row) for row in (*self.cells, *self.values)}
        if len(widths) > 1:
            raise ValueError("cells and values must be rectangular and of equal width")
        if any(v is not None and not math.isfinite(v) for row in self.values for v in row):
            raise ValueError("values must be finite numbers or None")
        if len({offset.key for offset in self.labels}) != len(self.labels):
            raise ValueError("a label can only have one offset")
        if len(self.notes) > 8:
            raise ValueError("a chart has at most 8 notes")
        if len(self.source) > 200:
            raise ValueError("the source must be at most 200 characters")
        if len({trend.series for trend in self.trends}) != len(self.trends):
            raise ValueError("a series can only have one trendline")
        if self.trends and self.kind not in ("line", "scatter", "column"):
            raise ValueError(f"a {self.kind} chart has no trendlines")
        if self.trends and self.percent:
            raise ValueError("a 100 % chart has no trendlines")
        if self.kind == "gantt" and any(
            a.kind == "value_line" and a.value_line_mode is not None for a in self.annotations
        ):
            # date lines stay manual/average, a median of dates would be meaningless
            raise ValueError("a Gantt date line has no median mode")
        if self.pareto:
            if self.kind not in ("column", "bar"):
                raise ValueError("only a column or bar chart can be a Pareto chart")
            if self.percent or self.range or self.errors or self.lines or self.secondary:
                raise ValueError("a Pareto chart cannot be stacked, floating or combined")
            if self.cells and len(self.cells) > 2:
                raise ValueError("a Pareto chart has exactly one series")
        if self.candlestick:
            if self.kind != "column":
                raise ValueError("only a column chart can be a candlestick chart")
            if (
                self.percent
                or self.range
                or self.errors
                or self.lines
                or self.trends
                or self.pareto
                or self.sort != "none"
            ):
                raise ValueError("a candlestick chart combines with no other variant")
        if not isinstance(self.interpolate, bool):  # pyright: ignore
            raise ValueError("interpolate must be true or false")
        if self.interpolate and self.kind != "line":
            raise ValueError("only a line chart can interpolate missing values")
        if self.other_threshold is not None:
            if isinstance(self.other_threshold, bool) or not math.isfinite(self.other_threshold):
                raise ValueError("other_threshold must be None or a finite number")
            if not 0 < self.other_threshold <= 100:
                raise ValueError("other_threshold must be above 0 and at most 100")
            if self.kind != "mekko":
                raise ValueError(f"a {self.kind} chart cannot combine small segments")
        if self.table is not None and self.kind != "table":
            raise ValueError("only a table chart has table options")
        if self.matrix is not None and self.kind != "matrix":
            raise ValueError("only a matrix chart has matrix options")
        if self.kind == "table" and self.table is None:
            object.__setattr__(self, "table", TableSpec())
        if self.kind == "matrix" and self.matrix is None:
            object.__setattr__(self, "matrix", MatrixSpec())
        if self.kind in ("table", "matrix") and (
            self.annotations
            or self.percent
            or self.sort != "none"
            or self.range
            or self.errors
            or self.lines
            or self.secondary
            or self.trends
        ):
            raise ValueError("a table or matrix has no chart options")
