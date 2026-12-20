# 0048. A double-click edits the chart element under the mouse

- Status: accepted
- Date: 2026-12-19
- Builds on: [0010](0010-annotations.md), [0023](0023-label-placement.md)

## Context

A double-click always opened the data sheet. Editing a value line, an axis or a label took a menu.
Impress does not tell an extension which shape is under the mouse, and it enters the group when a
double-click reaches it.

## Decision

- **Position:** the press is swallowed as before and its pixels are converted to the slide, as ADR 0010
  (amended) describes: relative to `event.Source`, with `ViewOffset`, and a scale checked against the
  zoom. Nothing is clicked, entered or selected.
- **Element:** `core/hit.py` searches the chart's layout, not its shapes, so charts drawn by older
  versions work and saved documents do not change. Texts win over lines, lines over areas. A text
  counts where its letters are (estimated), thin lines have a tolerance of 4 px.
- **Meaning:** the layouts tag value lines, group brackets, axis breaks, trendlines, the source line and
  notes with a `Part`; labels are known by their key, axes by their role. Indices are those of the
  stored state, also when sorting hides an annotation (`sorting.remap_sources`).
- **Command** (`core/parts.py`):

| Clicked | Opens |
|---|---|
| Total, value label outside a shape | label text (`EditLabel`) |
| Value line, group bracket, trendline, axis break, axis, source line, note | its own dialog |
| Value inside its bar or segment, bar, category, series name, arrow, anything else | data sheet |

- A value inside its bar opens the data sheet because it sits where one clicks to get at the data. Its
  label dialog stays in the menu.
- Any error, a rotated chart or an unknown position opens the data sheet. During pick mode, a label pick
  and *Move labels* the handler stays out of the way.
- `EditLabel` and `EditNote` fill in the current text. An unchanged label text changes nothing:
  as a custom text it would no longer follow the data.

## Alternatives considered

- **Enter the group and repeat the click** so that Impress finds the shape: slower, changes the
  selection, and could count as the third click of a triple-click.
- **Tags in the shape names:** needs a redraw of old charts and changes documents.
- **A setting for "always the data sheet":** only if users ask for it.

## Consequences

- A layout that draws a new editable element must tag it and give it a command in `core/parts.py`.
- Measured with simulated clicks on Windows only. To check by hand, with a real mouse: each row of the
  table; zoom 50 to 200 %; a display scaling other than 100 % and two monitors; moving the mouse during
  the double-click; Linux (X11 and Wayland).
