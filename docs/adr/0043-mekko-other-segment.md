# 0043. Combining small Mekko segments into an "Other" series

- Status: accepted
- Date: 2026-12-19

## Context

think-cell can bundle the small segments of a Marimekko chart into one *Other* segment to reduce
noise; LibreCharts showed every series row (M34). The option had to stay a display option like the
category sort (ADR 0013): the data sheet and the stored state keep every series, and the chart
draws what the threshold leaves.

## Decision

- `ChartState.other_threshold` (schema version 23) holds the threshold in percent of the column
  sum, `None` = off. A series is combined when its share is below the threshold in **every**
  column (a missing value counts as 0), so a series stays where it matters; a series exactly at
  the threshold stays. The threshold applies to the percent and the units variant alike. *Other*
  is appended as the last series and sums the combined values per column.
- `core/other.py` holds the pure transformation `with_other` (chart-kind-agnostic, so a pie chart
  can follow) and the annotation remap; `core/mekko.py display` wires it up and is the single
  source of the displayed data for the layout, the hit test, the same-scale scale and the
  alternative text. The CSV export keeps exporting the raw data sheet.
- **Indices stay data sheet indices.** The primitives carry the data sheet index of their series
  (colour overrides, focus and moved-label keys keep working unchanged); *Other* carries the
  primitive tag `NEUTRAL` and draws in the scheme's new `neutral` colour, not a palette slot. An
  annotation to *Other* is stored with the synthetic index `raw_count` (one past the last data
  sheet row); the remap moves it to the displayed *Other* series or drops it when there is none.
  Like a dangling index after a data edit, it can rebind if rows are added later.
- An arrow anchored to a combined series is unresolvable and left out of the displayed
  annotations, like a category gap that sorting separates; the stored annotation is untouched, so
  lowering the threshold draws it again.
- The UI is a context-menu and sidebar *Format* entry *Combine small segments...* with a small
  dialog (0 = off), one undo step; the command also takes `?other_threshold=5` for tests and
  automation, and a deck specification carries `"other_threshold"`.

## Consequences

- The alternative text of a Mekko chart now describes the displayed series (without the width
  row), matching "what you see"; the CSV export still describes the raw data sheet.
- A new display transformation of series must keep the data-sheet-index contract of primitives,
  label keys, colours, focus and annotations, or remap all of them together.
- `Scheme.neutral` is optional in the scheme JSON; older files fall back to the default grey.
