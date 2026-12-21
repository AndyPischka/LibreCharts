# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Open and close documents nobody looks at without crashing LibreOffice (ADR 0050, ADR 0051).

``load`` opens a document without a frame. Closing a frame destroys its windows, the sidebar among
them, and LibreOffice does that on the thread that closes. Off its main thread (a call over a
bridge: the command line, the tests, a script) that crashed LibreOffice on Windows now and then.
A document without a frame has no windows to destroy.

``close`` first waits for the releases of a caller in another process. The command line
(``worker.py``) and the integration tests work on documents over a bridge. When a proxy dies there,
the bridge sends a release that LibreOffice handles on a thread of its own: in order among
themselves, but *not* with our calls. A shape that loses its last reference that way while its
document is being closed crashes LibreOffice. So wait for the releases, then close.

Inside LibreOffice a proxy is released at once. There is nothing to wait for, but it does no harm.
"""

from __future__ import annotations

import gc
import time
import weakref
from typing import Any

import uno
import unohelper
from com.sun.star.io import XInputStream

SETTLE_TIMEOUT_S = 20
_TYPES = "com.sun.star.document.TypeDetection"
_FILTERS = "com.sun.star.document.FilterFactory"


class _Marker(unohelper.Base, XInputStream):
    """Held by nothing but a stream inside LibreOffice, see ``settle``."""


def load(ctx: Any, url: str, args: tuple[Any, ...] = ()) -> Any:
    """The document at ``url`` without a frame, loaded with the media descriptor ``args``.

    Like a hidden ``loadComponentFromURL``, but nothing is shown and no window is made: there is
    no controller (``getCurrentController()`` is ``None``), so nothing that needs a view works.
    ``args`` may name the filter (``FilterName``); without one, LibreOffice detects it. Raises
    whatever LibreOffice raises when it cannot load the file, ``ValueError`` if it cannot tell
    what the file is.
    """
    descriptor = (_prop("URL", url), *args)
    filter_name = _value(descriptor, "FilterName")
    if not filter_name:
        detection = ctx.ServiceManager.createInstanceWithContext(_TYPES, ctx)
        kind, descriptor = detection.queryTypeByDescriptor(descriptor, True)
        filter_name = _value(descriptor, "FilterName") or (
            _value(detection.getByName(kind), "PreferredFilter") if kind else ""
        )
        if not filter_name:
            raise ValueError(f"no filter for {url}")
        others = (p for p in descriptor if p.Name != "FilterName")
        descriptor = (*others, _prop("FilterName", filter_name))
    filters = ctx.ServiceManager.createInstanceWithContext(_FILTERS, ctx)
    service = _value(filters.getByName(filter_name), "DocumentService")
    document = ctx.ServiceManager.createInstanceWithContext(service, ctx)
    document.load(descriptor)
    return document


def close(ctx: Any, document: Any) -> None:
    """Close ``document``, whose shapes this process may just have let go of."""
    settle(ctx)
    document.close(True)


def settle(ctx: Any, timeout_s: float = SETTLE_TIMEOUT_S) -> bool:
    """Wait until LibreOffice has handled every release this process has sent so far.

    This sends a last one behind them, for an object that holds a marker of ours, and waits until
    LibreOffice lets go of the marker. Returns ``False`` if that takes longer than ``timeout_s``.
    """
    gc.collect()  # proxies in reference cycles
    stream = ctx.ServiceManager.createInstanceWithContext("com.sun.star.io.DataInputStream", ctx)
    marker = _Marker()
    stream.setInputStream(marker)
    released = weakref.ref(marker)
    del marker, stream
    deadline = time.monotonic() + timeout_s
    while released() is not None:
        if time.monotonic() > deadline:
            return False
        time.sleep(0.001)
    return True


def _prop(name: str, value: Any) -> Any:
    p = uno.createUnoStruct("com.sun.star.beans.PropertyValue")
    p.Name, p.Value = name, value
    return p


def _value(properties: Any, name: str) -> Any:
    """The value of the property ``name`` in a sequence of ``PropertyValue``, ``None`` if absent."""
    return next((p.Value for p in properties if p.Name == name), None)
