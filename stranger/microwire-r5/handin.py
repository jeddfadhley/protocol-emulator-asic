"""Microwire (93LC46B, x16) controller hand-in for Chronium, engine 0.

The firmware (microwire.pasm) makes every bit and every delay. The host only
passes the message's fields: the command (as an index 1-7 in the order the
task sheet lists them, not its opcode), the address, the READ word count and
the data word.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
# the command's position in TASK.md's list, from 2 (words 0-1 are the main loop)
CMD_INDEX = {"EWEN": 2, "EWDS": 3, "ERAL": 4, "WRAL": 5, "ERASE": 6, "WRITE": 7, "READ": 8}
A_PIN_OUT, A_PIN_OE, A_STATUS, A_FLAG_CLR = 0x63, 0x64, 0x40 + 0xD, 0x6D


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "microwire.pasm"))
    # `mov pc, y` with Y = 0..4 after `page 1` must land on table2's entries
    assert prog.labels["table2"] == 64, "microwire.pasm: page 1 padding is wrong"
    cfg = EngineConfig(clkdiv=49,                  # 1 tick = 50 clocks = 1 us
                       out_base=10, out_count=1,   # DI
                       set_base=8, set_count=3,    # CS, SK, DI
                       side_base=9,                # SK
                       in_base=0)
    await bench.write(A_PIN_OE, 0)                 # DO (uio 0) is never driven
    await bench.write(A_PIN_OUT, 0)                # CS, SK, DI idle low
    await bench.write(A_FLAG_CLR, 0xFF)            # flag 0: writes disabled at power-up
    await bench.apply(load_writes(ENGINE, prog))
    await bench.apply(config_writes(ENGINE, prog, 0, cfg))
    await bench.write(0x60, ctrl(enable=1, restart=1))


async def send(bench, msg):
    cmd = msg["cmd"]
    # word 0: [15:12] command index, [11:6] addr, [5:3] words (READ)
    w0 = CMD_INDEX[cmd] << 12 | (msg.get("addr", 0) & 63) << 6 | (msg.get("words", 0) & 7) << 3
    words = [w0]
    if "data" in msg:
        words.append(msg["data"] & 0xFFFF)
    for w in words:                                # wait for TX FIFO space (reads are free)
        while (await bench.status(ENGINE)) >> 5 & 7 >= 4:
            await bench.run(200)
        await bench.push(ENGINE, w)


async def finish(bench):
    """Return when the last message is on the wire: the TX FIFO is empty and
    the engine is back at its `pull` with CS low (PC = main, stalled)."""
    while True:
        st = await bench.status(ENGINE)
        if (st >> 5) & 7 == 0 and (st >> 11) & 1:
            return
        await bench.run(200)
