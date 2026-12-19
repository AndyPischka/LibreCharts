# M39: Usability (overview)

- Status: agreed (2026-12-19)
- Follows M36 to M38 and M40, recorded in ADR 0042 (menu and messages), ADR 0046 (sidebar
  controls), ADR 0045 (insert and data sheet) and ADR 0047 (shortcuts and gallery)

LibreCharts has most of the features of its models, but they are hard to find and cost clicks. These
milestones add no chart features. They make the existing ones easier to reach and quicker to use.

| | Plan | Result for the user | Size |
|---|---|---|---|
| M39 | [Double-click on chart elements](double-click-elements.md) | a double-click edits what was clicked | M; the spike succeeded |

Sizes use the scale of [thinkcell-feature-list.md](../thinkcell-feature-list.md).

## Order

**M39.** M33, M34, M37, M38 and M40 are done; M35 can go before it.

- M39 was put last because it could fail. Its spike succeeded (2026-12-19); a check by hand is open.

The numbers stay as they are. Each milestone ships on its own.

The order is a judgement from reading the code, not from user data. Before the first one starts, watch
two or three people build a real slide and change the order if they get stuck elsewhere.

## What they share

| Piece | Created in | Used by |
|---|---|---|
| `EditTrendline?series=` | M37 (done) | M39 |

Rules for all:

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
2. M39: built by converting the click position; the fallback through pick mode is not needed unless the
   check by hand fails.

## Out of scope

- A tab in the Notebookbar: extensions cannot add one.
- Live preview while hovering over an option.
- Handles on the slide to drag annotations or axis limits.
