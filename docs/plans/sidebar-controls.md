# M37: Sidebar controls

- Status: agreed (2026-12-19)
- Milestone: M37 (overview: [usability.md](usability.md))
- Complexity: L, in five work packages that each leave `main` shippable
- Builds on: ADR 0011 and 0041 (sidebar), 0012 (chart options), 0014 (format), 0016 (colours),
  0033 (axes and trends), 0040 (simulation)
- Start after M33 is merged: it adds a *Linked text* section to the same two files

## Goal

The sidebar is a column of buttons, also for options that are a state. Axis settings, trendlines,
series colours, font size, legend position and setting a focus are missing from it. After M37:

- a state is shown as a state (list or checkbox), an action as a button;
- the per-series and format options of the context menu are also in the sidebar;
- changing an option keeps the keyboard focus and the scroll position.

No new chart features, no new schema version.

## What the code does today

- `core/panel.py`: one `Panel` value with 20 fields, nearly all `tuple[Button, ...]`. A current
  choice is a disabled button (`enabled = not switch.current`).
- `lo/sidebar.py`: `refresh()` compares the whole `Panel`; any difference calls `draw()`, which
  disposes every control and creates all of them again. Both decks redraw for changes of the other.
- `options.changed` and `format.changed` accept one option per call, so going from floating bars to
  clustered ones takes two clicks and two undo steps.
- The context menu offers *Add trendline...* once per series, all with the same title
  (`_format_menu` in `core/menu.py`): the user cannot tell which series an entry means.

## Checked in LibreOffice 26.8.3 (headless, Windows)

| Question | Result |
|---|---|
| Does setting a value from code fire the listener? | `model.SelectedItems` and `model.State`: no. `control.selectItemPos()`: yes, **twice**. Only ever write to the model. |
| Does replacing `StringItemList` keep the selection? | No, it is cleared. Set `SelectedItems` after it. |
| Can a button carry a generated image? | Yes: a button model accepts a PNG from memory as its `Graphic` (`GraphicProvider` with `InputStream`). Swatches need no image files. |
| Can the extension write its own settings? | Yes, with `ConfigurationUpdateAccess` on `/org.librecharts.Settings`. |

How these controls look and react to the keyboard cannot be seen headless, hence the spike.

## Spike (first, by hand, Windows and Linux/GTK)

A throwaway panel with one control of each kind. Answer:

1. Do 16 x 16 px graphics in buttons look right in light, dark and high-contrast themes?
2. Does a closed list box fire on every arrow key? If so, the delay in *Drawing* is needed.
3. Does Tab move between the controls of a plain `UnoControlContainer`? If not, try tab controllers
   on the container; if that fails too, record it as a known limit.
4. What does a screen reader say for a button that has only a graphic and a `HelpText`?
5. Does an `ActionTrigger` in the context menu show an `Image`? Only then do the colour entries of
   the context menu get one.

**If 1 fails:** use a `Choice` with the colour numbers instead of swatches. The rest of M37 does not
depend on the spike.

## Design

### Controls (`core/panel.py`)

```python
Control = Label | Button | Icons | Flow | Choice | Toggle | Swatches | Entry

Option(title, command)                                # one entry of a Choice
Choice(key, title, options, current: int | None, enabled)
Toggle(key, title, on: bool, command_on, command_off, enabled)
Swatches(key, title, colours: tuple[Swatch, ...])     # Swatch(title, command, rgb, current)
Icons(key, buttons), Flow(key, buttons)               # wrapping grids, as today
Entry(key, title, actions: tuple[Button, ...])        # an annotation or note

Section(key, title, controls, collapsed)
Panel(charts: tuple[Section, ...], presentation: tuple[Section, ...])
```

- All are frozen dataclasses. `key` is stable across refreshes (`"variant"`, `"annotation:2"`); it
  identifies a control for in-place updates and for the focus.
- `structure(sections)` returns keys and types only. Equal structure means: update in place.
- `content()` has nine parameters today and eleven with M33. Bundle them in a frozen `Context`, with
  two new fields: `series` (the series the user picked in the panel) and `collapsed`.

### Sections of the charts deck

| Section | Controls | Shown |
|---|---|---|
| Insert | icons as today, template, from clipboard | always; open if no chart is selected |
| Chart | status, *Edit data*, variant `Choice`, sort `Choice`, toggles of the kind | with a chart |
| Data | link status and commands, import, export, save as template | with a chart |
| Format | series names, legend position, font size, number format, patterns, copy and apply format | with a chart |
| Axes | axis and gridlines toggles, *Axes...*, same scale | kinds with an axis |
| Series | series `Choice`, then for that series: swatches, as line, secondary axis, focus, trendline | kinds with series |
| Labels and notes | move, hide, change, reset labels, source, notes as `Entry` rows | with a chart |
| Annotations | icons as today, `Entry` rows with *change* and *remove*, remove all | with a chart |

The first sketch had *Axes and trends* and *Labels and focus*. Colour, line, secondary axis, focus and
trendline all belong to one series, so here one series list serves them all.

Focus on a category stays in the context menu. The presentation deck keeps its sections; scheme and
simulation become a `Choice` each, templates a `Choice` with an *Insert* button.

### Mapping of the options

| Option | Control | Command |
|---|---|---|
| Stacked, clustered, 100 %, floating, Pareto | `Choice` | new `ChangeChart?variant=<name>` |
| Mekko percent/units, pie/doughnut, area stacked/100 % | `Choice` | existing `percent=`, `doughnut=`, `grouping=` |
| Horizontal (waterfall, dumbbell), running total | `Toggle` | existing `horizontal=`, `stacked=` |
| Error bars, interpolate | `Toggle` | existing `errors=`, `interpolate=` |
| Sort order, working days | `Choice` | existing `sort=`, `working=`; *Custom...* opens the dialog |
| Axis, gridlines, markers, patterns | `Toggle` | existing `ChangeFormat` |
| Series names, legend, font size | `Choice` | existing `ChangeFormat` |
| Colour | `Swatches` | existing `ChangeChart?color=N&palette=M` |
| Line, secondary axis | `Toggle` | existing `line=N&on=`, `secondary=N&on=` |
| Focus | `Toggle` | existing `focus=series&index=N&on=` |
| Trendline | `Toggle` and *Options...* | existing `AddTrendline?series=N`, `RemoveTrendline?series=N`; new `EditTrendline?series=N` opens the dialog for that series |

`variant=` is for column and bar charts. It sets grouping, percent, range and Pareto together and
clears what the model forbids (error bars with floating bars, lines with 100 %), so every variant
change is one undo step. It goes through `_variant`, so moved labels are cleared exactly as today.
The old arguments stay: menus, scripts and decks use them.

A toggle that the variant rules out is shown disabled, not hidden: the structure stays the same and
the user sees that the option exists.

### Drawing (`lo/sidebar.py`)

`refresh()` takes one of three paths, looking only at the sections of its own deck:

1. Unchanged: nothing.
2. Same structure: write changed values to the existing models. No control is created.
3. Other structure: rebuild, then restore the scroll offset and, by `key`, the focus.

Rules:

- The listener looks up the command in the *current* control value by key, not in one fixed at
  creation time; otherwise a control updated in place would send the old command.
- A list event is ignored if its position is the one already shown. This also absorbs double events.
- A `Choice` waits 300 ms after the last arrow key before it dispatches (`threading.Timer`, then
  `AsyncCallback`, as `ui._Expiry` does). `dispose()` and a selection change in the document cancel a
  pending timer, so it can never hit another chart.
- If a command is refused, the model is written back to the state's value.
- A control that gets the focus outside the visible area is scrolled into view (`XFocusListener`).
- Refreshes from modify events stay coalesced in one `AsyncCallback`.

### Settings (`lo/settings.py`)

`read(name, default)` and `write(name, value)` for `/org.librecharts.Settings`; both catch errors and
fall back to the default. `scheme.configured_default` uses it. New property `CollapsedSections`
(string list) in `Config.xcs`. The module exists since M38, and so does the first checkbox
(`Toggle` in `core/panel.py`).

## Work packages

| | Content | Files | Done when |
|---|---|---|---|
| 1 | New content model with today's content, buttons only | `core/panel.py`, `lo/sidebar.py`, `tests/core/test_panel.py` | the panel looks as before; all tests ported |
| 2 | In-place updates, focus and scroll kept | `lo/sidebar.py` | a changed title or state does not rebuild the panel |
| 3 | `Choice` and `Toggle`; `variant=`; chart, format and axes sections; scheme and simulation | `core/options.py`, both panel files | no disabled button stands for a current value |
| 4 | Collapsible sections and settings | `lo/settings.py`, `Config.xcs`, `lo/scheme.py` | the collapsed state survives a restart |
| 5 | Series section with swatches; trendline titles with series names in the context menu | `core/swatch.py` (PNG bytes), `core/menu.py`, `lo/commands.py`, `entry.py` | every series option of the context menu is in the sidebar |

WP 1 changes no behaviour on purpose: porting about 30 tests is then reviewed apart from new
features. The duplicate trendline titles are a bug and can be fixed ahead of M37.

## Tests

**`tests/core/`**

- Sections and controls for every chart kind, for no chart, an orphaned and a linked chart.
- Every command in the panel is valid: run each `ChangeChart` and `ChangeFormat` command through
  `options.changed` or `format.settled`. This catches a control offered for a kind that rejects it.
- For every kind and variant, `current` of each `Choice` matches the state after its command ran.
- `variant=`: every pair of variants gives a valid `ChartState`.
- `structure()` does not change when only values change.
- Titles within one submenu of the context menu are unique.

**`tests/lo/test_sidebar.py`**

- Selecting another chart of the same shape of panel keeps the control objects; another kind rebuilds.
- Change a toggle in the panel: the state changes, one undo step, and undo is shown in the panel.
- Writing values during a refresh dispatches nothing.
- The existing timing test (one refresh per redraw) stays.

**By hand**, Windows and Linux: light, dark and high contrast; 100 % and 150 % scaling; narrow
sidebar; keyboard only; a Gantt chart with ten phases.

## Docs

New ADR (sidebar controls; amends 0011 and 0041), `ARCHITECTURE.md` (`lo/settings.py`,
`core/swatch.py`), README (sidebar), glossary (*section*, *swatch*), changelog, and a pitfall in
`AGENTS.md`: write list and checkbox values to the model, never through the control.

## Risks

| Risk | Answer |
|---|---|
| In-place updates leave stale values | one update function per control type; the rebuild path stays as a fallback |
| Lists feel slow because each change redraws the chart | the 300 ms delay; redraws already write only changed properties |
| Too many sections | some start collapsed, see below |

## Open questions

1. Which sections start collapsed? Proposal: *Data*, *Axes*, *Labels and notes*.
2. Should *Insert* collapse by itself when a chart is selected? Proposal: yes, unless the user
   opened or closed it by hand.

## Out of scope

Live preview while hovering, number format fields in the panel (the dialog stays), focus on
categories, editing the scheme's colours through swatches (the palette editor does that).
