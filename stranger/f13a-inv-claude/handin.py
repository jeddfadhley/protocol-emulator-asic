"""QUINTRUN (f13a) receiver hand-in.

Firmware (all decoding happens on the chip):
  edges.pasm   engine 0: times every run of LINE (ui_in[0], pin 8) to the
               sample, classifies it with the spec's windows (symbol 0..4,
               START, LONG >= 300, BADRUN), packs three symbols per word and
               reports events; DMA channel 0 writes the words into the
               packet-RAM ring 0..127.
  decode.pasm  engine 1, owner of the MAC: reads the ring through the MAC,
               frames (START, N blocks, the >= 300 high run), decodes and
               corrects every GF(5) block, checks N (1..16) and the bytes
               (<= 255), and pushes 0x1000|N, the N bytes, then 0x4000 when
               the frame is complete (0x2000 on a receiver error); DMA
               channel 1 writes them to RAM from word 128.

The host only waits, reads those words back and arranges them into lists:
a header starts a message, bytes are appended, the end word closes it, an
error word drops it.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes
from pemu.host import start_writes

HERE = os.path.dirname(os.path.abspath(__file__))

A_RAM_ADDR, A_RAM_DATA, A_DMA1_ADDR, A_MAC_CTRL = 0x68, 0x69, 0x74, 0x7A
OUT_BASE = 128          # DMA channel 1 writes the result words from here
OUT_MAX = 870           # words (128..997); the decoder's scratch starts at 1006
TAG_HEADER, TAG_ERROR, TAG_END = 0x1000, 0x2000, 0x4000
EDGE_TIMEOUT = 300      # engine 0 reports LONG once a run passes ~310 samples


async def setup(bench):
    edges = assemble_file(os.path.join(HERE, "edges.pasm"))
    decode = assemble_file(os.path.join(HERE, "decode.pasm"))
    await bench.apply(load_writes(0, edges, 0)
                      + config_writes(0, edges, 0, EngineConfig(in_base=8, jmp_pin=8, out_right=True,
                                                                autopush=True, push_thresh=16,
                                                                timeout=EDGE_TIMEOUT)))
    await bench.apply(load_writes(1, decode, 0)
                      + config_writes(1, decode, 0, EngineConfig(out_right=True)))
    await bench.write(A_MAC_CTRL, 1 | 1 << 2)          # MAC: owner engine 1, enabled
    await bench.ram_write(0, [0] * 128)                # the ring starts empty
    await bench.dma(0, 0, 255, rx=True)                # engine 0 RX -> ring 0..127, forever
    await bench.dma_wide(1, OUT_BASE, OUT_MAX, rx=True)  # engine 1 RX -> RAM 128..
    await bench.apply(start_writes(3))                 # start engines 0 and 1 together
    await bench.run(1000)                              # engine 1's init (about 100 clocks)


async def receive(bench, info):
    want = info["messages"]
    await bench.run(info["clocks"] + 4000)
    await bench.write(A_RAM_ADDR, OUT_BASE)
    seen, msgs, cur = 0, [], None
    for _ in range(30):
        end = (await bench.read(A_DMA1_ADDR, pop=False) & 0x3FF) - OUT_BASE
        while seen < end:
            w = await bench.read(A_RAM_DATA)
            seen += 1
            if w & TAG_ERROR:                          # frame dropped by the firmware
                cur = None
            elif w & TAG_END:                          # the firmware closed the frame
                if cur is not None and len(cur[1]) == cur[0]:
                    msgs.append(cur[1])
                cur = None
            elif w & TAG_HEADER:
                cur = (w & 0xFF, [])
            elif cur is not None:
                cur[1].append(w & 0xFF)
        if len(msgs) >= want:
            break
        await bench.run(20000)
    return msgs[:want]
