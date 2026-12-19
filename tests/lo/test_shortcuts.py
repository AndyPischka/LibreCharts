# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""The default shortcuts arrive in Impress, in the profile's UI language, and only there (M40)."""

import uno

from librecharts.core.shortcuts import SHORTCUTS

IMPRESS = "com.sun.star.presentation.PresentationDocument"
CALC = "com.sun.star.sheet.SpreadsheetDocument"


def _shortcuts(ctx, module):
    supplier = ctx.ServiceManager.createInstanceWithContext(
        "com.sun.star.ui.ModuleUIConfigurationManagerSupplier", ctx
    )
    return supplier.getUIConfigurationManager(module).getShortCutManager()


def _event(letter):
    event = uno.createUnoStruct("com.sun.star.awt.KeyEvent")
    event.KeyCode = uno.getConstantByName(f"com.sun.star.awt.Key.{letter}")
    event.Modifiers = uno.getConstantByName(
        "com.sun.star.awt.KeyModifier.SHIFT"
    ) | uno.getConstantByName("com.sun.star.awt.KeyModifier.MOD1")
    return event


def _command(manager, letter):
    try:
        return manager.getCommandByKeyEvent(_event(letter))
    except Exception:  # NoSuchElementException: the key is free
        return ""


def test_impress_knows_every_shortcut(ctx):
    manager = _shortcuts(ctx, IMPRESS)
    found = {command: _command(manager, letter) for command, letter in SHORTCUTS.items()}
    assert found == {command: f"org.librecharts:{command}" for command in SHORTCUTS}


def test_calc_keeps_its_keys(ctx):
    manager = _shortcuts(ctx, CALC)
    for letter in SHORTCUTS.values():
        assert not _command(manager, letter).startswith("org.librecharts:"), letter
