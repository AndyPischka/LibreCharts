"""Conventions for the UNO integration tests in tests/lo, and for the command line that drives
LibreOffice the same way, that a linter cannot express."""

import re
from pathlib import Path

LO_TESTS = Path(__file__).parent / "lo"
LO_CODE = Path(__file__).parent.parent / "src" / "librecharts" / "lo"


def test_undo_and_redo_go_through_ui_commands() -> None:
    # XUndoManager.undo()/redo() called from the test process made LibreOffice abort
    # intermittently; use helpers.uno_command(ctx, doc, ".uno:Undo") instead.
    offenders = [
        f"{path.name}:{number}"
        for path in sorted(LO_TESTS.glob("*.py"))
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if re.search(r"\.(undo|redo)\(\)", line) and not line.lstrip().startswith(("#", "Use"))
    ]
    assert offenders == []


def test_the_command_line_closes_documents_in_order() -> None:
    # The command line works over a bridge, like the tests: closing.close waits for the releases.
    offenders = [
        f"{name}:{number}"
        for name in ("worker.py", "deck.py")
        for number, line in enumerate((LO_CODE / name).read_text(encoding="utf-8").splitlines(), 1)
        if re.search(r"\.close\(True\)", line)
    ]
    assert offenders == []


def test_documents_are_closed_through_the_helper() -> None:
    # doc.close(True) right after dropping shapes crashes LibreOffice (ADR 0050); use
    # helpers.close(ctx, doc), which waits for LibreOffice to handle the releases first.
    offenders = [
        f"{path.name}:{number}"
        for path in sorted(LO_TESTS.glob("*.py"))
        if path.name != "helpers.py"
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if re.search(r"\.close\(True\)", line)
    ]
    assert offenders == []


def test_the_close_command_goes_through_the_helper() -> None:
    # .uno:CloseDoc dispatched over the bridge closes the frame off the main thread and takes
    # LibreOffice down (ADR 0051); use helpers.close_from_menu(ctx, doc).
    offenders = [
        f"{path.name}:{number}"
        for path in sorted(LO_TESTS.glob("*.py"))
        if path.name != "helpers.py"
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if ".uno:CloseDoc" in line
    ]
    assert offenders == []


def test_documents_for_our_code_only_are_loaded_without_a_frame() -> None:
    # Closing a document with a frame off LibreOffice's main thread crashed it on Windows (ADR
    # 0051); a hidden document is one nobody sees, so load it with closing.load. Allowed: the data
    # sheet, which the user edits, and opening a link's source for the user ("_default").
    offenders = [
        f"{path.name}:{number}"
        for path in sorted(LO_CODE.glob("*.py"))
        if path.name != "datasheet.py"
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if "loadComponentFromURL(" in line and '"_default"' not in line
    ]
    assert offenders == []
