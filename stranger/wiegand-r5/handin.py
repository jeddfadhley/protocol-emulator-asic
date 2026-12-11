"""Wiegand reader (transmitter) on Chronium: host side.

The firmware (wiegand_tx.pasm, engine 0) makes every pulse, its timing and
both parity bits. The host only passes the message's three fields, as
given, to engine 0's TX FIFO: F, FC, CN (3 words per message; the limit is
7 for 26-bit and 8 for 34-bit messages).
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
CLKDIV = 2499            # 50 MHz / 2500 = one tick every 50 us
PIN_D0, PIN_D1 = 8, 9    # uo_out[0], uo_out[1]
A_CTRL, A_PIN_SET, A_PC0 = 0x60, 0x66, 0x76
R_STATUS = 0x4D          # engine 0 STATUS
GAP_PCS = None           # PCs of the inter-frame idle (filled in by setup)
POLL = 2500              # clocks between host polls (50 us)


def _program():
    return assemble_file(os.path.join(HERE, "wiegand_tx.pasm"))


async def setup(bench):
    global GAP_PCS
    # Reset strap (isa.md section 1): with ui_in[7] high during reset, pins
    # 8-14 start high, so D0/D1 are idle (high) from the first clock. On the
    # model bench, before any clock is run, apply one reset clock with the
    # strap high and hold ui_in[7] high for two more clocks.
    core = getattr(bench, "core", None)
    strapped = False
    if core is not None and getattr(bench, "cycles", 1) == 0 and hasattr(core, "reset"):
        saved = bench.ui_drive
        bench.ui_drive = saved | 0x80
        core.reset(strap=1)
        strapped = True

    prog = _program()
    cfg = EngineConfig(clkdiv=CLKDIV,
                       out_base=PIN_D0, out_count=2,
                       set_base=PIN_D0, set_count=2,
                       pull_thresh=16,
                       crc_out=True, crc_poly=0x8000, crc_init=0)
    # both lines high before anything else (in case the strap was low)
    await bench.write(A_PIN_SET, (1 << PIN_D0) | (1 << PIN_D1))
    if strapped:
        bench.ui_drive = saved
    for a, v in load_writes(ENGINE, prog) + config_writes(ENGINE, prog, 0, cfg):
        await bench.write(a, v)
    n = len(prog.code)
    GAP_PCS = {0, 1, n - 2, n - 1}   # start (set/pull) and the gap loop
    await bench.write(A_CTRL, ctrl(enable=1 << ENGINE, restart=1 << ENGINE))
    await bench.run(10)


async def _tx_level(bench):
    return ((await bench.read(R_STATUS, pop=False)) >> 5) & 7


async def send(bench, msg):
    words = [int(msg["format"]) & 0xFFFF, int(msg["facility"]) & 0xFFFF,
             int(msg["card"]) & 0xFFFF]
    # wait until the TX FIFO (4 words) has room for the whole message
    while await _tx_level(bench) > 4 - len(words):
        await bench.run(POLL)
    for w in words:
        await bench.push(ENGINE, w)


async def finish(bench):
    # done when the FIFO is empty and the engine is past the last pulse
    # (in the inter-frame gap or back at the pull)
    while True:
        level = await _tx_level(bench)
        pc = await bench.read(A_PC0, pop=False)
        if level == 0 and pc in GAP_PCS:
            return
        await bench.run(POLL)
