# 0052. A Sankey chart draws flows as ribbons between layered nodes

- Status: accepted
- Date: 2026-12-23
- Amended: 2026-12-23 (label spike and annotation decisions during implementation; error
  surfacing and same-scale exclusion agreed with the maintainer)
- Builds on: [0003](0003-calc-datasheet.md), [0007](0007-relayout-on-resize.md), [0048](0048-double-click-elements.md)

## Context

Flow diagrams (Sankey) are the first topic of the M31 research plan. A spike on branch
`spike/sankey`, independently reviewed, showed that the layout works with the existing primitives;
the finding on branch `spike/sankey` (`docs/plans/sankey-spike-finding.md`) recommends go with
conditions. Its gate is only partly met: layout and resize are shown, legibility with the real
renderer is not — the spike's SVG drew translucent ribbons and small text, while `lo/render.py`
fills polygons opaquely and the default scheme uses 10 pt.

## Decision

- **A new chart kind `sankey`**, not an option of an existing kind: flows need their own data
  shape and layout. Accepted for implementation, subject to the consequences below.
- **Data sheet: a square matrix.** Rows are sources, columns are targets, the headers name the
  nodes, a cell is the flow (ADR 0003). Validation is strict: duplicate or empty headers, rows
  without a matching column and diagonal cells are refused with a clear message.
- **Refused data:** cycles (the message names the nodes of one cycle), self links, negative and
  non-finite values. Version 1 refuses cycles rather than drawing them backwards.
- **Layout as spiked:** longest-path layers; a link that skips layers runs through invisible lane
  nodes, never behind visible ones; value-weighted barycentre ordering that keeps the ordering
  with the fewest crossings; one global scale found by bisection; ribbons stacked by the rank of
  the nodes they run to, so a resize keeps their order (ADR 0007). Deterministic, but the row
  order of the data influences the node order — accepted and documented.
- **Limits:** 50 nodes, 200 links, a minimum plot width and height (at 12 cm at most 19 nodes per
  layer); beyond that a clear message, like the other layouts.
- **Minimum ribbon thickness 0.3 mm, accepted:** very unequal values are then not proportional.
  The data sheet, the CSV export and the alternative text keep the true values.
- **Labels:** beside the nodes of the first and last layer in side bands that grow with the
  longest name (a chart too narrow for its names is refused); above the nodes of the middle
  layers, plain on the ribbons. The label spike decided the details: the bands are sized by the
  calibrated text metrics of `core/hit.py`, background boxes cut into the ribbons, and rotated
  labels wrap character-wise in the narrow bars. Middle-layer names are not wrapped in version 1.
- **Annotations:** difference arrows compare the node totals (the larger of flowing in and out)
  and run as brackets in lanes below the plot, anchored at the node bottoms — lanes above would
  cross the middle-layer labels. Picking hits the node bars only; the level style and CAGR arrows
  are not offered (a Sankey matrix has no stacked series), and a stored level arrow still draws
  as a bracket.
- **Validation errors surface as an info bar** (milestone plan, 2026-12-23): a malformed matrix
  edit stays stored raw for correction, the chart keeps its last valid drawing, and
  `lo/samescale.py` shows the reason instead of swallowing it. Same-scale groups exclude Sankey
  in version 1: a matrix has no comparable value axis, so `core/samescale.py` refuses it like a
  percent chart.
- **Colour:** a ribbon takes the colour of its source node in version 1; revisitable.
- **Static layout only in version 1**; interactive node dragging stays out (open question of the
  research plan).
- **`Polygon` is extended** before any Sankey code: a transparency (percent, like
  `BUBBLE_TRANSPARENCY` in `lo/render.py`; ribbons at about 45 %) so crossing ribbons stay
  visible, and a `part` field that `tagged()` accepts, so ribbons take part in hit-testing
  (ADR 0048). A double-click opens the data sheet for every element in version 1, a ribbon
  included (milestone plan, 2026-12-23): no new part kind.

## Amendment: readability (2026-12-23)

- **Straighter ribbons:** after the scale is found, sweeps move the nodes of each layer to the
  positions that would straighten their ribbons, keeping order and gaps (weighted isotonic
  regression); lanes of skipping links count more. The order and the structure do not change.
- **Flow values** (`Format.flow_values`, schema 28): inside the target end of each ribbon, hidden
  where the source or target total is the same number or the ribbon is thinner than the text. They
  are movable labels like value labels.
- **Curves** are sampled at 24 steps; 8 showed corners at slide size.
- **Every node is a series** for colours and focus. A matrix that no longer parses gives menus and
  sidebar nothing to measure instead of an exception.

## Alternatives considered

- **An option of an existing chart kind** (like the variants of ADR 0049): no existing kind is
  close, and the matrix data sheet would not fit their category/series grid.
- **Reversing the links of a cycle** (the first spike): misstates the direction and the node
  totals.
- **Drawing skip-layer ribbons behind the nodes:** hidden flows; lanes keep them visible.
- **Stacking ribbons by pixel position:** their order would change with the size; rank stacking
  keeps it.
- **Measured text widths now:** needs the renderer in the loop; version 1 limits and shortens
  instead.
- **A flow element outside the chart model:** would lose state, links, deck specifications and
  annotations.

## Consequences

- `core/primitives.py` and `lo/render.py` change first; then the gate is repeated through the real
  renderer with 10 pt text, skip-layer links and drawing time included (finding, condition 1) —
  done on `spike/sankey`: the gate is met at 10 pt.
- The label spike resolved the label conditions: calibrated metrics size the side bands, and
  middle-layer labels sit plain above their nodes (no boxes, no rotation).
- A new chart kind means model, state with a schema version, layout module, data sheet, gallery
  and menu messages, a parts command, a deck-specification field and tests including `tests/lo`:
  a full milestone plan before implementation, as with every milestone.
- The ordering is a heuristic (33 crossings where 16 were possible in small random graphs);
  swapping neighbours after the sweeps is a cheap later improvement.
- To check by hand once implemented: legibility at 10 pt, very unequal values, 19 nodes per layer
  at 12 cm, the cycle message, a resize with skip-layer links.
