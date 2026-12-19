# 0040. Colour-blindness simulation

- Status: accepted
- Date: 2026-11-20
- Amended: 2026-12-19 (the simulation no longer replaces the scheme)

## Context

Patterns (ADR 0030) make charts readable without colour, but reviewers also want to see a deck as a
colour-blind reader sees it. A simulation must not require new rendering paths.

## Decision

- **`core/colorblind.py`** applies a 3x3 channel matrix for deuteranopia, protanopia and tritanopia
  to every colour of a scheme.
- The command `SimulateColorblind?kind=...` stores the kind in a document property of its own and
  redraws every chart as one undo step; `kind=off` ends the simulation. The stored scheme never
  changes: `scheme.look` applies the simulation when charts are drawn, so saving a scheme, the
  palette dialog and the design check see the real colours.
- The simulation is a review tool. While it is on, an info bar says so and offers to end it, also
  after the presentation was saved and reopened (`lo/simulation.py`).
- It covers charts only. Harvey balls, check marks, graphics and the agenda are not redrawn when the
  scheme changes and keep their real colours.

The first version replaced the stored scheme with the simulated one. Undo was the only way back, so
saving and closing the document lost the real colours.

## Consequences

The palette editor and a per-element alternative-text pass remain open; elements already carry a
title and description from M30's first step.
