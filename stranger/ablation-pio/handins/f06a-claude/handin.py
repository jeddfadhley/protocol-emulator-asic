"""Task f06a (TALLY receiver), host side. The three programs do the receiving;
the host collects words and arranges them (see NOTES.md)."""
import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))
PIN_OE = 0x64
W_START, W_VALID, W_BYTE = 0x0001, 0x0008, 0x0100

IN_MSG = 1500      # clocks between looks at the FIFO inside a message
IDLE = 2000        # and between messages (a 5th word takes over 2,400)


async def setup(bench):
    await bench.write(PIN_OE, 0x00FF)            # uio 0-7: the engines' bus, all 0
    for e, name, cfg in (
        (1, "bytes.pasm", EngineConfig(in_base=0, jmp_pin=2, pull_thresh=8)),
        (2, "check.pasm", EngineConfig(in_base=0, out_base=6, out_count=1, set_base=6,
                                       set_count=1, out_right=True, pull_thresh=8)),
        (0, "front.pasm", EngineConfig(in_base=9, jmp_pin=8, out_base=0, out_count=3,
                                       side_base=7, in_right=True)),
    ):
        await bench.setup(e, assemble_file(os.path.join(HERE, name)), 0, cfg)
    await bench.start(0b111)
    await bench.run(1500)


async def receive(bench, info):
    want = info["messages"]
    end = bench.cycles + info["clocks"] + 4000
    msgs, cur, reads = [], None, 0
    while len(msgs) < want:
        last_look = bench.cycles > end
        w = await bench.pop(1)
        reads += 1
        if w == W_START:
            cur = []
        elif w & W_BYTE:
            if cur is not None:
                cur.append(w & 0xFF)
        elif w == W_VALID:
            if cur is not None:
                msgs.append(cur[:-1])            # the last byte is the check byte
            cur = None
        if w:
            continue
        if last_look:
            break
        # The read limit is at least `limit` (it grows with every message).
        # Look at the safe interval while reads are left beyond the 5 each
        # message to come needs; only then spread out the rest.
        left = want - len(msgs)
        limit = 64 + sum(4 * len(m) + 16 for m in msgs) + 20 * left
        spare = limit - reads - 5 * left - 4
        gap = IN_MSG if cur is not None else IDLE
        if spare <= 0:
            gap = max(gap, (end - bench.cycles) // max(5 * left, 1))
        await bench.run(gap)
    return msgs
