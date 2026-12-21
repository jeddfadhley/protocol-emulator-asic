"""WEAVE-8 (f13b) receiver: host side. The firmware sends, per frame, one word
N-1 and then the message's bytes, corrected and in order, two per word."""
import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))
MAC_CTRL, PIN_OUT, PIN_OE = 0x7A, 0x63, 0x64
RX = 0                                  # the engine that talks to the host


async def setup(bench):
    common = dict(in_base=2, jmp_pin=9)   # uio2.. (CLK is "edge 6"), DAT
    engines = [
        ("collect.pasm", EngineConfig(out_base=2, out_count=1, set_base=3, set_count=1,
                                      out_right=True, **common)),
        ("synd3.pasm", EngineConfig(out_base=5, out_count=1, in_right=True, **common)),
        ("synd2.pasm", EngineConfig(out_base=4, out_count=1, in_right=True, **common)),
    ]
    await bench.write(PIN_OUT, 0)
    await bench.write(PIN_OE, 0xFC)       # uio2-7: levels the engines share
    await bench.write(MAC_CTRL, RX | 4)
    for e, (name, cfg) in enumerate(engines):
        await bench.setup(e, assemble_file(os.path.join(HERE, name)), 0, cfg)
    await bench.start(0b111)
    await bench.run(100)


async def receive(bench, info):
    """Reads are limited and may take 220 clocks each, and the FIFO holds
    four words, which arrive as fast as one per 172 clocks. So STATUS is
    polled only until the first data word of a frame is there; the next words
    follow at most WORD clocks apart, and are popped on that schedule."""
    WORD = 235                            # 4 CLK edges of 57 clocks, and some
    end = bench.cycles + info["clocks"] + 100_000
    sure, seen = 0, 0                     # words known to be in the FIFO; when seen

    async def wait_word(every):
        nonlocal sure, seen
        while not sure:
            t = bench.cycles
            sure = (await bench.status(RX)) >> 8 & 7
            seen = bench.cycles
            if not sure:
                if bench.cycles > end:
                    raise TimeoutError("no more data")
                await bench.run(max(1, every - (seen - t)))

    msgs = []
    while len(msgs) < info["messages"]:
        await wait_word(1000)             # between frames: poll rarely
        n = (await bench.pop(RX) & 15) + 1
        sure -= 1
        if not sure:                      # the data starts 12 N edges after N
            await bench.run(max(0, 12 * n * 43 - 1700))
        msg = []
        await wait_word(224)
        due = seen + WORD                 # when one more word is there for certain
        while len(msg) < n:
            if not sure:
                await bench.run(max(0, due - bench.cycles))
                sure, due = 1, due + WORD
            w = await bench.pop(RX)
            sure -= 1
            msg += [w >> 8, w & 255] if n - len(msg) > 1 else [w & 255]
        msgs.append(msg)
    return msgs
