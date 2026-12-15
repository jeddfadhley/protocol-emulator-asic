"""HEXPAIR (f02a) receiver hand-in for Chronium.

The firmware (hexpair_rx.pasm, engine 0) finds the edges, classifies every
interval into k, turns positions into pair codes and symbols, checks widths,
intervals, reserved codes, symbol count, CRC-5 and the END gap, and pushes
one word per message symbol (CHECK already removed), 0xFFFF at each END and
~code on an error. RX DMA channel 0 copies the words into packet RAM.

The host only waits for the signal, reads FLAGS (flag 0 = a message is
still open, set and cleared by the firmware), the DMA address, and the
words, and splits the words into messages at the 0xFFFF markers.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_DMA0_ADDR, A_FLAG_CLR, A_FLAGS

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
ERRORS = {1: "line high at the start", 3: "pulse width", 4: "interval / position",
          5: "reserved pair code", 6: "symbol count", 7: "CHECK (CRC-5)",
          8: "rising edge < 3000 after END"}


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "hexpair_rx.pasm"))
    cfg = EngineConfig(in_base=8, jmp_pin=8,          # LINE = ui_in[0] = pin 8
                       push_thresh=5, crc_out=True, crc_poly=0x2800,  # CRC-5 x^5+x^2+1
                       timeout=98)                    # 99 evaluations + 1 trap tick = 100
    win = assemble_file(os.path.join(HERE, "hexpair_win.pasm"))
    wcfg = EngineConfig(in_base=8, jmp_pin=8)
    await bench.write(A_CTRL, 0)
    await bench.apply(load_writes(ENGINE, prog, 0))
    await bench.apply(config_writes(ENGINE, prog, 0, cfg))
    await bench.apply(load_writes(1, win, 0))
    await bench.apply(config_writes(1, win, 0, wcfg))
    await bench.write(A_CTRL, ctrl(flush=3))
    await bench.write(A_FLAG_CLR, 0xFF)
    await bench.dma_wide(0, 0, 0x7FF, rx=True)        # RX FIFO -> RAM from word 0
    for c in (1149, 8, 0xFFA0):                       # engine 1's constants (-96 = 0xFFA0)
        await bench.push(1, c)
    await bench.start(3)
    await bench.run(100)


async def receive(bench, info):
    await bench.run(info["clocks"] + 400)              # the whole signal, then settle
    flags = await bench.read(A_FLAGS, pop=False)
    n = (await bench.read(A_DMA0_ADDR, pop=False)) & 1023
    words = await bench.ram_read(0, n) if n else []
    msgs, cur = [], []
    for w in words:
        if w == 0xFFFF:
            msgs.append(cur)
            cur = []
        elif w < 32:
            cur.append(w)
        else:
            code = ~w & 0xFFFF
            return [{"error": ERRORS.get(code, f"code {code}")}]
    if flags & 8:                                      # engine 1: interval in no window
        return [{"error": "interval outside every window"}]
    if flags & 1 or cur:
        return [{"error": "capture ends inside a message or a pulse"}]
    return msgs
