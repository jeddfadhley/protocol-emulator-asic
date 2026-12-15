"""Clock-to-output delay (jitter) test pattern on Chronium: the hand-in.

Engine 2 (clk.pasm) drives CLK (pin 8) by side-set and paces engines 0 and
1 (sig0.pasm, sig1.pasm) with event flags; they drive SIG (pin 9) in the even
and odd CLK cycles. All edges come from the firmware.

Host words per message (n = len(delays)):
  RAM_ADDR = 0, RAM_DATA x (2 + 2n): P_lo, (n << 8) | P_hi, d_lo, d_hi, ...
  DMA0, DMA1 (one word each: stream the message to engines 0 and 1)
  engine 2 FIFO x 2: P_lo, (n << 8) | P_hi
  = 2n + 7 words (limit ceil(20 (n + 1) / 8) + 4).
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes
from pemu.host import ctrl, ctrl2
from pemu.model import (A_BANK, A_CTRL, A_CTRL2, A_DMA0, A_DMA1, A_FLAGS, A_RAM_ADDR,
                        A_RAM_DATA, dma_word)

HERE = os.path.dirname(os.path.abspath(__file__))
E2_STATUS = 0x4D    # with BANK.ENG = 1
E2_FIFO = 0x4F      # with BANK.ENG = 1

_state = {"sent": 0, "done": 0}


async def setup(bench):
    sig = [assemble_file(os.path.join(HERE, f"sig{j}.pasm")) for j in (0, 1)]
    clk = assemble_file(os.path.join(HERE, "clk.pasm"))
    scfg = EngineConfig(set_base=9, set_count=1, autopull=True, pull_thresh=16,
                        in_right=True)
    ccfg = EngineConfig(side_base=8, in_right=True)
    writes = []
    for j in (0, 1):
        writes += load_writes(j, sig[j]) + config_writes(j, sig[j], 0, scfg)
    writes += load_writes(2, clk) + config_writes(2, clk, 0, ccfg)
    writes += [(A_RAM_ADDR, 0)] + [(A_RAM_DATA, 0)] * 128   # padding reads see written words
    writes += [(A_FLAGS, 0)]
    writes += [(A_CTRL, ctrl(enable=3, restart=7)), (A_CTRL2, ctrl2(enable=4))]
    writes += [(A_BANK, 1)]          # from now on 0x40 block = engine 2
    for a, v in writes:
        await bench.write(a, v)
    _state["sent"] = _state["done"] = 0


async def _poll(bench):
    """Pop completion words from engine 2's RX FIFO; return engine 2's TX level."""
    st = await bench.read(E2_STATUS, pop=False)
    for _ in range((st >> 8) & 7):
        await bench.read(E2_FIFO)
        _state["done"] += 1
    return (st >> 5) & 7


async def send(bench, msg):
    p = int(msg["period"])
    ds = [int(d) for d in msg["delays"]]
    n = len(ds)
    head = [p & 0xFFFF, (n << 8) | (p >> 16)]
    words = list(head)
    for d in ds:
        words += [d & 0xFFFF, d >> 16]
    # words engine 0 / 1 read for this message (the rest is padding they discard)
    t0 = 4 + 4 * ((n + 1) // 2)
    t1 = 6 + 4 * (n // 2)
    # wait (reads only) until both DMA channels have finished the previous
    # message and engine 2's FIFO has room for this header
    while True:
        level = await _poll(bench)
        c0 = (await bench.read(A_DMA0, pop=False) >> 7) & 255
        c1 = (await bench.read(A_DMA1, pop=False) >> 7) & 255
        if c0 == 0 and c1 == 0 and level <= 2:
            break
        await bench.run(32)
    await bench.write(A_RAM_ADDR, 0)
    for w in words:
        await bench.write(A_RAM_DATA, w)
    await bench.write(A_DMA0, dma_word(0, t0, False))
    await bench.write(A_DMA1, dma_word(0, t1, False))
    await bench.write(E2_FIFO, head[0])
    await bench.write(E2_FIFO, head[1])
    _state["sent"] += 1


async def finish(bench):
    while _state["done"] < _state["sent"]:
        await _poll(bench)
        await bench.run(32)
