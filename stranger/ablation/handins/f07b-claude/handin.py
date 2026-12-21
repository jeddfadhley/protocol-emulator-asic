"""SEESAW receiver: engine 2 finds edges, bursts and silence (edges.pasm),
engine 1 checks C (crc.pasm), engine 0 frames and packs (frame.pasm).
The host only pops engine 0's words and puts their hex digits into fields."""
import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))
PIN_OE = 0x64
POLL = 500          # clocks between looks at an empty FIFO


def _prog(name):
    return assemble_file(os.path.join(HERE, name))


async def setup(bench):
    await bench.setup(2, _prog("edges.pasm"), 0,
                      EngineConfig(in_base=9, out_base=0, out_count=5, set_base=5, set_count=2))
    await bench.setup(1, _prog("crc.pasm"), 0,
                      EngineConfig(in_base=0, jmp_pin=5, out_right=True))
    await bench.setup(0, _prog("frame.pasm"), 0,
                      EngineConfig(in_base=0, jmp_pin=5, out_right=True, push_thresh=16))
    await bench.write(PIN_OE, 0x7F)     # uio 0-6: the engines' own bus
    await bench.flag_clr(0xFF)
    await bench.start(0b111)
    await bench.run(100)


async def receive(bench, info):
    out, digits = [], ""
    stop = bench.cycles + info["clocks"] + 20_000
    while len(out) < info["messages"] and bench.cycles < stop:
        w = await bench.pop(0)
        if w == 0:                      # empty (no word is ever 0)
            await bench.run(POLL)
        elif w < 0x8000:                # frame digits after a leading 1
            digits += f"{w:x}"[1:]
        else:                           # the firmware's verdict on the frame
            n = w & 15
            if w < 0xC000 and len(digits) == 2 * n + 3:
                out.append({"tag": int(digits[0], 16),
                            "data": [int(digits[i:i + 2], 16) for i in range(1, 1 + 2 * n, 2)]})
            digits = ""
    return out
