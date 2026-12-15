"""CAN (Classical CAN, 500 kbit/s at 50 MHz) transmitter hand-in for Chronium.

Engine 0 runs can_tx.pasm: it builds every frame from the message's fields
(SOF, SRR/IDE/r1/r0, DLC), computes the CRC-15 with the engine's CRC unit,
bit-stuffs, and drives uio pin 0 open-drain (PIN_OUT[0] = 0, PINDIR = 1 for
dominant, 0 for recessive). Engine 1 runs metronome.pasm: event flag 0 every
100 clocks; engine 0 drives each bit right after a tick.

The host only passes fields. Per message it writes into the packet RAM:
    w0 = ext | rtr << 1 | len(data) << 2
    id words: base: id;  extended: id >> 18, (id >> 16) & 3, id & 0xFFFF
    one word per data byte
then starts DMA channel 0 on them, so the whole message is on chip before
the firmware starts the frame (a slow host only makes the gap longer).
Host writes per message: RAM_ADDR + words + DMA0 = len(data) + 4 (base) or
+ 6 (extended); the limit is ceil(payload bits / 8) + 4.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes
from pemu.model import A_CTRL, A_DMA0, A_PIN_CLR, A_PIN_OE, R_STATUS

HERE = os.path.dirname(os.path.abspath(__file__))
A_PC0 = 0x76
CAN_PIN = 0
REGIONS = (0, 16)          # double-buffered packet-RAM areas (words 0-127 window)

_state = {"n": 0, "idle_pc": None}


def _words(msg):
    ext, ident, rtr, data = int(msg["ext"]), int(msg["id"]), int(msg["rtr"]), list(msg["data"])
    w = [ext | rtr << 1 | len(data) << 2]
    if ext:
        w += [ident >> 18, (ident >> 16) & 3, ident & 0xFFFF]
    else:
        w += [ident]
    return w + [b & 0xFF for b in data]


async def setup(bench):
    tx = assemble_file(os.path.join(HERE, "can_tx.pasm"))
    met = assemble_file(os.path.join(HERE, "metronome.pasm"))
    _state["n"] = 0
    _state["idle_pc"] = tx.labels["idle"]
    # the CAN line: released (recessive) from reset; PIN_OUT[0] = 0 so that
    # a direction of 1 pulls it low (dominant)
    await bench.write(A_PIN_OE, 0)
    await bench.write(A_PIN_CLR, 1 << CAN_PIN)
    cfg_tx = EngineConfig(clkdiv=0, out_base=CAN_PIN, out_count=1, set_base=CAN_PIN, set_count=1,
                          in_base=0, out_right=True, pull_thresh=16, push_thresh=16,
                          crc_out=True, crc_poly=0x4599 << 1, crc_init=0)
    cfg_met = EngineConfig(clkdiv=0, out_base=8, out_count=1, set_base=8, set_count=0)
    await bench.apply(load_writes(0, tx) + config_writes(0, tx, 0, cfg_tx))
    await bench.apply(load_writes(1, met) + config_writes(1, met, 0, cfg_met))
    await bench.write(A_DMA0, 0)                       # channel 0 idle
    await bench.write(A_CTRL, 3 | 3 << 4)              # enable + restart engines 0 and 1


async def _dma_count(bench):
    return ((await bench.read(A_DMA0, pop=False)) >> 7) & 255


async def send(bench, msg):
    words = _words(msg)
    region = REGIONS[_state["n"] % 2]
    _state["n"] += 1
    await bench.ram_write(region, words)               # 1 + len(words) host writes
    while await _dma_count(bench):                     # previous message still feeding (reads are free)
        await bench.run(50)
    await bench.dma(0, region, len(words))             # 1 host write


async def finish(bench):
    # done when the DMA and the TX FIFO are empty and the firmware is back at
    # its idle pull, i.e. the last frame's EOF and intermission are over
    while True:
        if await _dma_count(bench) == 0:
            st = await bench.read(0x40 + R_STATUS, pop=False)
            pc = await bench.read(A_PC0, pop=False)
            if (st >> 5) & 7 == 0 and pc == _state["idle_pc"]:
                return
        await bench.run(100)
