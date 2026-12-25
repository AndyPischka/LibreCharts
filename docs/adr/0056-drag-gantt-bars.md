# 0056. Change Gantt dates by dragging bars

Status: accepted (2026-12-25)

## Context

Moving a date of a Gantt chart meant typing it into the data sheet. Dragging the bar was put back,
like every dragged shape that is not a label (ADR 0023).

## Decision

- *Change dates with the mouse* (context menu, sidebar, menu; or `F3`) enters the chart. A dragged
  bar or milestone moves both its dates, a handle one of them. A phase bar changes only the phase's
  own dates. Dates snap to whole days, or working days (`core/ganttdrag.py`). A double-click keeps
  opening the data sheet (ADR 0048).
- The resize watcher sees the drag after LibreOffice recorded it. For a Gantt chart we **undo that
  step** (`.uno:Undo`) and add one of our own that sets the state and redraws. The label technique
  (keep LibreOffice's step, read its undo as another drag) does not work here: new dates can change
  the time scale and the order of the rows, so the old geometry means other dates afterwards. An
  open data sheet is refreshed on every apply, or its next edit would write the old dates back.
- Dates are written only for a **fresh** drag: a child is selected, no undo or redo caused the
  check, the last undo step is LibreOffice's, and only selected marks differ from the layout. All
  else is put back, so a stale layout in a loaded document cannot change dates.
- A drag is refused, saying why, for a linked chart (the source owns the data), for a data sheet
  with formulas (without Calc their results would go stale) and for a rotated chart. A second click
  switches Impress to rotate mode: a turned mark is straightened and the bar above the slide says so.
- The new dates are shown in the info bar of the session. A second info bar would move the slide up
  and down under the mouse.

## Consequences

- Plans that chain activities with formulas cannot be dragged.
- On coarse time scales one pixel is several days; exact dates are typed.
- Dragging a phase does not move its activities.
