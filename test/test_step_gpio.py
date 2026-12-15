"""Unit test (pytest, no simulator): test/rtl_bench.py step_gpio, which the
RTL benches (RtlBench, test_stranger_rtl.StrangerBench) use, accepts both
shapes a GPIO device's step() may return, as sw/pemu/bench.py ModelBench does:
an int (pins pulled low) or a (low, high) tuple. Round 5 judge 4 rerun,
stranger/ROUND5-DEVIATIONS.md section 7.

    python3 -m pytest -q test/test_step_gpio.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sw"))
from rtl_bench import step_gpio            # noqa: E402
from pemu.bench import ModelBench          # noqa: E402


class Dev:
    def __init__(self, r):
        self.r, self.seen = r, None

    def step(self, wires):
        self.seen = wires
        return self.r


def test_int_shape():
    assert step_gpio([Dev(0b0001), Dev(0b0100)], 0x55) == (0b0101, 0)


def test_tuple_shape():
    assert step_gpio([Dev((0b0010, 0b1000)), Dev((0, 0b0001))], 0) == (0b0010, 0b1001)


def test_mixed_shapes_and_wires_passed():
    a, b = Dev(0b0001), Dev((0b0010, 0b0100))
    assert step_gpio([a, b], 0x1234) == (0b0011, 0b0100)
    assert a.seen == b.seen == 0x1234


def test_same_as_model_bench():
    """ModelBench applies the same rule: one clock with both shapes gives the
    same dev_low / dev_high as step_gpio."""
    devs = [Dev(0b0001), Dev((0b0010, 0b1000))]
    b = ModelBench()
    for d in devs:
        b.gpio(d)
    b._cycle()
    low, high = step_gpio(devs, b.wires)
    assert (b.dev_low, b.dev_high) == (low & 0xFF, high & 0xFF) == (0b0011, 0b1000)
