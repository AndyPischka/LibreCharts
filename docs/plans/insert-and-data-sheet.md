# M38: Insert and data sheet

- Status: agreed (2026-12-19)
- Milestone: M38 (overview: [usability.md](usability.md))
- Complexity: M, in three independent work packages
- Builds on: ADR 0003 and 0005 (data sheet), 0004 (state), 0020 (links), 0042 (info bars)
- Uses `undo.grouped` from M33

## Goal

1. A new chart lands where the slide has room for it, not always in the middle on top of the last.
2. The data sheet opens right after inserting, because that is the next step in nearly every case.
3. The data sheet explains itself: which cell means what for this kind of chart.

## What the code does today

- `chart._insert` uses a box of 60 % of the slide, centred. A placeholder stays empty behind it.
- There are three ways in: `commands._insert` (16 kinds), `insert_template` and
  `insert_from_clipboard`. The deck builder and the macro API go through `chart.insert_at` as well.
- `lo/datasheet.py` writes bare cells. The meaning of rows and columns is only in docstrings
  (`core/gantt.py`, `waterfall.py`, `bullet.py`, `boxplot.py`, `table.py`, `datasheet.ranged`,
  `datasheet.errored`).

## Checked in LibreOffice 26.8.3 (headless, Windows)

**Placeholder and undo work as one step.** Inside one undo context: select the placeholder, dispatch
`.uno:Delete`, insert the chart with its explicit undo action.

| Step | On the slide |
|---|---|
| after inserting | title and chart; one undo entry |
| undo | title and the empty placeholder, with its old position and size |
| redo, undo again | the same two states again |

Removing the placeholder with `page.remove()` and adding it back does **not** work: Impress creates a
new placeholder itself, and the old one comes back with a height of 1 mm. Use `.uno:Delete` only.

**Used area of the data sheet** (`gotoEndOfUsedArea`, which decides what is read back):

| Formatting | Used area |
|---|---|
| whole row, whole column, header cells right of the data, column width | unchanged |
| a cell range reaching far below the data (`A1:A40`) | **grows** |
| a cell note | **grows** |

So: format whole rows and whole columns only, and use no cell notes.

**Freezing** rows and columns had no effect in a hidden document. It must be tried in a visible one.

## WP 1: Where a new chart goes

### Rules (`core/placement.py`, new, pure)

```python
Slot(index: int, box: Box, selected: bool)       # an empty content placeholder
Place(box: Box, placeholder: int | None)         # placeholder: index of the one to replace

def place(slide: Size, slots: Sequence[Slot], charts: Sequence[Box]) -> Place
```

1. The selected empty placeholder.
2. Else the largest empty content placeholder. For equal sizes the upper one, then the left one.
3. Else the centre at 60 %, as today. While a chart already sits within 2 mm of that position, move
   5 mm right and down; after eight tries stay at the last position. Never leave the slide.

A placeholder smaller than 40 x 30 mm is skipped: some layouts cannot draw in it.

### Which shapes count (`lo/placement.py`, new)

- `OutlinerShape`, `ChartShape`, `OLE2Shape`, `TableShape`, `GraphicObjectShape` and `CalcShape` of
  `com.sun.star.presentation`, if `IsEmptyPresentationObject` is true.
- Title, subtitle, header, footer, date and slide number are other types and never match.
- Shapes named `librecharts-placeholder:` belong to the deck builder and are ignored.

### Inserting

- One helper for all three ways in, `commands._insert_state(ctx, frame, state)`: find the place, open
  `undo.grouped(doc, "Insert LibreCharts chart")`, delete the placeholder, insert, select the chart.
  The title must contain "LibreCharts", or the resize watcher takes the undo for a foreign one.
- If the placeholder is still there after `.uno:Delete` (a view that does not support it), insert into
  its box anyway and leave it in place.
- The 16 `insert_*_chart` functions of `lo/chart.py` differ only in their sample state. Replace them
  by one function and a table `SAMPLES: dict[ChartKind, Callable[[], ChartState]]` in
  `core/datasheet.py`. M40 needs the same table. Commands and their URLs do not change.
- `api.insert_chart` and the deck builder keep their behaviour: scripts rely on it.

Elements and graphics stay centred; they are small and usually moved by hand.

## WP 2: Open the data sheet after inserting

- Setting `OpenDataOnInsert` (boolean) in `Config.xcs`, read through `lo/settings.py`; a checkbox in
  the sidebar's *Insert* section. If M38 comes before M37, it creates `lo/settings.py`, and the
  checkbox is the first control in the panel that is not a button.
- Opens after the `Insert...Chart` commands and `InsertTemplate`. Not after *Insert from clipboard*:
  its data is already there.
- Only if the document window is visible. Hidden documents, the macro API and deck builds never open
  one.
- Open it through `AsyncCallback` after the insert has finished, as the double-click does, so that no
  Calc window opens inside the dispatch.

## WP 3: Guidance in the data sheet

### Content (`core/sheetguide.py`, new, pure)

```python
Guide(header_rows: int, header_columns: int, hint: str, widths: tuple[int, ...] = ())

def guide(state: ChartState) -> Guide     # hint: message key; widths: 1/100 mm from column A
```

The guide depends on the state, not only on the kind. Every kind has one header row and one header
column, except the table, where `TableSpec` says so.

| Chart | The hint says |
|---|---|
| column, bar, line, area, pie | one row per series, one column per category; an empty cell is a gap |
| floating bars | rows come in pairs: from, then to |
| error bars | rows come in pairs: value, then deviation |
| waterfall | row 2 holds changes; any entry in row 3 makes a total; an empty total is computed |
| Mekko | an optional first row named "Width" sets the column widths |
| butterfly | the first two series are drawn left and right |
| dumbbell | row 2 is the start, row 3 the end |
| funnel | one row of values, one column per stage |
| scatter | label, X, Y; a size makes a bubble, the group sets the colour |
| matrix | item, X, Y, size, group |
| Gantt | one date is a milestone, an entry in *Phase* makes a phase, further date pairs are more bars |
| bullet | actual, target, maximum, optional qualitative maximum |
| box plot | minimum, Q1, median, Q3, maximum, then outliers |
| table | markers such as `{harvey:75}`, `{check:tick}`, `{spark:1,3,2}` |

Check each hint against the parser when writing it; if they differ, the parser is right.

### Showing it (`lo/datasheet.py`)

- Header rows bold with a light fill, as whole rows; header columns bold, as whole columns. Widths are
  set once on opening, so the user's own widths survive a refresh.
- Freeze the headers in a visible window.
- Info bar `org.librecharts.guide` with the hint, closable. Once closed it stays away for that chart
  kind (setting `HiddenGuides`). It goes through `ui.when_ready`: a window that has just opened has no
  info bar container yet.
- A linked data sheet keeps its own bar and gets the formatting, but no hint: it cannot be edited.
- Switching to floating bars or error bars while the sheet is open changes what its rows mean.
  `change_chart` therefore calls `datasheet.refresh` when the guide differs.

Check the bar of *linked* data sheets at the same time: `_info_bar` runs right after loading and
suppresses every error, so it may be missing without a trace. If so, use `when_ready` there too.

## Tests

**`tests/core/`**

- Placement: selected before largest, ties, too small, none, three charts in a row, clamping at the
  edge, portrait and 4:3 slides.
- Guide: every kind and variant has one; its message exists in English and German.

**`tests/lo/`**

- Insert into the placeholder of a *Title, Content* slide: the chart has its box and the placeholder
  is gone; undo brings back an **empty** placeholder at the same place; redo works. Use `.uno:Undo`.
- *Title, 2 Content*: the second chart takes the second placeholder.
- A placeholder with text in it is never replaced.
- Reading back: for **every** chart kind, open the data sheet, enter a cell's own value again and
  compare `cells` and `values` with the stored state.
- Inserting in a hidden document opens no data sheet.

**By hand**: freezing, timing of the info bar, window focus after inserting, 25.8.7 on Linux.

Removing a shape from a *visible* document over the test bridge aborted LibreOffice once while the
machine was busy. Keep the insert tests hidden.

## Docs

ADR (where charts go, guidance in the data sheet; amends 0003), `ARCHITECTURE.md`, README (first
steps), changelog with the new default, glossary (*guide*), and two pitfalls in `AGENTS.md`: remove
placeholders with `.uno:Delete`; format only whole rows and columns of the data sheet.

## Decision

The data sheet opens by default, as in think-cell. This changes a habit, so the changelog says where
to switch it off.

## Out of scope

Finding free space between arbitrary shapes, changing the slide layout, a data editor of our own.
