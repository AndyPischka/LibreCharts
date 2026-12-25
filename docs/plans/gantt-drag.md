# Plan: drag Gantt bars to change dates

Status: agreed; spike done, `core/` implemented (step 2). Next: `lo/` (step 3).

## Goal

Drag a bar or milestone of a Gantt chart with the mouse; its dates in the data sheet follow.
One drag is one undo step.

## Behaviour

| Gesture | Result |
|---|---|
| Drag a bar or milestone sideways | Start and end move by the same number of days |
| Drag the left or right handle of a bar | Only the start or end date changes |
| Drag a phase bar | Only the phase's own dates change; its activities stay |
| Vertical movement, height change | Put back |
| Drag remark, label, header, grid | Put back (as today) |

- Dates snap to whole days. With a working-day calendar they snap to working days, and a moved bar
  keeps its number of working days.
- A first-pair bar cannot shrink to one day (start = end means milestone, another shape); it stays
  at least two days. Further pairs may be one day.
- A row with a single date cell (milestone) changes only that cell. A time of day is kept.
- Sorting by start date may move the row after the drop.
- An info bar names the new dates, because nothing is shown while dragging.
- The drag is refused, with the reason in an info bar, if the chart is linked (the source owns the
  data), if the data sheet holds any formula (without Calc, dependent values would go stale) or if
  the chart is rotated.
- A rotated or sheared mark is put back.

As with labels, the chart must be entered first: a new command *Change dates with the mouse*
(context menu, sidebar, menu), or `F3`. A double-click keeps opening the data sheet (ADR 0048).

## Approach

Today `lo/labels.check` puts a dragged bar back. For Gantt charts it instead:

1. asks the new pure module `core/ganttdrag.py` what the boxes of the shapes mean: new cells and
   values, a refusal, or nothing;
2. removes LibreOffice's own step for the drag (`.uno:Undo`);
3. applies the new state with `chart.redraw`, which adds one undo step;
4. refreshes an open data sheet, also on undo and redo of that step. Otherwise the next edit in
   the sheet writes the old dates back.

Removing LibreOffice's step is needed because a drag can change the time scale or the sort order.
The label technique (keep LibreOffice's step and read its undo as another drag, ADR 0023) would
then read wrong dates from the old geometry.

Only a fresh drag of a selected child counts. A check after a foreign undo or redo never writes
dates.

## Affected modules

| Module | Change |
|---|---|
| `core/ganttdrag.py` (new) | Boxes to date changes; refusals. Pure |
| `core/gantt.py` | `Row` keeps its data sheet row, `Mark` its column pair |
| `core/primitives.py`, `core/layout/gantt.py` | `Rect` and `Polygon` of a mark carry that identity (not compared, not a `Part`). Same primitive structure (ADR 0007) |
| `core/layout/chart.py`, `core/calendar.py` | `gantt_time_axis` (pixels per day); snapping and counting in working days. No inverse of the time scale is needed |
| `lo/labels.py`, `lo/resize.py` | Gantt branch of `check`; tell fresh drags from undo and redo |
| `lo/datasheet.py` | Reuse `refresh` |
| `lo/commands.py`, `extension/`, `core/menu.py`, `core/panel.py`, `core/messages.py` | Command, hint and refusal texts (then `uv run poe locales`) |

Docs: ADR, CHANGELOG, README, ARCHITECTURE, glossary if a new term appears.

## Steps

1. **Spike** (decides the approach): from the watcher's callback, with the group entered, dispatch
   `.uno:Undo` and redraw, including a redraw that replaces the children (changed scale). No crash,
   the group stays usable, exactly one undo step. On 25.8.7 and a current version.
2. `core/`: identity, time axis, `ganttdrag`, with unit tests. Done.
3. `lo/`: watcher branch, data sheet refresh, command.
4. Docs, then hand tests.

## Spike results

LibreOffice 25.8.7 and 26.2 on Linux, with the position dialog (headless) and with a virtual mouse
and keyboard (Xvfb, gtk3).

- `.uno:Undo` from the watcher's callback followed by `chart.redraw` works: one undo step, empty
  redo list, the group stays entered, also when a new time scale replaces the children. No crash in
  repeated runs.
- A mouse move keeps the duration; the right handle changes only the end date; Ctrl+Z and Ctrl+Y
  work inside the group.
- At the scale of the sample chart one arrow key press is one day.

To handle in the implementation:

- A second click on a mark switches Impress to rotate mode, where a corner drag rotates the bar.
  Position and size do not show it, so `check` must read `RotateAngle` and `ShearAngle`.
- Our own `.uno:Undo` reaches the watcher as a foreign undo (`_undone`, seen in the code). It must
  clear the flag, or the next drag counts as "after undo" and writes nothing.
- *Move labels* refuses Gantt charts. The new command enters the group itself.
- The position dialog resizes about the centre: `tests/lo` can test a move with it, a one-sided
  resize needs another way.

Not tested: Windows, macOS, a real desktop, an open data sheet.

## Tests

- `tests/core`: move, resize each side, snapping, working days and holidays, swapped dates, single
  date cell, milestone, several bars per row, sorted rows, minimum length, every refusal, tiny
  differences (rounding) change nothing.
- `tests/lo`: enter the chart, move a bar with `.uno:TransformDialog`, check the cells; one
  `.uno:Undo` restores dates and shapes; redo; a drag beyond the scale; an open data sheet.
- By hand: real mouse on Windows and Linux, zoom 50 to 200 %, a chart spanning several years.

## Limits

- On coarse scales one pixel is several days; exact dates are typed into the data sheet.
- An arrow-key nudge below half a day is put back, so nudging may not move a bar at all.

## Decisions

1. Dragging a phase does not move its activities (first version).
2. Sheets with formulas refuse the drag. This excludes plans that chain activities with `=C2+1`.
3. Whether an arrow key always moves by one day is decided after the hand tests.
4. An explicit command (or `F3`) enters the chart; a single click only selects it.
