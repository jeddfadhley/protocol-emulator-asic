"""Two limits of the shipped uart_rx, on the Python model (docs/uart-rx-limits.md).

    cd sw && python3 tests/uart_rx_limits.py            # both tables, about two minutes
    cd sw && python3 tests/uart_rx_limits.py rates      # table 1 only
    cd sw && python3 tests/uart_rx_limits.py glitches   # table 2 only

Deterministic: fixed seeds, no wall clock. Everything here is a model. Nothing
runs on the board or the RTL.

Table 1, sender rate. uart_rx at CLKDIV 3 (32 clocks a bit, 1,562,500 Bd at
50 MHz) receives 8N1 frames from a sender whose bit is 32/(1+e) clocks. A row
passes only if every phase gets exactly the bytes sent and flag 0 stays clear.
Senders:
  ideal   edges at exact fractional clock times, no gap between frames
  gap0.4  the same with 0.4 idle bits between frames
  single  the same with 4 idle bits between frames
  pl011   pemu.devmodels.Pl011Tx, the sender model the 9 Dec board harness
          uses, with its bit set to the same rate. It starts each frame on a
          chip clock after one idle clock, so its frames are slower than its bits.

Table 2, glitches. The XIAO -> Chronium reverse flow (pemu.xiao_uart, the
board harness) on the model, with G short lows on the receive pin while the
engine is enabled but no block's DMA is armed yet: the window between the
setup FLUSH and the first block. The board pin is undriven during the
sender's setup and has no pull-up (test/board/2026-12-09-xiao-uart-hw-reverse).
"""
import asyncio
import io
import json
import os
import random
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SW = os.path.dirname(HERE)
sys.path[:0] = [SW, HERE]

from pemu import devmodels  # noqa: E402
from pemu.asm import assemble_file  # noqa: E402
from pemu.bench import ModelBench  # noqa: E402
from pemu.host import EngineConfig  # noqa: E402
from pemu.model import A_FLAGS  # noqa: E402

CLKDIV = 3
CPB = 8 * (CLKDIV + 1)          # chip clocks per bit
RX_PIN = 11
PHASES = 4                      # random sub-bit start phases per rate (all must pass)
NBYTES = 32
RATES = [-5.3, -5.2, -4.6, +1.3, +1.4, +1.8, +1.9, +2.3, +2.4, +4.3, +4.4]
SENDERS = ["ideal", "gap0.4", "single", "pl011"]


class FracUart:
    """8N1 frames with a bit of `tb` clocks (not a whole number), `gap` idle bits after each."""

    def __init__(self, data, tb, gap, t0):
        self.edges, t = [], t0
        for b in data:
            for k, v in enumerate([0] + [(b >> i) & 1 for i in range(8)] + [1]):
                self.edges.append((t + k * tb, v))
            t += (10 + gap) * tb
        self.end, self.n, self.i, self.level = t, 0, 0, 1

    def step(self, wires):
        while self.i < len(self.edges) and self.edges[self.i][0] <= self.n:
            self.level = self.edges[self.i][1]
            self.i += 1
        self.n += 1
        return self.level


class Pl011Model:
    """devmodels.Pl011Tx with its bit set to `tb` clocks; idle for `t0` clocks first."""

    def __init__(self, data, tb, t0):
        self.tx = devmodels.Pl011Tx(1_562_500)
        self.tx.t_bit = tb * self.tx.t_chip
        self.tx.queue.extend(data)
        self.t0, self.n = int(t0), 0
        self.starts, self.last = [], 1
        self.end = t0 + len(data) * 10.5 * tb

    def step(self, wires):
        self.n += 1
        if self.n <= self.t0:
            return 1
        v = self.tx.step(wires)
        if self.last == 1 and v == 0 and self.tx.frame is not None and self.tx.frame_t0 == self.tx.t:
            self.starts.append(self.n)
        self.last = v
        if not self.tx.busy() and self.end > self.n + 1:
            self.end = self.n + 1
        return v


async def _receive(e_pct, sender, seed):
    rnd = random.Random(seed)
    data = [0x00, 0xFF, 0x55, 0xAA] + [rnd.randrange(256) for _ in range(NBYTES - 4)]
    rnd.shuffle(data)
    tb = CPB / (1 + e_pct / 100)
    t0 = 200 + rnd.random() * CPB
    if sender == "pl011":
        src = Pl011Model(data, tb, t0)
    else:
        src = FracUart(data, tb, {"ideal": 0, "gap0.4": 0.4, "single": 4}[sender], t0)
    b = ModelBench()
    prog = assemble_file(os.path.join(SW, "programs", "uart_rx.pasm"))
    cfg = EngineConfig(clkdiv=CLKDIV, in_base=RX_PIN, jmp_pin=RX_PIN, in_right=True)
    dev = b.ui(src, RX_PIN - 8)
    await b.setup(0, prog, 0, cfg)
    await b.start(1)
    got = []
    while dev.n < src.end + 30 * CPB:
        await b.run(CPB)
        while ((await b.status(0)) >> 8) & 7:
            got.append((await b.pop(0)) & 0xFF)
    err = (await b.read(A_FLAGS, pop=False)) & 1
    return got == data and not err, src


def rate_passes(e_pct, sender):
    """True if every one of PHASES runs at sender error e_pct (positive = fast) is byte-exact."""
    return all(asyncio.run(_receive(e_pct, sender, 1000 * s + round(e_pct * 10)))[0]
               for s in range(PHASES))


def pl011_frame_clocks(e_pct):
    """Mean chip clocks from one start edge to the next in the Pl011Tx model, back to back."""
    _, src = asyncio.run(_receive(e_pct, "pl011", 7))
    s = src.starts
    return (s[-1] - s[0]) / (len(s) - 1)


def rate_table(rates=RATES, senders=SENDERS):
    return {(e, s): rate_passes(e, s) for e in rates for s in senders}


# ----------------------------------------------------------------- glitches

def glitch_run(baud, n, width, gap, total=512):
    """XIAO -> Chronium at `baud` on the model; n lows of `width` chip clocks, `gap` clocks apart,
    before the first block. Returns the rate record of run.json."""
    import test_fpga_host as tfh
    import test_real_devices as trd
    from pemu import fpga, xiao_uart

    class Glitchy:
        def __init__(self, tx):
            self.tx, self.c = tx, 0

        def step(self, wires):
            self.c += 1
            k, r = divmod(self.c, gap)
            if k < n and r < width:
                return 0
            return self.tx.step(wires)

        def busy(self):
            return self.tx.busy()

    class Sender(trd.ModelHwSender):
        def __call__(self, baud_, total_):
            super().__call__(baud_, total_)
            self.link.ser.spi.ui_devs[:] = [(Glitchy(self.tx), xiao_uart.HW_RX_PIN - 8)]
            self.link.sleep(n * gap / 50e6 + 2e-5)
            return self

        def send(self, k, data):
            self.tx.queue.extend(data)
            self.sent += data
            self.link.sleep(len(data) * 10.2 * 1.02 / self.baud + 2e-5)

    old = xiao_uart.REV_BLOCK
    xiao_uart.REV_BLOCK = 512
    try:
        link = fpga.SerialLink(ser=tfh.FakeBridge())
        with tempfile.TemporaryDirectory() as d:
            xiao_uart.run(link, io.StringIO(), [], rates=[baud], total=total, seed=103, out_dir=d,
                          block=512, hw=True, direction="reverse", sender=Sender(link))
            with open(os.path.join(d, "run.json")) as f:
                return json.load(f)["rates"][-1]
    finally:
        xiao_uart.REV_BLOCK = old


GLITCH_CASES = [  # baud, glitches, width (clocks of 20 ns), spacing (clocks)
    (1_562_500, 0, 2, 400),
    (1_562_500, 6, 2, 400),
    (1_562_500, 6, 4, 400),
    (115_200, 6, 2, 5000),
    (115_200, 6, 60, 5000),
]
KEYS = ("bytes_received", "byte_errors", "framing_blocks", "rx_overflow_blocks", "stray_bytes", "go")


def main(argv):
    what = argv[1] if len(argv) > 1 else "all"
    if what in ("all", "rates"):
        print(f"Table 1. uart_rx, CLKDIV {CLKDIV} ({CPB} clocks a bit), {PHASES} phases x {NBYTES} bytes"
              " per cell. Sender error relative to the receiver's rate, + = fast.")
        print(f"{'sender':>8} | " + " | ".join(SENDERS))
        for e in RATES:
            print(f"{e:+7.1f}% | " + " | ".join(f"{'pass' if rate_passes(e, s) else 'FAIL':>{len(s)}}"
                                                 for s in SENDERS))
        print("uart_rx re-arms its start wait 79 ticks (of 80) after a start edge. With no idle gap,"
              f" a sender faster than 80/79-1 = {80 / 79 - 1:.2%} drifts a little later each frame.")
        for e in (1.8, 2.3):
            fc = pl011_frame_clocks(e)
            print(f"Pl011Tx model at {e:+.1f}%: {fc:.2f} clocks a frame, vs {10 * CPB / (1 + e / 100):.2f}"
                  f" for its bits, so frames arrive at {10 * CPB / fc - 1:+.2%}.")
    if what in ("all", "glitches"):
        print("\nTable 2. Reverse flow on the model, 512 bytes, lows on the receive pin before the first block.")
        for baud, n, w, gap in GLITCH_CASES:
            r = glitch_run(baud, n, w, gap)
            print(f"{baud:>9,} Bd, {n} lows of {w * 20} ns, {gap * 20 / 1000:g} us apart:",
                  {k: r[k] for k in KEYS})


if __name__ == "__main__":
    main(sys.argv)
