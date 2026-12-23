# Glossary

Use these terms consistently in code, UI strings and docs.

| Term | Meaning |
|---|---|
| **Chart** | One LibreCharts object on a slide: a group of shapes plus its data. |
| **Part** | An editable element of a chart that primitives are tagged with: axis break, value line, group bracket, trendline, source line, note or region (ADR 0048). |
| **Translation source** | English and German in `core/messages.py`; `locales/en.json` and `de.json` are generated from them for the translation platform. Every other language is a *translation* in `locales/<lang>.json` that falls back to English (ADR 0031). |
| **Corporate design file** | A colour-scheme file (ADR 0016) with optional check rules: further allowed colours and fonts and the slide margins every shape keeps (ADR 0029). |
| **Corporate design check** | Comparing every shape of a presentation, and its colour scheme, with a corporate design file; each mismatch is a *deviation*, and *fixing* corrects all of them in one undo step (ADR 0029). |
| **Alternative text** | The title (chart type) and description (data as sentences) a chart group carries for screen readers and exports; generated from the data on every redraw (ADR 0030). |
| **Pattern** | A hatch over a series fill or a dash pattern on a line series, chosen by series index, so series differ without colour (ADR 0030). |
| **Chart state** | The persisted description of a chart: raw data sheet cells (incl. formulas), their evaluated values, chart kind, grouping and a schema version. Stored as JSON in the document. |
| **Chart id** | Short random id of a chart. The chart's group shape is named `librecharts:<id>` (its *anchor*); the chart state is stored under the same key in the document. |
| **Fork** | Giving a copied chart its own id and its own copy of the state before editing it. |
| **Orphaned chart** | A chart whose group has an anchor but whose state is missing from the document, e.g. after copying it into another presentation. It still looks right but cannot be edited. |
| **Primitive** | A rectangle, line or text box produced by layout; plain geometry in 1/100 mm that the adapter turns into a shape. |
| **Gallery** | The dialog that offers every chart kind and template with a preview and a search (ADR 0047). |
| **Section** | A titled, collapsible group of controls in a sidebar panel (ADR 0046). |
| **Swatch** | One small square of a palette colour that gives a series that colour (ADR 0046). |
| **Data sheet** | The Calc document in which the user edits a chart's values (ADR 0003). |
| **Guide** | What a data sheet says about itself: which row and column are headings, and a hint in an info bar on what the cells mean for this chart (ADR 0045). |
| **Bar chart** | Column chart turned by 90 degrees: categories run top to bottom, values left to right ("Balkendiagramm"). Vertical ones are *column charts* ("Säulendiagramm"). |
| **Category** | One position on the category axis (x-axis of a column chart). |
| **Series** | One set of values across categories; one colour, one legend entry. |
| **Segment** | One rectangle: the value of one series in one category. |
| **Total label** | The label above a stacked column showing the sum of its segments. |
| **Waterfall** | Bridge chart: floating steps show increases and decreases between a start and an end value. Data sheet rows: names, values, "Total" marker (ADR 0008). |
| **Subtotal** | A waterfall column (marked in the "Total" row) that shows the running total instead of a change. |
| **Step** | One change column of a waterfall, floating between the running totals before and after it. |
| **Connector** | The thin line from the end of one waterfall column to the start of the next. |
| **Floating bar (range bar)** | A column or bar drawn between a from and a to level instead of from the baseline; the data sheet holds the two levels in row pairs (ADR 0025). |
| **Error bar** | A whisker with caps at value ± error over a bar or line point; the paired data row holds the absolute error magnitude (ADR 0025). |
| **Stacked waterfall** | A waterfall whose data sheet value rows each add their change to one running total, drawn as stacked floating segments per column (ADR 0025). |
| **Horizontal waterfall** | A waterfall chart turned on its side: steps top to bottom, values left to right (ADR 0025). |
| **Consistent rounding** | Labels rounded with the largest remainder method so that they add up to the rounded total they belong to: the segments of a stacked column or bar, the shares of a 100 % chart, a percent Mekko and a pie (ADR 0026). |
| **Decluttering** | Automatic label placement: labels that overlap move apart — a flat segment's label stacks outside with the column total, line labels of one category spread, pie outside labels spread per side (ADR 0026). |
| **Segment order** | The display order of a pie's segments, sortable by size per pie; display only, labels and arrows keep their data sheet indices (ADR 0025). |
| **Marimekko (Mekko)** | Stacked chart whose column width is also data (e.g. market size); segments show percent shares (ADR 0009). |
| **Percent Mekko / Units Mekko** | The two Mekko variants: every column 100 % high with percent labels, or column heights by their sums with absolute labels (ADR 0012). |
| **Chart option** | A per-chart switch the user can change after inserting, via the context menu or the sidebar (`ChangeChart` command, `core/options.py`). |
| **Stacked / Clustered** | The two ways to place the segments of one category: on top of each other in one column, or side by side as one bar per series. |
| **100 % chart** | A stacked column or bar chart whose columns are all 100 % high; segments show their share, the absolute column sum stays above (right of, for bars) the column. Negative values count as empty (ADR 0013). A percent Mekko is the same idea with variable column widths. |
| **Line chart** | One line per series through the category centres, with a marker and a value label at every point and the series name right of the last point; an empty value splits the line, unless the chart interpolates (ADR 0015, M32). |
| **Interpolation** | Bridging the empty values of a line chart with straight lines between the neighbouring known points (`ChartState.interpolate`, M32); bridged points get no marker and no label, the ends of a series are never extrapolated. |
| **Area chart** | Stacked areas: every series is one filled area between its cumulative edges. The 100 % variant shows shares of the column sums. Negative values count as empty, empty values as zero (ADR 0015). |
| **Pie chart / Doughnut** | One pie per category with one segment per series, clockwise from 12 o'clock; shares are labelled inside wide segments and outside narrow ones. A doughnut has a hole that shows the category sum (ADR 0018). |
| **Gauge** | A pie chart drawn as a half doughnut: the first row is the value, the rest fills the arc. Its middle shows the value (ADR 0049). |
| **Concentric rings** | A pie chart drawn as one doughnut with a ring per category, the first category inside (ADR 0049). |
| **Broken out segment** | A pie segment moved outwards; set per series (ADR 0049). |
| **Candlestick chart** | A column chart whose first four rows are open, high, low and close: a body from open to close and a whisker from low to high (ADR 0049). |
| **Region** | A light rectangle behind the points of a scatter chart, in data coordinates, with a text; an empty edge reaches to the axis (ADR 0049). |
| **Scatter chart / Bubble chart** | Points on two numeric axes read from a data sheet with one row per point (label, x, y, size, group). A point with a size is a bubble whose area is proportional to it (ADR 0018). |
| **Bubble** | The translucent circle of a bubble chart point; its diameter is layout output, unlike the fixed-size marker (ADR 0018). |
| **Butterfly chart** | Two series as bars mirrored around a central band of category names, on one common scale; further series are ignored (ADR 0018). |
| **Slide element** | A Harvey ball or check mark: a group of native shapes whose whole state is its group name (ADR 0021). |
| **Harvey ball** | A circle filled to 0, 25, 50, 75 or 100 %, drawn as an outline plus a sector. |
| **Check mark** | A tick, a cross or an empty circle; tick and cross have fixed colours. |
| **Agenda** | The chapters of a presentation, shown on the *main agenda slide* and on one *divider* per chapter; stored as `librecharts:agenda` (ADR 0022). |
| **Chapter** | One entry of the agenda: a title (one paragraph of the main slide's list), a level and an id; its slides are the ones after its divider. A *subchapter* is a chapter of level 2 under the one above it (ADR 0054). |
| **Main agenda slide** | The slide whose list (`librecharts-agenda`) shows all chapters; chapter titles are edited there or in the *Edit agenda* dialog. |
| **Divider** | The agenda slide before a chapter: the same list with that chapter highlighted (`librecharts-agenda:<chapter id>`); generated, never edited by hand. |
| **Gantt chart** | A project timeline: one row per data sheet row (label, start, end, remark, phase marker by column position), a two-level date scale on top (ADR 0019). |
| **Activity** | A Gantt row with a start and an end date, drawn as a bar from the start of its first to the end of its last day; a row can carry several bars (M17). |
| **Bar pair** | A start/end column pair of a Gantt data sheet: B/C is the first, F/G, H/I, ... give the same row further bars (M17). |
| **Working calendar** | The working days of a Gantt chart (`ChartState.calendar`): the weekdays that take width on the time scale, plus holidays that take none (M17). |
| **Holiday** | A single non-working day of a Gantt chart's working calendar, even when its weekday is a working day. |
| **Import (a Gantt chart)** | Replacing a Gantt chart's data sheet from a CSV file or a ProjectLibre / MS Project XML file; one undo step, annotations and moved labels are dropped (M17). |
| **Milestone** | A Gantt row with a single date (or start equal to end), drawn as a diamond with its date. |
| **Phase** | A Gantt row with text in the phase column: a thin bar with ticks over the rows below it; it gives them its colour. |
| **Heading row** | A Gantt row with a label but no dates: a bold label only. |
| **Time scale** | The two-level date header of a Gantt chart, e.g. weeks under months; chosen from the date range alone (ADR 0019). |
| **Date line** | A value line on a Gantt chart: a dashed vertical line at a date (a Calc serial number); the *today line* is one set to the day it was added. |
| **Linked text** | A text box, title or shape whose whole text is one cell of an external spreadsheet, shown as the source formats it and updated with the data links (ADR 0044). |
| **Data link** | A chart's tie to a range of an external spreadsheet (`ChartState.link`); the chart stores the fetched values and is updated on demand (ADR 0020). |
| **Source** | The spreadsheet file (`.ods`, `.xlsx`, `.xls`, `.csv`) a linked chart takes its data from. |
| **Update (a link)** | Read the linked range of the source again and redraw the chart if its data changed; *Update all links* does it for every linked chart of the presentation in one undo step. |
| **Deck specification** | One JSON file that describes a deck's charts by placeholder: kind, data grid and every chart option ("Deck-Beschreibung", ADR 0028). |
| **Placeholder** | A shape named `librecharts-placeholder:<key>` on a template slide; a build puts the chart of that key at its position and size and removes the placeholder ("Platzhalter", ADR 0028). |
| **Deck build** | Filling a template from a deck specification and saving it as an `.odp` or `.pptx`; one chart per placeholder, no undo actions (ADR 0028). |
| **Automation API** | `librecharts.api` for Python scripts, the `BuildDeck` dispatch command for macros, and the command line `uv run poe deck` (ADR 0028). |
| **Combination chart** | A column chart with single series drawn as lines (`ChartState.lines`), optionally on a secondary axis (`secondary`); line series are left out of stacking, clustering and picking (ADR 0015). |
| **Secondary axis** | The right-hand value axis of a combination chart, scaled to its line series only, unless manual limits say otherwise; it can have a title and a number format of its own. It is always drawn, even when the chart's value axis is off (ADR 0015). |
| **Marker** | The fixed-size dot on a line point; switched on or off per chart in the format (ADR 0015). |
| **Sort order** | Display order of the categories of a column or bar chart by value: data sheet order, descending or ascending. It never changes the data sheet or the stored annotation indices (ADR 0013). |
| **Chart format** | The per-chart look stored in `ChartState.format`: value axis, gridlines, series names, decimals, magnitude, unit, decimal separator and language (ADR 0014). |
| **Colour scheme** | The document-wide look stored as `librecharts:scheme`: series palette, text, line and background colour, font name and size. Built-in Default, Grey and High contrast, or a JSON file (ADR 0016). |
| **Palette** | The list of series colours in a colour scheme; a series index wraps around it. |
| **Series colour** | A per-series palette index in `ChartState.colors` (`None`: the series' own palette entry), set through the context menu (ADR 0016). |
| **Copy chart format** | Take one chart's `Format` and series colours and apply them to other selected charts, without touching their data (ADR 0016). |
| **Same-scale group** | Charts tied together by `ChartState.scale_group` so that one value unit has the same length in all of them, across the document (ADR 0017). |
| **Length per unit** | How many 1/100 mm one value unit gets; a same-scale group uses the smallest natural length of its charts (ADR 0017). |
| **Value axis** | The scale beside (below, for bar charts) the plot with one tick label per tick. Optional; a 100 % chart uses 0..100, a percent Mekko has none (ADR 0014). |
| **Gridlines** | One light line per axis tick across the plot, behind the segments; only drawn together with the value axis. |
| **Series labels** | The series names right of the last column, each level with its segment (think-cell style). |
| **Legend** | The names that explain a chart's colours, each with a symbol: beside the plot or in one of its corners (ADR 0053). |
| **Number format** | Decimals, magnitude and unit suffix applied to every value label; shares use decimals and separator only (ADR 0014). |
| **Magnitude** | The power of ten values are divided by (thousands, millions, billions) with a localized suffix such as "Tsd." or "k" (ADR 0014). |
| **Value line** | A dashed line across the plot at a target value or at a statistic of the column sums — the average by default, the median with `value_line_mode="median"` (M32) — with its label; a chart may have several (ADR 0014). |
| **Width row** | Optional Mekko data sheet row named "Width"/"Breite" right below the category names; sets column widths. |
| **Other segment** | The single segment a Mekko chart draws for all series whose share of their column stays below a threshold in every column (M34, ADR 0043); a display option, the data sheet keeps every series. |
| **Label key** | Names a movable label (a value label or a total) by its role and data sheet indices, independent of size and sort order (ADR 0023). |
| **Label offset** | How far the user moved a label's centre from where the layout puts it, in 1/100 mm; stored in the chart state under its label key and applied after the layout (ADR 0023). |
| **Annotation** | An arrow, axis break, value line, category gap or group bracket the user placed on a chart; stored in the chart state by indices (ADRs 0010, 0024). |
| **Difference arrow** | Annotation that shows the relative ("+25%") or absolute ("+5") difference between two columns, two bars of one series, or two series (a *between-series arrow*). Drawn as a *bracket* (above columns, right of bars) or as a *level difference*. On a waterfall chart it measures the level a column ends at; on a Mekko a segment value (its share on a percent Mekko, so an absolute difference reads as percentage points); on a pie a segment's share; on a scatter chart the point's y value; on a Sankey chart a node's total (ADR 0052). |
| **Between-series arrow** | Difference or CAGR arrow whose two ends measure two different series, usually of one category (ADR 0024). |
| **Level difference** | Difference arrow drawn right of the plot (below it on bar charts): dashed lines at the values of both columns, an arrow between them. |
| **CAGR arrow** | Annotation that shows the compound annual growth rate between two columns, over the years named by the categories (else the number of columns between them); on a scatter chart over the x distance of the two points (ADR 0024). |
| **Category gap** | The wider empty space between two adjacent categories of a column or bar chart; stored like an annotation and hidden while sorting separates its categories (ADR 0024). |
| **Group bracket** | A bracket over a range of categories with a text label, in a lane above the plot (right of the outside labels on a bar chart); its text is asked for after the picks (ADR 0024). |
| **Sidebar deck** | A LibreCharts tab of the Impress sidebar, with one panel each: *LibreCharts* (insert, selected chart, annotations) and *LibreCharts Presentation* (elements, arrange, agenda, document); the buttons mirror the menu commands (ADR 0041). |
| **Axis break** | Removes a value range from the scale of the whole axis (automatic, or a lower and an upper value from a dialog): columns reaching beyond it get a white gap with slanted lines and continue above it; labels keep the real values. |
| **Lane** | The strip one arrow occupies: above the plot for brackets (below it on Sankey charts), right of it for level differences. |
| **Pick mode** | After choosing an annotation command, the user clicks the columns, segments or points it connects; the chart group is entered meanwhile. |
| **Sankey chart** | A flow diagram (ADR 0052): nodes as bars in layers, flows as translucent *ribbons* between them; its data sheet is a square matrix of flows. |
| **Node** | One bar of a Sankey chart, named by a row and a column header of the matrix; its *total* is the larger of its flowing in and out. |
| **Flow** | One cell of a Sankey matrix: the value from its row node (the source) to its column node (the target). |
| **Ribbon** | The translucent band that draws a flow between two nodes, through invisible lane nodes where it skips layers. |
| **Core** | The pure-Python package `librecharts.core`; no UNO. |
| **Adapter** | The package `librecharts.lo`; the only place that talks to LibreOffice. |
