"""S/PDIF transmitter hand-in (Round 5).

Firmware: spdif.pasm on engine 0 (all pin activity), metronome.pasm on
engine 1 (raises flag 0 at every UI boundary, 8/9-clock UIs, exact rate).

Host: only packs the message's fields into 16-bit words and writes them to
a 1024-word ring in packet RAM; DMA channel 0 runs forever over that ring
into engine 0's TX FIFO. Per subframe, two words:
    A = 1 | (audio & 0x7FFF) << 1           (bit 0: "a frame is here")
    B = (audio >> 15 & 0x1FF) << 6 | V << 15
After each message the host writes one end marker word (0) and points
RAM_ADDR back at it, so the next message overwrites it. When the firmware
finds the marker at a frame start, it stops (after the transition that
starts the next slot) and holds the line.
Host words per message: 4 per frame + 1 marker + 1 RAM_ADDR (+ 2 once, to
start the DMA) <= 4n + 4, within ceil((48n + 1) / 8) + 4 = 6n + 5.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import (A_CTRL, A_DMA0_ADDR, A_DMA0_COUNT, A_FLAGS, A_PC0, A_PIN_CLR, A_RAM_ADDR,
                        A_RAM_DATA)

HERE = os.path.dirname(os.path.abspath(__file__))
RING = 1024
MAX_AHEAD = 960          # words the host may be ahead of the DMA read pointer
START_FRAMES = 24        # stream starts once this many frames are in RAM (or at finish)
CHUNK = 64               # words per RAM burst


class _State:
    pass


S = _State()


async def setup(bench):
    tx = assemble_file(os.path.join(HERE, "spdif.pasm"))
    met = assemble_file(os.path.join(HERE, "metronome.pasm"))
    S.halt_pc = tx.labels["halt"]
    cfg0 = EngineConfig(clkdiv=0, out_base=8, out_count=1, set_base=8, set_count=1, in_base=8,
                        out_right=True, autopull=False, pull_thresh=16,
                        crc_in=True, crc32=True, crc_poly=0, crc_init=0, crc_poly_x=0, crc_init_x=0,
                        x=0, y=0)
    cfg1 = EngineConfig(clkdiv=0)
    w = []
    w += load_writes(0, tx) + config_writes(0, tx, 0, cfg0)
    w += load_writes(1, met) + config_writes(1, met, 0, cfg1)
    w += [(A_PIN_CLR, 1 << 8),                      # S/PDIF line idles low
          (A_DMA0_COUNT, 0), (A_DMA0_ADDR, 0),      # channel 0 idle, at word 0, TX
          (A_RAM_ADDR, 0),
          (A_FLAGS, 0),
          (A_CTRL, ctrl(enable=3, loopback=True, restart=3))]
    for a, v in w:
        await bench.write(a, v)
    S.written = 0        # data words written (absolute, excluding markers)
    S.frames = 0
    S.started = False
    S.dma_abs = 0        # words the DMA has read (absolute)
    S.dma_last = 0
    await bench.run(3000)   # line still for well over one frame before the stream


async def _dma_pos(bench):
    v = await bench.read(A_DMA0_ADDR, pop=False) & 1023
    S.dma_abs += (v - S.dma_last) % RING
    S.dma_last = v
    return S.dma_abs


async def _start(bench):
    await bench.write(A_DMA0_ADDR, 0)
    await bench.write(A_DMA0_COUNT, 0x7FF)      # forever: a ring over the whole RAM
    S.started = True


async def _ram(bench, words):
    burst = getattr(bench, "write_burst", None)
    if burst is not None:
        await burst(A_RAM_DATA, list(words))
    else:
        for x in words:
            await bench.write(A_RAM_DATA, x)


async def send(bench, msg):
    v = 1 if msg["validity"] else 0
    words = []
    for left, right in msg["frames"]:
        for a in (left, right):
            a &= 0xFFFFFF
            words.append(1 | (a & 0x7FFF) << 1)
            words.append((a >> 15 & 0x1FF) << 6 | v << 15)
    words.append(0)                             # end marker
    i = 0
    while i < len(words):
        n = min(CHUNK, len(words) - i)
        if S.started:
            while S.written + i + n - await _dma_pos(bench) > MAX_AHEAD:
                await bench.run(200)
        await _ram(bench, words[i:i + n])
        i += n
    S.written += len(words) - 1
    S.frames += len(msg["frames"])
    await bench.write(A_RAM_ADDR, S.written % RING)   # next message overwrites the marker
    if not S.started and S.frames >= START_FRAMES:
        await _start(bench)


async def finish(bench):
    if not S.started:
        await _start(bench)
    while (await bench.read(A_PC0, pop=False)) != S.halt_pc:
        await bench.run(500)
