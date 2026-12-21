"""SEESAW (f07b) receiver. The firmware does the protocol; this file loads it
and collects its words: 0x100|byte for T, the data bytes and C, then 0x300
for a frame whose check is good (anything else: a bad frame, dropped)."""
import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))
WIRES = 8                    # ui_in[0]
STROBE, DIGIT, VALID, CRCOK = 0, 1, 3, 4   # uio pins used between the engines
PIN_OUT, PIN_OE = 0x63, 0x64
PACE = 300                   # clocks from a read that found nothing to the next


def load(name):
    return assemble_file(os.path.join(HERE, name))


async def setup(bench):
    await bench.write(PIN_OUT, 0)
    await bench.write(PIN_OE, 0x1F)
    await bench.setup(0, load("edges.pasm"), 0, EngineConfig(
        in_base=WIRES, set_base=STROBE, set_count=1))
    await bench.setup(1, load("digits.pasm"), 0, EngineConfig(
        in_base=CRCOK, jmp_pin=STROBE, out_base=DIGIT, out_count=3,
        autopush=True, push_thresh=9))
    await bench.setup(2, load("crc.pasm"), 0, EngineConfig(
        in_base=DIGIT, jmp_pin=VALID, set_base=CRCOK, set_count=1))
    await bench.start(0b111)
    await bench.run(500)
    await bench.flag_set(1)  # VALID is 0: engine 2 takes its start value
    await bench.run(1000)


async def receive(bench, info):
    end = bench.cycles + info["clocks"] + 5000
    out, words = [], []
    while len(out) < info["messages"] and bench.cycles < end:
        t0 = bench.cycles
        w = await bench.pop(1)
        if w == 0:           # FIFO empty (no word of the firmware is 0)
            await bench.run(max(1, PACE - (bench.cycles - t0)))
        elif w >> 8 == 1:
            words.append(w & 0xFF)
        else:                # end of frame
            if w == 0x300 and len(words) >= 2:
                out.append({"tag": words[0], "data": words[1:-1]})   # last is C
            words = []
    return out
