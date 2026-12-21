# 0051. Documents only our code works on have no frame

- Status: accepted
- Date: 2026-12-21
- Amends: [0050](0050-shapes-and-closing-documents.md) (`closing.close` stays; how we load changes)

## Context

On Windows, LibreOffice crashed about once in 50 builds when a script dispatched
`org.librecharts:BuildDeck` over a bridge
([issue 20](https://github.com/AndyPischka/LibreCharts/issues/20)). Windows had written a minidump of
each crash (`%LOCALAPPDATA%\CrashDumps`). Read with the symbols from LibreOffice's symbol server, all
eight dumps show the same stack:

- The builder closes the template it had loaded hidden. `SfxBaseModel::close` closes the
  document's frame, and the frame destroys its windows, the sidebar among them
  (`SfxWorkWindow::DeleteControllers_Impl` → `SidebarDockingWindow::dispose` →
  `SidebarController::disposing`). LibreOffice crashes in a window event listener on the way.
- That runs on the thread that closes. A command dispatched over a bridge runs on a bridge thread;
  from the menu or a macro it runs on the main thread. Windows ties a window to the thread that made
  it, and LibreOffice hands window work to its main thread. Destroying windows from another thread
  is a race: on a fully loaded machine every run of ten builds crashed.

Not only the builder does this. The command line works over a bridge, and data links and the data
import load their source files hidden, on whatever thread runs the command.

## Decision

- **Documents that only our code reads or changes are loaded without a frame**:
  `closing.load(ctx, url, args)` finds the filter (`TypeDetection`, unless `args` names one),
  creates the document service of that filter and calls `XLoadable.load`. There is no frame, no
  controller and no window, so closing on any thread destroys none. The deck builder, the command
  line, data links and the data import load this way.
- **A hidden `loadComponentFromURL` stays only for windows the user sees**: the data sheet, and
  opening a link's source. `tests/test_lo_conventions.py` enforces it.

## Alternatives considered

- **Close on the main thread**, as the tests do (`helpers.close`, ADR 0050): code inside LibreOffice
  cannot tell whether it runs on the main thread, and waiting there for the main thread would hang a
  build started from the menu. Without waiting, the template stays open after the command, and
  whatever still holds one of its shapes lets go of it during the close (ADR 0050).
- **Run the whole command on the main thread**: the same, and a script would get control back
  before the deck is written.

## Consequences

- A document loaded this way has no controller (`getCurrentController()` is `None`): nothing that
  needs a view works on it, such as `.uno:` commands, selections or info bars. Code that may get one
  checks for that (`textlinks.apply` does).
- Measured on Windows with LibreOffice 26.8.3, the old and the new code side by side, two
  LibreOffice processes each, three rounds of ten builds per process: the old code crashed in 5 of 6
  rounds, the new one in none (60 builds). Every crash dump showed the stack above.
- `tests/lo/test_closing.py` builds decks again and again from the test process, as a script would.
