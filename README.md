<p align="center">
  <img src="docs/branding/logo-560x200.png" alt="LibreCharts" width="420">
</p>

# LibreCharts

think-cell-style charts for **LibreOffice Impress**, as an open-source extension.
Charts are drawn as native shapes and fed from a Calc data sheet.

## Features

- **Chart types:** stacked, clustered and 100 % **column and bar charts**, **line, stacked and
  100 % area charts**, **pie, doughnut, scatter, bubble and butterfly charts**, **waterfall**,
  **Marimekko** and **Gantt charts** – since 9.0 also **gauges, concentric rings, broken-out pie
  segments, candlestick charts** and **coloured regions** behind scatter charts. **Sankey charts**
  draw flows as translucent ribbons between layered nodes, from a square matrix data sheet.
  Column charts can draw single series as **lines on a secondary axis**, with its own limits, title
  and number format.
- **Editing:** data is edited in a Calc window (formulas included), charts resize freely,
  everything is undoable, and decks save as ODP or PPTX. Value labels and totals can be **moved by
  hand** and stay where you put them.
- **Annotations:** **difference arrows, CAGR arrows and axis breaks**, plus **category gaps and
  group brackets**, on every chart type; **floating bars**, **error bars** and **stacked or
  horizontal waterfalls** on column, bar and waterfall charts. Labels are **rounded so they add
  up** and **move apart when they overlap**.
- **Look:** a **value axis** with gridlines, a **number format** per chart, **series labels or a
  legend** and **value lines** (target, average, median); a **colour scheme** for the whole deck,
  another palette colour per series, a **same scale** across slides, a **chart format** copied to
  other charts, and **patterns** beside the colours for colour-blind readers.
- **Data:** a chart can take its data from a **linked Calc or Excel file** and be updated in one
  step; **text boxes and titles** can show a cell of it. **CSV/ODS/XLSX import**, charts from the
  clipboard and **CSV export** round out the data workflow.
- **Gantt charts:** **several bars per row**, **working-day calendars** and **import from CSV or
  ProjectLibre**.
- **Beyond charts:** **Harvey balls**, **check marks**, **arranging shapes** (same size, grid,
  swap), an **agenda** with a highlighted divider slide before every chapter, subchapters, linked
  page numbers and an editing dialog, **tables and 2x2
  matrices**, **process, chevron and pyramid graphics** and an **icon set**.
- **Automation and quality:** decks can be **built from templates**, **checked against a corporate
  design** and fixed in one step, and **audited with jump-to-slide**; every element carries
  **alternative text**.
- **UI:** English, German, French, Spanish and Italian, with a searchable **chart gallery**,
  **keyboard shortcuts**, a **sidebar** and **double-click editing** of single chart elements.

**Status: 10.0 released; milestones M1 to M40 done (M31 research open); macOS CI pending.**
Further work is listed in [ROADMAP.md](ROADMAP.md).

### Version highlights

- **10.0** adds **Sankey charts**, a **legend** section, **secondary axis** options, **agenda**
  subchapters, linked page numbers and an editing dialog, a data sheet that opens below the
  presentation, **arrows from the right-clicked column** and a **sample presentation**.
- **9.0** adds **chart variants** (gauges, concentric rings, broken-out pie segments, coloured
  regions behind scatter charts, candlestick charts), **linked text** fields, Mekko **Other**
  segments, **median** value lines, **interpolation** of missing values, the **chart gallery**,
  **keyboard shortcuts**, a reworked **sidebar and menu**, info bars instead of message boxes and
  **double-click editing**.
- **7.0** adds **CSV/ODS/XLSX import**, charts from the clipboard, auto-updating links, a **deck
  audit with jump-to-slide**, deck-specification export, batch format and data operations, a
  **palette and font dialog**, a **colour-blindness simulation**, alternative text for every
  element and design checks over master slides.
- **6.0** adds single-label overrides and a **focus mode**, a **source line** and callouts, a
  per-chart font size and legend position, **manual axes and axis titles**, a **logarithmic axis**
  and **trendlines with forecasts**, **dumbbell, bullet, Pareto, funnel and box plot** charts,
  **tables and 2x2 matrices**, **distribute/align** commands, **process, chevron and pyramid
  graphics**, an **icon set** and **chart templates**.

LibreCharts is inspired by think-cell and empower charts but is not affiliated with them and
does not read or write their files.

## Requirements

- LibreOffice **25.8 or newer** (Windows and Linux tested; macOS supported, CI tests to follow).
  The minimum is enforced by the package.
- UI languages: English, German, French, Spanish and Italian; any other UI language shows English.
  Translations are welcome: [docs/translating.md](docs/translating.md).

## Install

1. Build the package (see below) or take `LibreCharts-<version>.oxt` from a
   [release](https://github.com/AndyPischka/LibreCharts/releases).
2. In LibreOffice: *Tools → Extension Manager → Add…* and pick the `.oxt`; restart LibreOffice.
3. In Impress, choose *Open sample presentation* in the **LibreCharts** menu to try it on a ready
   deck, or *Insert chart...* in the menu, toolbar or sidebar. The gallery
   shows every chart and your templates with a preview and finds them by name or purpose ("bridge",
   "project"). A new chart takes the place of an empty
   content placeholder, if the slide has one, and its data sheet opens in Calc below the presentation; an info bar there
   says what the rows and columns mean. Later, double-click a bar, which also selects its number in the data sheet (or select the chart and choose
   *Edit chart data*) to change its data. A double-click on a total, value line, axis, trendline,
   note or source line edits that element instead. *Open the data after inserting* in the sidebar switches the
   automatic opening off. The **LibreCharts** deck in the sidebar (icon with the difference
   arrow; *View → Sidebar*) offers the same commands for the selected chart in sections that open
   and close: variant and sort order as lists, switches as checkboxes, axes, format, labels and
   annotations, and for the series picked in *Series* its colour, line, secondary axis, focus and
   trendline. The **LibreCharts Presentation** deck (align icon) holds elements, arrange, agenda
   and document commands.
   A Marimekko chart can be switched between percent (every column 100 % high) and units (column
   heights follow their sums) from its context menu or the sidebar. *Combine small segments...*
   bundles the series below a share threshold into one *Other* segment (ADR 0043). Column and bar
   charts switch
   between stacked, clustered and 100 % the same way, and sort their categories by value; area
   charts switch between stacked and 100 %. A column chart can draw single series as lines and put
   them on a secondary axis (*Series as lines*). *Secondary axis...* sets the limits, the title and,
   if wanted, an own number format of that right-hand axis.
   The chart's context menu and the sidebar (*Format* and *Axes*) can show or hide the value axis and
   gridlines, switch between series labels, a legend or no names, hide the point markers of a line,
   and set the number format. The sidebar's *Legend* section (and *Format > Legend*) shows a
   legend on any chart whose colours mean something, puts it on a side or in a corner of the plot
   and sets its alignment, symbols, order, frame and title. *Add value line...* draws a target, the average or the median across
   the plot. A line chart can *Interpolate missing values*: empty cells are bridged with a straight
   line instead of splitting the series (the bridged points get no marker and no label).
   The context menu's *Series colour* submenu and the sidebar's swatches give a series another
   palette colour. The sidebar's
   *Document* section switches the document-wide colour scheme (*Default*, *Grey*, *High contrast*)
   or loads/saves a scheme file. Select several charts and choose *Use the same scale* to compare
   their values across slides; *Copy chart format* / *Apply chart format* transfer the look of one
   chart to others. *Show patterns* adds hatches and dashes beside the colours for colour-blind
   readers and black-and-white print; *Document → Colour-blind simulation* shows the charts as a
   colour-blind reader sees them, until the info bar ends it; every chart carries alternative text generated from its
   data. *Export chart data as CSV...* writes a chart's data to a file, and *Check corporate
   design...* checks every slide against a corporate design file and fixes what deviates.
   A Gantt chart's data sheet has one row per activity (Activity, Start, End, Remark, Phase): two
   dates give a bar, one date a milestone, text in *Phase* makes a phase over the rows below it.
   Further start/end pairs in F/G, H/I, ... give the same row more bars. *Working days* hides
   weekends and holidays from the time scale. *Import* fills the data sheet from a CSV file or a
   ProjectLibre `.pod` / MS Project XML file.
   *Add date line...* and *Add today line* mark a date; the rows can be sorted by start date.
   *Change dates with the mouse* (or `F3`, which enters the chart) lets you drag bars and
   milestones to new dates, or one end of a bar by its handle; `Esc` ends it.
   *Link data...* takes a chart's data from a range (or named range) of a Calc, Excel or CSV
   file instead of its data sheet; *Update link* or *Update all links* reads the file again,
   *Open source* opens it. A presentation whose linked files changed says so in an info bar
   when it is opened. Keep deck and workbook in one folder to move them together.
   *Link text...* makes a selected text box, title or shape show a single cell, with the number
   format of the file; it is updated together with the charts. An update replaces the whole text.
4. To annotate a column, bar, line or waterfall chart, select it and choose *Add difference arrow*,
   *Add level difference* or *Add CAGR arrow* (menu, toolbar or the chart's context menu), then
   click the columns as the bar above the slide says; `Esc` cancels. *Add axis break* opens a
   dialog: automatic, or the lower and upper value to cut out of the whole axis. Right-click a column
   and choose *Arrow from here* to leave only the other end to click. The context menu of
   the chart switches arrows between percent and absolute, or bracket and level, changes the axis
   break and removes annotations.

### Keyboard shortcuts

| Keys | Command |
|---|---|
| `Ctrl+Shift+I` | Insert chart (gallery) |
| `Ctrl+Shift+D` | Edit chart data |
| `Ctrl+Shift+T` | Copy chart format |
| `Ctrl+Shift+A` | Apply chart format |
| `Ctrl+Shift+H` | Use the same scale |
| `Ctrl+Shift+L` | Update all links |

On macOS use Command instead of Ctrl. Change them in *Tools → Customize → Keyboard*.

## Automate

A deck can be built from a **template** and a **deck specification**: one JSON file with a chart per
placeholder. A placeholder is any shape named `librecharts-placeholder:<key>`; the chart lands at its
position and size and the placeholder is removed. The template keeps its slides, master slides and
colour scheme.

```
uv run poe deck build --template template.odp --data charts.json --out deck.odp
uv run poe deck update deck.odp            # refresh linked charts and texts, save in place
uv run poe deck check deck.odp --design corporate.json [--fix]   # corporate design check
```

`poe deck` finds LibreOffice itself and runs headless; `--locale de` switches the messages, `--out`
lets `update` and `check --fix` write another file. `check` exits with code 3 when it found
deviations and did not fix them, so a build pipeline can stop there.

A corporate design file is a colour-scheme file with an optional `check` object:

```json
{"v": 1, "name": "Corporate", "palette": [13158, 16750848], "font_name": "Calibri",
 "check": {"colors": [43520], "fonts": ["Calibri Light"],
           "margins_mm": {"left": 12, "top": 10, "right": 12, "bottom": 10}}}
```

```json
{
  "version": 1,
  "charts": [
    {
      "placeholder": "revenue",
      "kind": "column",
      "data": [[null, "2023", "2024"], ["Product A", 10, 12], ["Product B", 20, 22]],
      "format": { "axis": true, "decimals": 0 }
    }
  ]
}
```

An optional `agenda` adds the agenda to the deck (and may be all the file holds): the main slide goes
behind template slide `after_slide` (default 1), and each chapter with a `slide` gets its divider
before that template slide, in ascending order. `"level": 2` makes a subchapter.

```json
"agenda": {"after_slide": 1, "chapters": [
  {"title": "Market", "slide": 2},
  {"title": "Competitors", "level": 2, "slide": 3},
  {"title": "Outlook"}
]}
```

Every chart option works as a field: `grouping`, `percent`, `sort`, `doughnut`, `range`, `errors`,
`horizontal`, `stacked`, `lines`, `secondary`, `colors`, `format`, `calendar`, `interpolate`, `pareto`,
`gauge`, `concentric`, `exploded`, `candlestick` and `regions`, e.g.
`"regions": [{"x1": 20, "y2": 30, "color": 2, "text": "Target"}]` (a missing edge is open). A chart
without a placeholder stops the build before anything is written; a placeholder without a chart
stays and is reported. Annotations are added through the command
`org.librecharts:AddAnnotation?kind=value_line&mode=median` (the mode is `average` by default).
A **Sankey chart** (`"kind": "sankey"`) takes a square matrix as `data`: the first row and the
first column name the nodes, and a cell is the flow from its row node to its column node.

From a Python script inside LibreOffice, `librecharts.api` offers `build_deck(...)`,
`update_links(ctx, doc)`, `insert_chart(ctx, doc, slide, spec_json)` and
`check_design(doc, design_file, fix=False)`. A Basic macro dispatches
the command:

```basic
oDispatcher = createUnoService("com.sun.star.frame.DispatchHelper")
oDispatcher.executeDispatch(ThisComponent.getCurrentController().getFrame(), _
  "org.librecharts:BuildDeck?template=file:///…/template.odp&data=file:///…/charts.json" & _
  "&out=file:///…/deck.odp", "", 0, Array())
```

*Update all links* is the command `org.librecharts:UpdateAllLinks`;
`org.librecharts:CheckDesign?file=...&fix=true` checks and fixes a deck,
`org.librecharts:ExportCsv?url=...` writes the selected chart's data.

### Recipes

- **Football field** (valuation ranges): insert a bar chart and switch it to *Floating bars*.
  Enter one column per valuation method with its lowest value in the first row and its highest in the second,
  then add a value line at the current price.
- **Heat map or scenarios behind a scatter chart:** *Regions > Add region...* in the context menu or the
  sidebar; enter the number of columns and rows for a grid.
- **Candlestick chart:** insert it from the gallery, or enter open, high, low and close as the first four rows
  of a column chart and choose the variant.

## Develop

Requires [uv](https://docs.astral.sh/uv/).

```
uv run poe setup    # dependencies + git hooks
uv run poe check    # lint, format, types, tests (what CI runs)
uv run poe build    # dist/LibreCharts-<version>.oxt
uv run poe deck     # build a deck from a template and a spec, update its links, check a design
uv run poe locales  # write the translation sources after changing a UI string
uv run poe test-lo  # integration tests against an installed LibreOffice
```

More: [CONTRIBUTING.md](CONTRIBUTING.md), [ARCHITECTURE.md](ARCHITECTURE.md), [AGENTS.md](AGENTS.md) (for AI agents).

## License

[MPL-2.0](LICENSE)
