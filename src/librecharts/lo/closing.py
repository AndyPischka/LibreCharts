# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Close a document from outside LibreOffice's process without crashing it (ADR 0050).

The command line (``worker.py``) and the integration tests work on documents over a bridge. When a
proxy dies here, the bridge sends a release that LibreOffice handles on a thread of its own: in
order among themselves, but *not* with our calls. A shape that loses its last reference that way
while its document is being closed crashes LibreOffice. So wait for the releases, then close.

Inside LibreOffice a proxy is released at once. There is nothing to wait for, but it does no harm.
"""

from __future__ import annotations

import gc
import time
import weakref
from typing import Any

import unohelper
from com.sun.star.io import XInputStream

SETTLE_TIMEOUT_S = 20


class _Marker(unohelper.Base, XInputStream):
    """Held by nothing but a stream inside LibreOffice, see ``settle``."""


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
