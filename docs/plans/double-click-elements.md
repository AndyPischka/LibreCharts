# M39: Double-click on chart elements

- Status: work packages 1 and 2 done (2026-12-19); the handler (3) and the check by hand are open
- Milestone: M39 (overview: [usability.md](usability.md))
- Complexity: M after the spike
- Builds on: ADR 0010 (pick mode), 0023 (labels), 0033 (axes)

## Goal

A double-click opens the editor for what was clicked. Today it always opens the data sheet.

| Clicked | Opens | Command |
|---|---|---|
| Value label outside a shape, total | label text dialog | new `EditLabel?role=&category=&series=` |
| Value label inside its bar or segment | data sheet | `EditData` |
| Value line or its label | value line dialog | `EditValueLine?index=` |
| Group bracket | text dialog | `EditBracketText?index=` |
| Axis break mark | axis break dialog | `EditAxisBreak` |
| Axis line, axis number, axis title | axis dialog | `Axes` |
| Trendline | trendline dialog | `EditTrendline?series=` (from M37) |
| Source line | source dialog | `SetSource` |
| Note | note text dialog | new `EditNote?index=` |
| Anything else | data sheet, as today | `EditData` |

Category labels and series names open the data sheet: their text *is* data, and the chart state has
no override for them (`LabelRole` is `value` or `total`). The first sketch listed category labels
under the label dialog; that would need a new schema version.

## What the code does today

`lo/doubleclick.py` swallows the second press if a chart is selected, so Impress does not enter the
group, and opens the data sheet asynchronously. It does not know which shape was under the mouse.

## Spike: result

The plan was to swallow the press, enter the group and repeat the click so that Impress finds the shape
(option C). It is not needed. **The click position can be converted to the slide exactly** (option D),
and the chart's own layout says what is there. Nothing is clicked, entered or selected.

Why the first attempt to convert pixels was off vertically, and what works:

| Value | Finding |
|---|---|
| Window | The event's coordinates belong to `event.Source`, the inner edit window, not to the frame's component window. |
| Corner | `controller.ViewOffset` is always current. |
| Scale | `VisibleArea` keeps its **old size** when an info bar, the sidebar or the slide panel resizes the window without a zoom change. Window size / `VisibleArea` is therefore used per axis only if it agrees with `ZoomValue` (a rounded percentage); if neither axis does, the scale comes from `ZoomValue` and the window's resolution. |

Measured on LibreOffice 26.8.3, headless, Windows, with simulated clicks:

| Check | Result |
|---|---|
| Clicks on 2 mm squares at 38, 50, 100 and 200 % zoom, ruler, slide panel and sidebar switched | 147 of 147 hit |
| Position error, info bar shown and removed, panels switched without a zoom change | at most 1 px; 4 px where the scale check was too generous, since tightened |
| Double-clicks on elements of real charts | 100 of 101 right, on 8 chart kinds at 60 to 100 % zoom, info bar shown for most. The other one, on a busy PC, was not counted as a double-click by LibreOffice |
| Time to find the element | 2 to 25 ms typically |

The criteria:

| Criterion | State |
|---|---|
| Right shape at every zoom, with and without panels and rulers | met, simulated |
| No text editing, nothing moved, no flicker, no sidebar rebuild | met by design: no second click, no change of selection |
| Data sheet within half a second | the search adds almost nothing. Opening the sheet itself took 0.2 to 0.6 s on an idle PC and over 1 s on a busy one, as before |
| Works on GTK, or falls back | **open**: not tried on Linux |

Still to be tried by hand, with a real mouse: Windows at a display scaling other than 100 %, two
monitors, and Linux (X11 and Wayland).

**Decided:** in a stacked column the value sits in the middle of the segment, where one clicks to get
at the data. A value inside its bar or segment opens the data sheet; its label dialog stays in the
menu.

The prototype is on the local branch `spike/m39-double-click`; it is not merged.

## Design

### From the click to the part (`core/hit.py`, new, pure)

`hit.at(primitives, x, y, tolerance, font_size)` returns the index of the primitive at a chart point,
for the primitives of `layout_chart(state, width, height, length)`. Saved documents and the renderer do
not change, and charts drawn by older versions work at once.

- Texts win over lines, lines over areas; among equals the topmost wins.
- Text counts where its letters are (estimated), not its whole box: boxes are often as wide as the
  column. Hidden labels do not count.
- Lines and points have a tolerance of 4 px at any zoom.

The conversion of the pixels is a function in `lo/doubleclick.py`. A rotated chart opens the data sheet.

### Parts (`core/primitives.py`)

```python
PartKind = Literal["axis_break", "value_line", "group_bracket", "trend", "source", "note"]

Part(kind: PartKind, index: int = 0)     # index: annotation, trend series or note
```

`Line`, `Text`, `Rect` and `Polyline` get `part: Part | None = None`. Labels need none: they have their
`key`. The role alone is not enough: the source line has the role `axis`, and error bars have the role
`annotation`.

Tagging happens where a group of primitives is added, with one helper, not in each constructor:

```python
out += tagged(_value_line(...), Part("value_line", index))
```

**Indices under sorting:** `sorting.remap` drops a category gap whose categories were separated, so a
position in the layout's annotation list is not always the one in `state.annotations`. `remap` gets a
companion that returns the original index of each kept annotation, and `layout_chart` maps the tags
back, as `labels.keyed` does for label keys.

### From the part to the command (`core/parts.py`, new, pure)

`command_for(state, primitive) -> str` implements the table above. Everything without a rule gives
`EditData`. A linked chart gets the same commands; its data sheet is read-only as today.

### Handler (`lo/doubleclick.py`)

The press stores the slide position and is swallowed as today; the asynchronous callback finds the
element and runs its command. No state machine and no session. Any error ends in `EditData`, so a
double-click always does something. While pick mode, *Move labels* or a label pick is active, the
handler stays out of the way.

## Work packages

1. ~~Spike and decision~~ done; ADR 0010 is amended.
2. ~~`Part` tags in all layouts, `sorting` companion, `core/hit.py`, `core/parts.py`~~ done. Axes need
   no tag: their role says it, and `command_for` asks whether the chart has an axis dialog.
3. The handler, `EditLabel` and `EditNote` with the current text filled in.

## Tests

**`tests/core/`**

- For every chart kind with annotations: each annotation that is drawn, the axis, the source and each
  note can be reached, and the index names the right one. Include a sorted chart with a separated gap.
- Tags do not change number, order or geometry of the primitives.
- `command_for` for every row of the table.
- `hit.at`: for every chart kind, the centre of every visible text finds that text; a point in a column
  beside its label finds the column; tolerance of lines; hidden labels.

**`tests/lo/`**

- The conversion: a click on small shapes selects them, also after an info bar resized the window
  (visible document, Windows only).
- A double-click on a label and on a thin line runs the right command.
- Dialogs cannot run headless. `EditLabel` and `EditNote` take `text=` for tests and scripts, as
  `SetSource` does.
- The existing double-click tests still pass: a bar opens the data sheet.

**By hand:** the open points in *Spike: result*, on Windows and Linux.

## Docs

`ARCHITECTURE.md` (`core/hit.py`, `core/parts.py`), README, glossary (*part*), changelog.

## Risks

| Risk | Answer |
|---|---|
| Event coordinates or `VisibleArea` behave differently on another platform or version | the scale check falls back to the zoom value; one real-click test on Windows |
| Thin lines are hard to hit | 4 px tolerance; the label beside a value line counts too |
| A label covers the middle of a column, so the data sheet is harder to reach | decided: values inside a shape open the data sheet |

## Open question

Should a setting bring back "always the data sheet"? Proposal: only if trial users ask for it.

## Out of scope

Editing text directly on the slide, dragging value lines or axis limits, double-click on elements and
graphics.
