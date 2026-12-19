# M37-M40: Usability (overview)

- Status: agreed (2026-12-19)
- Follows M36, recorded in ADR 0042 (menu and messages)

LibreCharts has most of the features of its models, but they are hard to find and cost clicks. These
milestones add no chart features. They make the existing ones easier to reach and quicker to use.

| | Plan | Result for the user | Size |
|---|---|---|---|
| M37 | [Sidebar controls](sidebar-controls.md) | options are lists and checkboxes, and the missing ones are there | L |
| M38 | [Insert and data sheet](insert-and-data-sheet.md) | a new chart fills the placeholder; its data sheet opens and explains itself | M |
| M39 | [Double-click on chart elements](double-click-elements.md) | a double-click edits what was clicked | M, if its spike succeeds |
| M40 | [Shortcuts and chart gallery](shortcuts-and-gallery.md) | keys for frequent commands; one searchable dialog for charts and templates | M |

Sizes use the scale of [thinkcell-feature-list.md](../thinkcell-feature-list.md).

## Order

**M33, M38, M37, M40, M39.** M34 and M35 can go in between.

- M38 before M37: it is smaller, its main technical risk is settled, and new users benefit from it
  with their first chart.
- M37 after M33: both change `core/panel.py` and `lo/sidebar.py`.
- M40 after M38: the gallery uses its sample table and its way of inserting.
- M39 last: it is the only one that may fail, and it uses a command from M37.

The numbers stay as they are. Each milestone ships on its own.

The order is a judgement from reading the code, not from user data. Before the first one starts, watch
two or three people build a real slide and change the order if they get stuck elsewhere.

## What they share

| Piece | Created in | Used by |
|---|---|---|
| `undo.grouped` | M33 | M38 |
| `lo/settings.py`, new properties in `Config.xcs` | M38 or M37, whichever is first | both |
| Table of sample states, `_insert_state` | M38 | M40 |
| `EditTrendline?series=` | M37 | M39 |

Rules for all four:

- Existing commands keep their URLs and arguments: menus, scripts and decks use them.
- No new schema version: nothing here changes what a chart *is*.
- Every change by the user is one undo step.
- Every new string comes in English and German, then `uv run poe locales`.
- Headless LibreOffice cannot show look, keyboard use, dialogs and focus. Each plan has a list to go
  through by hand on Windows and Linux.

The measurements in the plans were made once, on LibreOffice 26.8.3 under Windows. They show what is
possible, not that it works everywhere; each plan names what is still to be checked.

## Decisions

1. The order above.
2. M38: the data sheet opens by default after inserting.
3. M39: if the spike fails, the same editors are offered through pick mode.
4. M40: six default shortcuts.

## Out of scope

- A tab in the Notebookbar: extensions cannot add one.
- Live preview while hovering over an option.
- Handles on the slide to drag annotations or axis limits.
