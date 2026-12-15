"""LPC host (I/O and memory read cycles) on Chronium, engine 0.

The firmware (lpc_host.pasm) makes every LPC signal: LCLK, LFRAME# and the
LAD nibbles. The host only passes the message's fields: the cycle type as
one word (0 = io, 1 = mem) and the address as 16-bit words (io: one word;
mem: high half, then low half).
"""
import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PC0, A_PIN_OE, A_PIN_OUT

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
STATUS = 0x40 + 0xD
_idle_pc = 0


async def setup(bench):
    global _idle_pc
    prog = assemble_file(os.path.join(HERE, "lpc_host.pasm"))
    _idle_pc = prog.wrap_bottom
    # Idle levels before the engine runs: LFRAME# (8) high, LCLK (9) low,
    # LAD (0-3) released (pulled up), LAD data 1111.
    await bench.write(A_PIN_OE, 0x0000)
    await bench.write(A_PIN_OUT, 0x010F)
    cfg = EngineConfig(clkdiv=0, out_base=0, out_count=4, set_base=0, set_count=4,
                       side_base=8)
    await bench.setup(ENGINE, prog, 0, cfg)
    await bench.start(1 << ENGINE)


def _words(msg):
    addr = int(msg["addr"])
    if msg["cycle"] == "io":
        return [0, addr & 0xFFFF]
    if msg["cycle"] == "mem":
        return [1, (addr >> 16) & 0xFFFF, addr & 0xFFFF]
    raise ValueError(f"unknown cycle type {msg['cycle']!r}")


async def _tx_level(bench):
    return ((await bench.read(STATUS, pop=False)) >> 5) & 7


async def send(bench, msg):
    words = _words(msg)
    # Push the whole message at once (reads are free): wait for room.
    while await _tx_level(bench) + len(words) > 4:
        await bench.run(8)
    for w in words:
        await bench.push(ENGINE, w)


async def finish(bench):
    # The last cycle is on the wire when the TX FIFO is empty and the engine
    # stalls at its idle instruction (waiting for the next type word).
    while True:
        st = await bench.read(STATUS, pop=False)
        pc = await bench.read(A_PC0, pop=False)
        if ((st >> 5) & 7) == 0 and (st >> 11) & 1 and pc == _idle_pc:
            return
        await bench.run(4)
