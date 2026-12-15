"""RAILFLIP-T2 (f05b) receiver hand-in.

Firmware (all decoding is on the chip):
  engine 0  rx_edges.pasm  edges of Z/O -> bits (flags 0/1), interval timing,
                           end of frame (wait timeout), wire levels after it
  engine 1  rx_frame.pasm  framing: ch, k, k words, then a status word, into
                           its RX FIFO -> DMA channel 1 -> packet RAM 768..
  engine 2  rx_crc.pasm    the alternating-polynomial CRC-8, one bit at a
                           time through a next-state table in packet RAM
                           0..767 read with the MAC's RD command

The host: setup() loads the programs and the constant CRC table and starts the
engines. receive() lets the signal play, then reads the words the firmware
wrote and puts them into the messages' fields (ch, words).
"""
import os

from pemu import assemble_file, EngineConfig, config_writes, load_writes
from pemu.host import start_writes
from pemu.model import (A_DMA1_ADDR, A_DMA1_COUNT, A_FLAG_CLR, A_MAC_CTRL,
                        A_RAM_ADDR, A_RAM_DATA)

HERE = os.path.dirname(os.path.abspath(__file__))

OUT_BASE = 768          # packet RAM words the firmware's output goes to
OUT_WORDS = 256
BASE1 = 384             # the CRC table: parity 0 at 0..383, parity 1 at 384..767
TIMEOUT0 = 38           # engine 0: the wait gives up 61 samples after an edge


def crc_table():
    """Next-state table for rx_crc.pasm (depends on the protocol only)."""
    table = []
    for base_next, poly in ((BASE1, 0x07), (0, 0x31)):
        for a in range(384):
            r = a & 0xFF                     # R xor (b << 7)
            f = r >> 7
            nxt = ((r << 1) & 0xFF) ^ (poly if f else 0)
            table.append(base_next + nxt)
    return table


async def setup(bench):
    progs = {e: assemble_file(os.path.join(HERE, name)) for e, name in
             ((0, "rx_edges.pasm"), (1, "rx_frame.pasm"), (2, "rx_crc.pasm"))}
    for p in progs.values():            # `set` immediates name these code addresses
        for name, val in p.defines.items():
            if name.lower() in p.labels and p.labels[name.lower()] != val:
                raise ValueError(f"{p.name}: .define {name} {val} != label at {p.labels[name.lower()]}")
    cfgs = {
        0: EngineConfig(in_base=8, jmp_pin=9, out_right=True, timeout=TIMEOUT0),
        1: EngineConfig(jmp_pin=8, pull_thresh=16, push_thresh=16, crc_init=1),
        2: EngineConfig(x=128, y=255, crc_init=255),
    }
    writes = []
    for e in (0, 1, 2):
        writes += load_writes(e, progs[e]) + config_writes(e, progs[e], 0, cfgs[e])
    for a, v in writes:
        await bench.write(a, v)
    await bench.ram_write(0, crc_table())
    await bench.write(A_MAC_CTRL, 2 | 4)                 # MAC: owner engine 2, enabled
    await bench.write(A_DMA1_ADDR, OUT_BASE | 0x8000)     # channel 1: RX FIFO -> RAM
    await bench.write(A_DMA1_COUNT, OUT_WORDS)
    await bench.write(A_FLAG_CLR, 0xFF)
    for a, v in start_writes(0b111):
        await bench.write(a, v)


async def receive(bench, info):
    # the whole signal plays, plus time for the last status word to reach RAM
    await bench.run(info["clocks"] + 400)
    end = (await bench.read(A_DMA1_ADDR, pop=False)) & 1023
    avail = (end - OUT_BASE) % 1024
    await bench.write(A_RAM_ADDR, OUT_BASE)
    used = 0

    async def word():
        nonlocal used
        used += 1
        return await bench.read(A_RAM_DATA)

    msgs = []
    while len(msgs) < info["messages"] and used + 3 <= avail:
        ch = await word()
        k = await word()
        if k > 7 or used + k + 1 > avail:
            break
        words = [await word() for _ in range(k)]
        status = await word()
        if status != 1:
            # the firmware found this frame bad, so the capture is invalid; the
            # spec lets a receiver stop at the first error
            break
        msgs.append({"ch": ch, "words": words})
    return msgs
