"""EV1527 encoder (rc_encode) hand-in: engine 0 drives DOUT = pin 8.

The host only passes the message's fields: three TX FIFO words per message,
code[15:0], code[19:16] and data. All bit coding and timing is in
ev1527_tx.pasm.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
DOUT = 8                 # uo_out[0]
CLKDIV = 1749            # 1750 clocks per tick, T = 10 ticks = 350 us at 50 MHz
A_CTRL, A_PIN_CLR, A_PC0 = 0x60, 0x67, 0x76
STATUS = 0x40 + 0xD


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "ev1527_tx.pasm"))
    cfg = EngineConfig(clkdiv=CLKDIV, out_base=DOUT, out_count=1, set_base=DOUT,
                       set_count=1, out_right=True)
    await bench.write(A_PIN_CLR, 1 << DOUT)          # idle low
    await bench.apply(load_writes(ENGINE, prog, 0) + config_writes(ENGINE, prog, 0, cfg))
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))


async def send(bench, msg):
    code, data = int(msg["code"]) & 0xFFFFF, int(msg["data"]) & 0xF
    # bench.send polls STATUS (free reads) for FIFO room, then pushes each word
    await bench.send(ENGINE, [code & 0xFFFF, code >> 16, data], polls=10_000_000)


async def finish(bench):
    # Done when the TX FIFO is empty and the engine is stalled on the
    # opening `pull` (PC 0): the last word, its sync bit and the sync low
    # have all gone out.
    while True:
        st = await bench.read(STATUS, pop=False)
        pc = await bench.read(A_PC0, pop=False)
        if ((st >> 5) & 7) == 0 and (st >> 11) & 1 and pc == 0:
            return
        await bench.run(2000)
