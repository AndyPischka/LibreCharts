# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Minimal test runner for UNO integration tests. Runs under LibreOffice's own Python.

Started by scripts/test_lo.py: ``python runner.py <pipe-name> [module]``. Connects to the soffice
listening on that pipe, calls every ``test_*(ctx)`` function of the given ``tests/lo`` module (or of
all ``test_*.py`` modules) in file order, prints PASS/FAIL per test, then always asks LibreOffice to
terminate. ``python runner.py --list`` prints the module names.
"""

import contextlib
import gc
import importlib
import inspect
import sys
import time
import traceback
from pathlib import Path

import uno

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent.parent / "src")]

import helpers  # noqa: E402 - needs the path above

CONNECT_TIMEOUT_S = 60


def connect(pipe: str):
    local = uno.getComponentContext()
    resolver = local.ServiceManager.createInstanceWithContext(
        "com.sun.star.bridge.UnoUrlResolver", local
    )
    deadline = time.monotonic() + CONNECT_TIMEOUT_S
    while time.monotonic() < deadline:
        try:
            return resolver.resolve(f"uno:pipe,name={pipe};urp;StarOffice.ComponentContext")
        except Exception:
            time.sleep(0.5)
    raise SystemExit(f"could not connect to soffice on pipe {pipe!r}")


def modules() -> list[str]:
    return [path.stem for path in sorted(HERE.glob("test_*.py"))]


def collect(only=None):
    for path in sorted(HERE.glob("test_*.py")):
        if only is not None and path.stem != only:
            continue
        module = importlib.import_module(path.stem)
        functions = inspect.getmembers(module, inspect.isfunction)
        for name, fn in sorted(functions, key=lambda item: item[1].__code__.co_firstlineno):
            if name.startswith("test_") and fn.__module__ == module.__name__:
                yield f"{path.stem}::{name}", fn


def _alive(ctx) -> bool:
    try:
        ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
    except Exception:
        return False
    return True


def main() -> int:
    if sys.argv[1] == "--list":
        print("\n".join(modules()))
        return 0
    only = sys.argv[2] if len(sys.argv) > 2 else None
    ctx = connect(sys.argv[1])
    desktop = ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
    passed = failed = skipped = 0
    try:
        for test_id, fn in collect(only):
            try:
                fn(ctx)
            except helpers.Skip as reason:
                skipped += 1
                print(f"SKIP {test_id}: {reason}")
                continue
            except Exception:
                failed += 1
                print(f"FAIL {test_id}\n{traceback.format_exc()}")
                if not _alive(ctx):
                    # Every further test would only fail on the dead connection.
                    print(f"ABORT LibreOffice is gone after {test_id}; remaining tests not run")
                    break
            else:
                passed += 1
                print(f"PASS {test_id}")
            finally:
                # Release this test's UNO proxies now, on this thread, while no document
                # teardown is in progress. Letting them linger made the bridge release them
                # during the next test's document close, which crashes headless Linux
                # LibreOffice (issue #4: SIGSEGV in SfxItemPool during SdrObject teardown).
                gc.collect()
                time.sleep(0.1)
        if passed + failed and not _alive(ctx):
            failed += 1
            print("ABORT LibreOffice died after the last test of this run")
    finally:
        with contextlib.suppress(Exception):  # connection drops while LibreOffice shuts down
            desktop.terminate()
    print(f"{passed} passed, {failed} failed, {skipped} skipped")
    # A run without any test is an error (wrong module name); one with only skips is not.
    return 1 if failed or not (passed or skipped) else 0


if __name__ == "__main__":
    sys.exit(main())
