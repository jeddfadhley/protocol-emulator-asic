"""f04a (QUARUN) receiver. All decoding is in the three programs; the host only
collects words: 0x100|byte = the next payload byte, a word 1..0xFF = end of
frame (bit 4: the firmware found it good), 0 = the FIFO was empty."""
import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = 8                 # ui_in[0]
PRESET = 197             # runs.pasm: see NOTES.md
GOOD_ISR = 0x0303        # crc.pasm: the ISR after a good frame
A_PIN_OE = 0x64
SLOWEST = 350            # clocks between polls that can never overflow the FIFO


def _prog(name):
    return assemble_file(os.path.join(HERE, name))


async def setup(bench):
    await bench.write(A_PIN_OE, 0x1F)      # uio 0-4: wires between the engines
    await bench.setup(0, _prog("bytes.pasm"), 0, EngineConfig(jmp_pin=3))
    await bench.setup(1, _prog("crc.pasm"), 0, EngineConfig(
        jmp_pin=3, set_base=4, set_count=1, y=GOOD_ISR))
    await bench.setup(2, _prog("runs.pasm"), 0, EngineConfig(
        in_base=DATA, jmp_pin=DATA, out_base=0, out_count=2, set_base=3, set_count=1,
        out_right=True, y=PRESET))
    await bench.start(0b111)
    await bench.run(1000)                  # the idle line is seen as idle


async def receive(bench, info):
    k, t_end = info["messages"], bench.cycles + info["clocks"]
    msgs, cur, reads, earned = [], [], 0, 64
    while len(msgs) < k and bench.cycles < t_end + 5000:
        t0 = bench.cycles
        w = await bench.pop(0)
        reads += 1
        if w & 0x100:
            cur.append(w & 0xFF)
        elif w:
            if w & 0x10 and cur:
                msgs.append(cur)
                earned += 4 * (len(cur) + 4)
            cur = []
        else:
            # Empty: pace the polls so that the read limit holds (each
            # message still to come allows at least 4 * 5 reads).
            sure = earned + 20 * (k - len(msgs)) + 4 * max(len(cur) - 1, 0) - reads
            sure -= 2 * (k - len(msgs)) + 8
            gap = max(200, (t_end - bench.cycles) // max(sure, 1))
            if gap > SLOWEST and earned + 4 * len(cur) - reads > 20:
                gap = SLOWEST
            await bench.run(max(0, gap - (bench.cycles - t0)))
    return msgs
