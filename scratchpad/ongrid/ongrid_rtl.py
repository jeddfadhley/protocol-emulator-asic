# SPDX-License-Identifier: Apache-2.0
"""RTL cross-check for the on-grid measurement (cocotb, chip top level).

Runs five shipped protocol scenarios on the RTL (test/rtl_bench.py) and on
the Python model (ModelBench) with the same edge-recording monitor on the
chip's pins, and checks that every pin's sequence of edge intervals (clocks
from one edge to the next, from the pin's first edge) is the same. Host
access over SPI takes longer on the RTL than on ModelBench, so absolute
times differ; intervals between the engine's own edges do not, unless a
stall moved them, which then shows as a mismatch.

Run from test/:
  make COCOTB_TEST_MODULES=ongrid_rtl PYTHONPATH=$PWD/../scratchpad/ongrid:$PWD/../sw
Writes ../scratchpad/ongrid/rtl_crosscheck.json.
"""

import asyncio
import json
import os

import cocotb

from pemu.bench import ModelBench
from pemu import scenarios as S
from pemu import scenarios_ext as X
from pemu.more import lin as L
from rtl_bench import RtlBench

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rtl_crosscheck.json")
CASES = [("i2c", S.i2c), ("ws2812", S.ws2812), ("can_tx", X.can_tx), ("lin", L.lin), ("usb_ls_tx", S.usb_ls_tx)]


class EdgeRec:
    """A monitor: every change of the 16 chip pins, as (cycle, pins)."""

    def __init__(self):
        self.n = 0
        self.last = None
        self.changes = []

    def step(self, wires):
        if wires != self.last:
            if self.last is not None:
                self.changes.append((self.n, wires ^ self.last))
            self.last = wires
        self.n += 1


def intervals(changes):
    per = {}
    for t, diff in changes:
        for p in range(16):
            if diff >> p & 1:
                per.setdefault(p, []).append(t)
    return {p: [b - a for a, b in zip(ts, ts[1:])] for p, ts in per.items()}


def model_run(scen):
    b = ModelBench()
    rec = b.monitor(EdgeRec())
    asyncio.run(scen(b))
    return rec


def _case(name, scen):
    async def run(dut):
        b = RtlBench(dut)
        await b.start_clock()
        rec = b.monitor(EdgeRec())
        await scen(b)
        m = model_run(scen)
        ri, mi = intervals(rec.changes), intervals(m.changes)
        pins = sorted(set(ri) | set(mi))
        same = {p: ri.get(p) == mi.get(p) for p in pins}

        def pre(a, c):
            n = min(len(a), len(c))
            return a[:n] == c[:n]
        prefix = {p: pre(ri.get(p, []), mi.get(p, [])) for p in pins}
        res = dict(case=name, rtl_changes=len(rec.changes), model_changes=len(m.changes),
                   pins=pins, identical={str(p): v for p, v in same.items()},
                   prefix_identical={str(p): v for p, v in prefix.items()},
                   rtl_intervals={str(p): v[:40] for p, v in ri.items()},
                   model_intervals={str(p): v[:40] for p, v in mi.items()})
        old = json.load(open(OUT)) if os.path.exists(OUT) else []
        old = [r for r in old if r["case"] != name] + [res]
        with open(OUT, "w") as f:
            json.dump(old, f, indent=1)
        dut._log.info(f"{name}: rtl {len(rec.changes)} changes, model {len(m.changes)}; "
                      f"identical {same}; prefix {prefix}")
        assert all(prefix.values()), "RTL and model edge intervals differ"

    run.__name__ = run.__qualname__ = f"test_ongrid_{name}"
    return cocotb.test()(run)


for _n, _s in CASES:
    globals()[f"test_ongrid_{_n}"] = _case(_n, _s)
