# Review briefing: Sankey spike (M31, topic 1)

Please review the Sankey research spike before an ADR is written. The spike decides whether a
Sankey chart is feasible with the existing primitive set; its finding recommends "go".

- Branch: `spike/sankey` (prototype, deliberately **not** extension code)
- Files to review:
  - `spikes/sankey/sankey.py` – the layout (the core of the review)
  - `spikes/sankey/test_sankey.py` – the invariant tests
  - `docs/plans/sankey-spike-finding.md` – the claims to verify
  - `spikes/sankey/svg.py`, `spikes/sankey/render.py` – only peripherally (visual check tooling)
- Context: [docs/plans/research-flow-hierarchy-motion.md](../../docs/plans/research-flow-hierarchy-motion.md),
  topic 1; project invariants in `ARCHITECTURE.md` and `AGENTS.md` (native shapes, `core/` without
  UNO, layout as a pure function, primitive structure independent of size (ADR 0007), deterministic
  output, one undo step).

Run it yourself:

```
uv run pytest spikes/sankey -o addopts=""
PYTHONPATH=src uv run python -m spikes.sankey.render /tmp/sankey-out   # SVG + PNG via LibreOffice
```

## Questions

1. **Algorithm correctness** (`sankey.py`): longest-path layering, DFS back-edge cycle breaking,
   value-weighted barycentre ordering with best-crossing-keep, global scale and clamping fallback,
   ribbon stacking and bezier sampling. Look for correctness bugs, non-determinism and edge cases:
   duplicate links between the same pair, links that skip a layer, nodes with only incoming or only
   outgoing flow, a two-layer graph, very unequal flow values.
2. **Verify the finding's claims**: is the gate assessment (legible at slide size, stable order on
   resize) justified? Are the performance numbers plausible? Is any limitation missing that would
   change the go/no-go recommendation?
3. **Project fit**: does the layout honour ADR 0007 (same primitive structure at every size) and
   use only the existing primitives? Would it integrate into `core/layout/` later without breaking
   the invariants?
4. **Known weak spots** (check these specifically):
   - `crossings()` counts only links between *adjacent* layers; skip-layer links are ignored.
   - Barycentre sweeps can oscillate between down and up passes (mitigated by keeping the best).
   - Label width is estimated (character count × constant), not measured; `MIN_RIBBON` clamping
     distorts proportionality for tiny flows.
   - Reversed (cycle-broken) links are drawn in the reversed direction.
   - `parse_matrix` does not check for duplicate headers.

## Out of scope

Style and lint (ruff enforces those), the colour concept, UI/persistence design – those are
decisions for the ADR and the milestone plan, not for this review.

## Expected output

A prioritized list of findings (bug / risk / question), each with `file:line` and a concrete
suggestion, plus an explicit verdict: does any finding change the **go** recommendation in
`docs/plans/sankey-spike-finding.md`?
