"""Margin test: the kit's runner, with uio_in reaching the chip one clock late
(the engines talk over uio2-7). Arguments as run_receive.py."""
import os
import runpy
import sys

KIT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "kit")
sys.path[:0] = [os.path.join(KIT, "..", "..", "sw"), KIT]
from pemu.model import Core  # noqa: E402

inner, last = Core.clock, [0]


def clock(self, ui=0, uio=0, **kw):
    last[0], old = uio, last[0]
    return inner(self, ui, old, **kw)


Core.clock = clock
sys.argv = sys.argv[1:] if sys.argv[1].endswith(".py") else ["run_receive.py"] + sys.argv[1:]
runpy.run_path(os.path.join(KIT, "run_receive.py"), run_name="__main__")
