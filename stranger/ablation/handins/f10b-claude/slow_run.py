"""run_tx.py with every host access taking 220 clocks, like the RTL's SPI bench.
  python3 slow_run.py f10b MSGS.json --trace OUT.txt"""
import os
import runpy
import sys

K = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "kit")
sys.path[:0] = [os.path.join(K, "..", "..", "sw"), K]
from pemu.bench import ModelBench           # noqa: E402

w0, r0 = ModelBench.write, ModelBench.read


async def write(self, a, v):
    for _ in range(219):
        self._cycle()
    await w0(self, a, v)


async def read(self, a, pop=True):
    for _ in range(217):
        self._cycle()
    return await r0(self, a, pop)


ModelBench.write, ModelBench.read = write, read
runpy.run_path(os.path.join(K, "run_tx.py"), run_name="__main__")
