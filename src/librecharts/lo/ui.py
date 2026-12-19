# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Small UI helpers: the user's UI locale, messages (info bar or box) and LibreOffice commands."""

from __future__ import annotations

import contextlib
import threading
import traceback
from collections.abc import Callable
from typing import Any

import uno
import unohelper
from com.sun.star.awt import XCallback
from com.sun.star.beans import PropertyValue

_INFOBOX = uno.Enum("com.sun.star.awt.MessageBoxType", "INFOBOX")
_QUERYBOX = uno.Enum("com.sun.star.awt.MessageBoxType", "QUERYBOX")
_BUTTONS_OK = 1  # com.sun.star.awt.MessageBoxButtons.BUTTONS_OK
_BUTTONS_YES_NO = 3  # com.sun.star.awt.MessageBoxButtons.BUTTONS_YES_NO
_RESULT_YES = 2  # com.sun.star.awt.MessageBoxResults.YES
_BAR_INFO, _BAR_SUCCESS = 0, 1  # com.sun.star.frame.InfobarType
MESSAGE_BAR = "org.librecharts.message"
_EXTENSION_ID = "org.librecharts.extension"
_DONE_SECONDS = 6.0  # how long a success message stays
_READY_ATTEMPTS, _READY_RETRY_S = 20, 0.25


def prop(name: str, value: Any) -> PropertyValue:
    p = PropertyValue()
    p.Name, p.Value = name, value
    return p


def ui_locale(ctx: Any) -> str:
    """LibreOffice's UI locale, e.g. ``de-DE``; empty if it cannot be read."""
    try:
        provider = ctx.getValueByName("/singletons/com.sun.star.configuration.theDefaultProvider")
        access = provider.createInstanceWithArguments(
            "com.sun.star.configuration.ConfigurationAccess",
            (prop("nodepath", "/org.openoffice.Setup/L10N"),),
        )
        return str(access.ooLocale or "")
    except Exception:
        return ""


def extension_url(ctx: Any) -> str:
    """The extension's folder as a URL, or empty if it cannot be found."""
    try:
        provider = ctx.getValueByName(
            "/singletons/com.sun.star.deployment.PackageInformationProvider"
        )
        return str(provider.getPackageLocation(_EXTENSION_ID)).rstrip("/")
    except Exception:
        return ""


def uno_command(ctx: Any, frame: Any, command: str) -> None:
    """Dispatch a LibreOffice command such as ``.uno:EnterGroup`` in ``frame``."""
    helper = ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.DispatchHelper", ctx)
    helper.executeDispatch(frame, command, "", 0, ())


def is_visible(frame: Any) -> bool:
    """Whether ``frame`` has a window the user can see (not so for hidden documents)."""
    with contextlib.suppress(Exception):
        return bool(frame.getContainerWindow().isVisible())
    return False


def end_text_editing(ctx: Any, controller: Any) -> None:
    """Leave the text the user is editing, if any; its shape stays selected.

    While a text is edited, LibreOffice discards what is written to its shape, and *Delete* removes
    a character instead of the shape.
    """
    uno_command(ctx, controller.getFrame(), ".uno:SelectObject")


def show_info(ctx: Any, frame: Any, message: str, *, done: bool = False) -> None:
    """Tell the user ``message`` in an info bar above the document, without a click to go on.

    The bar replaces the previous message. With ``done`` (a success message) it goes away by itself;
    hints and errors stay until the user closes them or the next message comes. A report of several
    lines, and any message where no info bar can be shown, comes in a box. Where there is no window
    (headless, hidden documents) the message is printed.
    """
    window = None
    with contextlib.suppress(Exception):
        window = frame.getContainerWindow()
    if window is None or not window.isVisible():
        print(message)
        return
    if "\n" in message or not _show_bar(ctx, frame, message, done):
        _show_box(ctx, window, message)


def _show_bar(ctx: Any, frame: Any, message: str, done: bool) -> bool:
    """Whether ``message`` is now shown in the LibreCharts info bar of ``frame``."""
    try:
        controller = frame.getController()
        key = str(controller.getModel().RuntimeUID)
        _expiring.pop(key, None)  # first: an earlier message must not remove the new bar
        if controller.hasInfobar(MESSAGE_BAR):
            controller.removeInfobar(MESSAGE_BAR)
        kind = _BAR_SUCCESS if done else _BAR_INFO
        controller.appendInfobar(MESSAGE_BAR, "LibreCharts", message, kind, (), True)
        if not controller.hasInfobar(MESSAGE_BAR):
            return False
        if done:
            _expiring[key] = _Expiry(ctx, key, controller)
        return True
    except Exception:  # no info bar container in this window, or not yet (document just opened)
        traceback.print_exc()
        return False


def _show_box(ctx: Any, window: Any, message: str) -> None:
    toolkit = ctx.ServiceManager.createInstanceWithContext("com.sun.star.awt.Toolkit", ctx)
    box = toolkit.createMessageBox(window, _INFOBOX, _BUTTONS_OK, "LibreCharts", message)
    box.execute()
    box.dispose()


# Success messages that will go away, by document: only the latest one may remove the bar.
_expiring: dict[str, _Expiry] = {}


class _Expiry(unohelper.Base, XCallback):
    """Removes the info bar of a success message after a while, on the main thread."""

    def __init__(self, ctx: Any, key: str, controller: Any) -> None:
        self.key, self.controller = key, controller
        self._async = ctx.ServiceManager.createInstanceWithContext(
            "com.sun.star.awt.AsyncCallback", ctx
        )
        timer = threading.Timer(_DONE_SECONDS, self._post)
        timer.daemon = True  # never keeps LibreOffice from closing
        timer.start()

    def _post(self) -> None:
        with contextlib.suppress(Exception):  # LibreOffice may be closing
            self._async.addCallback(self, None)  # None: void any, see lo/resize.py

    def notify(self, data: Any) -> None:
        if _expiring.get(self.key) is not self:  # a newer message owns the bar
            return
        del _expiring[self.key]
        with contextlib.suppress(Exception):  # the document may be closed
            if self.controller.hasInfobar(MESSAGE_BAR):
                self.controller.removeInfobar(MESSAGE_BAR)


def later(ctx: Any, action: Callable[[], None]) -> None:
    """Run ``action`` on the main thread once the current command or event is finished."""
    callback = ctx.ServiceManager.createInstanceWithContext("com.sun.star.awt.AsyncCallback", ctx)
    callback.addCallback(_Later(action), None)  # None: void any, see lo/resize.py


class _Later(unohelper.Base, XCallback):
    def __init__(self, action: Callable[[], None]) -> None:
        self.action = action

    def notify(self, data: Any) -> None:
        try:
            self.action()
        except Exception:
            # Never let an exception escape into LibreOffice's callback processing.
            traceback.print_exc()


_waiting: dict[str, _WhenReady] = {}


def when_ready(ctx: Any, key: str, show: Callable[[], bool]) -> None:
    """Call ``show`` on the main thread until it returns ``True``, for a few seconds at most.

    For info bars of a document that is just being opened: the document-open job runs before the
    view is complete, and until then ``appendInfobar`` raises "Could not create Infobar". Only one
    ``show`` per ``key`` waits at a time.
    """
    if key not in _waiting:
        _waiting[key] = _WhenReady(ctx, key, show)


class _WhenReady(unohelper.Base, XCallback):
    def __init__(self, ctx: Any, key: str, show: Callable[[], bool]) -> None:
        self.key, self.show = key, show
        self.attempts = 0
        self._async = ctx.ServiceManager.createInstanceWithContext(
            "com.sun.star.awt.AsyncCallback", ctx
        )
        self._post()

    def _post(self) -> None:
        self._async.addCallback(self, None)  # None: void any, see lo/resize.py

    def notify(self, data: Any) -> None:
        self.attempts += 1
        try:
            shown = self.show()
        except Exception:  # no info bar container yet, or the document closed meanwhile
            shown = False
        try:
            if shown or self.attempts >= _READY_ATTEMPTS:
                _waiting.pop(self.key, None)
            else:
                threading.Timer(_READY_RETRY_S, self._post).start()
        except Exception:
            # Never let an exception escape into LibreOffice's callback processing.
            traceback.print_exc()
            _waiting.pop(self.key, None)


def ask(ctx: Any, frame: Any, message: str) -> bool:
    """Ask a yes/no question; ``False`` where there is no window to ask in (headless)."""
    window = None
    with contextlib.suppress(Exception):
        window = frame.getContainerWindow()
    if window is None or not window.isVisible():
        print(message)
        return False
    toolkit = ctx.ServiceManager.createInstanceWithContext("com.sun.star.awt.Toolkit", ctx)
    box = toolkit.createMessageBox(window, _QUERYBOX, _BUTTONS_YES_NO, "LibreCharts", message)
    try:
        return box.execute() == _RESULT_YES
    finally:
        box.dispose()
