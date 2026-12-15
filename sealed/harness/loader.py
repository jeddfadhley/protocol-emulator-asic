"""Load one sealed test file and run it on a SealedBench, classifying the
outcome. Shared by the model runner and the cocotb module."""

import asyncio
import sys
import importlib.util
import traceback

from shim import BudgetExceeded, Unsupported

sys.dont_write_bytecode = True  # never write into the received folder


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not asyncio.iscoroutinefunction(getattr(mod, "test", None)):
        raise TypeError("the file does not define 'async def test(bench)'")
    return mod


def _short(exc):
    msg = f"{type(exc).__name__}: {exc}".strip()
    return msg if len(msg) <= 600 else msg[:600] + " ..."


def classify(exc):
    """(status, message) for an exception raised by a test (None = passed)."""
    if exc is None:
        return "pass", ""
    if isinstance(exc, Unsupported):
        return "skip", _short(exc)
    if isinstance(exc, AssertionError):
        tb = traceback.extract_tb(exc.__traceback__)
        where = next((f"line {f.lineno}: {f.line}" for f in reversed(tb)
                      if f.filename.endswith(".py") and "/harness/" not in f.filename), "")
        return "fail", (_short(exc) + (f"  [{where}]" if where else ""))
    if isinstance(exc, BudgetExceeded):
        return "error", _short(exc)
    return "error", _short(exc) + " | " + "".join(
        traceback.format_exception_only(type(exc), exc)).strip()[:200]
