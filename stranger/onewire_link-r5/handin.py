"""1-Wire bus master (writes) on Chronium: host side.

The firmware (onewire_tx.pasm, engine 0) makes every edge on the wire: the
reset pulse, the wait for the presence pulse, and one write slot per bit.
The host only passes the message: one word with the bit count - 1, then the
message bytes two per FIFO word (first byte in the low half).
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes

HERE = os.path.dirname(os.path.abspath(__file__))
ENG = 0
FIFO = 0x40 + 0xF       # engine 0 TX FIFO port
STATUS = 0x40 + 0xD     # engine 0 STATUS
PC0 = 0x76
A_CTRL, A_PIN_OUT, A_PIN_OE = 0x60, 0x63, 0x64


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "onewire_tx.pasm"))
    cfg = EngineConfig(clkdiv=249,            # 5 us per tick at 50 MHz
                       out_base=0, out_count=1, set_base=0, set_count=1,
                       side_base=0, in_base=0, jmp_pin=0,
                       out_right=True, autopull=True, pull_thresh=16)
    await bench.write(A_PIN_OE, 0)            # pin 0 released (idle high via pull-up)
    await bench.write(A_PIN_OUT, 0)           # open drain: value stays 0, firmware toggles direction
    await bench.apply(load_writes(ENG, prog, 0) + config_writes(ENG, prog, 0, cfg))
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))


async def _push(bench, word):
    # wait for room in the TX FIFO (status reads are free), then push
    while ((await bench.read(STATUS, pop=False)) >> 5) & 7 >= 4:
        await bench.run(200)
    await bench.write(FIFO, word)


async def send(bench, msg):
    data = [int(b) & 0xFF for b in msg]
    await _push(bench, 8 * len(data) - 1)
    for i in range(0, len(data), 2):
        lo = data[i]
        hi = data[i + 1] if i + 1 < len(data) else 0
        await _push(bench, lo | hi << 8)


async def finish(bench):
    # done when the engine is back at its first word, stalled on an empty FIFO
    while True:
        st = await bench.read(STATUS, pop=False)
        pc = await bench.read(PC0, pop=False)
        if pc == 0 and (st >> 11) & 1 and ((st >> 5) & 7) == 0:
            return
        await bench.run(500)
