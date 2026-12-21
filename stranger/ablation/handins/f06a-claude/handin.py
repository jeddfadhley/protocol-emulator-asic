"""TALLY (f06a) receiver: host side. The firmware does all the decoding; the
host only collects words: 0xFF00 | byte = a message byte, 1 = message good
(checked by the firmware), 2 = error: drop what came since the last end."""
import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))
A_FIFO1 = 0x5F                  # engine 1's FIFO port
A_MAC_CTRL = 0x7A
CLK, DAT = 8, 9

# Fewest clocks between two words is about 640 (3 bytes in 8 one-pulse
# symbols), so the 4-word FIFO holds about 2,500 clocks of the fastest data.
# Between messages it may wait longer: the 5th word of a new message comes at
# least 4,700 clocks after its first edge (start marker, then a byte is sent
# only when the next one is complete).
MIN_WAIT, MAX_WAIT, MAX_IDLE = 700, 1700, 4000


async def setup(bench):
    def prog(name):
        return assemble_file(os.path.join(HERE, name))
    await bench.write(0x61, 0)                      # flags clear
    await bench.setup(0, prog("tally_clk.pasm"), 0, EngineConfig(in_base=DAT, jmp_pin=CLK))
    await bench.setup(1, prog("tally_bits.pasm"), 0, EngineConfig(in_base=DAT, jmp_pin=CLK, pull_thresh=8))
    await bench.setup(2, prog("tally_dat.pasm"), 0, EngineConfig(in_base=CLK, jmp_pin=DAT))
    await bench.write(A_MAC_CTRL, 1 | 4)            # engine 1 owns the multiply unit
    await bench.start(0b111)
    await bench.run(1000)                           # engine 0 sees 600 idle clocks


async def receive(bench, info):
    k = info["messages"]
    end = bench.cycles + info["clocks"] + 3000      # the last "good" comes 600 after the last edge
    msgs, cur = [], []
    # The host rule allows 4 W + 64 reads, W = bytes + 4 per message. Only
    # count on what is certain so far: k messages, and the bytes received.
    budget = 64 + 16 * k
    while len(msgs) < k:
        if budget <= 0:
            break
        w = await bench.read(A_FIFO1)
        budget -= 1
        if w >= 0xFF00:
            cur.append(w & 0xFF)
            budget += 4
        elif w == 1:
            msgs.append(cur)
            cur = []
        elif w:
            cur = []
        else:                                       # FIFO empty: pause
            left = end - bench.cycles
            if left <= 0:
                break
            spare = budget - (k - len(msgs)) - 4    # reads for the end words, margin
            await bench.run(min(MAX_WAIT if cur else MAX_IDLE, max(MIN_WAIT, left // max(spare, 1))))
    return msgs
