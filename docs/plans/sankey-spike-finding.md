# Finding: Sankey spike (M31, topic 1)

- Status: spike reviewed and corrected on branch `spike/sankey`; recommendation: **go** (with conditions).
  Gate **met for layout, resize and 10 pt legibility through the real renderer**; label variant
  recommended (calibrated widths, no boxes), contrast in dark schemes open
- ADR: [0052](../adr/0052-sankey-chart.md) (accepted)
- Prototype: `spikes/sankey/` (layout, SVG renderer for the visual check, pytest module); not extension code
- Plan: [research-flow-hierarchy-motion.md](research-flow-hierarchy-motion.md), topic 1

## Data format

Flows as `Link(source, target, value)`; the nodes derive from the links in order of first
appearance. `parse_matrix` derives the links from a **square matrix** (row header = source, column
header = target), which fits the Calc data sheet without a second sheet: empty and zero cells
carry no flow, negative cells are refused.

Open for the milestone plan: where the matrix lives in the data sheet, and its validation.
`parse_matrix` still accepts duplicate headers (they become parallel links), empty names and rows
without a matching column, and it drops values on the diagonal silently. All four should be refused
with a clear message.

## Algorithm

- **Refused data:** cycles (the message names the nodes of one cycle), self links, negative and
  non-finite values. An earlier version reversed one link of a cycle; that misstated not only its
  direction but also the totals of its nodes (A → B → C → A with 5 each showed "A 10").
- **Layering:** longest path; every link runs to a strictly higher layer.
- **Lanes:** a link that skips layers gets an invisible node in every layer it passes. Its ribbon
  runs between the visible nodes and never behind them, and it counts in the ordering.
- **Ordering:** value-weighted barycentre, 6 down/up sweeps, keeping the ordering with the fewest
  crossings. Ties break by node index, so the layout is deterministic.
- **Placement:** one global scale so ribbon thicknesses stay comparable across layers: the largest
  at which every layer fits, minimum heights and gaps included (bisection). If the minimum heights
  alone do not fit, the layout refuses the size. Layers are centred vertically.
- **Ribbons:** cubic bezier bands with horizontal controls, 8 samples per side and layer step,
  stacked at each node by the rank of the nodes they run to. The rank, unlike the position used
  before, does not depend on the size.

## Limits

- 50 nodes, 200 links, a minimum plot width, and the height: at 12 cm at most **19 nodes per layer**
  fit. The gate example needs about 2 cm. These errors depend on the size, like "chart area too
  small" in the other layouts.
- Lanes need height too. In random graphs of 50 nodes in five layers at 24 × 12 cm, 80 adjacent links
  plus 20 that skip layers always fitted, plus 40 fitted in 16 of 20 graphs, plus 80 never.
- Flows below the minimum thickness (0.3 mm) are drawn at it, so very unequal values are not
  proportional: 1 and 100 next to 1,000,000 look the same. The ADR must accept or mark this.
- The ordering is a heuristic: 33 crossings where 16 were possible, summed over 51 small random
  graphs without skipping links. Swapping neighbours after the sweeps would be a cheap improvement.
- The order of the rows matters: shuffling the gate example gave another node order in 36 of 50
  cases. Deterministic, but the ADR should say whether that is wanted.

## Primitive types

`Rect` for nodes, `Polygon` for ribbons, `Text` for labels, and `Rect` with `BACKGROUND` behind
middle-layer labels. No new primitive type is needed, but **`Polygon` must be extended**:

- **Transparency:** `lo/render.py` fills polygons opaquely (only `Bubble` is translucent), so
  crossing ribbons would hide each other. The spike's SVG draws them at 45 % opacity.
- **Double-click editing (ADR 0048):** `Polygon` has no `part` field and `tagged()` skips it.

Open: the colour concept (the prototype colours by source node) and annotations.

## Performance (measured on the dev machine, Windows)

| Case | Time |
|---|---|
| Gate example, 24 × 12 cm and 16 × 9 cm | 1.5 ms |
| Gate example with two links that skip layers | 2-4 ms |
| 50 nodes / 120 links, five layers | 10 ms |
| 50 nodes / 200 links (maximum), five layers | 15 ms |
| 50 layers / 193 links, many skipping (artificial extreme, 60 cm high) | 340 ms |
| Gate example through `lo/render.py`, full draw of 40 primitives | 539 ms |
| Gate example with skip links through `lo/render.py`, 42 primitives | 203 ms |

This is the **layout only** for the first rows; the last two are full draws of new shapes through
the real renderer (the first includes warm-up). Redraws update existing shapes in place and write
only what changed, so a resize costs less. Drawing was otherwise not measured: the maximum is 330
shapes, against 40 in the gate example. The earlier numbers for 50 nodes are withdrawn: the graph
of the performance test did not fit into the chart, which went unnoticed.

## Resize and undo behaviour

The layout is a pure function of the links and the size. Tests assert, on the gate example and on
100 random graphs, the same primitive structure, node order and ribbon order at 24 × 12 cm and
16 × 9 cm (ADR 0007). Undo was not prototyped; a real chart would keep nodes and links in the chart
state like the other kinds, one undo step per data edit.

## Labels

Values use `format_value` like the other charts. The label spike
(`spikes/sankey/label_variants.py`, rendered through `lo/render.py` at 10 pt, PNGs in
`spikes/sankey/out/lo_labels_*.png`) compared three variants and recommends **calibrated widths
and no background boxes**:

- **Calibrated widths solve the wrapping.** The metrics of `core/hit.py` (0.6 per point and
  character, 1.25 per point line height) make every name fit on one line; the flat estimate of
  the first spike was a quarter too narrow. The layout takes the character width as a parameter
  (`char_width`), because the side bands grow with it.
- **No boxes (`plain`) beats boxes (`boxed`).** Dark text on the 45 % translucent ribbons stays
  readable, and no white patch cuts into a flow. Boxes are rejected.
- **Rotated in-bar labels are a no-go**: the renderer wraps rotated text inside the narrow bar
  ("El/ect/rici/ty"), and the primitive set has no switch for wrapping.

Open for the milestone plan: the contrast of plain labels over ribbons in dark colour schemes
(the renderer picks the text colour from the scheme, not from the ribbon below), and measured
text widths should the estimate ever prove too rough.

## Gate

| Requirement | Result |
|---|---|
| 10 nodes / 15 links laid out at slide size | met, also with two extra links that skip layers |
| Resizes without reordering | met, nodes and ribbons |
| Labels legible | **met at 10 pt through `lo/render.py`**: all labels readable, ribbons translucent, crossings visible; with the calibrated widths and no boxes of the label spike (see Labels) |

## Recommendation: go, with conditions

Nothing found speaks against a Sankey made of native shapes. Before the milestone plan is accepted:

1. **Done** (branch `feat/polygon-transparency`, gate module `tests/lo/test_sankey_gate.py`):
   `Polygon` has a transparency and a part field, and the gate was repeated through `lo/render.py`
   at 10 pt with skip links; drawing times above.
2. **Spiked, recommended** (see Labels): calibrated widths (the `core/hit.py` metrics) and middle
   labels without background boxes. Implement in the milestone plan and check the contrast in
   dark colour schemes.

For the ADR and the milestone plan:

3. Decide the colour concept, cyclic data (v1: refused), the minimum thickness and the row order.
4. Validate the matrix strictly.
5. Write a full milestone plan (data sheet, state, persistence, gallery and menu,
   parts/double-click, unit and `tests/lo` tests) before implementation, as with every milestone.
6. Static layout only in v1; interactive node dragging stays out (open question of the plan).

Estimate for a full implementation: **medium to high**. The layout risk is manageable, but renderer
and labels need work besides the usual integration (state, persistence, UI).
