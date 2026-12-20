# 0050. Nothing lets go of a shape while its document closes

- Status: accepted
- Date: 2026-12-20
- Amends: [0044](0044-linked-text.md) (an undo step may hold a shape, see below)

## Context

From 2026-10-29 on, LibreOffice crashed in every run of the integration tests on headless Linux
([issue 4](https://github.com/AndyPischka/LibreCharts/issues/4)), always in `~SvxShape` →
`~SdrObject` → `SfxItemSet`. Reproduced in a local container, the cause is this:

- Closing a document destroys its model inside `close()`, with the SolarMutex held. The model first
  disconnects every shape from its `SdrObject` so that none outlives the model's item pool, but it
  finds the shapes through *weak* references (`SdrModel::ClearModel`).
- A shape whose last reference goes away on another thread at that moment has a reference count of
  zero, so it is not found. Its destructor waits for the SolarMutex and then destroys the `SdrObject`
  after the pool is gone.

Three things let go of shapes at that moment:

1. **Our undo actions.** LibreOffice drops the undo list while it closes the document, and PyUNO frees
   every Python object that LibreOffice lets go of on a new thread (`pyunoGCThread`; despite its name
   it has nothing to do with Python's cycle collector). Our undo actions held the group they had
   inserted. Users could hit this too: insert a chart, close the presentation.
2. **Callers in another process.** When a proxy dies there, the bridge sends a release that
   LibreOffice handles on a separate thread, not in order with the caller's calls
   (`Bridge::makeReleaseCall`). The tests do this, and so does the command line: `poe deck check`
   reads every shape and closes the deck at once, and crashed about one run in ten.
3. **The tests, by closing on a thread of the bridge.** LibreOffice calls the listeners of a button
   on the main thread, but *without* the SolarMutex. A test that pressed a sidebar button could close
   the document in the middle of the panel's refresh. A user closes on the main thread, where this
   cannot happen.

## Decision

- **Undo actions are kept while their document closes.** `undo.add_action` registers one close
  listener per document. In `notifyClosing` it moves the document's actions into a list where they
  stay until the next document closes. The teardown finds their shapes and cuts them off; letting go
  of them afterwards is harmless. This works wherever the actions live: inside LibreOffice, or in a
  process that drives it over a bridge. Redo still puts the very same group back, which
  LibreOffice's own undo steps for it need.
- **A data sheet session lets go of its chart when it ends**, because it is freed later, on any
  thread. The pick and move-labels sessions do the same in `disposing`, but Impress never calls that
  for selection listeners and key handlers (25.8 and the current development version): such a session
  stays registered and keeps its chart, so LibreOffice finds the shape and nothing happens.
- **The command line closes with `closing.close(ctx, doc)`** (`lo/worker.py`, `lo/deck.py`). It
  first waits until LibreOffice has handled every release sent so far: it sends one more, for an
  object that holds a marker of ours, and waits for the marker. Inside LibreOffice, where a build
  from the menu runs, that takes a few milliseconds.
- **Tests close with `helpers.close(ctx, doc)`.** It waits the same way, then closes the document on
  LibreOffice's main thread, like a user does: a call made from within a callback of the main thread
  runs there. `tests/test_lo_conventions.py` enforces both.
- **`scripts/test_lo.py` fails a module whose LibreOffice ends with an error code** after its last
  test: a crash that follows a close can come after the runner has checked that LibreOffice is alive.

## Alternatives considered

- **Undo actions let go of their shapes in `notifyClosing`**: safe inside LibreOffice, where the
  release happens at once on the closing thread. In another process it sends the releases right into
  the close: `poe deck check --fix` crashed in every run.
- **No shapes in undo actions at all** (ADR 0044, linked text): a redo would have to draw a new group,
  and LibreOffice's own undo steps for the old one (a move, a resize) would no longer work.
- **Waiting a fixed time or calling `gc.collect()`** before closing: tried, still crashed. The
  releases have left the process by then; only their order on the other side matters.
- **A newer LibreOffice**: 26.2.7 crashes the same way.

## Consequences

- The undo actions of the presentation closed last stay in memory until the next one closes: their
  chart states and the shapes, cut off from any document.
- `tests/lo/test_closing.py` closes presentations right after a command, again and again, with undo
  actions inside LibreOffice and in the test process; `test_cli.py` checks a deck again and again.
  Without the fixes above they crash LibreOffice, though as races not in every run.
- A new class that keeps a shape and is registered with LibreOffice has to let go of it before
  LibreOffice lets go of the object: in `disposing` where that is called, else when its work is done.
