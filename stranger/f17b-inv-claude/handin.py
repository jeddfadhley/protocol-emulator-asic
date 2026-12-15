"""NOTCH sender (task f17b): one engine, firmware notch_tx.pasm.

The host gives only the message's values: one FIFO word addr<<4 | N, then one
word per data byte. Slots, MARK timing, framing, the CHECK and the gap are made
by the firmware.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
A_CTRL, A_PIN_OUT, A_PIN_OE, A_PC0 = 0x60, 0x63, 0x64, 0x76
FIFO0, STATUS0 = 0x4F, 0x4D


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "notch_tx.pasm"))
    cfg = EngineConfig(clkdiv=1, set_base=0, set_count=2, out_base=0, out_count=1)
    await bench.write(A_PIN_OUT, 0)
    await bench.write(A_PIN_OE, 0b11)          # wires 0 (FRAME) and 1 (MARK), idle low
    await bench.apply(load_writes(ENGINE, prog, 0))
    await bench.apply(config_writes(ENGINE, prog, 0, cfg))
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))
    await bench.run(16)                        # engine now stalled on its first pull


async def _push(bench, word):
    # wait for room in the TX FIFO (reads only), then one write
    while (await bench.read(STATUS0, pop=False)) >> 5 & 7 >= 4:
        await bench.run(50)
    await bench.write(FIFO0, word)


async def send(bench, msg):
    addr, data = int(msg["addr"]), [int(b) for b in msg["data"]]
    assert 0 <= addr <= 15 and 0 <= len(data) <= 15 and all(0 <= b <= 255 for b in data)
    await _push(bench, addr << 4 | len(data))
    for b in data:
        await _push(bench, b)


async def finish(bench):
    # wait (reads only) until the FIFO is empty and the engine is back on its
    # first pull with nothing to send: the last message and its gap are out
    while True:
        st = await bench.read(STATUS0, pop=False)
        pc = await bench.read(A_PC0, pop=False)
        if (st >> 5 & 7) == 0 and pc == 0 and st >> 11 & 1:
            return
        await bench.run(200)
