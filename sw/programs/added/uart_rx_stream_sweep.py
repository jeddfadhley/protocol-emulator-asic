"""Sender-rate sweep for uart_rx and uart_rx_stream on the Python model.

    cd sw && python3 programs/added/uart_rx_stream_sweep.py PROG CLKDIV MODE LO HI [N]

PROG uart_rx | uart_rx_stream | uart_rx_glitch; MODE single (frames 4 idle bits apart) or
stream (no idle; GAP=<bits> env, may be fractional, sets an idle gap). The sender's bit time is (8*(CLKDIV+1)) / (1 + e) clocks,
e = LO..HI percent in 0.1 % steps (positive = sender fast). Each rate runs
PHASES (default 8) times with a random sub-bit phase of the first edge and
random data (always including 00 FF 55 AA). Pass = in every run exactly the
bytes sent, in order, and flag 0 clear. N bytes per run: 8 single, 32 stream.
"""
import asyncio, os, random, sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from pemu.asm import assemble_file
from pemu.bench import ModelBench
from pemu.host import EngineConfig
from pemu.model import A_FLAGS

PHASES = int(os.environ.get("PHASES", 8))   # random edge phases (and data) per rate; all must pass
HERE = os.path.dirname(os.path.abspath(__file__))
RX_PIN = 11


class FracUart:
    """8N1 frames at a non-integer bit time; level as a function of the clock."""

    def __init__(self, data, tb, gap_bits, t0):
        self.n = 0
        self.edges = []          # (clock, level) sorted
        t = t0
        for b in data:
            bits = [0] + [(b >> i) & 1 for i in range(8)] + [1]
            for k, v in enumerate(bits):
                self.edges.append((t + k * tb, v))
            t += (10 + gap_bits) * tb
        self.end = t
        self.i = 0
        self.level = 1

    def step(self, wires):
        while self.i < len(self.edges) and self.edges[self.i][0] <= self.n:
            self.level = self.edges[self.i][1]
            self.i += 1
        self.n += 1
        return self.level


async def one(prog, div, e, mode, nbytes, seed):
    rnd = random.Random(seed)
    data = [0x00, 0xFF, 0x55, 0xAA] + [rnd.randrange(256) for _ in range(nbytes - 4)]
    rnd.shuffle(data)
    cpb = 8 * (div + 1)
    b = ModelBench()
    added = os.path.join(HERE, prog + ".pasm")   # uart_rx_stream, uart_rx_glitch
    p = assemble_file(added if os.path.exists(added) else os.path.join(HERE, "..", prog + ".pasm"))
    cfg = EngineConfig(clkdiv=div, in_base=RX_PIN, jmp_pin=RX_PIN, in_right=True,
                       timeout=15 if prog.endswith("stream") else 0xFFFF)
    gap = 4 if mode == "single" else float(os.environ.get("GAP", 0))
    src = b.ui(FracUart(data, cpb / (1 + e), gap,
                        200 + rnd.random() * cpb), RX_PIN - 8)
    await b.setup(0, p, 0, cfg)
    await b.start(1)
    got = []
    end = src.end + 30 * cpb
    while src.n < end:
        await b.run(cpb)
        while ((await b.status(0)) >> 8) & 7:
            got.append((await b.pop(0)) & 0xFF)
    err = (await b.read(A_FLAGS, pop=False)) & 1
    return got == data and not err


def main():
    prog, div, mode, lo, hi = sys.argv[1], int(sys.argv[2]), sys.argv[3], float(sys.argv[4]), float(sys.argv[5])
    n = int(sys.argv[6]) if len(sys.argv) > 6 else (8 if mode == "single" else 32)
    res = []
    k = round(lo * 10)
    while k <= round(hi * 10):
        e = k / 1000
        ok = all(asyncio.run(one(prog, div, e, mode, n, seed=1000 * s + k)) for s in range(PHASES))
        res.append((k / 10, ok))
        print(f"{prog} div={div} {mode} e={k/10:+.1f}% {'pass' if ok else 'FAIL'}", flush=True)
        k += 1
    passing = [x for x, ok in res if ok]
    # the contiguous band around 0
    i0 = min(range(len(res)), key=lambda i: abs(res[i][0]))
    a = b_ = i0
    while a > 0 and res[a - 1][1]: a -= 1
    while b_ < len(res) - 1 and res[b_ + 1][1]: b_ += 1
    print(f"BAND {prog} div={div} {mode}: {res[a][0]:+.1f}% .. {res[b_][0]:+.1f}%"
          f"  (passes outside band: {[x for x in passing if x < res[a][0] or x > res[b_][0]]})")


if __name__ == "__main__":
    main()
