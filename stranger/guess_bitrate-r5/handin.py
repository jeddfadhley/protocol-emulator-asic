"""guess_bitrate hand-in: MIDI-rate UART 8N1 (31250 baud) transmitter on uio[0].

The firmware (midi_tx.pasm, engine 0) makes every bit; the host only pushes
each message byte, as is, one byte per TX FIFO word (n words for n bytes,
limit n + 4). STATUS reads (free) are used to wait for FIFO space.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_PIN_OE, A_PIN_SET, engine_base, R_STATUS, R_FIFO

HERE = os.path.dirname(os.path.abspath(__file__))
ENG = 0
TX_PIN = 0
CLKDIV = 199            # 200 clocks per tick, 8 ticks per bit = 1600 clocks


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "midi_tx.pasm"))
    cfg = EngineConfig(clkdiv=CLKDIV, out_base=TX_PIN, out_count=1,
                       set_base=TX_PIN, set_count=1, out_right=True, x=7)
    await bench.apply(load_writes(ENG, prog) + config_writes(ENG, prog, 0, cfg))
    # idle high: value first (pull-up already holds the wire high), then drive
    await bench.write(A_PIN_SET, 1 << TX_PIN)
    await bench.write(A_PIN_OE, 1 << TX_PIN)
    await bench.write(A_CTRL, ctrl(enable=1 << ENG, restart=1 << ENG))
    await bench.run(1000)


async def _status(bench):
    return await bench.read(engine_base(ENG) + R_STATUS, pop=False)


async def send(bench, msg):
    for byte in msg:
        while (await _status(bench)) >> 5 & 7 >= 4:     # TX FIFO full: wait
            await bench.run(100)
        await bench.write(engine_base(ENG) + R_FIFO, int(byte) & 0xFF)


async def finish(bench):
    # wait until the FIFO is empty and the engine stalls at its pull (PC 1):
    # the last stop bit has then reached its last tick
    while True:
        s = await _status(bench)
        if (s >> 5 & 7) == 0 and (s & 31) == 1 and s >> 11 & 1:
            break
        await bench.run(100)
    await bench.run(1600)
