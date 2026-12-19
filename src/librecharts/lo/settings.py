# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""The user's settings of the extension, kept by LibreOffice (``extension/Config.xcs``)."""

from __future__ import annotations

import traceback
from typing import Any

import uno

from librecharts.lo import ui

OPEN_DATA = "OpenDataOnInsert"  # boolean: a new chart opens its data sheet
HIDDEN_GUIDES = "HiddenGuides"  # chart kinds whose data sheet hint the user closed
COLLAPSED = "CollapsedSections"  # closed sections of the sidebar (core/panel.py)
_PATH = "/org.librecharts.Settings"
_READ, _UPDATE = "ConfigurationAccess", "ConfigurationUpdateAccess"


def read(name: str, default: Any, ctx: Any = None) -> Any:
    """The setting ``name``; ``default`` if it is not set or cannot be read.

    ``ctx`` is only needed outside LibreOffice, for tests.
    """
    try:
        value = _access(ctx or uno.getComponentContext(), _READ).getPropertyValue(name)
    except Exception:  # e.g. the extension's schema is not registered
        return default
    return default if value is None else value


def write(name: str, value: Any, ctx: Any = None) -> None:
    """Keep ``value`` as the setting ``name``; a failure is printed, never raised."""
    try:
        access = _access(ctx or uno.getComponentContext(), _UPDATE)
        if isinstance(value, tuple):  # a plain tuple arrives as a list of "any"
            uno.invoke(access, "setPropertyValue", (name, uno.Any("[]string", value)))
        else:
            access.setPropertyValue(name, value)
        access.commitChanges()
    except Exception:
        traceback.print_exc()


def _access(ctx: Any, service: str) -> Any:
    provider = ctx.getValueByName("/singletons/com.sun.star.configuration.theDefaultProvider")
    return provider.createInstanceWithArguments(
        f"com.sun.star.configuration.{service}", (ui.prop("nodepath", _PATH),)
    )
