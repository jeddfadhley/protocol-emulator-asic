"""f11a STAIRCASE-RUNS receiver: host side.

The firmware (rx.pasm, engine 0) finds the edges, measures every run,
recovers the unit from the staircase, turns runs into base-4 digits,
assembles the bytes, counts them against N, checks the CRC-8 and the gap
between messages. Two more engines listen to the same wire: engine 1
(win.pasm) checks every digit run and the end pulse against the spec's
exact windows |64n - 4kS| <= S, and engine 2 (stair.pasm) checks S and the
8-4-2-2 staircase exactly with the MAC; engine 0 requires both verdicts
(flags 3/4 and 2) at every end pulse. Engine 0's RX
FIFO is drained by DMA channel 0 into the packet RAM, so the host does
nothing while the signal plays. Afterwards it reads how many words the DMA
wrote and reads them back. Per message the firmware writes:
    N-1, d0, ..., d(N-1), C, 0xFFFF      (0xFFFF = every check passed)
or, on an error, 0xFFFF - code and then nothing more. The host only cuts
the word list at the 0xFFFF markers and takes the N data words.
"""
import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_DMA0_ADDR, A_MAC_CTRL

HERE = os.path.dirname(os.path.abspath(__file__))

# Stalled evaluations of the end-of-message gap wait (isa.md 2.2): with the
# fixed number of ticks from the end pulse's falling edge to that wait, an
# edge at 999 samples or less after the fall completes the wait (error) and
# 1000 or more traps to `idle`. Calibrated on the model (NOTES.md).
GAP_TIMEOUT = 948
OK = 0xFFFF
RAM_WORDS = 1000          # DMA window; at most 16 * (16 + 3) words are used


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "rx.pasm"))
    cfg = EngineConfig(in_base=8, jmp_pin=8, push_thresh=8, crc_in=True,
                       crc_poly=0x0700, crc_init=0, timeout=GAP_TIMEOUT)
    await bench.setup(0, prog, 0, cfg)
    win = assemble_file(os.path.join(HERE, "win.pasm"))
    await bench.setup(1, win, 0, EngineConfig(in_base=8))
    stair = assemble_file(os.path.join(HERE, "stair.pasm"))
    await bench.setup(2, stair, 0, EngineConfig(in_base=8))
    await bench.write(A_MAC_CTRL, 2 | 4)          # OWNER = engine 2, EN
    await bench.flag_clr(0xFF)
    await bench.dma_wide(0, 0, RAM_WORDS, rx=True)
    await bench.start(7)


async def receive(bench, info):
    await bench.run(info["clocks"] + 5000)
    n = (await bench.read(A_DMA0_ADDR, pop=False)) & 0x3FF
    words = await bench.ram_read(0, n) if n else []
    if os.environ.get("F11A_DEBUG"):                # development aid only
        import sys
        print("firmware words:", " ".join(f"{w:x}" for w in words), file=sys.stderr)
    msgs, cur = [], []
    for w in words:
        if len(msgs) == info["messages"]:
            break
        if w == OK:
            count = cur[0] + 1
            msgs.append(cur[1:1 + count])
            cur = []
        elif w > 0xFF:            # error marker: the capture is invalid here
            break
        else:
            cur.append(w)
    return msgs
