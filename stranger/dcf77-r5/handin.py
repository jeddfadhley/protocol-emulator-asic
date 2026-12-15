"""DCF77 time-code transmitter on Chronium (Round 5 hand-in).

Engine 0 (dcf77_mark.pasm) times every second (1000 ticks at CLKDIV 0, 1 kHz
clock) and drives DATA on pin 8. Engine 1 (dcf77_enc.pasm) turns the host's
fields into one symbol per second (no mark / 0 / 1): BCD coding, Z2 = not
cest, the fixed bits and the three even parities (with the CRC unit) are all
done there, and it hands each symbol to engine 0 through event flags 0-3.

The host only pushes the message's fields, 8 words per message:
special, call | dst_announce << 1 | cest << 2 | leap_announce << 3,
minute, hour, day, weekday, month, year (plain binary, as given).
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes
from pemu.host import start_writes
from pemu.model import A_FLAG_CLR, A_FLAG_SET, A_FLAGS, A_PC1, A_PIN_CLR, A_PIN_OE

HERE = os.path.dirname(os.path.abspath(__file__))
MARK = assemble_file(os.path.join(HERE, "dcf77_mark.pasm"))
ENC = assemble_file(os.path.join(HERE, "dcf77_enc.pasm"))
DATA_PIN = 8                 # uo_out[0]
ENC_ENGINE = 1


async def setup(bench):
    await bench.write(A_PIN_CLR, 1 << DATA_PIN)       # DATA low: full carrier
    await bench.write(A_PIN_OE, 0)
    await bench.apply(load_writes(0, MARK, 0))
    await bench.apply(config_writes(0, MARK, 0, EngineConfig(set_base=DATA_PIN, set_count=1)))
    await bench.apply(load_writes(ENC_ENGINE, ENC, 0))
    # OUT_RIGHT: fields go out bit 0 first. The CRC with polynomial 0x8000
    # (width 1) fed by every `out y, 1` keeps the running parity in bit 15.
    await bench.apply(config_writes(ENC_ENGINE, ENC, 0,
                                    EngineConfig(out_right=True, crc_out=True,
                                                 crc_poly=0x8000, crc_init=0)))
    await bench.write(A_FLAG_CLR, 0xFF)
    await bench.write(A_FLAG_SET, 1 << 3)              # ACK: the encoder may write the first symbol
    await bench.apply(start_writes(0b011))


async def _push(bench, word):
    while ((await bench.status(ENC_ENGINE)) >> 5) & 7 >= 4:   # TX FIFO full: wait (reads are free)
        await bench.run(50)
    await bench.push(ENC_ENGINE, word & 0xFFFF)


async def send(bench, msg):
    words = [
        msg["special"],
        msg["call"] | msg["dst_announce"] << 1 | msg["cest"] << 2 | msg["leap_announce"] << 3,
        msg["minute"], msg["hour"], msg["day"], msg["weekday"], msg["month"], msg["year"],
    ]
    for w in words:
        await _push(bench, w)


async def finish(bench):
    # Done when the encoder is back at its `pull` for a next message with the
    # FIFO empty, and engine 0 has acknowledged second 59's symbol (flag 3):
    # that ACK comes 101 ms into second 59, after the second-58 mark ended.
    nxt = ENC.labels["next"]
    while True:
        pc = await bench.read(A_PC1, pop=False)
        flags = await bench.read(A_FLAGS, pop=False)
        level = ((await bench.status(ENC_ENGINE)) >> 5) & 7
        if pc == nxt and flags & 8 and level == 0:
            return
        await bench.run(100)
