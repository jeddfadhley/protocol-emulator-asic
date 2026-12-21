"""WEAVE-8 receiver, plain-PIO chip: host side.

The host computes two things of the protocol: the bit de-interleave
(deinterleave() below) and the compare of a frame's length with its header.
Everything else it does is moving words between FIFOs.
"""
import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))
PIN_OE = 0x64
POLL = 1400        # clocks between STATUS reads: 5 words never come this fast
F_TIMING, F_UNCORRECTABLE = 1 << 0, 1 << 7


async def setup(bench):
    def prog(name):
        return assemble_file(os.path.join(HERE, name))
    await bench.setup(0, prog("rx.pasm"), 0, EngineConfig(in_base=9, jmp_pin=8))
    await bench.setup(1, prog("feed.pasm"), 0, EngineConfig(
        out_base=0, out_count=1, in_base=4, jmp_pin=0,
        autopull=True, pull_thresh=16, autopush=True, push_thresh=8))
    await bench.setup(2, prog("fix.pasm"), 0, EngineConfig(
        out_base=0, out_count=8, in_base=0, jmp_pin=0, out_right=True, pull_thresh=4))
    await bench.write(PIN_OE, 0xF1)     # uio 0, 4-7: the engine 1 <-> 2 link
    await bench.start(0b111)


async def collect(bench, clocks):
    """All words engine 0 pushes while the signal plays."""
    end = bench.cycles + clocks + 400   # trailer: 150 clocks after the last edge
    raw = []
    while True:
        t = bench.cycles
        level = (await bench.status(0) >> 8) & 7
        for _ in range(level):
            raw.append(await bench.pop(0))
        if t >= end:
            return raw
        await bench.run(max(0, POLL - (bench.cycles - t)))


async def correct(bench, words):
    """Engines 1 + 2: codeword pairs in, corrected bytes out."""
    out = []
    for i in range(0, len(words), 4):
        part = words[i:i + 4]
        for w in part:
            await bench.push(1, w)
        await bench.run(450 * len(part))
        out += await bench.drain(1, len(part), polls=8)
    return out


def deinterleave(words):
    """Host help: data bit q is bit q // 2N of codeword q % 2N."""
    cols = 2 * len(words)
    bits = "".join(f"{w:016b}" for w in words)
    code = "".join(bits[m::cols] for m in range(cols))
    return [int(code[i:i + 16], 2) for i in range(0, len(code), 16)]


async def receive(bench, info):
    raw = await collect(bench, info["clocks"])
    if await bench.flags() & F_TIMING:
        raise ValueError("CLK edge spacing outside the limits")
    msgs, at = [], 0
    while at < len(raw):
        # the header word is [0, codeword]: the engines return 0 and N - 1
        n = (await correct(bench, raw[at:at + 1]))[0] + 1
        frame = raw[at + 1:at + 2 + n]
        if len(frame) != n + 1 or frame[n] != ((-(n + 1) << 4) | 15) & 0xFFFF:
            raise ValueError(f"message {len(msgs)}: frame length does not match its header")
        msgs.append(await correct(bench, deinterleave(frame[:n])))
        at += n + 2
    if await bench.flags() & F_UNCORRECTABLE:
        raise ValueError("uncorrectable codeword")
    return msgs
