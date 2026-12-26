# AGENTS.md

LibreCharts is a think-cell-style chart extension (`.oxt`) for **LibreOffice Impress**, written in
Python-UNO. Charts are drawn as native Draw shapes; chart data is edited in a Calc window.
Status: M1-M20 done, M21 languages done (macOS CI pending): charts, annotations, automation, corporate design check, accessibility, five UI languages. See [ROADMAP.md](ROADMAP.md) for milestones and non-goals.

## Commands

Run everything through `uv run poe <task>` (uv installs Python 3.11 and the dev tools on demand).

| Task | What it does |
|---|---|
| `uv run poe setup` | `uv sync` + install git hooks (pre-commit and commit-msg) |
| `uv run poe check` | lint + format-check + typecheck + test; **exactly what CI runs** |
| `uv run poe test` | pytest with coverage gate (90 % on `librecharts.core`) |
| `uv run poe lint` / `format` | ruff check / ruff format (in place) |
| `uv run poe typecheck` | pyright (strict for `core/`, basic elsewhere) |
| `uv run poe build` | build `dist/LibreCharts-<version>.oxt` |
| `uv run poe deck` | build a deck from a template and a JSON specification, update its data links (M18), or check it against a corporate design (M19) |
| `uv run poe locales` | write `core/locales/en.json` and `de.json` from `core/messages.py` (the translation sources, M21) |
| `uv run poe test-lo` | UNO integration tests against a real LibreOffice (not in `check`; CI job `integration`) |

`test-lo` needs LibreOffice installed (override discovery with `LIBREOFFICE_PROGRAM`). It uses a
throwaway profile and LibreOffice's own Python, one LibreOffice per `tests/lo` module, see
[CONTRIBUTING.md](CONTRIBUTING.md#testing). Runs on Windows and in CI on Linux against the minimum
version 25.8.7. macOS is supported by the scripts (ADR 0031) but not yet tested in CI.

## Project map

```
src/librecharts/core/   Pure Python: geometry, scaling, chart models. NO uno imports.
src/librecharts/lo/     UNO adapters: turn core models into shapes, Calc sync. Only place for uno.
extension/              Static .oxt files (manifest, menus, entry.py). entry.py stays thin.
scripts/build_oxt.py    Packs extension/ + src/librecharts + LICENSE into the .oxt
scripts/deck.py         Command line (M18): finds LibreOffice, starts it headless, runs the worker
tests/                  Mirrors src/; no LibreOffice required
tests/lo/               UNO integration tests (`test_*(ctx)`), run under LibreOffice's Python
docs/adr/               Architecture decision records     docs/plans/   Plans for large features
```

Architecture, layering and invariants: [ARCHITECTURE.md](ARCHITECTURE.md).
Domain terms: [docs/glossary.md](docs/glossary.md). Use them consistently in code and docs.

## Conventions

- Code, comments, docs: **English**. UI strings: German + English in `core/messages.py` (both
  required for every string); further languages are `core/locales/<lang>.json`, maintained through
  Weblate and falling back to English ([docs/translating.md](docs/translating.md), ADR 0031). After
  adding or changing a message, run `uv run poe locales`.
- Python >= 3.11 (the minimum is set by the supported LibreOffice versions). No runtime
  dependencies: the extension runs inside LibreOffice's bundled Python (ADR 0001).
- Commits: Conventional Commits (`feat(core): ...`), enforced by a commit-msg hook. Trunk-based:
  short-lived branches, PRs into `main`.
- `core/` stays testable without LibreOffice. If you need `uno`, the code belongs in `lo/`.
- Tests assert behaviour of public functions; do not mock what you own. UNO objects may be faked
  at the `lo/` boundary only.

## Boundaries

Allowed without asking: edit code, tests and docs; run `uv run poe ...`, `uv sync`, `git status/diff/log`;
install project-local dependencies that are already declared; `git commit` and `git push` to `main`
once `check` is green (Conventional Commits, logically split commits).

Ask first: adding or removing a dependency (`uv add/remove`), changing CI,
the license, or `.claude/settings.json` / `opencode.json`, any global or system installation.

Never: force-push, create tags or releases, read or write `.env*` files, commit secrets,
overwrite files you have not read, skip hooks (`--no-verify`).

The rules above are mirrored as permissions in `.claude/settings.json` and `opencode.json`.

## Pitfalls

- `import uno` in `core/` fails lint (ruff `TID251`). Move the code to `lo/` instead of adding a `noqa`.
- UNO text properties (`shape.String`) only stick after the shape is added to a draw page or group.
- LibreOffice does not record shapes inserted via the API for undo. Wrap chart changes in
  `lo/undo.py` (lock recording, add one explicit action); an undo context alone is a no-op entry.
- Sidebar panel (`lo/sidebar.py`): `UnoControlContainerModel` has no `createInstance` or
  `insertByName`; create the control and its model with the service manager and `addControl`.
  Headless LibreOffice has no sidebar: tests build the panel with `UIElementFactoryManager` and read
  its controls; the look and the clicks are tested by hand.
- Write list and checkbox values to the control's model (`SelectedItems`, `State`), never through
  the control: `selectItemPos` fires the item listener, twice. Replacing `StringItemList` clears the
  selection. Sequence properties need `uno.invoke` with a typed `uno.Any` (`lo/sidebar.py`).
- Selecting another shape reports an empty selection first: coalesce selection listeners.
- `print` inside LibreOffice's process shows nowhere in `test-lo` on Windows; debug to a file.
- Extensions cannot add tabs to the Notebookbar (ribbon): its tabs are fixed in LibreOffice. An
  `OfficeToolBar` in `Addons.xcu` is shown in its "Extension" group and in the classic UI.
- Pass `None` for a void `any` argument. `uno.Any(...)` as a plain call argument works on
  LibreOffice 26.8 but raises on 25.8 ("use uno.invoke instead"); CI tests on 25.8.
- Never let an exception escape a dispatch or a UNO listener: LibreOffice may abort. `entry.py`
  and the listeners in `lo/` catch and print them.
- In a protocol handler, `url.Path` of an `org.librecharts:` URL keeps the query
  (`BuildDeck?template=...`). Match commands with `startswith` and read the arguments with
  `_query(url)`.
- A Python UNO object only shows interface methods to other UNO clients (Basic, a bridge), never its
  plain methods; a service with a single `XJob.execute` could not even be called through the bridge.
  New macro API therefore goes into a dispatch command (`org.librecharts:BuildDeck?...`, ADR 0028).
- A deck build (`lo/deck.py`) runs on a template without a frame and adds no undo actions
  (`chart.insert_at(..., undo_action=False)`): nobody undoes a build, and the explicit undo actions
  of `lo/undo.py` would hold proxies of a document that is closed right after saving.
- On documents, `addEventListener` is ambiguous in PyUNO and picks the wrong interface. Use
  `addDocumentEventListener` for document lifetime events.
- In headless mode LibreOffice 26.8 intermittently aborts when a *visible* Calc window is closed.
  Keep test documents hidden; data sheets of hidden presentations open hidden too.
- In `tests/lo`, trigger undo/redo with `helpers.uno_command(ctx, doc, ".uno:Undo")`, never
  `XUndoManager.undo()` (aborted LibreOffice; enforced by `tests/test_lo_conventions.py`).
- Never let the last reference to a shape go away while its document closes: LibreOffice crashes
  (ADR 0050). PyUNO frees every Python object LibreOffice lets go of on a thread of its own
  (`pyunoGCThread`), and the releases of a bridge are not in order with its calls. `undo.add_action`
  keeps undo actions until their document is gone; never register one any other way. Code that runs
  in another process (`lo/worker.py`, `lo/deck.py`) closes with `closing.close(ctx, doc)`.
- Load a document that only our code works on with `closing.load(ctx, url, args)`, never a hidden
  `loadComponentFromURL`: closing a frame off the main thread (a command dispatched over a bridge, the
  command line) crashed LibreOffice on Windows (ADR 0051; enforced by `tests/test_lo_conventions.py`).
  Such a document has no controller.
- Impress never calls `disposing` of selection listeners and key handlers. Do not rely on it.
- In `tests/lo`, close documents with `helpers.close(ctx, doc)`, never `doc.close(True)`: releases of
  proxies are not in order with our calls, and a close from the test runs beside the main thread
  (ADR 0050; enforced by `tests/test_lo_conventions.py`). To close like the user does, use
  `helpers.close_from_menu`: `.uno:CloseDoc` over the bridge crashes LibreOffice (ADR 0051).
- Text written over a shape's text loses its character formatting, is not recorded for undo, and is
  discarded while the user edits that text. Use `textlinks.apply` / `set_text`.
- Delete a placeholder with `.uno:Delete` (select it first, after `ui.end_text_editing`), never with
  `page.remove()`: undo would bring it back 1 mm high, next to a new one (ADR 0045).
- Format whole rows and whole columns of the data sheet only. A formatted cell range below the data
  and cell notes extend the used area, which is read back as data. Calc records API writes for undo
  even while its undo manager is locked: call `clear()` afterwards.
- A text such as `60+`, `1/2` or `10%` becomes a number when it is written to the data sheet. Keep
  sample names free of them; `test_every_kind_reads_back_...` finds them.
- Setting `IsEmptyPresentationObject` on a placeholder without text aborts LibreOffice: set a text
  first. Placeholder names, titles and descriptions do not survive PPTX.
- Setting `Name` on a shape is recorded for undo unless recording is locked (`undo.py`).
- Document-open jobs run for visible documents only; reload with `hidden=False` to test them.
  They run before the view is complete: add info bars through `ui.when_ready` (`lo/links.py`,
  `offer_update`).
- Commands dispatched from `tests/lo` run on a UNO bridge thread, beside the resize watcher on the
  main thread. Store chart states before redrawing (`lo/samescale.py`), or the watcher lays out a
  chart from its stale state.
- A chart redraw writes only changed properties, batched per shape (`lo/render.py`); new shapes
  still get every property. Every write fires a document modify event, so a `doc.addModifyListener`
  must not do real work in `modified`: coalesce into one `AsyncCallback` (`lo/resize.py`,
  `lo/sidebar.py`). A synchronous sidebar refresh made a Gantt date edit take 20 s+.
- Layout output must have the same primitive structure for every size (resize re-layout, ADR 0007).
- In `tests/lo`, read a shape's geometry in one pass (`child = group.getByIndex(i)`, read, move
  on). Proxies collected in a list and read later intermittently returned default geometry
  (0, 0, 100, 100) in LibreOffice 26.8.
- Code that must run *inside LibreOffice* (resize watcher, document job) only runs there: importing
  `librecharts.lo.resize` in a test starts a watcher in the test process, not in LibreOffice. Insert
  charts through `dispatch(ctx, doc, "org.librecharts:...")` when a test needs the watcher.
- LibreOffice scales group children when the group is resized; zero-size children (waterfall gaps)
  become non-zero. The resize watcher puts them back, so never skip it for such charts.
- Simulated clicks (`helpers.click`, Toolkit robot) need a visible document and land only roughly
  where intended. LibreOffice counts double-clicks itself from press timing; it ignores a
  `ClickCount` you send, so send two quick presses. It times them when it handles them, not when
  they are sent: the first click on a chart in a fresh LibreOffice takes ~0.4 s, which pushed cold
  double-clicks past the 500 ms double-click time. Warm up with a single click first, then wait
  1 s. The robot takes VCL button codes (right = 4).
  `test-lo` gives each module a fresh profile: with a shared one, clicks of a later module missed.
- Map mouse pixels to the slide only as ADR 0010 (amended) describes: relative to `event.Source`, with
  `ViewOffset` and a scale checked against `ZoomValue`. `VisibleArea` is stale after an info bar or a
  panel resized the window. Pick mode lets Impress hit-test; in tests,
  `controller.select(child)` inside an entered group stands in for a click.
- `test-lo` starts LibreOffice with `--headless`: a modal dialog's `execute()` returns at once
  there, so dialogs (`lo/axisdialog.py`) cannot be driven by tests; test the logic behind them in
  `core/` and the dialog by hand. `tests/lo/test_dialogs.py` builds every dialog in every
  language and, on Windows only, checks that no label is cut off: add a new dialog there.
- `insertByName` does not set the `Name` of a dialog control's model: set it if a listener tells
  the controls apart by `event.Source.getModel().Name`.
- PPTX import turns text boxes and rectangles into custom shapes; do not filter by `ShapeType` when
  checking labels of a reloaded chart.
- Pass a UNO object as an `any` argument via
  `uno.invoke(obj, "method", (..., uno.Any("<interface>", value)))` (e.g. context menu entries).
- Clipboard tests and tests needing visible documents call `helpers.skip_on_headless_linux(...)`:
  both abort LibreOffice in headless Linux (CI). They run locally on Windows.
- `tests/lo/` holds plain `test_*(ctx)` functions run by `tests/lo/runner.py`, not pytest; pytest
  ignores that directory. Shared helpers live in `tests/lo/helpers.py`.
- Use `<lo:LibreOffice-minimal-version>` in `extension/description.xml`, with
  `xmlns:lo="http://libreoffice.org/extensions/description/2011"`. Without the `lo:` namespace
  LibreOffice rejects the package with "unsatisfied dependencies".
- Never kill `soffice` processes by name; the user may have documents open. Use a throwaway
  profile (`-env:UserInstallation=file:///.../tmp_profile`) for experiments and let the script
  call `desktop.terminate()` itself.
- Slides cannot be moved through the API (`.uno:MovePage*` needs the slide sorter, which hidden
  documents lack). `insertNewByIndex(i)` inserts *after* slide `i`, never before the first; removing
  a slide is recorded for undo unless recording is locked. Slide names do not survive PPTX: mark a
  slide with a named shape instead (ADR 0022).
- Character attributes set on a paragraph object lose against those of its text portions (e.g. in
  a reloaded document). Set them through `text.createTextCursorByRange(paragraph)` and read them
  from the paragraph's first portion.
- A chart's position and size are those of its invisible frame (`render.layout_box`), never of the
  group: a label moved out of the chart makes the group's bounding box grow (ADR 0023).
- Shapes removed from a group and added again lose their geometry (position 0/0, 100 x 100 after a
  redo), so LibreOffice's undo steps cannot be rescued by putting shapes back: `render.rerender`
  updates them in place when the primitive structure is unchanged.
- In `tests/lo`, move a child like a user does: enter the chart (`MoveLabels`) and place it with
  `.uno:TransformDialog` (`TransformPosX`/`TransformPosY`), which LibreOffice records as one undo
  step; an API move records nothing. Session registries such as `labels.active` live in the
  LibreOffice process, not in the test process.
- Reading every child of a chart costs milliseconds (17 ms for 122 shapes): never do it for all
  charts on every modify event (`lo/resize.py` reads them where a label can have moved).
- `XUndoManagerListener` methods are `undoActionAdded`, `actionUndone`, `actionRedone`, ...; a
  missing method makes `addUndoAction` raise an `AttributeError` through the bridge.
- Windows is the primary dev OS; use forward slashes in scripts and avoid shell-specific syntax in poe tasks.
- `core/locales/*.json` ship inside the `.oxt` (`scripts/build_oxt.py` packs `*.py` and these
  files only). Data a module reads at run time must be added there too, or it is missing in
  LibreOffice although every unit test passes.
- LibreOffice sorts the menu and toolbar nodes of `extension/Addons.xcu` by name length, then
  alphabetically: all names on one level need the same length (`m03_01`, `m03_02`, ADR 0042).
- `appendInfobar` raises "Could not create Infobar" for about a second after a document is opened.
  Use `ui.show_info` for messages (falls back to a box) and `ui.when_ready` for other info bars; a
  test that reads an info bar waits for the view first (`tests/lo/test_messages.py`).
- A new chart kind or gallery variant (`VARIANT_SAMPLES`) needs the messages `gallery_hint_<kind>`
  and `gallery_keywords_<kind>` and a preview; after changing a layout or a sample run `uv run python scripts/make_previews.py`.
- A layout that draws a new editable element tags its primitives (`Part`) and gets a command in
  `core/parts.py`, or a double-click on it opens the data sheet (ADR 0048).
- `helpers.click` is too rough for a double-click test: what is hit decides what opens. Use
  `_click_exactly` of `tests/lo/test_doubleclick.py`.
- A default shortcut goes into `extension/Accelerators.xcu` and `core/shortcuts.py`. The key must be
  free in every UI language we ship (ADR 0047).
- Menu and toolbar titles in `extension/Addons.xcu` stay English + German; give a new entry a
  message key in `ADDON_KEYS` (`core/messages.py`), the build adds the other languages. A
  submenu has no command: map its node name to a message key in `ADDON_GROUPS`.

## Definition of done

1. `uv run poe check` passes locally.
2. New behaviour has tests; `core/` coverage stays >= 90 %.
3. Docs updated per the table below.
4. Changes touching `extension/` or `lo/`: `uv run poe test-lo` passes (add a test in `tests/lo/`).

## Keep the docs in sync

| Change | Update |
|---|---|
| New dependency, tool or architecture decision | new ADR in `docs/adr/` |
| New module or changed module boundaries | [ARCHITECTURE.md](ARCHITECTURE.md) |
| New or changed command | this file + [README.md](README.md) |
| New domain term | [docs/glossary.md](docs/glossary.md) |
| New or changed UI string | `core/messages.py` (English + German), then `uv run poe locales` |
| Milestone reached or moved | [ROADMAP.md](ROADMAP.md) |
| User-visible change | [CHANGELOG.md](CHANGELOG.md) |

## Larger features

Before implementing anything that spans several modules, write a plan to `docs/plans/<topic>.md`
and get it agreed. After implementation, delete the plan; move lasting decisions into an ADR first.
See [docs/plans/README.md](docs/plans/README.md).

## This file is living

If an agent makes the same mistake twice, add the rule here, or better, enforce it in the linter.
