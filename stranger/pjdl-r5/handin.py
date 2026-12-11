"""PJDL transmitter hand-in (mode 1) for Chronium.

The firmware (pjdl_tx.pasm, engine 0) makes every edge. The host only passes
the message: one word with the byte count N, then the bytes, two per word
(low byte first). That is 1 + ceil(N / 2) host writes per message, within
the limit of N + 4.
"""
import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
PIN = 8                     # uo_out[0]
A_PIN_CLR = 0x67
A_STATUS = 0x40 + 0xD       # engine 0 STATUS
PULL_PC = 3                 # address of the frame's `pull block` in pjdl_tx.pasm

_prog = None


async def setup(bench):
    global _prog
    _prog = assemble_file(os.path.join(HERE, "pjdl_tx.pasm"))
    await bench.write(A_PIN_CLR, 1 << PIN)       # line low at once (reset strap may leave it high)
    cfg = EngineConfig(clkdiv=199, out_base=PIN, out_count=1, set_base=PIN, set_count=1,
                       out_right=True, autopull=False, pull_thresh=16)
    await bench.setup(ENGINE, _prog, 0, cfg)
    await bench.start(1 << ENGINE)


async def send(bench, msg):
    data = [int(b) & 0xFF for b in msg]
    words = [len(data)]
    for i in range(0, len(data), 2):
        lo = data[i]
        hi = data[i + 1] if i + 1 < len(data) else 0
        words.append(lo | hi << 8)
    await bench.send(ENGINE, words, polls=10_000_000)


def _idle(st):
    pc = (st & 0x1F) | ((st >> 15) & 1) << 5
    tx_level = (st >> 5) & 7
    stalled = (st >> 11) & 1
    return pc == PULL_PC and tx_level == 0 and stalled


async def finish(bench):
    # Reads only: wait until the engine is back at the frame pull with
    # nothing left to send (the last frame is out and the line is idle low).
    for _ in range(10_000_000):
        if _idle(await bench.status(ENGINE)):
            return
    raise TimeoutError("transmitter did not go idle")
