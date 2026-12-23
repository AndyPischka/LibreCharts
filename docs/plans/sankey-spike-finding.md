# Finding: Sankey spike (M31, topic 1)

- Status: spike done on branch `spike/sankey`, gate **passed**, recommendation: **go** (with conditions)
- Prototype: `spikes/sankey/` (layout, SVG renderer for the visual check, pytest module); not extension code
- Plan: [research-flow-hierarchy-motion.md](research-flow-hierarchy-motion.md), topic 1

## Data format

Flows as `Link(source, target, value)`; the nodes derive from the links in order of first
appearance. `parse_matrix` derives the links from a **square matrix** (row header = source, column
header = target), which fits the Calc data sheet without a second sheet: empty and zero cells
carry no flow, the diagonal is skipped, negative cells are refused. Open for the milestone plan:
where the matrix lives in the data sheet and how duplicate or missing headers behave.

## Algorithm

- **Cycle breaking:** deterministic DFS back-edge reversal. Limitation: a reversed link is drawn
  in its reversed direction, which misrepresents that flow. A real implementation should refuse
  cyclic data or draw backward ribbons.
- **Layering:** longest path; every link runs to a strictly higher layer.
- **Ordering:** value-weighted barycentre, 6 down/up sweeps, keeping the sweep with the fewest
  crossings (counted between adjacent layers; links that skip a layer are not counted). Ties
  break by node index, so the layout is deterministic.
- **Placement:** one global scale (minimum over the layers) so ribbon thicknesses stay comparable
  across layers; node height = max(value · scale, minimum height, ribbon stacks); layers are
  centred vertically. Clamping can overflow a layer; the scale then shrinks and is retried
  (max 10 iterations).
- **Ribbons:** cubic bezier bands with horizontal controls, 8 samples per side (fixed count, so
  the primitive structure is independent of size), stacked at each node in the vertical order of
  the nodes on the other side.
- **Limits:** 50 nodes / 200 links / a minimum plot width; beyond that a "too complex" error.

## Primitive types

Only the **existing** primitives suffice: `Rect` for nodes, `Polygon` for ribbons, `Text` for
labels, and `Rect` with `BACKGROUND` as a box behind middle-layer labels that would otherwise
sit on ribbons. No new primitive type is needed. Open: the colour concept (the prototype colours
by source node), part tagging and hit-testing for double-click editing (ADR 0048), annotations.

## Performance (measured on the dev machine, Windows)

| Case | Layout time |
|---|---|
| Gate example, 24 × 12 cm | 1.3 ms |
| Gate example, 16 × 9 cm | 2.0 ms |
| 50 nodes / 120 links | 15.7 ms |
| 50 nodes / 200 links (maximum) | 35.5 ms |

Interactive resizing is uncritical. The crossing count is quadratic in the links per layer pair;
the limits above keep it bounded.

## Resize and undo behaviour

The layout is a pure function of the links and the size. Tests assert the same primitive
structure and the same node order at different sizes: a resize re-lays out without reordering
(ADR 0007). Undo was not prototyped; a real chart would keep nodes and links in the chart state
like the other kinds, one undo step per data edit. Labels are placed by an **estimated** text
width (character count · constant), not measured text: a very long name in a middle layer can
overflow the chart edge (documented limitation).

## Gate

The 10-node/15-link example renders acceptably at slide size (24 × 12 cm and 16 × 9 cm): side
labels in reserved bands, middle labels above their nodes on background boxes, all legible; the
node order is identical at both sizes. **Gate passed.**

## Recommendation: go, with conditions

1. Refuse cyclic data or draw backward ribbons (the prototype misdraws reversed links).
2. Decide the colour concept and replace the estimated label width with measured text metrics.
3. Write the ADR and a full milestone plan (data sheet, state, persistence, gallery and menu,
   parts/double-click, unit and `tests/lo` tests) before implementation, as with every milestone.
4. Static layout only in v1; interactive node dragging stays out (open question of the plan).

Estimate for a full implementation: **medium** — the layout risk turned out manageable; the work
is the integration (state, persistence, UI), as with the other chart kinds.
