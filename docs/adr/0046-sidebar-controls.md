# 0046. Sidebar controls: states as lists and checkboxes, updated in place

- Status: accepted
- Date: 2026-12-19
- Amends: [0011](0011-sidebar.md), [0041](0041-two-sidebar-decks.md)

## Context

The sidebar was a column of buttons, also for options that are a state: the current choice was a
disabled button. Axis settings, trendlines, series colours, font size, legend position and focus
were missing from it, and every change disposed and recreated all controls, which lost the keyboard
focus and the scroll position. Changing from floating to clustered bars took two clicks and two
undo steps.

## Decision

**Content** (`core/panel.py`)

- A panel is a tuple of collapsible sections of typed controls: `Label`, `Button`, `Icons`, `Flow`,
  `Choice` (list), `Toggle` (checkbox), `Swatches` and `Entry` (annotation or note with its
  actions). A state is shown as a state, an action as a button. A switch the chart's variant rules
  out is shown disabled rather than hidden.
- One *Series* section serves colour, line, secondary axis, focus and trendline of the series
  picked in its list. Focus on a category stays in the context menu.
- `ChangeChart?variant=<name>` sets grouping, percent, floating bars and Pareto together and drops
  what the variant forbids, in one undo step. The older arguments stay for menus, scripts and decks.
- Commands starting with `panel:` (picked series and template) change only what the panel shows.

**Drawing** (`lo/sidebar.py`)

- A refresh looks only at the sections of its own deck. Unchanged: nothing. Same `structure()`
  (keys and types): values are written to the existing controls. Otherwise the panel is rebuilt and
  restores the scroll offset and the focused control.
- Listeners look up the command in the current content by key, never in one fixed at creation.
- Lists and checkboxes are written through their model only, because `selectItemPos` fires the
  listeners twice. A list applies its choice 0.3 s after the last arrow key; a change of the
  selection cancels it. A refused command sets the control back to the state.
- Selection and modify events are coalesced into one asynchronous refresh: selecting another chart
  reports an empty selection in between, which would rebuild the panel twice.
- Colour swatches are PNG images generated in `core/swatch.py`; no image files.
- Closed sections are kept in the setting `CollapsedSections`. *Data*, *Axes* and *Labels and notes*
  start closed; *Insert* also closes while a chart is selected, until the user opens it.

## Consequences

- A new option needs a control in `core/panel.py`; `tests/core/test_panel.py` runs every command
  the panel offers against its chart.
- Headless LibreOffice cannot show look and keyboard use. To check by hand on Windows and Linux:
  swatches in light, dark and high-contrast themes; 100 % and 150 % scaling; a narrow sidebar;
  keyboard only (Tab between controls, arrow keys in a closed list); what a screen reader says for
  a swatch; a Gantt chart with ten phases.
