# Changelog

All notable user-visible changes are documented here.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versioning: [SemVer](https://semver.org/).

## [Unreleased]

## [10.0.2] - 2026-12-27

LibreCharts 10.0.2 lets *Start chapter here* place the dividers of subchapters.

### Fixed
- **Start chapter here** also places the dividers of **subchapters**: it takes the entry listed
  next in the agenda. Before, it passed over subchapters and added a new chapter instead.

## [10.0.1] - 2026-12-26

LibreCharts 10.0.1 repairs dialogs that did nothing or did not open in 10.0.0, and texts that were
cut off.

### Changed
- **Edit agenda...** can be made larger; the list of chapters grows with it.

### Fixed
- **Number format...** and **Secondary axis...** open again; both dialogs failed while being built.
- Long labels in the **sidebar** are no longer cut off: buttons and checkboxes wrap, and buttons
  side by side take as many rows as they need. Two dialogs got wider for the same reason.
- The buttons of **Edit agenda...** work: a click on *New chapter*, *To subchapter*, *OK* and the
  others did nothing.
- The **page number of a subchapter** in the agenda ends flush with those of the chapters.

## [10.0.0] - 2026-12-25

LibreCharts 10.0 adds Sankey charts, a legend section and secondary axis options, Gantt dates you
can drag with the mouse, a much more capable agenda, and makes everyday work easier: the data sheet
stays clear of the chart, arrows start where you right-click, and a sample presentation shows
newcomers around.

### Added
- **Change dates with the mouse** (Gantt charts: menu, sidebar, context menu): drag a bar or
  milestone to move it, or a handle to move one end. The data sheet follows and one `Ctrl+Z` takes
  the drag back. Linked charts and data sheets with formulas are left alone.
- **Open sample presentation** (menu and sidebar) makes a new deck with a column, a waterfall and
  a Gantt chart and an agenda, to try LibreCharts on.
- The sidebar **follows the slide you are on**: it marks the chapter of the current slide with ▸
  in the list of chapters.
- **Arrow from here**: right-click a column, bar, point or segment and pick difference, level
  difference or CAGR; then only the end is left to click.
- A new data sheet opens **below the presentation**, which makes room for it, so the chart stays in
  sight while you edit its numbers. Both windows go back to where they were when the sheet closes.
- A **double-click on a bar** (segment, point, value) opens the data sheet with the matching cell
  selected.
- **Subchapters** in the agenda: a line that starts with a tab, or is numbered `1.1`, is one. A
  divider lists the subchapters of its own chapter only, and each may have a divider of its own.
- The **page numbers** of the agenda are links to the dividers, and saving the presentation brings
  them up to date after slides were moved, added or deleted.
  They end flush with the right edge of the slide's content.
- **Edit agenda...** (menu and sidebar) opens a dialog: add, rename, reorder and delete chapters,
  make them subchapters, and place a divider before any slide or remove it, all as one undo step.
  Enter adds the next chapter; a double-click on a chapter goes to its divider.
- The sidebar lists the chapters with the slides of their dividers: picking one goes there, and
  *Place divider here* sets a missing divider before the current slide.
- A **deck specification** can carry an `agenda`, so a built deck has its agenda and dividers.
- **Legend section in the sidebar** (ADR 0053), for every chart kind whose colours mean something,
  waterfall, dumbbell, bullet, Pareto, Gantt, matrix, butterfly and Sankey included: show or hide
  it, put it on one of four sides or in a corner of the plot, align it, pick squares, circles or
  lines, reverse the order, add a frame and a title. Also in the *Format > Legend* menu.
- **Sankey charts** (M31, ADR 0052): a new chart kind draws flows as translucent ribbons between
  layered nodes. The data sheet is a square matrix — rows are sources, columns are targets, the
  headers name the nodes, a cell is the flow. **Difference arrows** compare the node totals.
  Insert it from the chart gallery or the *LibreCharts* menu; a deck specification takes it as
  `"kind": "sankey"` with the matrix as `data`. Ribbons run as straight as the node order allows,
  a flow shows its value unless a node already says it (switch *Flow values*, or hide single
  labels), and every node can be coloured or focused in the sidebar.
- **Secondary axis options** (*Secondary axis...* in the menu and the sidebar, or a double-click on
  the right axis): manual minimum, maximum and step, an axis title, and a number format of its own
  for the axis and the values of its series, e.g. percent next to euros.

### Changed
- The **toolbar and the insert menu are shorter**: the buttons and entries for single chart
  kinds are gone. *Insert chart...* shows every kind with a preview; the commands behind the
  removed entries still work for shortcuts and macros.
- Legend entries are as wide as their names and wrap into rows; before, they shared the width
  equally.
- A scatter chart's group legend can be hidden like any other (existing charts keep it).

### Fixed
- **Arrow labels** use the chart's decimal separator: a German chart reads `+13,4%`, not `+13.4%`.
- A trendline of a series on the secondary axis follows that axis; it was drawn on the left scale.
- Value-axis titles (and the y title of a matrix) read bottom to top. They were never turned and
  broke into short pieces.
- The KPI names of a bullet chart show again with the value axis off (the default), and long names
  no longer wrap into the narrow axis band.
- *Update agenda* no longer gives a divider to the wrong chapter after deleting one and adding
  another, or inserting one above a renamed one.
- Deleting a chapter keeps a divider on which you put something (shapes or speaker notes) as a
  normal slide.
- The formatting you give the agenda list stays, and the dividers take its font and colour. A new
  agenda uses the text font and colour of the slide master, and long lists shrink to fit.

## [9.0.0] - 2026-12-21

LibreCharts 9.0 combines the 8.0 charts that close gaps to think-cell with the 9.0 usability work:
chart variants, linked text, a chart gallery, keyboard shortcuts, a new sidebar and menu, and
double-click editing of single chart elements.

### Changed
- **Double-click edits what you click** (M39, ADR 0048): a total, a label outside its shape, a value
  line, group bracket, trendline, axis, axis break, source line or note opens its own dialog. Bars,
  values inside them and everything else open the data sheet, as before.
- **Sidebar controls** (M37, ADR 0046): options that are a state are lists and checkboxes instead
  of buttons, and each column or bar variant is one click and one undo step. The sections can be
  closed and stay that way; changing an option keeps the scroll position and the keyboard focus.
  The sidebar now also has axes and gridlines, font size, legend position, and per series its
  colour, line, secondary axis, focus and trendline.
- The context menu names the series of each trendline entry.
- The sidebar offers a Pareto chart only for a single series.
- **Inserting a chart** (M38, ADR 0045): a new chart takes the place of an empty content placeholder
  (the selected one, else the largest), and charts without one no longer cover each other. Its data
  sheet opens right away; to switch that off, clear *Open the data after inserting* in the sidebar.
- The sidebar is split into two decks: *LibreCharts* (insert, selected chart, annotations) and
  *LibreCharts Presentation* (elements, arrange, agenda, document).
- **Menu and messages** (M36): the *LibreCharts* menu is grouped into submenus and now also holds
  commands that were only in the sidebar or a context menu. Messages appear in an info bar above the
  slide instead of a box to click away; success messages disappear by themselves.
- *Insert template...* shows the saved templates in a list instead of asking for a name.
- The colour-blindness simulation is a switch: it leaves the colour scheme unchanged, an info bar
  ends it, also after reopening the presentation, and the sidebar offers all three kinds.

### Added
- **Chart variants** (M35, ADR 0049):
  - Pie charts become **gauges** or **concentric rings**, and single segments can be broken out.
  - **Coloured regions** behind the points of a scatter chart, one by one or as a grid for heat maps
    and scenarios; a double-click changes a region.
  - Column charts whose rows are open, high, low and close become **candlestick charts**.
  - The gallery offers the gauge, the rings and the candlestick chart directly.
- **Chart gallery** (M40, ADR 0047): *Insert chart...* shows every chart and your templates in one
  dialog with a preview and a sentence on when to use it, and finds them by name or by other words
  such as "bridge", "project" or "KPI".
- **Keyboard shortcuts** (M40): `Ctrl+Shift+I` insert chart, `D` edit data, `T` copy format, `A` apply
  format, `H` same scale, `L` update all links. Change them in *Tools > Customize > Keyboard*.
- **The data sheet explains itself** (M38): headings are set off and stay in view, and an info bar
  says what the rows and columns mean for this kind of chart. Closing it hides it for that kind.
- **Mekko "Other"** (M34, ADR 0043): *Combine small segments...* in the context menu and the
  sidebar's *Format* section combines the series of a Marimekko chart whose share of their column
  is below a threshold in every column into one *Other* segment, drawn in the scheme's neutral
  colour (one undo step; also `"other_threshold": 5` in a deck specification). Arrows to a
  combined series hide and return when the threshold drops; the data sheet, the CSV export and
  the stored state keep every series, while the alternative text describes what is shown.
- **Linked text** (M33): *Link text...* makes a text box, title or shape show a cell of a Calc,
  Excel or CSV file as the file formats it. *Update all links*, the info bar for changed files,
  the deck audit and `poe deck update` cover texts like charts, in one undo step.
- An *Inverted pyramid* button in the sidebar, next to the upright pyramid.
- **Quick wins** (M32): the value-line dialog offers a *Median* line beside *Average* and a manual
  value, and a line chart can *Interpolate missing values* (one undo step, also in the sidebar and
  as `"interpolate": true` in a deck specification) instead of splitting its series at empty cells.
  Bridged points get no marker and no label; the ends of a series are never extrapolated.

### Fixed
- LibreOffice could crash when a presentation was closed after inserting a chart, an element or a
  graphic (ADR 0050).
- `poe deck check` could crash LibreOffice after its report, when it closed the deck.
- LibreOffice could crash on Windows when a script outside it built a deck with
  `org.librecharts:BuildDeck` (ADR 0051).
- Scatter charts ignored the logarithmic value axis.
- A logarithmic axis over a short range, such as 51 to 63, had too few or no numbers.
- Arrows were picked at the wrong scatter points when the axis limits were set by hand.
- The names below pie charts were shifted when the legend was on the left.
- A deck specification exported from a Pareto chart was refused when it was read again.
- *Undo* in a data sheet that has just opened no longer empties it.
- The last age group of a new butterfly chart lost its "+" with the first edit of the data.
- The deck audit reported the source of every linked chart as changed since the last update.
- The real colours were lost when a presentation was saved and closed during the colour-blindness
  simulation.
- The toolbar buttons appear in their intended order, with separators between the groups.
- *Reset label positions* puts all moved labels of a chart back again, in one undo step; in 7.0 it
  asked to click a single label instead.
- In a vertical dumbbell chart, the label of the lower point now sits below that point instead of
  between the two points; the plot reserves the room it needs above the category names.
- The icons of *Category gap* and *Group bracket* were solid black squares; they now show two
  column groups with a gap marker and three columns under a bracket.
- The sidebar's *Pyramid* button inserts an upright pyramid instead of reporting that it cannot be
  inserted; the graphic used to be laid out upside down.

## [7.0.0] - 2026-11-20

LibreCharts 7.0 combines the 6.0 depth of analysis with the 7.0 workflow: labels, focus and chart
notes; manual axes and trendlines; five comparison charts; tables and matrices; layout graphics and
chart templates; data import, a deck audit and accessibility tools.

### Added
- **Labels and emphasis** (M22): hide, retitle or reset single labels; a focus mode that mutes
  everything outside the selected series and categories; a chart source line and free callouts;
  per-chart font size and legend position.
- **Axes and trends** (M23): manual minimum, maximum and step, axis titles, a logarithmic value
  axis on line and scatter charts, and trendlines with forecasts, R² and an optional equation.
- **Comparison charts** (M24): dumbbell, bullet, funnel and box plot charts, plus a Pareto switch on
  column and bar charts.
- **Table and matrix** (M25): a styled table chart with Harvey balls, check marks, sparklines and a
  heatmap, and a 2x2 matrix with quadrant lines and labelled axes.
- **Layout tools and graphics** (M26): distribute and align commands, process, chevron and pyramid
  graphics and a small built-in icon set.
- **Chart templates** (M27): save a chart as a named template, insert it again, share it as JSON and
  use `"template"` in a deck specification.
- **Data import** (M28): CSV, ODS and XLSX files into any data sheet, and a chart from clipboard
  cells.
- **Audit** (M29): report unreadable charts, links, stale sources and design deviations by slide,
  jump to a finding, export a deck specification and apply format or data operations in batch.
- **Design and accessibility** (M30): palette and font dialog, colour-blindness simulation,
  alternative text for every element, and design checks over master slides and layouts.

Existing presentations open unchanged; the schema moved to version 21. Charts saved by 7.0 cannot
be read by 6.0 or older.

## [5.0.0] - 2026-11-19

LibreCharts 5.0 adds workflow features on top of the 4.0 charts: build decks from data, check them
against a corporate design, make charts accessible, and use LibreCharts in French, Spanish and
Italian. Existing presentations open unchanged.

### Added
- **Automation** (M18): a presentation can be built from a template and a JSON deck specification.
  A template marks the place of each chart with a shape named `librecharts-placeholder:<key>`; the
  specification names the placeholder, the chart type, the data and any chart option, and the build
  puts the chart at the placeholder's position and size. Slides, master slides and the colour scheme
  of the template stay. On the command line, `uv run poe deck build --template t.odp --data d.json
  --out deck.odp` does it headless, and `uv run poe deck update deck.odp` refreshes every data link
  of a deck in place. Python scripts inside LibreOffice use `librecharts.api`; a Basic macro calls
  the command `org.librecharts:BuildDeck?template=...&data=...&out=...`.
- **Corporate design check** (M19): *Check corporate design...* (menu and sidebar) compares every
  slide with a corporate design file and offers to fix what deviates, in one undo step. The file is
  the colour scheme file of *Load scheme*, optionally with a `check` object: more allowed `colors`
  and `fonts`, and `margins_mm` that every shape keeps from the slide edges. Fills, lines and text
  in other colours get the closest corporate colour, other fonts the scheme's font, shapes outside
  the margins move inside, and charts switch to the corporate scheme. On the command line:
  `uv run poe deck check deck.odp --design corporate.json [--fix]`; without `--fix` it exits with
  code 3 when it found deviations, so a build pipeline can stop there.
- **Alternative text** (M20): every chart carries a title (its type) and a description of its data
  for screen readers and the PDF export, in the chart's language and number format. It follows
  every data edit.
- **Patterns** (M20): *Format → Show patterns* hatches series fills and dashes line series beside
  their colours, so charts stay readable for colour-blind readers and in black-and-white print.
  *Copy chart format* copies the setting.
- **CSV export** (M20): *Export chart data as CSV...* writes a chart's data sheet to a CSV file; a
  chart with a decimal comma writes semicolons between the fields, as spreadsheets expect. Gantt
  dates are written as ISO dates.
- **French, Spanish and Italian** (M21): menus, toolbar, context menu, sidebar, dialogs and
  messages follow LibreOffice's UI language; numbers use the language's magnitude suffixes and
  dates its day-first format. Other UI languages show English. Translations are maintained as
  JSON files for Weblate (`docs/translating.md`); more languages are welcome.
- **macOS** (M21): the scripts (`poe test-lo`, `poe deck`) find LibreOffice in `/Applications`
  and its bundled Python.

### Changed
- Charts saved by 5.0 use chart-state schema 16 (the new *patterns* option). 4.0 and older cannot
  read these charts' data; their shapes still display. 5.0 reads every older chart.
- The alternative text of a chart is regenerated whenever the chart is redrawn, so a description
  typed by hand into the chart's *Description* is replaced.
- *Check corporate design...* and *Export chart data as CSV...* are new entries in the LibreCharts
  menu and the context menu; *Show patterns* is in the *Format* menu and the sidebar.

### Known limits
- LibreOffice's PPTX filter drops the alternative text of groups: ODP keeps it, a chart from a
  PPTX file gets it back with its next change.
- macOS is not tested in CI yet; Windows and Linux are.
- The corporate design check does not look at master slides, layouts or pictures.

## [4.0.0] - 2026-11-06

### Changed
- The sample data of a new area chart shows *Product A* and *Product B* instead of revenue and
  costs: areas stack, so revenue and costs added up to a total nobody reads.
- Chart redraws write only the properties that changed, batched into one call per shape, instead
  of rewriting every property of every shape. Editing the data of a large chart is much faster.
- German and English UI strings reviewed and aligned: the ambiguous *Open source* is now *Open
  source file* / *Quelldatei öffnen*, *Show percentage* is *Show percentage difference* /
  *Prozentuale Differenz zeigen*, and menu, toolbar and sidebar agree on *Same scale*, *Own scale*
  and *Arrange in grid*. The built-in colour schemes are translated (*Standard*, *Grau*, *Hoher
  Kontrast*). The extension description lists the chart types and features of the release.

### Fixed
- An area chart's first and last value labels sat half on the background, where their white text
  was invisible: the areas stopped at the first and last category's centre. They now reach the
  plot's edges, so every label sits on its area.
- The series names of a combination chart with a secondary axis sit in their own band again;
  before, they were drawn over the axis numbers at the chart's right edge, so names and numbers
  ran into each other and the right edge looked misplaced. Level arrows and value lines also
  start behind the axis band now, like the level lanes of a bar chart start below its axis.
- The German prompt for selecting a Harvey ball used the wrong article (*eine* instead of *einen*),
  and the status line of a butterfly chart with more than two series ran its two sentences together.
- *Start chapter here* is pressable right after inserting an agenda: before, it stayed grey on a
  content slide until *Update agenda* was pressed. The sidebar cannot hear a plain slide change,
  so the button no longer depends on the current slide; on an agenda slide, the command says why
  it cannot run there.
- Undoing a resize after editing chart data brings the chart back to its old size; before, the undo
  did nothing visible. Charts are now redrawn in place where their shapes allow it.
- Dragging a shape out of a chart no longer counts as resizing the chart.
- Editing chart data while the LibreCharts sidebar is open is fast again: a changed date in a
  Gantt data sheet took 20 seconds and more, because the sidebar refreshed itself for every shape
  of the redrawn chart.

### Added
- **Several bars per row** (M17): a Gantt row can carry more than one bar. The data sheet takes
  further start/end pairs in columns F/G, H/I, ...; all bars of a row share its line, and the
  remark follows the last bar.
- **Working days** (M17, *Working days* in the context menu and the sidebar): a Gantt chart can
  hide weekends and holidays from its time scale. *All days* and *Monday to Friday* switch
  quickly; *Custom...* asks for the weekdays and a list of holidays.
- **Importing project data** (M17, *Import* in the context menu and the sidebar): a Gantt chart's
  data sheet can be filled from a CSV file or a ProjectLibre `.pod` / MS Project XML file. Summary
  tasks become phases, milestones milestones, notes remarks; the project's working calendar is
  taken over when the file has one.
- **Consistent rounding** (M16): where value labels are the parts of a shown total they are rounded
  so that they add up to it — the segments of a stacked column or bar next to their total, and the
  shares of a 100 % column, a percent Mekko and a pie, which sum to exactly 100 %.
- **Decluttering** (M16): labels that overlap move apart automatically. A segment too small to
  hold its label no longer hides it: the label stacks outside with the column total — above a
  column, right of a bar end, below a column of negative values (left of a negative bar's end)
  — and stays inside the chart. The labels of several line series at one category move apart,
  as do the outside labels of tiny pie segments.
- **Floating bars** (M15, *Floating bars* on column and bar charts): the data sheet's series rows
  come in pairs — a from level and a to level — and each pair is drawn as a bar between the two
  levels, labelled with the to value. Arrows on a floating bar measure its to level.
- **Error bars** (M15, *Error bars* on column, bar and line charts): the row below each series row
  holds its absolute error magnitude; every bar and line point gets a whisker with caps at value ±
  error, and the scale covers value ± error.
- **Stacked and horizontal waterfalls** (M15, *Stacked* and *Horizontal* on a waterfall chart):
  several value rows stack their changes in one running total as floating segments per column, and
  the horizontal variant turns the chart on its side (steps top to bottom, values left to right).
- **Sorting pie segments** (M15, *Sort segments* on a pie chart): the segments of each pie can be
  ordered by size, descending or ascending; display only, like the category sort.
- **Annotations everywhere** (M14): difference and CAGR arrows now also connect **Mekko segments,
  pie segments and scatter points**, placed by clicking them like on column charts. On a percent
  Mekko and on pies the label shows the difference of the shares in percentage points; on a
  scatter chart a CAGR counts the x distance of its two points.
- **Difference arrows between series**: pick one bar of a series and one of another to compare
  them, usually within one category. Where the series stack, the arrow is drawn as a level
  difference automatically; on a pie, as a bracket between the segments.
- **Category gaps** (*Add category gap* on column and bar charts): a wider empty space between two
  adjacent categories. Sorting that separates them hides the gap until the sort order returns.
- **Group brackets** (*Add group bracket* on column and bar charts): a bracket over a range of
  categories with its own text ("Phase 1"), asked for after picking. *Change text...* edits it.
- **Page numbers in the agenda**: the agenda slide and every divider show, flush right behind each
  chapter, the slide number of the chapter's divider. Every agenda command renumbers them; after
  moving or adding slides, *Update agenda* brings them up to date. Chapters without a divider have
  no number yet. Titles hang behind their numbers at the indent now instead of the next default tab.
- **Moving labels** (*Move labels*, *Reset label positions* in the LibreCharts menu, the chart's
  right-click menu and the sidebar): enter a chart and drag value labels and totals to another place,
  for example out of a segment too flat to hold them. A moved label keeps its distance from its
  segment through data edits, sorting, resizing, copying, data link updates and saving as ODP or
  PPTX; dragging it back onto its place snaps it there; each drag can be undone. *Reset label
  positions* puts all labels of a chart back in one undo step. Switching the chart variant (stacked,
  clustered, 100 %, ...) resets them. Series names, axis and category labels, arrow labels and the
  legend stay where they are.
- The sidebar's Elements and Arrange sections show icons instead of text; the text is the tooltip.
- The sidebar panel scrolls when the sidebar is lower than its content.
- **Harvey balls and check marks** (*Insert Harvey ball*, *Insert check mark*, the sidebar's Elements
  section): small circles filled to 0, 25, 50, 75 or 100 %, and ticks, crosses or empty circles. The
  right-click menu of a selected element switches its state, *Next state* cycles it (also for several
  elements at once); they stay round when resized and survive copying and saving as ODP or PPTX.
- **Arranging shapes** (*Same width*, *Same height*, *Same size*, *Arrange in grid*, *Swap
  positions* in the LibreCharts menu and the sidebar): works on any selected shapes, charts included;
  one undo step each. The grid offers 2, 3 or 4 columns with 5 mm gaps.
- **Agenda** (*Insert agenda*, *Start chapter here*, *Update agenda* in the LibreCharts menu and the
  sidebar): an agenda slide with a numbered list of chapters, and before every chapter a divider
  slide with the same list and that chapter highlighted. Type the chapters on the agenda slide, one
  per line; *Start chapter here* on the first slide of a chapter inserts its divider, *Update
  agenda* renames, adds and removes chapters on every divider. A chapter is the slides after its
  divider: move a chapter by moving its slides together with the divider. Dividers repeat the
  agenda slide's title, layout and list, not its other content, and are rewritten on every update.
  Each command is one undo step; the agenda survives saving as ODP or PPTX.
- **Data links** (*Link data...* in the context menu, the sidebar or the LibreCharts menu): a chart
  takes its data from a range or a named range of a Calc, Excel or CSV file. *Update link* reads
  the selected charts' files again, *Update all links* every linked chart of the presentation, in
  one undo step and opening each file once; a file you have open is read with its unsaved edits.
  The chart keeps the fetched values, so it still shows (and saves as ODP or PPTX) without the
  file. Files are opened hidden, read-only and without running macros. A deck moved together with
  its workbooks keeps its links. The data sheet of a linked chart is read-only (*Show chart
  data*); *Remove link* makes the chart's data editable again, *Open source* opens the file at the
  linked range. When a presentation is opened and a linked file changed since its last update, an
  info bar offers *Update now*; nothing is updated without asking.
- **Gantt charts** (*Insert Gantt chart*): a project timeline with one row per activity. The data
  sheet has the columns Activity, Start, End, Remark and Phase; its date columns show dates, and
  formulas work. Two dates give a bar, one date a milestone (a diamond with its date), any text in
  *Phase* makes the row a phase over the rows below it (bold, in its own colour), a row without dates
  is a heading. The date scale picks days, weeks, months, quarters or years by itself and shades every
  other month or year. *Add date line...* draws a dashed line at a date, *Add today line* at today's
  date (it stays there); rows can be sorted by start date within their phase; gridlines are optional.
- **Pie and doughnut charts** (*Insert pie chart*): one pie per category column, one segment per
  series, with the share inside or next to each segment; the context menu or the sidebar switches
  to a doughnut that shows the category sum in its hole.
- **Scatter and bubble charts** (*Insert scatter chart*): the data sheet has one row per point
  (label, X, Y, Size, Group). A number in *Size* turns a point into a bubble, a *Group* gives its
  points one colour and a legend entry. Both axes are drawn, gridlines and a value line are
  optional.
- **Butterfly charts** (*Insert butterfly chart*): the first two series as bars mirrored around the
  category names on one scale; sorting, value axis, gridlines and the same scale as bar charts work
  as for bar charts.
- **Compact sidebar**: the insert-chart and add-annotation buttons are icon-only (tooltip with the
  name) and sit side by side, as do the colour scheme buttons, so the whole panel fits without
  scrolling. The value line has its own icon.
- **Colour schemes** for the whole document: built-in *Default*, *Grey* and *High contrast* buttons
  in the sidebar's *Document* section, plus *Load scheme...* and *Save scheme...* for a corporate
  design file (JSON). The scheme sets the series palette, text, line and background colours and the
  font of every chart; new presentations use the scheme configured in the extension
  (`DefaultScheme`, default *Default*). A scheme change is one undo step and survives ODP/PPTX.
- **Series colours**: the context menu's *Series colour* submenu gives one series another palette
  colour or its default colour back (one undo step). The choice follows a later scheme change.
- **Same scale**: select several charts and choose *Use the same scale* (LibreCharts menu, toolbar
  or sidebar) so that one value has the same length in all of them, across slides. *Use own scale*
  releases the group. The shared scale is the tightest chart's natural scale, is recomputed after a
  resize or data edit, and treats an axis break as hidden while the chart is grouped.
- **Copy chart format**: *Copy chart format* remembers the selected chart's format (axis,
  gridlines, series names, number format and series colours) and *Apply chart format* applies it to
  all selected charts in one undo step.
- **Line charts** (*Insert line chart*): one line per series with a marker and a value label at every
  point and the series name right of the last point; an empty value splits the line. Markers can be
  hidden from the *Format* section.
- **Area charts** (*Insert area chart*): stacked areas, with the 100 % variant from the context menu
  or the sidebar. Negative values count as empty; value lines are the annotation they take.
- **Combination charts**: a column chart can draw single series as lines (*Series as lines* in its
  context menu), optionally on a **secondary axis** right of the plot that is scaled to those series
  and always shown. Difference and CAGR arrows can measure a line series.
- Charts can show a **value axis** with tick labels and optional **gridlines**; a 100 % chart uses
  a fixed 0..100 scale, a percent Mekko has no value axis.
- **Number formats** per chart: decimals, thousands/millions/billions with a localized suffix, and
  a unit suffix. New charts take the decimal separator and the magnitude language of the UI locale;
  an existing chart keeps them wherever it is opened.
- **Series labels** right of the last column (think-cell style) or a **legend** above the plot, so
  column, bar and Mekko charts can be read without guessing colours. New charts show labels when
  stacked, a legend when clustered, and nothing on a waterfall.
- **Value lines**: *Add value line...* draws a target value or the average of the column sums across
  the plot; a chart can have several, and existing ones are edited from the annotation list.
- Value labels on dark segments are white, for contrast (WCAG relative luminance).
- The context menu and the sidebar have a *Format* section with the axis, gridline and series-name
  switches and the number-format dialog. Every switch is one undo step.
- Column and bar charts switch between stacked, clustered and 100 % after inserting, from the
  context menu or the sidebar (one undo step each). A 100 % chart shows shares inside the
  segments and the absolute column sum outside.
- Column and bar charts can sort their categories by value (descending or ascending) without
  reordering the data sheet. Annotations stay with their category; the sort order survives data
  edits, undo, copies and ODP/PPTX files.
- Marimekko charts can be switched between percent and units: *Show with units* / *Show as 100 %*
  in the chart's context menu and the sidebar (one undo step). The units variant scales column
  heights by their sums, shows absolute values, the column sum above and the width below each column.
- A LibreCharts deck in the Impress sidebar: buttons to insert charts, edit the selected
  chart's data and add annotations, and the list of the chart's annotations with a remove button
  each. It follows the selection.
- Installable `.oxt` with a "LibreCharts" menu in Impress (German and English UI).
- *LibreCharts → Insert column chart* inserts a stacked column chart with sample data, drawn as native
  shapes with segment and total labels. Insert is a single undo step.
- A "LibreCharts" toolbar with icons for both commands. In the Notebookbar (ribbon) interface it
  appears in the "Extension" group.
- *LibreCharts → Insert Marimekko chart* (and a toolbar button): percent Mekko whose column widths are
  the column sums or the values of an optional "Width" row in the data sheet; shares inside, widths
  above, series names to the right.
- *LibreCharts → Insert waterfall chart* (and a toolbar button): steps float between running
  totals, columns marked in the "Total" row of the data sheet show subtotals, connectors link the
  columns and steps carry their sign.
- *LibreCharts → Insert bar chart* (and a toolbar button) inserts a horizontal bar chart with the
  same data sheet, resizing, undo and ODP/PPTX support as column charts.
- Resizing a chart lays it out again for the new size instead of stretching it; undo and redo
  of the resize work as usual.
- Copied or duplicated charts can be edited independently of the original.
- Chart data is stored in the document and survives saving as ODP and PPTX.
- *LibreCharts → Edit chart data* opens the chart's data in a Calc window. Every edit updates the
  chart immediately (one undo step each); formulas are kept when the window is closed and reopened.
- Double-clicking a chart opens its data sheet, like *Edit chart data*.
- Column, bar and waterfall charts take annotations, placed by clicking columns after choosing the
  command in the menu, the toolbar or the chart's context menu:
  - difference arrows above the columns or as a level difference right of the chart, showing the
    change in percent or as an absolute value;
  - CAGR arrows, counting the years named by the categories;
  - an axis break for the whole axis: automatic, or a lower and an upper value to cut out,
    chosen in a dialog (also changeable later). Columns reaching beyond it get a break mark and
    keep their real labels.
  On bar charts the arrows run right of and below the bars and the axis break is vertical. On
  waterfall charts an arrow measures the level a column ends at, and the axis break only cuts the
  range below all steps (it shortens the start and end columns and moves the steps down).
  Annotations follow data edits, resizing, undo, copies and ODP/PPTX files.
- The chart's context menu has a "LibreCharts" submenu: edit data, add annotations, switch or
  remove existing ones.
