"""Runs run_tx.py with every host write/read slowed to ~SLOW clocks (as over
SPI on the RTL), to check the FIFO never runs dry inside a frame.
    python3 slowhost.py SLOW f09b MSGS.json --trace OUT.txt"""
import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(TOP, "sw"))
from pemu.bench import ModelBench  # noqa: E402

SLOW = int(sys.argv.pop(1))
_w, _r = ModelBench.write, ModelBench.read


async def write(self, addr, value):
    for _ in range(SLOW - 1):
        self._cycle()
    await _w(self, addr, value)


async def read(self, addr, pop=True):
    for _ in range(SLOW - 3):
        self._cycle()
    return await _r(self, addr, pop)


ModelBench.write, ModelBench.read = write, read
sys.argv[0] = os.path.join(TOP, "stranger/kit/run_tx.py")
runpy.run_path(sys.argv[0], run_name="__main__")
