# M37-M40: Usability

- Status: draft, to be agreed
- Milestones: M37 to M40, each shipped on its own
- Builds on: ADR 0010 (pick mode), 0011 and 0041 (sidebar), 0012 (chart options), 0016 (colour
  schemes), 0031 (translations), 0037 (templates), 0040 (colour-blindness simulation), 0042 (menu and
  messages, the result of M36)

## Goal

LibreCharts has most of the features of its models, but they are hard to find and cost clicks. This
plan adds no chart features. It makes the existing ones easier to reach and quicker to use.

| | Milestone | Content | Size | Depends on |
|---|---|---|---|---|
| M37 | Sidebar controls | Lists, checkboxes, colour swatches and collapsible sections; the options that are missing today | L | - |
| M38 | Insert and data sheet | Fill an empty placeholder, avoid overlaps, open the data sheet; guidance in the data sheet | M | - |
| M39 | Double-click on chart elements | Edit a label, value line or axis where it is | M, after a spike | - |
| M40 | Shortcuts and chart gallery | Default shortcuts; one searchable dialog for charts and templates | M | - |

Sizes use the scale of [thinkcell-feature-list.md](../thinkcell-feature-list.md).

The order is a judgement from reading the code, not from user data. Before M37 starts, watch two or
three people build a real slide and adjust the order if they get stuck elsewhere.

## M37: Sidebar controls

Axes, trendlines, series colours, font size, legend position and setting a focus are missing from
the sidebar. What is there is a column of buttons, also for options that are a state, not an action.

### Content model (`core/panel.py`)

Replace the tuples of buttons by sections of typed controls, still plain data:

| Control | Used for |
|---|---|
| `Button` | actions (edit data, export) |
| `Choice` (list box) | variant, sorting, series names, legend position, font size, scheme, simulation |
| `Toggle` (checkbox) | axis, gridlines, markers, patterns, interpolation, Pareto, focus per series |
| `Swatches` | series colours: pick the series, then the colour |
| `Section` | heading with collapsed state |

- Charts deck: *Insert*, *Data*, *Chart*, *Format*, *Axes and trends*, *Labels and focus*,
  *Annotations*. The insert section opens when no chart is selected; chart sections show only with a
  chart.
- Collapsed sections are remembered per user in the extension settings (`Config.xcs`).
- Each colour has its palette number as tooltip and accessible name. The context menu keeps
  *Colour 1* and so on, with a small colour image if the spike below shows that works.

### Drawing (`lo/sidebar.py`)

- Today every change removes and recreates all controls. With lists and checkboxes that loses the
  keyboard focus and flickers. Update controls in place when the structure is unchanged, and rebuild
  only when it changed.
- Setting a control from code must not dispatch its command again (guard like `_syncing` in
  `lo/datasheet.py`).
- Refreshes stay coalesced in one `AsyncCallback`.

### Spike first

1. Do buttons show a background colour on Windows and GTK, or do swatches need generated images?
2. Does a context menu entry (`ActionTrigger`) show an image passed as a bitmap?
3. Does a list box in the sidebar dispatch on every arrow key, and does that need a delay?

Result: a new ADR that amends 0011 and 0041.

## M38: Insert and data sheet

### Where a new chart goes

New charts always land in the middle of the slide at 60 % of its size, also on top of each other.

- New pure function in `core/placement.py`. Input: slide size, boxes of the shapes, empty
  placeholders, selected placeholder. Output: the box for the new chart.
- Order: the selected empty placeholder, else the largest empty content placeholder, else the centre
  as today. If a chart already has that position, shift the new one.
- Title, subtitle, footer, date and slide number placeholders are never used.
- Applies to charts, tables, matrices, templates and charts from the clipboard, not to the deck
  build, which has its own placeholders.
- **Spike:** removing the placeholder and inserting the chart must be one undo step, and undo must
  bring back a working placeholder. Shapes removed and added again through the API can lose
  properties (AGENTS.md). If no way is reliable, use the placeholder's box and leave it in place.

### Open the data sheet after inserting

- New setting `OpenDataOnInsert`, with a checkbox in the sidebar's *Insert* section.
- Only for commands in a visible window; never for hidden documents, the macro API or a deck build.

### Guidance in the data sheet

- `core/sheetguide.py` describes each chart kind: header rows and columns, meaning of the columns,
  and one or two sentences on special cells (waterfall totals, Gantt milestones and phases, box plot
  columns, bullet target).
- `lo/datasheet.py` formats the header cells, sets column widths, freezes the header and shows the
  hint in an info bar that can be closed. A linked data sheet keeps its existing bar.
- The sheet is never saved, so the formatting does not reach the chart state.
- **Risk:** formatted empty cells may extend the used area that is read back. A test must show that
  opening a sheet leaves the stored cells unchanged for every chart kind.

## M39: Double-click on chart elements

A double-click on a chart always opens the data. It should open what was clicked:

| Clicked | Opens |
|---|---|
| Value, total or category label | Label text dialog |
| Value line, axis break, group bracket | The dialog that changes it |
| Axis number or axis title | Axis dialog |
| Anything else | Data sheet, as today |

**Spike first, it decides whether M39 happens.** Mouse positions cannot be mapped to the slide
reliably (ADR 0010), so Impress has to say which shape was hit:

- *Option A:* let the second press through, so that Impress enters the group, then read the
  selected child.
- *Option B:* enter the group, read the selection after the next click (this is pick mode and costs
  one more click).

Go ahead only if option A finds the right shape at several zoom levels, does not start text editing
and leaves the double-click on bars as fast as today. Otherwise drop M39 and record why in ADR 0010.

Labels already carry a key in their shape name. Axis numbers and annotations do not: primitives
get a source tag that the renderer writes in the same way. The number and order of the primitives
must stay the same, or older undo steps stop working.

## M40: Shortcuts and chart gallery

### Shortcuts

None are defined today. Ship defaults for *Edit chart data*, *Copy chart format*, *Apply chart
format*, *Same scale* and *Update all links*, limited to Impress.

- **Spike:** ship `Accelerators.xcu` in the extension; check that it works on 25.8, that a user's own
  shortcut wins, and that uninstalling removes it.
- Do not use Ctrl+Alt: on German and many other Windows keyboards that is AltGr.
- If the spike fails, document how to assign the commands under *Tools > Customize*.

### Chart gallery

- One dialog *Insert chart...* with a larger preview, name and one line on when to use the chart,
  the user's templates, and a search field.
- Filtering and contents live in `core/gallery.py`; previews come from `scripts/make_icons.py`.
- It becomes the first entry of *Insert chart* and a toolbar button. The direct commands stay.
- Uses and extends the picker `lo/listdialog.py`.

## Affected modules

| Area | Modules |
|---|---|
| Shortcuts, settings | `Config.xcs`, new `Accelerators.xcu`, `scripts/build_oxt.py` |
| Sidebar | `core/panel.py`, `lo/sidebar.py` |
| Insert, data sheet | new `core/placement.py` and `core/sheetguide.py`, `lo/chart.py`, `lo/datasheet.py` |
| Double-click | `core/primitives.py`, `core/layout/*`, `lo/render.py`, `lo/doubleclick.py` |
| Gallery | new `core/gallery.py`, general picker from `lo/listdialog.py` |
| Strings | `core/messages.py` (English and German), then `uv run poe locales` |

## Test strategy

- `core/`: panel contents per chart kind and selection, placement rules, sheet guide for every kind,
  gallery search.
- `tests/lo/`: insert into a placeholder with undo and redo;
  opening a data sheet leaves the state unchanged; panel controls show and change the state.
- By hand on Windows and Linux: sidebar look and keyboard use, high contrast, info bar timing,
  dialogs, shortcuts. Headless LibreOffice cannot show these.
- Each milestone: `uv run poe check`, `uv run poe test-lo`, and the docs listed in AGENTS.md.

## Open questions

1. **Order against M33-M35.** Proposal: M33 next, with M37 to M40 after it.
2. **Data sheet opens after inserting: on or off by default?** Proposal: on, as in think-cell. It
   changes what existing users are used to, so it belongs in the changelog.
3. **How many shortcuts, and which keys?** Proposal: only the five above; pick the keys after the
   spike.
4. **Toolbar.** Keep ten insert buttons, or replace them with the gallery button in M40? Proposal:
   keep them until the gallery has been used for one release.

## Out of scope

- A tab in the Notebookbar: extensions cannot add one.
- Live preview while hovering over an option.
- Handles on the slide to drag annotations or axis limits.
