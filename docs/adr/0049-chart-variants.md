# 0049. Gauges, rings, scatter regions and candlesticks are options of existing charts

- Status: accepted
- Date: 2026-12-20
- Builds on: [0018](0018-pie-scatter-butterfly.md), [0025](0025-range-waterfall-variants.md), [0048](0048-double-click-elements.md)

## Context

think-cell has gauges, concentric doughnuts, broken out segments, shaded areas behind scatter charts and
candlesticks. Each is close to a chart we already draw.

## Decision

No new chart kind. Each variant is an optional field of the chart state, so annotations, styles, links and
deck specifications keep working (schema versions 24 to 26).

- **Pie family** (`gauge`, `concentric`, `exploded`): a pie chart is either a pie, a doughnut, a gauge or
  rings. A gauge is a half doughnut without a needle; its middle shows the first value, or the sum if there
  are more than two rows. In rings the first category is the innermost one, and a share that does not fit its
  ring is left out. Breaking out is set per series, like its colour; rings ignore it.
- **Scatter regions** (`regions`): rectangles in data coordinates with a palette entry and a text, behind
  everything else. They are decoration, so they live in the state and a dialog, not in the data sheet. An
  empty edge is open: it ends at the axis, also after the data changed. Regions never widen an axis. The fill
  is a light tint of the palette colour and is not muted by a focus. A grid of regions is made once and then
  consists of single regions.
- **Candlestick** (`candlestick`): an option of the column chart that reads the first four rows by position
  as open, high, low and close. A category with a missing or impossible value is a gap instead of an error:
  an error would leave the old picture standing. The axis is always drawn and does not start at zero, because
  candles have no labels. Annotations measure the close value. It joins no same-scale group.
- The variant is offered only if the data sheet holds such rows. The gallery inserts it, like gauges and
  rings, with sample data (`VARIANT_SAMPLES`).

## Alternatives considered

- **A chart kind per variant:** more entries everywhere and no way to switch an existing chart.
- **Regions as columns of the data sheet:** mixes decoration with data; CSV export and links would carry it.
- **A needle on the gauge:** a second mark for the value the arc already shows.
- **Pie-of-pie:** deferred until users ask; *Other* (ADR 0043) covers most of the need.
- **A football-field chart:** floating bars with a value line already draw it; the README has the recipe.

## Consequences

- A logarithmic axis now also applies to scatter charts (it was ignored), and one that spans less than two
  ticks such as 51 to 63 gets evenly spaced ticks.
- `Line.series` names the series of a whisker for focus muting; it is not a colour.
- To check by hand: the region dialog.
