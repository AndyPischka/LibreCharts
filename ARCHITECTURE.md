# Architecture

A map of the code and the rules that keep it testable. Decisions and their reasons live in
[docs/adr/](docs/adr/); terms in [docs/glossary.md](docs/glossary.md).

## Layers

```
LibreOffice Impress
   │  menu / dispatch
   ▼
extension/entry.py          UNO protocol handler. Thin: translate a command into a call to lo/.
   │
   ▼
src/librecharts/lo/         UNO adapter. Builds shapes from core models, talks to Calc, reads
   │                        the document. The only package (besides extension/) allowed to import uno.
   ▼
src/librecharts/core/       Pure Python. Chart models, layout, axis scaling. Input: numbers and
                            sizes. Output: plain geometry (rectangles, lines, text positions).
```

Dependencies point downward only: `core` knows nothing about `lo` or `extension`.

`scripts/build_oxt.py` packs `extension/`, the package with its `core/locales/*.json` and adds the
translated menu titles to `Addons.xcu`; `scripts/locales.py` writes the translation sources;
`scripts/loenv.py` finds LibreOffice and its Python on Windows, Linux and macOS.

`src/librecharts/api.py` is the automation surface (build a deck, update links, insert a chart,
check a corporate design): it
only names the functions and delegates to `lo/`. `cli.py` and `lo/worker.py` are the command line of
[ADR 0028](docs/adr/0028-automation.md); `scripts/deck.py` starts LibreOffice for them.

## Modules in `core/`

| Module | Role |
|---|---|
| `model.py` | `ChartState`: the persisted description of a chart (raw cells, evaluated values, kind, grouping, annotations with their end series and bracket text, Mekko/100 % option `percent`, category `sort`, `format`, Gantt working `calendar`, line series `lines`/`secondary`, series palette overrides `colors`, same-scale group `scale_group`, data `link`, moved-label offsets `labels`, schema version) |
| `format.py` | Chart format options: defaults for a new chart, `ChangeFormat` arguments, which chart kind supports what, number-format parsing and validation, locale rules, `apply` for "copy chart format" (ADR 0014) |
| `style.py` | Colour schemes (palette, text, line, background, the neutral colour of an *Other* segment, font), the built-ins, scheme JSON and the black/white text colour for a fill by WCAG relative luminance; hatch and dash patterns by series index (ADRs 0014, 0016, 0030, 0043) |
| `samescale.py` | Same-scale groups: orientation, joinability, the natural length per value unit of every layout and the smallest common one (ADR 0017) |
| `value_line.py` | Value lines: the average or median of a chart, the level a line marks, validation of the dialog's value or date (Gantt date lines) |
| `annotations.py` | Which annotations a chart kind supports, the values and labels of arrows (between series, in percentage points on share charts), the bracket label check, command arguments (ADRs 0010, 0024) |
| `axis_break.py` | The axis break: automatic or manual value range to remove from the scale, `fold`, validation of the dialog's input |
| `options.py` | Chart options the user can switch after inserting (variants, 100 %, sorting, Mekko percent/units, line series and their axis, floating bars, error bars, line interpolation, waterfall variants, Gantt working days): the switches offered for a chart and the `ChangeChart` command's arguments (ADRs 0012, 0013, 0015, 0025; M17, M32) |
| `percent.py` | Shares and the "negatives count as empty" rule for 100 % charts and the Mekko |
| `rounding.py` | Consistent rounding: segment labels that add up to the rounded total, shares that sum to 100 % (largest remainder, ADR 0026) |
| `sorting.py` | Display permutation of the categories (and of a pie's segments), reordered data and annotation indices (ADRs 0013, 0025) |
| `picking.py` | Pick mode: chart point -> column, bar, line point, Mekko or pie segment or scatter point, `PickSession` collects the picks for one annotation, `placed` fits a between-series arrow to the chart (ADR 0024) |
| `links.py` | Data links: range addresses and names, relative and absolute source URLs, the fetched grid (names as shown, values as numbers), the read-only view, update reports (ADR 0020) |
| `menu.py` | Contents of the chart's context menu as plain data |
| `panel.py` | Contents of the two sidebar panels as plain data: collapsible sections of lists, checkboxes, buttons, swatches and annotation entries (ADR 0046) |
| `gallery.py` | The chart gallery's entries (chart kinds, some variants and templates with hint, keywords, preview) and the search in them (ADR 0047) |
| `shortcuts.py` | The default keyboard shortcuts, for showing them (ADR 0047) |
| `swatch.py` | Colour swatches of the sidebar as PNG bytes |
| `state_io.py` | `ChartState` <-> JSON with schema migrations; malformed input raises `StateError` |
| `deck.py` | Deck specification: one JSON file describing a chart per placeholder (kind, data grid, options, format), placeholder shape names, validation with message keys (ADR 0028) |
| `cli.py` | The command line's arguments (`argparse`, localized): `build`, `update` and `check`, so `--help` needs no LibreOffice (ADRs 0028, 0029) |
| `designcheck.py` | Corporate design check: the check rules of a scheme file (allowed colours and fonts, margins), the deviations of a presentation's shapes and its scheme, their fixes (closest allowed colour, the scheme's font, a box inside the margins) and the report (ADR 0029) |
| `alttext.py` | Alternative text of a chart: its type as the title and its data as sentences, in the chart's language and number format (ADR 0030) |
| `csvexport.py` | A chart's data sheet as CSV: evaluated values, the dialect of the chart's decimal separator, ISO dates for Gantt date columns (ADR 0030) |
| `messages.py` | All user-visible strings in English and German (a test enforces both); further languages from `locales/<lang>.json` with English as fallback; the message of every add-on menu entry (`ADDON_KEYS`) (ADR 0031) |
| `locales/*.json` | Translations, one flat key -> text object per language; `en.json` and `de.json` are generated from `messages.py` as the sources of the translation platform (ADR 0031) |
| `locale_format.py` | Numeric dates per language: `30.06.2026`, `30/06/2026` or ISO (ADR 0031) |
| `datasheet.py` | Data sheet conventions: cell grid -> `ChartData` (categories, series), row-paired grids for floating bars and error bars (`ranged`/`errored`); `SAMPLES`, what a new chart of each kind shows |
| `sheetguide.py` | What a data sheet says about itself: headings, column widths and the hint for the chart's state (ADR 0045) |
| `placement.py` | Where a new chart goes: an empty placeholder, else the middle beside other charts (ADR 0045) |
| `scale.py` | "Nice" value axis ranges |
| `primitives.py` | `Rect`, `Line`, `Polyline`, `Polygon`, `Marker`, `Bubble`, `Text`: layout output in 1/100 mm, styling left to the renderer (`BACKGROUND`, `SHADE` and `NEUTRAL` fills, bold `heading` text) |
| `elements.py` | Harvey ball and check mark names (state in the group name, ending in a letter), the cycle of states and the primitives of each (ADR 0021) |
| `arrange.py` | Geometry of same width / height / size, grid and swap on rectangles |
| `agenda.py` | The agenda: list shape names, chapters and their JSON, titles from the main slide's text, reconciling edits, what *Insert agenda*, *Start chapter here* and *Update agenda* change, the numbered and highlighted list lines (ADR 0022) |
| `agendadraft.py` | What the agenda dialog changes before the presentation does: chapters and dividers added, moved, removed, and the arguments of *Edit agenda* (ADR 0022) |
| `geometry.py` | Circle geometry: `polar` and `sector` (pie and doughnut segments as point lists; shared with the Harvey balls of M12) |
| `gantt.py` | Gantt data sheet rules (one row per activity; label, start, end, remark, phase and further start/end pairs by column position) -> rows with bars and milestones, of type bar, milestone, phase or heading; Calc serial numbers <-> dates; sort by the earliest start (ADR 0019, M17) |
| `ganttdrag.py` | What dragging the marks of a Gantt chart means for its dates: moving and resizing bars, milestones and phases in whole (working) days, and why a drag is refused |
| `gantt_import.py` | Import of Gantt data: CSV by header or position, MSPDI XML and ProjectLibre `.pod`, the base calendar, and the imported table as a data sheet (M17) |
| `timescale.py` | The Gantt date scale: unit pair from the date range, periods, header labels and date texts per language; working days take the width, non-working days none (M17) |
| `calendar.py` | Working-day calendars: working days and holidays, counting working days in a range, parsing the dialog's holidays and the `WorkingDays` query (M17) |
| `scatter.py` | Scatter data sheet rules (one row per point; label, x, y, size, group by column position) -> points and groups (ADR 0018) |
| `regions.py` | The regions of a scatter chart: commands that add, change and remove them, the grid, names and limits (ADR 0049) |
| `candlestick.py` | Open, high, low and close rows -> candles, the close values that annotations measure, the format such a chart is drawn with (ADR 0049) |
| `layout/column.py`, `layout/bar.py` | `ChartData` + size -> primitives for stacked, clustered and 100 % columns / horizontal bars, plus floating (from/to) bars and error-bar whiskers (ADR 0025); labels of segments too small to hold them move out and stack in the total's lane (ADR 0026); columns also draw annotations (arrows with series ends, category gaps, group brackets) and line series on a secondary axis; `column_at`/`bar_at` hit-test, gap-aware |
| `layout/line.py` | Points at the category centres, one `Polyline` per run of values (one run in total when the chart interpolates missing values, M32), markers, a label at every point (the labels of one category move apart when they overlap, ADR 0026) and the series names right of the last point, error-bar whiskers on request (ADR 0025) |
| `layout/area.py` | Stacked and 100 % areas: one `Polygon` per series between its cumulative edges, labels inside, series names right of the last category |
| `layout/pie.py` | Pies, doughnuts, gauges and concentric rings (ADR 0049): one pie per category, one `Polygon` per segment clockwise from 12 o'clock (in the segment sort order, ADR 0025), shares inside or outside by angle (outside labels move apart per side, ADR 0026), the sum in a doughnut's hole; difference and CAGR arrows between segments; `pie_at` |
| `layout/scatter.py` | Scatter and bubble charts: forced axes without zero, `Marker`s or `Bubble`s, group legend, value line, difference and CAGR arrows between points, coloured regions behind them; `scatter_at` |
| `layout/gantt.py` | Label column, two-level date header, a band per row with one or more bars, milestone diamonds and phase brackets, remarks next to the last bar, shading, gridlines and date lines; a working calendar hides non-working days (M17) |
| `layout/butterfly.py` | Two series as bars mirrored around a band of category names, one common scale, optional axis and gridlines |
| `waterfall.py` | Waterfall data sheet rules (value row, "Total" marker row; stacked: more value rows) -> steps with running totals and per-row segments |
| `layout/waterfall.py` | Steps -> floating bars, totals, connectors and signed labels, stacked segments, and the horizontal (bar-oriented) variant |
| `mekko.py` | Mekko data sheet rules (optional "Width" row, negatives ignored) -> segments, column widths and the segment values an annotation measures (ADR 0024); `display` adds the *Other* combining of M34 and remaps the annotations (ADR 0043) |
| `other.py` | Combining small series into one *Other* series for display: the pure `with_other` transformation, the annotation remap and the threshold parsing (M34, ADR 0043) |
| `layout/mekko.py` | Variable-width columns, 100 % high (percent) or scaled by their sums (units); value, total and width labels, series names, difference and CAGR arrows over segment levels; `mekko_at` |
| `layout/common.py` | Number format, value axis and gridlines, series labels, value-line lanes shared by the layouts |
| `layout/legend.py` | The one legend of every chart: its entries per kind, the room it takes from the plot box, its eight positions and its look (ADR 0053) |
| `layout/chart.py` | `layout_chart(state, w, h, length_per_unit=None)`: applies sorting, picks the layout by chart kind, passes the shared scale of a same-scale group (ADR 0017) and applies the label offsets |
| `labels.py` | Label placement: `place` applies offsets, hidden flags and custom text of value labels and totals, `moved` finds them again from the shapes' boxes (ADRs 0023, 0032) |
| `focus.py` | Focus mode: mutes primitives outside the selected series or categories (ADR 0032) |
| `hit.py` | Which primitive is at a chart point, texts before lines before areas; the scale of a view (ADR 0048) |
| `parts.py` | The command a double-click on a primitive runs, from its `Part` tag, label key or role (ADR 0048) |
| `datacell.py` | Which data sheet cell belongs to what was double-clicked, selected when the sheet opens |
| `sheetwindow.py` | How the presentation window and the data sheet's window share the screen |
| `notes.py` | Chart source line and free callouts (ADR 0032) |
| `trend.py` | Least-squares linear and exponential fits, R² and forecast labels (ADR 0033) |
| `table.py`, `matrix.py` | Typed table cells and 2x2 matrix points (ADR 0035) |
| `templates.py` | Chart templates as JSON, stripping the data link and same-scale group (ADR 0037) |
| `bullet.py`, `boxplot.py` | Fixed-column data sheets of the bullet and box plot charts (ADR 0034) |
| `importdata.py` | CSV tables and replacing a chart's data sheet (ADR 0038) |
| `audit.py`, `deck_export.py` | Deck audit findings and exporting a deck specification (ADR 0039) |
| `textlinks.py` | Linked text: the stored link, recognising a placeholder that lost its name in a PPTX, which cells cannot be shown (ADR 0044) |
| `colorblind.py` | Colour-blindness simulation of a scheme (ADR 0040) |
| `graphics.py`, `icons.py` | Process, chevron and pyramid graphics and the built-in icon set (ADR 0036) |

Data flow: Calc cells -> `ChartState` (stored in the document) -> `datasheet.parse` -> `ChartData`
-> `layout_column` -> primitives -> `lo/` draws shapes. Stored state is part of the user's files,
so every released schema version must stay readable (`state_io.py`).

## Invariants

1. **`core/` never imports `uno`.** Enforced by ruff (`TID251`) so that the layout logic is unit-testable
   without LibreOffice.
2. **No runtime dependencies.** Everything ships inside the `.oxt` and runs on LibreOffice's bundled
   Python (ADR 0001).
3. **A chart is a group of native Draw shapes** (ADR 0002); the slide still looks right if the
   extension is not installed.
4. **Layout is a pure function** of chart data, available size and the optional shared scale: same
   input, same geometry. The kinds and order of primitives depend on the data only, never on the
   size (ADR 0007).
5. **The chart state in the document is the truth; the Calc data sheet is a view** (ADRs 0003, 0005).
   State lives in a document property anchored by the group name (ADR 0004, schema in ADR 0006).

## Modules in `lo/`

| Module | Role |
|---|---|
| `store.py` | Chart id anchor (group name `librecharts:<id>`), state in a document custom property, the document-wide scheme and agenda properties, `claim` forks renamed copies; no `uno` import, unit-tested with fakes |
| `render.py` | Primitives -> shapes in a group with a `Look` (scheme, series colours, patterns); `describe` writes the group's alternative text; `layout_box` reads a chart's position and size from its frame; `rerender` updates the shapes in place when the structure is unchanged and replaces them otherwise; `sync_geometry` moves them for a resize or label move (poly shapes through `PolyPolygon`) |
| `scheme.py` | Reads and writes the document's colour scheme; the configured default for new documents; stores the colour-blindness simulation and builds the renderer's `Look` with both (ADRs 0016, 0040) |
| `designcheck.py` | Corporate design check: reads every slide into `ShapeInfo` records (charts by their frame, groups entered), writes the fixes and the scheme as one undo action (ADR 0029) |
| `samescale.py` | Collects a scale group's charts and sizes, redraws every affected chart in one lock and marks the document busy meanwhile (ADRs 0017, 0023) |
| `undo.py` | One explicit undo action per chart operation; the actions of a closing document are kept until it is gone (ADR 0050) |
| `elements.py` | Harvey balls and check marks: find, insert, change state (one undo step), re-lay out after a resize; the state is the group name (ADR 0021) |
| `arrange.py` | The selected shapes and the undo action for same size, grid and swap; the geometry is `core/arrange.py` |
| `agenda.py` | Finds the agenda slides by their list shapes, inserts and removes slides, writes the lists; every command is one undo action that re-applies the agenda before or after it; refreshes the page numbers on save (ADR 0022) |
| `agendadialog.py` | The *Edit agenda* dialog: a list of chapters over a `core/agendadraft.py` draft, handed to `agenda.py` on OK (ADR 0022) |
| `chart.py` | Insert (with the UI locale for number formats), `redraw`, `add_annotation`, `apply_changes`, `set_scheme`, `fit_to_size`: chart operations on a presentation |
| `datasheet.py` | Calc window as a transient view: write stored cells (Gantt date columns in a date format), sync every committed edit back; a protected read-only view for linked charts; sets off the headings and shows the guide, whole rows and columns only (ADR 0045) |
| `sheetwindow.py` | Moves the presentation window up and the data sheet below it, and back before either closes, so LibreOffice does not remember the strips |
| `sample.py` | The sample presentation for new users: charts with the gallery's sample data and an agenda (ADR 0055) |
| `placement.py` | Finds the empty content placeholders of the current slide and replaces one by a new chart, in one undo step (ADR 0045) |
| `settings.py` | Reads and writes the user's settings (`extension/Config.xcs`): default scheme, opening the data after inserting, closed guides, closed sidebar sections |
| `links.py` | Data links: find, open (without a frame, read-only, no macros) and read the sources of linked charts, each once per update; the info bar when sources changed (ADR 0020) |
| `textlinks.py` | Linked text: finds linked shapes on slides and in groups, claims copies, writes text with the old look, one undo step per change (ADR 0044) |
| `richtext.py` | A shape's text with its direct formatting as plain values, for undo (ADR 0044) |
| `deck.py` | A deck from a template: find the placeholder shapes, insert the charts of a specification at their boxes (without undo actions), save as `.odp` or `.pptx` (ADR 0028) |
| `worker.py` | The command line's UNO side: connect to a headless LibreOffice on a pipe, build, update or check, save, shut down (ADRs 0028, 0029) |
| `closing.py` | Loads a document that only our code works on without a frame (ADR 0051); closes a document from another process (command line, tests) once LibreOffice has handled the releases sent before (ADR 0050) |
| `linkdialog.py` | The link dialog (modal, built in code) for charts and texts: file, sheet, range or name; reads the range before it links |
| `commands.py` | Menu commands (selection handling, messages, same scale, copy format, scheme files, data links, Gantt import, `BuildDeck`, `CheckDesign`, `ExportCsv`); called by `extension/entry.py` |
| `resize.py` | One watcher per presentation: after a resize, re-lays charts out in place, including their scale group (ADRs 0007, 0017); looks for moved labels where one can have moved (ADR 0023) |
| `ganttdrag.py` | Writes the dates of a dragged Gantt mark: replaces LibreOffice's undo step for the drag with one of its own, refreshes an open data sheet, else puts the shapes back (ADR 0056) |
| `labels.py` | Moved labels: reads the shapes' boxes, stores the offsets `core/labels.moved` finds (no undo action) and puts other dragged shapes back; the *Move labels* session (ADR 0023) |
| `doubleclick.py` | One mouse click handler per presentation: double-click on a chart edits the element under the mouse or opens its data sheet (ADR 0048) |
| `graphics.py` | Process, chevron, pyramid and icon groups: insert, change, fit (ADR 0036) |
| `templates.py` | The user's template folder, listing, reading, writing and deck-template resolution (ADR 0037) |
| `dataimport.py` | Reading CSV, ODS and XLSX files and the clipboard (ADR 0038) |
| `audit.py` | Walking a presentation for the audit (ADR 0039) |
| `simulation.py` | The colour-blindness simulation as a switch: one undo step, and the info bar that ends it (ADR 0040) |
| `gallerydialog.py` | The chart gallery (modal, built in code): search, list, preview and hint (ADR 0047) |
| `regiondialog.py` | The region dialog of a scatter chart (modal, built in code); validation in `core/regions.py` |
| `listdialog.py` | Choose one entry of a list (modal, built in code): icons and chart templates |
| `axisdialog.py` | The axis break dialog (modal, built in code); asks, then adds or changes the break |
| `calendardialog.py` | The working-days dialog of a Gantt chart (modal, built in code): weekdays and holidays; validation in `core/calendar.py` (M17) |
| `textdialog.py` | The group bracket label dialog (modal, built in code); asks for the text after the picks and for *Change text...*; also the one-line dialog for source, notes and labels |
| `formatdialog.py` | The number-format, value-line and *Other*-threshold dialogs (modal, built in code); validation lives in `core/format.py`, `core/value_line.py` and `core/other.py` |
| `pick.py` | Pick mode: enters the chart group, turns selected shapes into an annotation; a group bracket asks for its label (ADRs 0010, 0024) |
| `sidebar.py` | The two LibreCharts sidebar panels (charts, presentation): window with the controls of `core/panel.py`, follows selection and document, updates in place (ADR 0011, 0041, 0046) |
| `contextmenu.py` | One interceptor per presentation: the LibreCharts submenu in a chart's context menu |
| `ui.py` | UI locale; messages in an info bar, with a box as fallback; `when_ready` retries info bars while a document opens; `later` runs something after the current command; texts come from `core/messages.py` (ADR 0042) |

Further invariants of the adapter:

6. **A chart group starts with an invisible frame rectangle** covering the full layout box, so the
   group's size equals the layout size and re-rendering at the current size is stable. A label
   moved out of the chart makes the group's bounding box grow, the frame stays: position and size of
   a chart are always read from the frame (`render.layout_box`), never from the group (ADR 0023).
7. **Every chart operation is exactly one undo step.** LibreOffice does not record API shape
   inserts, so `lo/undo.py` locks its recording and registers an explicit action.

8. **The data sheet is a view, the document property is the truth.** Every committed Calc edit
   is stored and redrawn immediately; the Calc document's modified flag is reset after each sync,
   so closing it never asks to save. It is never written to disk.

Update this file whenever a module is added or a boundary changes.
