"""Qi packet transmitter (Power Receiver -> Power Transmitter) on Chronium.

The firmware (qi_tx.pasm, engine 0) does all the protocol work: preamble,
start/parity/stop bits, the checksum, the packet length from the header, the
differential bi-phase line code and its timing. The host only pushes the
message bytes, one byte per TX FIFO word, in order.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
A_CTRL = 0x60
A_PIN_SET = 0x66
A_PC0 = 0x76
A_STATUS0 = 0x40 + 0xD
QI_PIN = 8  # uo_out[0]

_prog = None
_pull_pc = None


def _program():
    global _prog, _pull_pc
    if _prog is None:
        _prog = assemble_file(os.path.join(HERE, "qi_tx.pasm"))
        # the header pull (third instruction) is where the engine idles
        # between packets once the TX FIFO is empty
        _pull_pc = 2
    return _prog


async def setup(bench):
    prog = _program()
    cfg = EngineConfig(
        clkdiv=499,             # one tick = 500 clocks = 10 us; a bit = 50 ticks
        out_base=QI_PIN, out_count=1, in_base=QI_PIN,
        out_right=True, in_right=True, pull_thresh=8,
        crc_out=True, crc_poly=0x0100, crc_init=0,
    )
    await bench.apply(load_writes(ENGINE, prog, 0))
    await bench.apply(config_writes(ENGINE, prog, 0, cfg))
    await bench.write(A_PIN_SET, 1 << QI_PIN)          # line idles high
    await bench.write(A_CTRL, ctrl(enable=1, loopback=True, restart=1))


async def send(bench, msg):
    # one write per byte: len(msg) words, within ceil(8 len / 8) + 4.
    # Reads are free: poll the TX FIFO level and push only when there is
    # room (a byte takes 275,000 clocks on the wire, so this is never late).
    level = 4
    for b in msg:
        while level >= 4:
            level = ((await bench.read(A_STATUS0, pop=False)) >> 5) & 7
            if level >= 4:
                await bench.run(2000)
        await bench.write(A_STATUS0 + 2, b & 0xFF)   # engine 0 FIFO port (0x4F)
        level += 1


async def finish(bench):
    # done when every word has been pulled and the engine is back at the
    # header pull, i.e. the last packet's closing transition is out
    _program()
    while True:
        st = await bench.read(A_STATUS0, pop=False)
        pc = await bench.read(A_PC0, pop=False)
        if ((st >> 5) & 7) == 0 and pc == _pull_pc:
            return
        await bench.run(2000)
