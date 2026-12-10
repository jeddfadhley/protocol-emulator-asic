#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""How fast must the host be? For one blind attempt, on the model bench:

    python3 test/host_rate.py <attempt> [--pads 0,25,50,...] [--dir stranger]

1. The host accesses the attempt makes (each is one register read or write,
   2 data bytes; over SPI one 3-byte transaction). Reports their number and
   the densest sustained write rate: the shortest time any WINDOW (64)
   consecutive writes take, as writes and data bytes per second at the
   attempt's chip clock. Once the attempt's FIFO is full this is the rate
   the program consumes host data.
2. SPI capacity at SCK = clk/8: one access per SPI_CLOCKS (204) clocks
   (test/rtl_bench.py transfer: 24 bits x 8 clocks + CS_N set-up and release).
3. The pad sweep (test/stranger_slowhost.py): the same attempt with every
   host access delayed by `pad` idle clocks, judged by judge.py's rule with
   the stand-in. The largest pad that still passes is the slowest host the
   attempt tolerates; over SPI the host is SPI_CLOCKS - 1 clocks slower per
   access than on the judge's bench.
"""
import argparse
import asyncio
import importlib.util
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "sw"))
from pemu import sigrok            # noqa: E402
from pemu.bench import ModelBench  # noqa: E402

SPI_CLOCKS = 204
WINDOW = 64


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Rec(ModelBench):
    def __init__(self, pad):
        super().__init__()
        self.pad = pad
        self.at = []      # clock of each write
        self.reads = 0

    async def write(self, a, v):
        await self.run(self.pad)
        self.at.append(self.cycles)
        await super().write(a, v)

    async def read(self, a, pop=True):
        await self.run(self.pad)
        self.reads += 1
        return await super().read(a, pop)


def run(judge, d, proto, pad):
    att = load(os.path.join(d, proto, "attempt.py"), f"a_{proto}_{pad}")
    b = Rec(pad)
    tr = b.monitor(sigrok.Trace(b))
    want = list(asyncio.run(att.scenario(b, random.Random(f"{proto}:{judge.beacon_for(proto)}"))))
    res = sigrok.decode(att.DECODER, tr.samples, att.CHANNELS, att.SAMPLERATE,
                        getattr(att, "OPTIONS", {}), getattr(att, "STACK", ()))
    got = sigrok.texts(res, att.ANNOTATION)
    bad = [1 for ss, es, n, k, dd in res if k == "ann" and ("warn" in dd[0].lower() or "error" in dd[0].lower())]
    ok = got == want and not bad
    b.trace_samples = tr.samples
    return ok, b, att, got, want, len(bad)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("proto")
    ap.add_argument("--dir", default=os.path.join(ROOT, "stranger"))
    ap.add_argument("--pads", default="0,25,50,75,100,125,150,175,203")
    a = ap.parse_args()
    judge = load(os.path.join(ROOT, "stranger", "judge.py"), "judge")
    ok, b, att, got, want, nbad = run(judge, a.dir, a.proto, 0)
    clk = float(att.SAMPLERATE)
    at = b.at
    n = len(at)
    dense = min((at[k + WINDOW - 1] - at[k] for k in range(n - WINDOW + 1)), default=None)
    print(f"{a.proto}: chip clock {clk / 1e6:g} MHz, {n} host writes and {b.reads} reads in "
          f"{b.cycles:,} clocks (judge's bench, 1 clock each)")
    # writes while the protocol pins are active (first to last edge on the
    # attempt's channels): the host data the transmission itself consumes
    tr = b.trace_samples
    mask = 0
    for bit in att.CHANNELS.values():
        mask |= 1 << bit
    edges = [k for k in range(1, len(tr)) if (tr[k] ^ tr[k - 1]) & mask]
    if edges:
        t0, t1 = edges[0], edges[-1]
        w = [t for t in at if t0 <= t <= t1]
        if w:
            per = (t1 - t0) / len(w)
            print(f"  required: {len(w)} writes while the protocol pins are active "
                  f"(clocks {t0:,}-{t1:,}), one per {per:,.1f} clocks on average = "
                  f"{clk / per:,.0f} writes/s = {2 * clk / per:,.0f} data bytes/s")
    if dense is not None:
        per = dense / (WINDOW - 1)
        print(f"  peak: densest {WINDOW} consecutive writes, one per {per:.1f} clocks = "
              f"{clk / per:,.0f} writes/s = {2 * clk / per:,.0f} data bytes/s")
    print(f"  available: SPI at SCK = clk/8 ({clk / 8 / 1e6:g} MHz), one access per {SPI_CLOCKS} clocks = "
          f"{clk / SPI_CLOCKS:,.0f} accesses/s = {2 * clk / SPI_CLOCKS:,.0f} data bytes/s "
          f"({3 * clk / SPI_CLOCKS:,.0f} bytes/s on the wire), reads (polls) not counted")
    best = None
    for pad in [int(x) for x in a.pads.split(",")]:
        ok, b, att, got, want, nbad = run(judge, a.dir, a.proto, pad)
        inplace = sum(g == w for g, w in zip(got, want))
        print(f"  host access +{pad} clocks: {'PASS' if ok else 'FAIL'} "
              f"({inplace}/{len(want)} in place, {len(got)} decoded, {nbad} warnings, {b.cycles:,} clocks)",
              flush=True)
        if ok and (best is None or pad > best):
            best = pad
    print(f"  largest pad that passes: {best}; SPI needs +{SPI_CLOCKS - 1}")


if __name__ == "__main__":
    main()
