"""Run the kit runner with every host access stretched to K clocks (SPI-like, as on the RTL).
    python3 stranger/f09a/slowhost.py K <run_tx.py args...>"""
import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.bench import ModelBench  # noqa: E402

K = int(sys.argv[1])
w0, r0 = ModelBench.write, ModelBench.read


async def w(self, a, v):
    await self.run(K // 2)
    await w0(self, a, v)
    await self.run(K - K // 2 - 1)


async def r(self, a, pop=True):
    await self.run(K // 2)
    x = await r0(self, a, pop)
    await self.run(K - K // 2 - 3)
    return x


ModelBench.write, ModelBench.read = w, r
sys.argv = [os.path.join(HERE, "..", "kit", "run_tx.py")] + sys.argv[2:]
runpy.run_path(sys.argv[0], run_name="__main__")
