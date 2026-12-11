"""T55xx (T5557 / ATA5577C) reader-to-tag downlink on Chronium.

Engine 0 runs carrier.pasm: the 125 kHz field on pin 8 (uo_out[0]), which
drops whole carrier periods while event flag 0 is set (the gaps).
Engine 1 runs sequencer.pasm: it reads one header word and the message's
fields from its TX FIFO, puts the command bits in order and times the start
gap, every bit's field-on time, the write gaps and the field-on time after
the command, all in carrier periods counted with event flag 1.

The host only passes the message's fields, one FIFO word per field
(32-bit values as two 16-bit halves). It does no protocol work.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes
from pemu.model import A_FLAGS, A_CTRL

HERE = os.path.dirname(os.path.abspath(__file__))

CARRIER, SEQ = 0, 1
FIFO1 = 0x50 + 0xF          # engine 1's TX FIFO port
STATUS1 = 0x50 + 0xD
PC1 = 0x77

_seq_prog = None


def _progs():
    car = assemble_file(os.path.join(HERE, "carrier.pasm"))
    seq = assemble_file(os.path.join(HERE, "sequencer.pasm"))
    return car, seq


async def setup(bench):
    global _seq_prog
    car, seq = _progs()
    _seq_prog = seq
    await bench.apply(load_writes(CARRIER, car))
    await bench.apply(load_writes(SEQ, seq))
    # carrier: tick = 8 clocks, SET drives pin 8 only
    await bench.apply(config_writes(CARRIER, car, 0, EngineConfig(clkdiv=7, set_base=8, set_count=1)))
    # sequencer: CLKDIV 0, no pins, OSR shifts MSB first, pull threshold 16
    await bench.apply(config_writes(SEQ, seq, 0, EngineConfig(clkdiv=0, out_base=0, out_count=1)))
    await bench.write(A_FLAGS, 0)
    # enable and restart both engines on the same clock
    await bench.write(A_CTRL, 0b11 | 0b11 << 4)


def _words(msg):
    """One word per field of the message, as given (no protocol work)."""
    cmd = msg["cmd"]
    pw = msg.get("password")
    hdr = ((cmd == "write") << 3) | ((cmd == "read") << 2) | ((cmd == "reset") << 1) | (pw is not None)
    words = [hdr]
    if cmd in ("write", "read"):
        words.append(int(msg["page"]) & 1)
    if pw is not None:
        pw = int(pw) & 0xFFFFFFFF
        words += [pw >> 16, pw & 0xFFFF]
    if cmd == "write":
        d = int(msg["data"]) & 0xFFFFFFFF
        words += [int(msg["lock"]) & 1, d >> 16, d & 0xFFFF]
    if cmd in ("write", "read"):
        words.append(int(msg["block"]) & 7)
    return words


async def _tx_level(bench):
    return (await bench.read(STATUS1, pop=False) >> 5) & 7


async def send(bench, msg):
    for w in _words(msg):
        while await _tx_level(bench) >= 4:
            await bench.run(100)
        await bench.write(FIFO1, w)


async def finish(bench):
    main = _seq_prog.labels["main"]
    while True:
        st = await bench.read(STATUS1, pop=False)
        pc = await bench.read(PC1, pop=False)
        if pc == main and (st >> 5) & 7 == 0 and st >> 11 & 1:
            return
        await bench.run(2000)
