# Sankey chart kind (M31, topic 1)

- Status: **agreed with the maintainer on 2026-12-23** (decisions below); implementation starts on a
  feature branch from `main` with `feat/polygon-transparency` cherry-picked
- Milestone: M31 topic 1, first implementation after [ADR 0052](../adr/0052-sankey-chart.md)
- Builds on: ADR 0052 (decisions), ADR 0003 (data sheet), ADR 0007 (layout invariants), ADR 0048
  (double-click), the spike on branch `spike/sankey` with its
  finding (`docs/plans/sankey-spike-finding.md` there) and the label spike
- Complexity: high — a new chart kind end to end

## Goal

Add a **Sankey** chart kind: flows as translucent ribbons between layered nodes, data as a square
matrix in the Calc data sheet, and **difference arrows between nodes** as annotations. The spike
proved layout, resize and 10 pt legibility through the real renderer; the label spike recommends
calibrated text metrics and middle labels without background boxes. All decisions of ADR 0052
apply; this plan only says how they are implemented.

## Data sheet and data model

- **Matrix sheet:** (N+1) × (N+1) cells — A1 a corner label ("Source \ Target"), row headers are
  sources, column headers are targets, a cell is the flow. Headers are data (node identities),
  unlike the fixed-column sheets of scatter/Gantt.
- **State:** the existing `cells`/`values` grids carry the matrix; **no new persisted fields**.
  Schema 26 → 27 with a no-op migration, **agreed to bump now** with a release note (like Gantt
  v9→v10). Note: older builds refuse all v27 states, not only Sankey ones.
- **Parser:** new pure `core/sankey.py`, dispatched from `core/layout/chart.py` like scatter/Gantt.
  It derives `SankeyData(nodes, flows)`; a flow is `Flow(source, target, value, row, column)` —
  not `Link`, which `core/model.py` already uses for external data links.
- **Strict validation** (the `BoxError`/`BulletError` pattern) with en+de message keys:
  - squareness after trimming only wholly blank trailing rows/columns; 2…50 nodes;
  - headers non-empty, unique, and row/column header sequences identical (same order), so the
    diagonal is unambiguous;
  - blank or zero = no flow; positive finite = flow; negative = error; raw non-empty with an
    evaluated `None` = error (non-numeric or formula error), never silently an empty cell;
  - a positive diagonal cell = self-link error naming node and cell;
  - a declared node without any incident flow = error (strict v1);
  - cycles = error naming one concrete cycle path; edges are never reversed;
  - at least one flow, at most 200.
- **Error surfacing** (**agreed: info bar**): `lo/samescale.py` currently swallows `ValueError`
  from `layout_chart` and keeps the last drawing. Catch `SankeyError` specifically, keep the raw
  edit for correction, and show the message as an info bar via `ui.show_info`/`ui.when_ready`, as
  other messages do.
- **Sample:** `SAMPLES["sankey"]` via `state_from_table` with a small acyclic, conservation-
  balanced example (e.g. Coal → Electricity → Industry/Households → Losses). Node names must stay
  free of number-like text (`60+`, `1/2`, `10%` — Calc coerces them). Caveat:
  `tests/lo/test_datasheet.py` edits cell B2 blindly, which is the forbidden diagonal in a matrix —
  parameterize a valid cell for Sankey.
- **Guide:** a `guide_sankey` message explains rows/columns in the data sheet info bar
  (`core/sheetguide.py`).

## Layout

- New `core/layout/sankey.py`, ported from the spike (`spikes/sankey/sankey.py` on
  `spike/sankey`): longest-path layers, lanes for links that skip layers, value-weighted
  barycentre ordering keeping the ordering with the fewest crossings, one global scale found by
  bisection, ribbons stacked by the rank of their opposite nodes (resize-stable).
- Primitives: `Rect` nodes, `Polygon` ribbons with `transparency = 45` (the ADR 0052 extension,
  branch `feat/polygon-transparency`), `Text` labels. No new primitive type.
- **Labels** (label spike recommendation): the calibrated metrics of `core/hit.py` (0.6 per point
  and character, 1.25 per point line height); side bands for the first and last layer; middle
  labels above the node **without** background boxes; `TOP_BAND` sized for a calibrated line.
  Open: contrast of plain labels over ribbons in dark colour schemes.
- **Limits:** 50 nodes, 200 flows, minimum plot width, at most 19 nodes per layer at 12 cm height;
  clear messages like the other layouts. Minimum ribbon thickness 0.3 mm (ADR 0052); true values
  stay in the sheet, CSV export and alternative text.
- **Colour:** a ribbon takes the colour of its source node (ADR 0052, v1).
- Invariants: pure function of data and size, same primitive structure at every size,
  deterministic, resize without reordering — the spike's tests are ported.

## Annotations (agreed: included in v1)

Difference arrows between two nodes, as the think-cell feature list asks for flows:

- **Scope v1:** `difference` arrows only, bracket style, measuring the **node totals** (the node
  value = max of its in/out sums, as the layout computes them). Percent label relative to the
  start node, absolute as the existing `LabelMode`. Level style and CAGR stay deferred (open
  question below).
- **State:** the existing `Annotation` — `start`/`end` are **node indices** in header order,
  `series` unused. Dangling indices after a matrix edit are simply not drawn (existing
  convention). `SUPPORTED` in `core/annotations.py` gains `"sankey": {"difference"}`; the count
  check there must use the **node count** for Sankey, not `data.categories`.
- **Placing:** pick mode as existing — `core/picking.py` `target_at` gains a `sankey` branch that
  returns the node under the click (hit-tested against the layout's node rects); the existing
  `PickSession` and the `org.librecharts:AddAnnotation?kind=difference` command are reused, menu
  and context entries follow `SUPPORTED`.
- **Drawing:** a bracket arrow in a lane above the plot between the two nodes' x-centres (nodes
  may sit in different layers), label with the difference of the totals; one undo step. The arrow
  follows the nodes on resize and data edits like on the other kinds.
- **Tests:** `core/` arrow geometry, percent/absolute, dangling indices; `tests/lo/` pick two
  nodes, one undo step, ODP/PPTX reload.

## State, options, persistence

- `ChartKind` += `"sankey"`; `SCHEMA_VERSION` 26 → 27 with a no-op migration and tests
  (round-trip, migration chain, newer-version rejection).
- `formats.supports` decisions: value axis **no**, gridlines **no**, series names/legend **no**
  (node labels instead), number format **yes**, font size **yes**, patterns **yes**; grouping and
  sort stay at their defaults. Same-scale groups: **excluded** (agreed proposal — flows of
  different charts are not comparable). Annotations: **difference arrows between nodes included**
  (agreed, see the Annotations section above).
- Persistence as usual (state JSON in the document property); ODP/PPTX round-trip tests. Alternative
  text describes nodes and flows (`core/alttext.py`); CSV export writes the matrix
  (`core/csvexport.py`). Data links work kind-agnostically through the cached grids — verify with a
  test; the linked sheet stays read-only.

## UI

- **Insert command** `InsertSankeyChart`: dispatch in `extension/entry.py`, handler in `lo/chart.py`
  (`new_state` via `SAMPLES`), menu entry in `extension/Addons.xcu` (ADR 0042: same-length node
  names per level; titles en+de through an `ADDON_KEYS` message key). Placement within the grouped
  menu: open question below.
- **Gallery:** messages `gallery_hint_sankey` and `gallery_keywords_sankey` (en+de in
  `core/messages.py`, then `uv run poe locales`), preview `extension/images/previews/sankey.png`
  via `uv run python scripts/make_previews.py`. `tests/core/test_gallery.py` parametrizes over
  `SAMPLES`, so the new kind needs all three or those tests fail.
- **Sidebar/context menu:** only the supported options appear (number format, font size, patterns);
  no axes, legend, variant or sort sections.
- **Double-click** (ADR 0048, ADR 0052, **agreed**): in v1 a click on a ribbon, node or label
  opens the **data sheet** — a ribbon is data. No new `PartKind`; the `Polygon.part` field stays
  unused until a command exists (ADR 0048 consequence).
- **Keyboard:** no new default shortcut in v1 (the gallery shortcut covers insertion).
- **Deck specification:** `"kind": "sankey"` with the matrix as its data table
  (`state_from_table`); `core/deck.py` validates the kind against `ChartKind` automatically.
  Round-trip test through `core/deck_export.py`; README *Automate* section documents the field.

## Affected modules

| Area | Modules |
|---|---|
| Data/model | `core/model.py` (ChartKind, SCHEMA_VERSION), `core/state_io.py` (migration), `core/sankey.py` (new parser), `core/datasheet.py` (SAMPLES), `core/sheetguide.py` |
| Layout | `core/layout/sankey.py` (new), `core/layout/chart.py` (dispatch), `core/primitives.py` + `lo/render.py` (already on `feat/polygon-transparency`) |
| Options/output | `core/format.py` (supports matrix), `core/alttext.py`, `core/csvexport.py` |
| Annotations | `core/annotations.py` (SUPPORTED, node-count check), `core/picking.py` (sankey target), `core/layout/sankey.py` (arrow lanes) |
| lo/UI | `lo/chart.py`, `lo/datasheet.py` (error surfacing), `lo/samescale.py` (SankeyError), `extension/entry.py`, `extension/Addons.xcu`, `extension/images/previews/sankey.png` |
| Texts | `core/messages.py` (gallery hint/keywords, guide, error keys, menu title), `core/locales/*` via `uv run poe locales` |
| Automation | `core/deck.py`, `core/deck_export.py`, README *Automate* |
| Tests | `tests/core/test_sankey.py` (new), `tests/core/test_state_io.py`, `tests/core/test_gallery.py`, `tests/core/test_layout_chart.py` (SAMPLES-driven), `tests/lo/test_sankey.py` (new), `tests/lo/test_datasheet.py` (B2 caveat) |

## Test strategy

- `core/`: every validation rule and its message key; layout invariants (structure across sizes,
  determinism, resize order — ported from the spike); label metrics; JSON round-trip and
  migration; gallery messages present; deck-spec round-trip.
- `tests/lo/`: insert from menu and gallery; edit matrix cells (a valid cell, not the B2
  diagonal); the error messages for negative flow, diagonal flow, cycle, mismatched headers; one
  undo step per edit; ODP/PPTX reload; CSV export; alternative text; deck build with a Sankey
  spec; pick two nodes for a difference arrow, one undo step, reload.
- Visual: repeat the renderer gate with the production layout (10 pt, plain labels) — the spike's
  gate module pattern (`tests/lo/test_sankey_gate.py` on `spike/sankey`).
- `uv run poe check` and `uv run poe test-lo` green; `core/` coverage stays ≥ 90 %.

## Decisions agreed with the maintainer (2026-12-23)

1. Double-click opens the data sheet for everything in v1; no new `PartKind`.
2. Annotations **included** in v1: difference arrows between nodes (section above).
3. Matrix validation **strict**: identical row/column header sequences, isolated declared nodes
   refused.
4. Schema bump 26 → 27 **now**, with a release note about older builds.
5. Validation errors surface as an **info bar**, the raw edit stays for correction.
6. Same-scale groups exclude Sankey (proposal, not objected).

## Still open (minor, decidable during implementation)

- Menu placement of *Insert Sankey chart* within the grouped menu (proposal: with the other
  insert commands).
- Level-style and CAGR arrows on Sankey: deferred past v1.
- Contrast of plain labels over ribbons in dark colour schemes (from the label spike).

## Out of scope

Interactive node dragging, backward ribbons/cycles, measured text widths, per-ribbon colour
editing, level-style and CAGR arrows on Sankey, further M31 topics (treemap, maps, small
multiples, animation, diagnostics).

## Definition of done

- `uv run poe check` and `uv run poe test-lo` green; `core/` coverage ≥ 90 %.
- Docs: CHANGELOG entry, README (feature list, gallery, *Automate*), ROADMAP (M31 topic 1),
  glossary terms (node, flow, ribbon) if new; ADR 0052 amended if any open question is decided
  differently than proposed.
- After implementation this plan is deleted; lasting decisions move into ADR 0052 (amended) or a
  new ADR first.
