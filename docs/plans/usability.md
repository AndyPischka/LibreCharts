# M36-M40: Usability

- Status: draft, to be agreed
- Milestones: M36 to M40, each shipped on its own
- Builds on: ADR 0010 (pick mode), 0011 and 0041 (sidebar), 0012 (chart options), 0016 (colour
  schemes), 0031 (translations), 0037 (templates), 0040 (colour-blindness simulation)

## Goal

LibreCharts has most of the features of its models, but they are hard to find and cost clicks. This
plan adds no chart features. It makes the existing ones easier to reach and quicker to use.

| | Milestone | Content | Size | Depends on |
|---|---|---|---|---|
| M36 | Menu and messages | Grouped menu; info bar instead of message boxes; template list; simulation as a switch | M | - |
| M37 | Sidebar controls | Lists, checkboxes, colour swatches and collapsible sections; the options that are missing today | L | M36 (messages) |
| M38 | Insert and data sheet | Fill an empty placeholder, avoid overlaps, open the data sheet; guidance in the data sheet | M | M36 (messages) |
| M39 | Double-click on chart elements | Edit a label, value line or axis where it is | M, after a spike | - |
| M40 | Shortcuts and chart gallery | Default shortcuts; one searchable dialog for charts and templates | M | M36 (picker) |

Sizes use the scale of [thinkcell-feature-list.md](../thinkcell-feature-list.md).

The order is a judgement from reading the code, not from user data. Before M37 starts, watch two or
three people build a real slide and adjust the order if they get stuck elsewhere.

## M36: Menu and messages

### Grouped menu

Today `Addons.xcu` holds 49 menu entries in one flat list without separators. At the same time
commands such as *Add value line*, *Axes*, *Insert template* and the deck audit are missing from the
menu and exist only in the sidebar or the context menu.

- Top level: *Edit chart data*, separator, then the submenus *Insert chart*, *Insert element*,
  *Data*, *Format*, *Annotations*, *Arrange*, *Agenda* and *Document*.
- Every command that works without further arguments gets an entry in its group. Commands for single
  series, labels or annotations stay in the context menu and the sidebar.
- The toolbar keeps its entries and gets separators between its groups.
- Command URLs do not change, so macros and customised toolbars keep working.
- **Translation build:** `scripts/build_oxt.py` finds titles by command URL in innermost nodes. A
  submenu has no URL, so its title would stay English in French, Spanish and Italian. Add a
  `ADDON_GROUPS` table (node name to message key) and handle it in `localized_addons` and
  `tests/test_ui_strings.py`.

### Info bar instead of message boxes

`lo/commands.py` reports nearly everything with a modal box, also success ("Chart format copied").

- New `ui.notify(ctx, frame, message, kind)`: one LibreCharts info bar per window, replaced by the
  next message. Success messages disappear after some seconds, hints and errors stay until closed.
- Use it for success, for "select a chart first" and for "not available for this chart type".
- Keep a box for questions (`ui.ask`) and for long reports (design check, link update with errors).
- Without a visible window the message is printed, as `ui.tell` does today. If the info bar cannot
  be created, fall back to the box: a message must never get lost.
- It must not replace the bars of pick mode, *Move labels* and changed links: own identifier.

### Template list

*Insert template...* asks for the name as free text. Turn `lo/icondialog.py` into a general list
picker and use it for icons and templates. Without templates, say how to save one. The command
argument `name=` keeps working.

### Colour-blindness simulation as a switch

The simulation replaces the stored scheme (ADR 0040), so the real colours are lost if the user saves
and closes the document.

- Keep the scheme unchanged and store the kind in a document property of its own. A new
  `scheme.drawn(doc)` returns the simulated scheme. Everything that draws uses it: charts through
  `scheme.look`, and also slide elements and the agenda, which call `scheme.load` directly today.
- `SaveScheme`, the palette dialog and the sidebar's scheme name keep reading the real scheme.
- The design check compares the colours on the slides, so it would report every chart while the
  simulation is on. It says so and offers to end the simulation first.
- The sidebar offers *Off* and all three kinds; today it offers only deuteranopia.
- While active, an info bar with *End simulation* is shown, also after reopening the document.
- Amends ADR 0040.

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
- Uses and extends the picker of M36.

## Affected modules

| Area | Modules |
|---|---|
| Menu, shortcuts, settings | `extension/Addons.xcu`, `Config.xcs`, new `Accelerators.xcu`, `scripts/build_oxt.py` |
| Messages | `lo/ui.py`, `lo/commands.py` |
| Simulation | `core/colorblind.py`, `lo/scheme.py`, `lo/chart.py` |
| Sidebar | `core/panel.py`, `lo/sidebar.py` |
| Insert, data sheet | new `core/placement.py` and `core/sheetguide.py`, `lo/chart.py`, `lo/datasheet.py` |
| Double-click | `core/primitives.py`, `core/layout/*`, `lo/render.py`, `lo/doubleclick.py` |
| Gallery | new `core/gallery.py`, general picker from `lo/icondialog.py` |
| Strings | `core/messages.py` (English and German), then `uv run poe locales` |

## Test strategy

- `core/`: panel contents per chart kind and selection, placement rules, sheet guide for every kind,
  gallery search, simulated and real scheme side by side.
- `tests/`: every menu command exists in `entry.py`; every group title is translated;
  `test_entry_commands.py` already finds commands hidden by an earlier prefix.
- `tests/lo/`: the menu structure in the configuration; insert into a placeholder with undo and redo;
  opening a data sheet leaves the state unchanged; switching the simulation on, saving, reopening and
  switching it off restores the colours; panel controls show and change the state.
- By hand on Windows and Linux: sidebar look and keyboard use, high contrast, info bar timing,
  dialogs, shortcuts. Headless LibreOffice cannot show these.
- Each milestone: `uv run poe check`, `uv run poe test-lo`, and the docs listed in AGENTS.md.

## Open questions

1. **Order against M33-M35.** Proposal: M36 first, because M33 to M35 add further menu entries and
   messages. Then M33, with M37 to M40 after it.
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
