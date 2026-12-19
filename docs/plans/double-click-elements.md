# M39: Double-click on chart elements

- Status: agreed (2026-12-19); **the spike decides whether it is built**
- Milestone: M39 (overview: [usability.md](usability.md))
- Complexity: M after the spike
- Builds on: ADR 0010 (pick mode), 0023 (labels), 0033 (axes)

## Goal

A double-click opens the editor for what was clicked. Today it always opens the data sheet.

| Clicked | Opens | Command |
|---|---|---|
| Value label, total | label text dialog | new `EditLabel?role=&category=&series=` |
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

## First measurements (LibreOffice 26.8.3, headless, Windows, simulated clicks)

| Way to find the shape | Result |
|---|---|
| A: let the double-click through, read the selection | **Fails.** Impress enters the group but selects nothing; only a third click selects a shape. |
| B: convert pixels with `VisibleArea` and `ZoomValue` | Horizontally right, vertically off by about 30 px at 38 % zoom, more than a label's height. The cause is unknown, so ADR 0010 still holds. |
| C: swallow the press, enter the group, **repeat one click** at the same place through the toolkit robot, read the selection | Impress does the hit-testing. Five of nine clicks selected a shape, always in the clicked column. The other four were aimed near the top of the columns and, with the error of B, landed above them. 0.4 to 1.3 s, including delays of the script. |
| Bounding boxes from the accessibility tree | Not reachable from Python: the windows do not offer `XAccessible`. |

C is the candidate. Option A of the first sketch is out.

## Spike

Build C in a throwaway branch and try it by hand: simulated clicks do not tell the whole story.

1. The handler keeps the position of the event and swallows the press. Positions are relative to an
   inner window (181 px right of the component window in the test), so find out which window the robot
   needs as `Source`.
2. Asynchronously: `.uno:EnterGroup`, one `mousePress` and `mouseRelease` through `XToolkitRobot` at
   the same place, wait for the selection (300 ms at most), `.uno:LeaveGroup`, select the chart.

Build M39 only if **all** of these hold:

- the right shape at 50, 100 and 200 % zoom, with and without slide panel and rulers;
- the repeated click never starts text editing: it can come within the system's double-click time and
  count as the third click of a triple-click;
- nothing is moved if the user moves the mouse during the double-click;
- a double-click on a bar opens the data sheet within half a second;
- no visible flicker, and the sidebar does not rebuild in between;
- it works on GTK too, or falls back to the data sheet there.

**If it fails:** close M39, record the result in ADR 0010, and offer *Edit element* as a pick mode
command: the user starts it, then clicks once (`lo/labelpick.py` already does this for labels).

## Design

### From the shape to the part: by position in the group

A chart's children are the invisible frame and then one shape per primitive, in order
(`render._specs`). So the index of the selected child minus one is the index of the primitive in
`layout_chart(state, width, height, length)`; `pick._anchor` already relies on this.

It is simpler than the first sketch, which wrote tags into shape names: saved documents do not change,
charts drawn by older versions work at once, and the renderer stays untouched. If the number of
children does not match (a redraw is running, or another version drew the chart), open the data sheet.

### Parts (`core/primitives.py`)

```python
PartKind = Literal["axis", "axis_break", "value_line", "group_bracket", "trend", "source", "note"]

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

### State machine (`lo/doubleclick.py`)

Press, entering, waiting, done; one session per document, as in `lo/pick.py`. Errors and timeouts end
in `EditData`, so a double-click always does something. While pick mode, *Move labels* or a label pick
is active, the handler stays out of the way.

## Work packages

1. Spike and decision; ADR 0010 is amended either way.
2. `Part` tags in all layouts, `sorting` companion, `core/parts.py`.
3. The state machine, `EditLabel` and `EditNote` with the current text filled in.

## Tests

**`tests/core/`**

- For every chart kind with annotations: each annotation that is drawn, the axis, the source and each
  note can be reached, and the index names the right one. Include a sorted chart with a separated gap.
- Tags do not change number, order or geometry of the primitives.
- `command_for` for every row of the table.

**`tests/lo/`**

- For every chart kind: one child more than primitives, and the text of a label shape equals that of
  the primitive at its index.
- Dialogs cannot run headless. `EditLabel` and `EditNote` take `text=` for tests and scripts, as
  `SetSource` does.
- The existing double-click tests still pass: a bar opens the data sheet.

**By hand:** the list in *Spike*, on Windows and Linux.

## Docs

ADR 0010 amended, `ARCHITECTURE.md` (`core/parts.py`), README, glossary (*part*), changelog.

## Risks

| Risk | Answer |
|---|---|
| The toolkit robot behaves differently in later LibreOffice versions | fallback to the data sheet; one real-click test on Windows |
| The data sheet opens more slowly, and that is the most frequent action | hard limit in the spike |
| Thin lines are hard to hit | Impress has its own tolerance; the label beside a value line counts too |

## Open question

Should a setting bring back "always the data sheet"? Proposal: only if trial users ask for it.

## Out of scope

Editing text directly on the slide, dragging value lines or axis limits, double-click on elements and
graphics.
