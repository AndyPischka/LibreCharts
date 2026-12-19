"""The command chain of ``extension/entry.py``, read as source: the module itself needs ``uno``."""

import ast
from pathlib import Path

ENTRY = Path(__file__).parent.parent / "extension" / "entry.py"


def _branches() -> list[tuple[str, bool]]:
    """Every command ``dispatch`` tests for, in order, and whether it matches as a prefix."""
    tree = ast.parse(ENTRY.read_text(encoding="utf-8"))
    dispatch = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == "dispatch"
    )
    chain = next(
        node
        for node in ast.walk(dispatch)
        if isinstance(node, ast.If) and "url.Path" in ast.unparse(node.test)
    )
    found: list[tuple[str, bool]] = []
    while True:
        is_prefix = isinstance(chain.test, ast.Call)  # url.Path.startswith(...)
        found += [
            (node.value, is_prefix)
            for node in ast.walk(chain.test)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        ]
        if not (len(chain.orelse) == 1 and isinstance(chain.orelse[0], ast.If)):
            return found
        chain = chain.orelse[0]


def test_no_command_is_hidden_by_an_earlier_prefix() -> None:
    # "ResetLabels" never ran because startswith("ResetLabel") came first.
    branches = _branches()
    assert len(branches) > 50
    hidden = [
        f"{command} (by {earlier})"
        for index, (command, _) in enumerate(branches)
        for earlier, is_prefix in branches[:index]
        if command == earlier or (is_prefix and command.startswith(earlier))
    ]
    assert hidden == []
