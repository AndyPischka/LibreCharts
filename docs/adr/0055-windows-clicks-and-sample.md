# 0055. Data sheet below the presentation, clicks on a column, and the sample presentation

Status: accepted (2026-12-23)

## Context

A new data sheet opened wherever Calc last was, usually on top of the chart whose numbers it shows.
The selection of a chart is the whole group, so neither a double-click nor the context menu knew
which column the user meant. New users found no chart to try the commands on.

## Decision

- A new data sheet goes **below** the presentation window, which gives up the room
  (`core/sheetwindow.py`, `lo/sheetwindow.py`). Laying the sheet over the presentation hid half of
  a chart in the middle of the slide. Both windows go back before either closes, and only if the
  user has not moved them: LibreOffice remembers the last place of a module's window. A window too
  small for two is left alone, and hidden documents are never moved.
- What a click hit comes from **the layout**, not from the selection: a double-click selects the
  matching data sheet cell (`core/datacell.py`). The context menu takes the position of the right
  button press from the mouse click handler, because the context menu event reports it relative to
  another window than mouse coordinates (the one that includes the slide panel).
- The **sample presentation** is built by code (`lo/sample.py`) from the sample data of the
  gallery, in the user's language, not shipped as a file: it cannot go stale against the layouts.
- Menu and toolbar offer the **gallery** instead of one entry per chart kind; the commands stay for
  shortcuts, macros and the automation of ADR 0028.

## Consequences

- LibreCharts now moves the user's Impress window while a data sheet is open.
- Window placement depends on the window system; it is tested on a visible document and skipped on
  headless Linux.
