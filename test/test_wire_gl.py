# SPDX-License-Identifier: Apache-2.0
"""A wire-judged hand-in (the invented-protocols round, stranger/<id>-inv-<vendor>)
on the routed netlist with cell delays. The driver is test/wire_gl.py.

The hand-in and its attempt.py run unchanged, as in test_wire_rtl.py: the same
seed rule, every host access over SPI, both of the round's decoders on the
capture. The bench is test_gl_programs.LockstepBench, in two steps:

  RTL (GATES unset): the model is clocked alongside the RTL and compared on
    every clock and every host read; the core's bus operations are recorded.
  gates (GATES=yes): the model replays that recorded bus, with the netlist's
    own input pins, and must equal the netlist's pins on every clock. The pins
    must also equal the RTL's clock for clock, and every byte the host read
    over SPI must equal the RTL run's (the gate-level check on MISO).

delay_ns is the time from the last rising clock edge to each of the first 400
output changes: 0 on the RTL, and different at each corner on the gates, which
shows that the delays were applied.

Output: WIRE_OUT/<name>.<rtl|typ|slow|fast>.json, .pins.gz, .host.json.gz; the
.json is written last and in one step, so a stopped run leaves none. On the
gates, WIRE_RTL is the folder of the hand-in's RTL run.
GLP_SELFTEST=<clock> flips one model pin there; the run must then fail.
"""
import gzip
import importlib.util
import json
import os
import random
import time

import cocotb
from cocotb.simtime import get_sim_time
from cocotb.triggers import First, RisingEdge, ValueChange

from test_gl_programs import LockstepBench, read_rle, write_rle


class WireBench(LockstepBench):
    def __init__(self, dut, bus=None):
        super().__init__(dut, bus)
        self.host = []          # bytes returned by every SPI transaction that reads
        self.delays = []

    async def start_clock(self, strap=0):
        await super().start_clock(strap)
        cocotb.start_soon(self._delay())

    async def _half_clock(self):
        """Not needed: no wire-judged hand-in has a half-clock monitor."""

    def monitor(self, dev):
        assert not getattr(dev, "half_clock", False), "half-clock monitors are not supported here"
        return super().monitor(dev)

    async def _delay(self):
        d, rise = self.dut, None
        edge, out = RisingEdge(d.clk), (ValueChange(d.uio_out), ValueChange(d.uo_out))
        while len(self.delays) < 400:
            if await First(edge, *out) is edge:
                rise = get_sim_time("ps")
            elif rise is not None:
                self.delays.append((get_sim_time("ps") - rise) / 1000)

    async def transfer(self, tx):
        rx = await super().transfer(tx)
        if tx[0] & 0x80:
            self.host.append([tx[0], *rx[1:]])
        return rx


def _dump(path, obj):
    with gzip.open(path, "wt") as f:
        json.dump(obj, f)


def _read(path):
    with gzip.open(path, "rt") as f:
        return json.load(f)


@cocotb.test()
async def test_wire_gl(dut):
    name, wdir, seed, out = (os.environ[k] for k in ("WIRE", "WIRE_DIR", "WIRE_SEED", "WIRE_OUT"))
    gates = os.environ.get("GATES") == "yes"
    level = os.environ["WIRE_CORNER"] if gates else "rtl"
    base, rtl = os.path.join(out, name), os.path.join(os.environ.get("WIRE_RTL", out), name)
    spec = importlib.util.spec_from_file_location(f"attempt_{name}", os.path.join(wdir, name, "attempt.py"))
    att = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(att)
    key = getattr(att, "SEED_KEY", name)

    b = WireBench(dut, _read(rtl + ".bus.json.gz") if gates else None)
    await b.start_clock()
    t0, rep, why = time.time(), None, None
    try:
        rep = await att.scenario(b, random.Random(f"{key}:{seed}"))
    except AssertionError as e:
        why = f"FAIL: {e}"
        rep = dict(getattr(att._J.scenario, "last", {}) or {})
    except Exception as e:      # noqa: BLE001 - recorded as a FAIL
        why = f"raised {e!r}"
    judged = b.cycles           # the clock count rtl-verdicts.txt reports
    await b.run(2)              # the last clock's pins reach the compare
    wall = time.time() - t0

    write_rle(f"{base}.{level}.pins.gz", b.pins)
    _dump(f"{base}.{level}.host.json.gz", b.host)
    vs_rtl = None
    if gates:
        rt, host = read_rle(rtl + ".rtl.pins.gz"), _read(rtl + ".rtl.host.json.gz")
        vs_rtl = {"pins_equal": rt == b.pins, "host_reads_equal": host == b.host,
                  "rtl_clocks": len(rt), "host_reads": len(host),
                  "first_difference": next((i for i, (p, q) in enumerate(zip(rt, b.pins)) if p != q), None)}
    else:
        _dump(base + ".bus.json.gz", b.record)
    decoded = why is None and (rep or {}).get("verdict") == "PASS"
    ok = decoded and b.mismatch is None and (vs_rtl is None or vs_rtl["pins_equal"] and vs_rtl["host_reads_equal"])
    res = {"protocol": name, "level": level, "seed": f"{key}:{seed}",
           "clk_ns": float(os.environ.get("PEMU_CLK_NS", "20")),
           "verdict": "PASS" if ok else "FAIL", "decoders": "PASS" if decoded else "FAIL", "why": why,
           "clocks": judged, "clocks_compared": b.compared, "edges_compared": b.edges,
           "reads_compared": None if gates else b.reads, "lockstep": b.mismatch is None,
           "first_mismatch": b.mismatch, "vs_rtl": vs_rtl,
           "delay_ns": [min(b.delays), max(b.delays)] if b.delays else None,
           "wall_s": round(wall, 1), "report": rep}
    with open(f"{base}.{level}.tmp", "w") as f:
        json.dump(res, f, indent=1, default=str)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f"{base}.{level}.tmp", f"{base}.{level}.json")
    dut._log.info("wire_gl %s", json.dumps({k: v for k, v in res.items() if k != "report"}, default=str))
    assert ok, f"{name} {level}: {why or b.mismatch or vs_rtl}"
