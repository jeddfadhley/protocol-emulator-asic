"""Local checks only. Run with PYTHONPATH=sw python3 -B stranger/g07/check.py [--all]."""

import asyncio
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from pemu.bench import ModelBench
from pemu.model import Effects

import handin

HERE = Path(__file__).resolve().parent


def decode(bits):
    """Reconstruct from the flags and the ones placed so far, as in TASK.md."""
    assert 9 <= len(bits) <= 25 and sum(bits) % 2 == 0, bits
    rows = [i for i in range(4) if bits[i]]
    cols = [w for w, b in zip((8, 4, 2, 1), bits[4:8]) if b]
    tile = [0] * 4
    pos = 8
    for r in rows:
        for w in cols:
            if ((w == cols[-1] and not tile[r]) or
                    (r == rows[-1] and not any(row & w for row in tile))):
                tile[r] |= w
            else:
                assert pos < len(bits) - 1
                tile[r] |= w * bits[pos]
                pos += 1
    assert pos == len(bits) - 1
    assert rows == [i for i, row in enumerate(tile) if row]
    assert cols == [w for w in (8, 4, 2, 1) if any(row & w for row in tile)]
    return tile


def check(changes, start, end, expected):
    """Derive bits from CLK highs, then demand exact nominal edges on both pins."""
    changes = [(t, v) for t, v in changes if t < end]
    while changes[1:] and changes[1][0] <= start:
        changes.pop(0)
    assert changes[0][0] <= start and changes[0][1] == 0
    blocks = []
    block = []
    for i, (t, value) in enumerate(changes[1:], 1):
        until = changes[i + 1][0] if i + 1 < len(changes) else end
        if value == 0 and until - t >= 1956:
            blocks.append(block + [(t, 0)])
            block = []
        else:
            block.append((t, value))
    assert not block and len(blocks) == len(expected)
    previous_end = None
    frames = []
    for edges, msg in zip(blocks, expected):
        highs = [(t, v >> 1) for t, v in edges if v & 1]
        bits = [b for t, b in highs]
        assert decode(bits) == msg, (msg, bits)
        t = highs[0][0] - 50
        assert t > start if previous_end is None else t - previous_end >= 2000
        nominal = []
        level = 0
        for b in bits:
            for offset, value in ((0, 2*b), (50, 2*b+1), (150, 2*b)):
                if value != level:
                    nominal.append((t + offset, value))
                    level = value
            t += 200
        if level:
            nominal.append((t, 0))
        assert edges == nominal, (msg, edges, nominal)
        previous_end = t
        frames.append(bits)
    assert previous_end is None or end - previous_end >= 2000
    return frames


def runner():
    cases = HERE / "cases.json"
    msgs = [item["msg"] for item in json.loads(cases.read_text())]
    with tempfile.TemporaryDirectory(dir=HERE) as folder:
        trace = Path(folder) / "trace.txt"
        log = subprocess.check_output(
            [sys.executable, "-B", "stranger/kit/run_tx.py", "g07", str(cases),
             "--trace", str(trace)], text=True)
        print(log, end="")
        end, start = map(int, re.search(r"(\d+) clocks, .*returned at clock (\d+)", log).groups())
        changes = []
        for line in trace.read_text().splitlines():
            t, v = line.split()
            level = int(v, 16) & 3
            if not changes or changes[-1][1] != level:
                changes.append((int(t), level))
    frames = check(changes, start, end, msgs)
    assert frames[0] == [int(b) for b in "101011100001"]
    print("Exact waveform and decoded tiles OK. Lengths:", [len(b) for b in frames])


async def sweep():
    """Speed up the exhaustive pass by omitting clocks between instructions.

    No input sampling, DMA, other engines or RAM traffic. Each MAC command
    finishes within a tick. Count the delay ticks in the edge timestamps.
    """
    bench = ModelBench()
    await handin.setup(bench)
    await bench.run(1)  # restart
    core = bench.core
    engine, mac = core.engines[0], core.mac
    assert core.pin_oe & 3 == 3 and mac.en and mac.owner == 0
    flags = pins = longest = 0
    for word in range(65536):
        msg = [(word >> shift) & 15 for shift in (12, 8, 4, 0)]
        assert pins == 0 and not engine.txf
        engine.txf.append(word)
        changes = [(0, 0)]
        clocks = 0
        while True:
            fx = Effects()
            engine.execute(0, flags, core.imem[0], fx, mac)
            assert not engine.stalled and not fx.oe_mask and not fx.late_val
            if fx.tx_pop:
                engine.txf.pop()
            flags = (flags & ~fx.flag_clr) | fx.flag_set
            if fx.mac_cmd is not None:
                mac.step(False, core.ram, fx.mac_cmd)
                for _ in range(engine.clkdiv):
                    if not mac.busy:
                        break
                    mac.step(mac.request()[0], core.ram)
                assert not mac.busy
            new = (pins & ~fx.out_mask) | fx.out_val
            if pins != new:
                changes.append((clocks, new))
                pins = new
            clocks += (1 + engine.delay) * (engine.clkdiv + 1)
            engine.time = (engine.time + engine.delay) & 65535
            engine.delay = 0
            assert clocks < 20000
            if engine.pc == 0:
                break
        check(changes, 0, clocks, [msg])
        longest = max(longest, clocks)
    print("All 65536 tiles OK. Longest pull-to-pull interval:", longest, "clocks")


if __name__ == "__main__":
    runner()
    if "--all" in sys.argv:
        asyncio.run(sweep())
