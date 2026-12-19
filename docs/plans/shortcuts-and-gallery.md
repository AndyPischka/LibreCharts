# M40: Shortcuts and chart gallery

- Status: agreed (2026-12-19)
- Milestone: M40 (overview: [usability.md](usability.md))
- Complexity: shortcuts S, gallery M; two independent work packages
- Builds on: ADR 0031 (translations), 0037 (templates), 0042 (menu)
- The gallery uses the sample table and `_insert_state` from M38

## Goal

- The most frequent commands have a key.
- One dialog shows all charts and the user's templates, says when to use which, and can be searched.

## WP 1: Shortcuts

### Checked in LibreOffice 26.8.3

- An `Accelerators.xcu` in the extension works: Impress's shortcut manager returns the command.
- A shortcut that the user assigns to the same key wins over the extension's.

Still to check: 25.8.7, other UI languages, removing the extension, and that the command gets the
right frame while a data sheet window is open.

### Keys

LibreOffice's shortcuts differ by UI language: in the profile tested, Ctrl+Shift+F, K and U were bold,
italic and underline. A key must be free in **all** languages we ship. In that one profile these
Ctrl+Shift letters were free, in Impress and globally: A, D, E, H, I, J, L, T, W, X.

| Command | Proposal | Memory aid |
|---|---|---|
| Edit chart data | Ctrl+Shift+D | data |
| Insert chart (gallery) | Ctrl+Shift+I | insert |
| Copy chart format | Ctrl+Shift+T | take |
| Apply chart format | Ctrl+Shift+A | apply |
| Same scale | Ctrl+Shift+H | height |
| Update all links | Ctrl+Shift+L | links |

Not used: Ctrl+Alt (AltGr on many keyboards), Ctrl+Shift+E and U (input methods on Linux), function
keys (taken by Impress or the desktop).

### Steps

1. List the keys in use for en, de, fr, es and it, from `ModuleUIConfigurationManagerSupplier` and
   `GlobalAcceleratorConfiguration`. Replace a proposal that is taken.
2. `extension/Accelerators.xcu`, under
   `PrimaryKeys/Modules/com.sun.star.presentation.PresentationDocument`, with an entry in
   `META-INF/manifest.xml`. `Command` is a localised property: check that every UI language finds the
   `en-US` value.
3. One table in `core/shortcuts.py` for the tooltips in the sidebar; a test compares it with the
   `.xcu`. The README lists the keys.

**If a check fails on 25.8:** ship no defaults and document *Tools > Customize > Keyboard* instead.

## WP 2: Chart gallery

### Dialog

```
+- Insert chart ------------------------------------------+
| Search: [ project            ]                          |
| +---------------------+  +----------------------------+ |
| | Gantt chart         |  |                            | |
| | Template: Roadmap   |  |          preview           | |
| |                     |  |                            | |
| |                     |  +----------------------------+ |
| |                     |  Shows tasks, phases and        |
| +---------------------+  milestones over time.          |
|                                    [ Insert ] [Cancel]  |
+---------------------------------------------------------+
```

- Search filters while typing. Arrow down in the search field moves into the list; Enter or a
  double-click inserts.
- It opens with the chart inserted last in this session selected.
- Without a match the preview area says so and *Insert* is disabled.

### Content (`core/gallery.py`, new, pure)

```python
Item(title: str, hint: str, command: str, preview: str, keywords: tuple[str, ...])
# hint: when to use it, one sentence; command: InsertGanttChart or InsertTemplate?name=...

def items(templates: Sequence[Template], locale: str) -> tuple[Item, ...]
def search(items: Sequence[Item], query: str) -> tuple[Item, ...]
```

- 16 chart kinds in menu order, then templates by name. A template uses the preview of its kind and
  its own description as the hint. `lo/templates.list_templates` must return the templates themselves,
  not only names and paths; it already parses each file. Template names need URL quoting.
- Search ignores case and accents. Every word must match the start of a word in title, keywords or
  hint; matches in the title come first.
- Keywords carry other names (bridge, Marimekko, tornado, KPI, roadmap). They are messages, separated
  by commas, so translators can add their own. The English title always matches too.

### Previews (`scripts/make_previews.py`, new)

Draw them from the product itself: `layout_chart` for each sample state gives the primitives, and the
rasteriser of `scripts/make_icons.py` turns them into a PNG of 240 x 150 px. Text becomes grey bars.
The preview then shows what is really inserted, and a new chart kind needs no drawing.

- The rasteriser needs lines and scaled polygons; move it to a module that both scripts use.
- The files are committed to `extension/images/previews/`, like the icons. `build_oxt.py` already packs
  everything below `extension/`.
- Not at run time: supersampling in plain Python is too slow for a dialog.

### Code

- New `lo/gallerydialog.py`. `lo/listdialog.py` stays for icons and the plain template list.
- New command `InsertChart` in `entry.py`; `InsertChart?kind=gantt` inserts without the dialog, for
  tests and scripts.
- First entry of *Insert chart* in the menu, first button of the toolbar and of the sidebar's *Insert*
  section. Menu and toolbar nodes are renumbered, and all names keep their length (ADR 0042).
- The ten insert buttons of the toolbar stay for one release. Then decide.

## Tests

**`tests/core/`**

- Every chart kind has an item, a hint in English and German, and a preview file.
- Every command of the gallery is known to `entry.py`.
- Search: accents, several words, order, no match, a template named like a chart.
- The shortcut table equals `Accelerators.xcu`; no key twice; none with Ctrl+Alt.

**`tests/lo/`**

- Impress's shortcut manager returns our command for each key, Calc's does not.
- `InsertChart?kind=...` inserts every kind. `test_menu.py` expects the new first entries.

Whether a later LibreOffice takes one of our keys cannot be tested with the extension installed, since
our value hides theirs. Repeat step 1 of the shortcuts before a release.

**By hand**: the dialog with the keyboard only, in light, dark and high contrast, with no and with 50
templates; the keys on a German and an English keyboard, also while a text is being edited.

## Docs

ADR (shortcuts and gallery), README (*Keyboard shortcuts*), `ARCHITECTURE.md`, changelog, glossary
(*gallery*), and a rule in `AGENTS.md`: a new chart kind needs a hint, keywords and a preview.

## Decision

Six default keys. A proposal that is taken in one of our languages is replaced, not dropped.

## Open question

Variants such as 100 % or doughnut as items of their own? Proposal: no, the sidebar switches them.
Their names are keywords, so searching for "doughnut" finds the pie chart.

## Out of scope

Recommending a chart from the data, sharing templates, live previews of templates.
