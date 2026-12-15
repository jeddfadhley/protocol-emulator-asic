"""AC '97 controller, AC-link output frames, on Chronium (round 5 hand-in).

Firmware ac97.pasm runs on engine 0. It times every bit from BIT_CLK (pin 0)
and drives SYNC (pin 8, side-set) and SDATA_OUT (pin 9).

The host only packs each message's fields into 16-bit words and appends
them to a ring in the packet RAM. DMA channel 0 feeds the ring to the
engine's TX FIFO. Words per message:
  H  = 0x8000 | cmd<<14 | has_data<<13 | (pcm k present)<<(12-k), k=0..9 | codec<<1
  C  = read<<15 | reg<<8                       (if a command)
  D  = data                                    (if a write)
  A  = v>>16 << 12, B = v & 0xFFFF             (per non-None PCM entry, slot order)
and finish() writes a STOP word 0x0000 after the last message. The
firmware works out the tag bits (frame valid, slot 1/2 valid, codec ID),
the slot layout, the zero fill and all the timing.

The stream starts once the ring is nearly full, or in finish(), so frames
are back to back however slowly the host writes words.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes

HERE = os.path.dirname(os.path.abspath(__file__))

A_CTRL, A_FLAGS, A_PIN_CLR = 0x60, 0x61, 0x67
A_RAM_ADDR, A_RAM_DATA = 0x68, 0x69
A_FLAG_CLR = 0x6D
A_DMA0_ADDR, A_DMA0_COUNT = 0x72, 0x73
RING = 1024
LIMIT = RING - 16          # never let unread words reach this many
SYNC_PIN, SDATA_PIN = 8, 9
DONE_FLAG = 1 << 0

_st = {}


def encode(msg):
    cmd, pcm = msg.get("cmd"), msg["pcm"]
    assert len(pcm) == 10
    h = 0x8000
    words = []
    if cmd is not None:
        h |= 1 << 14
        h |= (int(cmd["codec"]) & 3) << 1
        rd = int(cmd["read"]) & 1
        words.append(rd << 15 | (int(cmd["reg"]) & 0x7F) << 8)
        if not rd:
            h |= 1 << 13
            words.append(int(cmd["data"]) & 0xFFFF)
    for k, v in enumerate(pcm):
        if v is not None:
            h |= 1 << (12 - k)
            v = int(v) & 0xFFFFF
            words += [(v >> 16) << 12, v & 0xFFFF]
    return [h] + words


async def _dma_addr(bench):
    return (await bench.read(A_DMA0_ADDR, pop=False)) & (RING - 1)


async def _start(bench):
    await bench.write(A_DMA0_COUNT, 0x7FF)          # ring: the channel never stops
    _st["started"] = True


async def setup(bench):
    _st.clear()
    _st.update(wp=0, started=False, sent=0)
    prog = assemble_file(os.path.join(HERE, "ac97.pasm"))
    cfg = EngineConfig(clkdiv=0, out_base=SDATA_PIN, out_count=1, set_base=SDATA_PIN,
                       set_count=1, side_base=SYNC_PIN, in_base=0, jmp_pin=0)
    await bench.apply(load_writes(0, prog, 0) + config_writes(0, prog, 0, cfg))
    await bench.write(A_PIN_CLR, 1 << SYNC_PIN | 1 << SDATA_PIN)   # idle: SYNC low
    await bench.write(A_FLAG_CLR, 0xFF)
    await bench.write(A_DMA0_COUNT, 0)              # channel idle until the stream starts
    await bench.write(A_DMA0_ADDR, 0)               # TX, from word 0
    await bench.write(A_RAM_ADDR, 0)
    # the engine starts and blocks on its first `pull` (TX FIFO empty)
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))


async def send(bench, msg):
    words = encode(msg)
    n = len(words)
    wp = _st["wp"]
    while True:
        rp = await _dma_addr(bench) if _st["started"] else 0
        used = (wp - rp) % RING
        if used > LIMIT:           # never true while the host keeps ahead: the DMA
            break                  # ran past the STOP word (underrun); do not hang
        if used + n + 1 <= LIMIT:
            break
        if not _st["started"]:
            await _start(bench)
        else:
            await bench.run(512)
    for w in words:                     # RAM_ADDR steps on by itself (wraps at 1024)
        await bench.write(A_RAM_DATA, w)
    _st["wp"] = (wp + n) % RING
    _st["sent"] += 1


async def finish(bench):
    if not _st.get("sent"):
        return
    await bench.write(A_RAM_DATA, 0x0000)             # STOP after the last message
    if not _st["started"]:
        await _start(bench)
    while not (await bench.read(A_FLAGS, pop=False)) & DONE_FLAG:
        await bench.run(256)
