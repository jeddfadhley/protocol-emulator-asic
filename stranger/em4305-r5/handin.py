"""EM4305 reader-to-tag (downlink) transmitter on Chronium.

Engine 0 (carrier.pasm) makes the 125 kHz field on pin 8 (uo_out[0]) and
skips the rising edge of every RF period for which flag 1 is set.
Engine 1 (sequencer.pasm) sequences the command: it counts RF periods on
flag 0 and sets/clears flag 1, and computes every check bit (command
pattern and parity, address parity, row parities, column parities).

The host passes only the message's fields: one header word
(command index | address << 2) and the 32-bit word as two 16-bit halves.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes

HERE = os.path.dirname(os.path.abspath(__file__))

A_CTRL, A_FLAGS, A_PIN_CLR = 0x60, 0x61, 0x67
E1_STATUS, E1_FIFO = 0x50 + 0xD, 0x50 + 0xF
PIN = 8                               # uo_out[0]
FLAG_IDLE = 1 << 4
CMD = {"login": 0, "write": 1, "protect": 2}


def _programs():
    car = assemble_file(os.path.join(HERE, "carrier.pasm"))
    seq = assemble_file(os.path.join(HERE, "sequencer.pasm"))
    # the return addresses written as constants in sequencer.pasm
    d, L = seq.defines, seq.labels
    assert d["R_HRET"] == L["hret"] and d["R_DATA"] == L["data"], "return labels moved"
    assert d["R_RRET"] == L["rret"] and d["R_PRET"] == L["pret"], "return labels moved"
    assert 63 - d["R_CRET"] == L["cret"], "return labels moved"
    assert L["start"] == 64 and max(L[k] for k in ("hret", "data", "rret", "pret", "cret")) < 64
    return car, seq


async def setup(bench):
    car, seq = _programs()
    cfg0 = EngineConfig(clkdiv=99, set_base=PIN, set_count=1)          # 100 clocks a tick
    cfg1 = EngineConfig(clkdiv=0, out_right=True, pull_thresh=16,
                        crc_out=True, crc_poly=0x0100, crc_init=0)     # x^8 + 1 fold
    await bench.apply(load_writes(0, car) + config_writes(0, car, 0, cfg0))
    await bench.apply(load_writes(1, seq) + config_writes(1, seq, 0, cfg1))
    await bench.write(A_FLAGS, 0)
    await bench.write(A_PIN_CLR, 1 << PIN)                             # field off until started
    await bench.write(A_CTRL, ctrl(enable=3, restart=3))               # both engines, same clock


async def _wait_idle(bench):
    """Engine 1 is idle (previous command and its 400+ periods of field are
    done) and has no words waiting. Reads only."""
    while True:
        flags = await bench.read(A_FLAGS, pop=False)
        status = await bench.read(E1_STATUS, pop=False)
        if flags & FLAG_IDLE and (status >> 5) & 7 == 0:
            return
        await bench.run(400)


async def send(bench, msg):
    cmd = CMD[msg["cmd"]]
    addr = int(msg.get("addr", 0)) & 15
    word = int(msg["data"] if cmd else msg["password"]) & 0xFFFFFFFF
    await _wait_idle(bench)
    for w in (cmd | addr << 2, word & 0xFFFF, word >> 16):             # 3 host words
        await bench.write(E1_FIFO, w)


async def finish(bench):
    await _wait_idle(bench)
