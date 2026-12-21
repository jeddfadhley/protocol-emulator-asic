"""Offline checks only. This file is never imported by handin.py."""

import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def encode(word):
    # Build each candidate from the original strings, as specified in TASK.md.
    raw = f"{word:016b}"
    invert = str.maketrans("01", "10")
    for a in range(16):
        candidate = raw[:a].translate(invert) + raw[a:]
        if candidate.count("1") == 8:
            break
    else:
        raise ValueError(word)
    h, l = candidate[:8], candidate[8:]
    for b in range(8):
        high, low = l[:b] + h[b:], h[:b] + l[b:]
        if high.count("1") == low.count("1") == 4:
            break
    else:
        raise ValueError(word)
    header = "".join(("01", "10")[int(bit)] for bit in f"{a:04b}{b:03b}")
    return header + high + low


def writes(word):
    for i, bit in enumerate(encode(word)):
        yield 200*i, 2, int(bit) << 1
        yield 200*i + 50, 1, 1
        yield 200*i + 150, 1, 0
    yield 6000, 2, 0


def sweep():
    # Use the reference engine directly. Skip inert delay ticks and count
    # their full duration. Feed the next word each time the PC wraps to 0.
    from pemu import EngineConfig, assemble_file
    from pemu.model import Effects, Engine

    program = assemble_file(str(HERE / "even.pasm"))
    cfg = EngineConfig(set_base=0, set_count=1, out_base=1)
    engine = Engine(prog=program.prog_reg(0), trap=program.trap_reg(),
                    pinmap=cfg.pinmap(), pincfg=cfg.pincfg(program), shift=cfg.shift())
    headers = set()
    for word in range(65536):
        engine.txf.append(word)
        t, observed = 0, []
        while True:
            fx = Effects()
            engine.execute(0, 0, program.code, fx)
            if fx.tx_pop:
                engine.txf.pop(0)
            if fx.out_mask:
                observed.append((t - 501, fx.out_mask, fx.out_val))
            assert not (fx.oe_mask or fx.late_val or engine.stalled), word
            t += 1 + engine.delay
            engine.time = (engine.time + engine.delay) & 65535
            engine.delay = 0
            if engine.pc == 0:
                break
            assert t < 8000, word
        assert t == 8000 and not engine.txf, (word, t)
        assert observed == list(writes(word)), (word, observed)
        headers.add(encode(word)[:14])
        if (word + 1) % 16384 == 0:
            print(word + 1, "frames checked", flush=True)
    print(len(headers), "different (a, b) pairs")


def check_trace(words, trace, start, end):
    changes = []
    level = None
    for line in trace.read_text().splitlines():
        stamp, value = line.split()
        t, v = int(stamp), int(value, 16) & 3
        if t > start and v != level:
            changes.append((t, v))
        if t <= start:
            initial = v
        level = v
    assert initial == level == 0
    check_edges(words, changes, start, end)


def check_edges(words, changes, start, end):
    if not words:
        assert not changes
        return

    # Only leading idle is free. Demand nominal timing on every edge.
    first = next(t for t, v in changes if v & 1) - 50
    assert first > start
    assert end >= first + len(words) * 8000
    expected = []
    level = 0
    for i, word in enumerate(words):
        for offset, mask, value in writes(word):
            new = (level & ~mask) | value
            if new != level:
                expected.append((first + 8000*i + offset, new))
                level = new
    assert len(changes) == len(expected), (len(changes), len(expected))
    for actual, wanted in zip(changes, expected):
        assert actual == wanted, (actual, wanted)
    print(len(words), "frames,", len(expected), "exact edges, first frame at", first,
          "and", end - changes[-1][0], "samples from the final edge")


async def slow_host(words, clocks):
    """Give each access a fixed cost on ModelBench to test FIFO headroom."""
    import handin
    from pemu.bench import ModelBench

    class SlowBench(ModelBench):
        async def read(self, addr, pop=True):
            value = await super().read(addr, pop)
            await self.run(clocks - 3)
            return value

        async def write(self, addr, value):
            await self.run(clocks - 1)
            await super().write(addr, value)

    class Monitor:
        level = 0

        def step(self, pins):
            assert bench.core.pin_oe & 3 == 3
            if pins & 3 != self.level:
                self.level = pins & 3
                changes.append((bench.cycles, self.level))

    bench = SlowBench()
    await handin.setup(bench)
    start = bench.cycles
    changes = []
    bench.monitor(Monitor())
    for word in words:
        await handin.send(bench, word)
    await bench.run(100_000)
    assert bench.cycles <= 16_000_000
    check_edges(words, changes, start, bench.cycles)


if __name__ == "__main__":
    assert encode(4660) == "01011010010110" "01110010" "10110100"
    parser = argparse.ArgumentParser()
    parser.add_argument("--sweep", action="store_true")
    parser.add_argument("--slow", type=int, metavar="CLOCKS_PER_ACCESS")
    parser.add_argument("--trace", type=Path)
    parser.add_argument("--messages", type=Path, default=HERE / "messages.json")
    parser.add_argument("--start", type=int)
    parser.add_argument("--end", type=int)
    args = parser.parse_args()
    words = [x["msg"] for x in json.loads(args.messages.read_text())]
    if args.sweep:
        sweep()
    elif args.slow:
        import asyncio
        asyncio.run(slow_host(words, args.slow))
    elif args.trace and args.start is not None and args.end is not None:
        check_trace(words, args.trace, args.start, args.end)
    else:
        parser.error("use --sweep, --slow CLOCKS or --trace PATH --start SETUP_END --end TOTAL_CLOCKS")
