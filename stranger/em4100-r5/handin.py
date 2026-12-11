"""EM4100 tag on Chronium: engine 0 sends each message as one 64-bit
Manchester RF/64 frame on pin 8 (uo_out[0]).

The host only passes the fields: three TX FIFO words per message
(customer, id >> 16, id & 0xFFFF). Header, row parities, column parities,
stop bit and all timing are made by the firmware (em4100.pasm).
finish() raises event flag 0 ("no more messages"); the firmware sends what
is queued, holds the line high one bit, drives it low and raises flag 1.
"""
import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
A_FLAGS, A_FLAG_SET = 0x61, 0x6C
A_STATUS = 0x40 + 0xD
A_FIFO = 0x40 + 0xF
POLL = 2000          # clocks between status polls (reads are free)


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "em4100.pasm"))
    cfg = EngineConfig(
        clkdiv=399,                 # 1 tick = 400 clocks = 8 us = one 125 kHz period
        out_base=8, out_count=1,    # mov pins -> pin 8
        set_base=8, set_count=1,    # set pins -> pin 8
        out_right=False, autopull=False, pull_thresh=16,
        crc_out=True, crc_poly=0x1000, crc_init=0,
    )
    await bench.write(A_FLAGS, 0)   # flags start clear
    await bench.setup(ENGINE, prog, 0, cfg)
    await bench.start(1 << ENGINE)


async def _push(bench, word):
    while ((await bench.read(A_STATUS, pop=False)) >> 5) & 7 >= 4:
        await bench.run(POLL)
    await bench.write(A_FIFO, word & 0xFFFF)


async def send(bench, msg):
    c = int(msg["customer"]) & 0xFF
    d = int(msg["id"]) & 0xFFFFFFFF
    for w in (c, d >> 16, d & 0xFFFF):
        await _push(bench, w)


async def finish(bench):
    await bench.write(A_FLAG_SET, 1)
    while not ((await bench.read(A_FLAGS, pop=False)) >> 1) & 1:
        await bench.run(POLL)
