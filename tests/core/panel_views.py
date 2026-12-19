"""Reading the sidebar's content in tests."""

from librecharts.core.panel import (
    Button,
    Choice,
    Control,
    Entry,
    Flow,
    Icons,
    Label,
    Panel,
    Swatches,
    Toggle,
)


def buttons(panel: Panel, section: str) -> list[Button]:
    """Every button of a section, the ones in grids included, top to bottom."""
    found: list[Button] = []
    shown = panel.section(section)
    for control in shown.controls if shown else ():
        if isinstance(control, Button):
            found.append(control)
        elif isinstance(control, Icons | Flow):
            found.extend(control.buttons)
    return found


def commands(control: Control) -> list[str]:
    """Every command a control can send."""
    if isinstance(control, Button):
        return [control.command]
    if isinstance(control, Icons | Flow):
        return [button.command for button in control.buttons]
    if isinstance(control, Choice):
        return [option.command for option in control.options]
    if isinstance(control, Toggle):
        return [control.command_on, control.command_off]
    if isinstance(control, Swatches):
        return [colour.command for colour in control.colours]
    if isinstance(control, Entry):
        return [action.command for action in control.actions]
    return []


def every_command(panel: Panel) -> list[str]:
    return [
        command
        for section in (*panel.charts, *panel.presentation)
        for control in section.controls
        for command in commands(control)
    ]


def label(panel: Panel, key: str) -> str:
    control = panel.find(key)
    return control.text if isinstance(control, Label) else ""


def choice(panel: Panel, key: str) -> Choice:
    control = panel.find(key)
    assert isinstance(control, Choice), key
    return control


def toggle(panel: Panel, key: str) -> Toggle:
    control = panel.find(key)
    assert isinstance(control, Toggle), key
    return control


def entries(panel: Panel) -> list[Entry]:
    shown = panel.section("annotations")
    return [c for c in (shown.controls if shown else ()) if isinstance(c, Entry)]
