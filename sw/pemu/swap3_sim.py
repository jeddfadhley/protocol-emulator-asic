"""swap3 on the reference model, clock for clock, with an I2C target.

    python3 -m pemu.swap3_sim [--swaps 20] [--seed 1]

Runs pemu.swap3's host program (Swap3Host, the same code the board run
uses) against the model with the XIAO's I2C target (periph.I2cTarget,
holding target_byte's pattern, stretching SCL after each ACK as an RP2040
target can). Host accesses are spaced by random gaps (seeded), so the swap
writes land at many different phases of engines 0 and 1.

Differential test: the same setup with no swaps (engine 2 runs WS2812 the
whole time). Pins 8, 9, 10 and 12 (engines 0 and 1) must be identical every
clock. Two negative controls must differ and fail the GO rule: IMEM_SEL = 7
(the swapped program lands in engines 0 and 1 too), and freeze1 (one
host write of engine 0's own first word, unchanged: one clock).

Every clock's bus inputs and pin outputs are recorded (RecCore), so the
cocotb test (test/test_swap3_rtl.py) replays the run on the RTL and checks
it clock for clock.
"""

import argparse
import json
import random
from array import array

from .bench import ModelBench
from .model import Core
from .periph import I2cTarget
from . import swap3 as S


class RecCore(Core):
    """The model, recording every clock's inputs and the pins after it."""

    def __init__(self, strap=1, record=True):
        super().__init__(strap)
        self.record = record
        self.ops = []                     # (ui, uio, we, re, rc, pre, addr, wdata, rdata)
        self.trace = array("I")           # pin_out after each clock
        self.oe = array("I")

    def clock(self, ui_in=0, uio_in=0, we=False, re=False, addr=0, wdata=0, rc=False,
              pre=False, rst_n=True):
        r = super().clock(ui_in, uio_in, we=we, re=re, addr=addr, wdata=wdata, rc=rc, pre=pre,
                          rst_n=rst_n)
        if self.record:
            self.ops.append((ui_in, uio_in, int(we), int(re), int(rc), int(pre), addr & 0x7F,
                             wdata & 0xFFFF, r if re else None))
        self.trace.append(self.pin_out)
        self.oe.append(self.pin_oe)
        return r


def _now(coro):
    try:
        coro.send(None)
    except StopIteration as e:
        return e.value
    raise RuntimeError("bench coroutine suspended")


class SimIO:
    """Swap3Host's io on the model: one bus op per clock plus a random gap
    after each access (the board's host is far slower; the gaps vary the
    phase at which each write lands)."""

    def __init__(self, seed=1, gap=(2, 60), stretch=11, record=True):
        self.core = RecCore(strap=1, record=record)
        self.b = ModelBench(self.core)
        self.b.ui_drive = 0x80            # pin 15 (the reset strap) tied high
        self.tgt = self.b.gpio(I2cTarget(S.SDA, S.SCL, address=S.I2C_ADDR, stretch=stretch))
        self.tgt.mem = [S.target_byte(i) for i in range(256)]
        self.rng = random.Random(seed)
        self.gap = gap
        self.writes = self.reads = 0

    def _gap(self):
        _now(self.b.run(self.rng.randint(*self.gap)))

    def write(self, addr, value):
        _now(self.b.write(addr, value))
        self.writes += 1
        self._gap()

    def read(self, addr):
        v = _now(self.b.read(addr))
        self.reads += 1
        self._gap()
        return v

    def wait(self, n):
        _now(self.b.run(n))

    def now(self):
        return self.b.cycles / S.CLOCK


def run(swaps=20, seed=1, control=None, ws_clocks=6000, total=None, record=True):
    """One run. swaps = 0 is the baseline: setup, start, then idle until
    `total` clocks. Returns (io, host, start clock, result)."""
    io = SimIO(seed, record=record)
    h = S.Swap3Host(io, control=control)
    if swaps:
        res = h.run(swaps, ws_clocks)
    else:
        h.setup()
        io.wait(total - io.b.cycles)
        res = h.finish()
    start = int(round(h.events[0]["t"] * S.CLOCK))
    return io, h, start, res


def differential(swaps=20, seed=1, control=None, ws_clocks=6000):
    """(swap run, baseline, first differing clock of pins 8/9/10/12 or None, verdicts)."""
    a = run(swaps, seed, control, ws_clocks)
    n = len(a[0].core.trace)
    base = run(0, seed, total=n + 0)
    ta, tb = a[0].core.trace, base[0].core.trace
    m = min(len(ta), len(tb))
    first = next((i for i in range(m) if (ta[i] ^ tb[i]) & S.E01_MASK), None)
    ja = S.judge(ta[a[2]:], a[3], swaps)
    return a, base, first, ja


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--swaps", type=int, default=20)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--ws-clocks", type=int, default=6000)
    ap.add_argument("--control", choices=["imem7", "freeze1"], default=None,
                    help="a negative control: must differ and fail")
    a = ap.parse_args(argv)
    run_, base, first, j = differential(a.swaps, a.seed, a.control, a.ws_clocks)
    out = {"swaps": a.swaps, "seed": a.seed, "control": a.control,
           "clocks": len(run_[0].core.trace), "first_difference": first,
           "host_writes": run_[0].writes, "host_reads": run_[0].reads,
           "target_log_starts": run_[0].tgt.log.count("start"), "judge": j}
    print(json.dumps(out, indent=1))
    return 0 if (first is None) == (a.control is None) and j["go"] == (a.control is None) else 1


if __name__ == "__main__":
    raise SystemExit(main())
