# 0053. One legend for every chart, placed outside the layouts

- Status: accepted
- Date: 2026-12-23
- Builds on: [0014](0014-chart-format.md), [0023](0023-label-placement.md)

## Context

Seven layouts each called a shared `legend()` and reserved a fixed band for it: equal entry widths,
four positions, no look. Scatter charts always drew their group legend at the top, and most other
kinds with meaningful colours had none. Users asked for one place to manage legends.

## Decision

- **`layout_chart` owns the legend** (`core/layout/legend.py`). A legend beside the plot shrinks
  the box the kind's layout gets, and the result is shifted into place; a legend in a corner of
  the plot is drawn over it on a background. Layouts know nothing about legends. Picking and the
  same-scale computation take the same box (`legend.box`).
- **`Format.series_names == "legend"` stays the switch**, so stored charts and copied formats keep
  their meaning. `ChangeFormat?show_legend=` turns it on, and off to what a new chart of the kind
  shows.
- **Look** (`Format`, schema 29): eight positions, alignment, symbol (square, circle, line),
  reverse order, frame, title.
- **Every kind whose colours mean something** has entries; table, funnel and box plot have none.
  A dumbbell chart colours its end points differently while its legend is shown.
- **Sizes come from the text metrics of `core/hit.py`:** rows wrap, a column fits the longest name
  (at most 40 % of the width).
- **Scatter charts** now switch their group legend like the others; new ones and migrated ones
  have it on.

## Alternatives considered

- **Each layout keeps drawing its own:** every new option in a dozen places, and each kind to be
  taught again.
- **Free dragging of the legend:** rejected by the maintainer in favour of four sides and four
  corners, which survive every resize.
- **A separate on/off field beside `series_names`:** two sources of truth for one question.

## Consequences

- A new chart kind gets a legend by adding its entries in `legend.py`.
- The width estimate is not a measurement: a wide theme font may still wrap a name.
- A legend in a corner can cover data; that is the user's choice.
