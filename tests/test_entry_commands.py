"""The command chain of ``extension/entry.py``, read as source: the module itself needs ``uno``."""

import ast
import re
from html import unescape
from pathlib import Path

from librecharts.core.datasheet import sample_pie_state
from librecharts.core.gallery import items
from librecharts.core.templates import Template

ENTRY = Path(__file__).parent.parent / "extension" / "entry.py"
ADDONS = ENTRY.with_name("Addons.xcu")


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


def test_every_command_of_the_gallery_is_known() -> None:
    branches = _branches()
    offered = items((Template("A & B", sample_pie_state()),), "en")
    for command in (item.command for item in offered):
        assert any(
            command.startswith(known) if is_prefix else command == known
            for known, is_prefix in branches
        ), command


def test_every_menu_and_toolbar_command_is_known() -> None:
    source = ADDONS.read_text(encoding="utf-8")
    commands = {unescape(url) for url in re.findall(r"<value>org\.librecharts:([^<]+)<", source)}
    assert len(commands) > 80
    branches = _branches()
    unknown = [
        command
        for command in sorted(commands)
        if not any(
            command.startswith(known) if is_prefix else command == known
            for known, is_prefix in branches
        )
    ]
    assert unknown == []
