"""DSI transmitter hand-in: engine 0 runs dsi_tx.pasm, the host only pushes
the level byte (one word per message)."""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes, ctrl

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
FIFO = 0x4F         # engine 0 TX FIFO port
STATUS = 0x4D       # engine 0 STATUS: [7:5] TX level, [11] STALLED
PC0 = 0x76
A_CTRL, A_PIN_SET, A_PIN_OE = 0x60, 0x66, 0x64
DSI_PIN = 8         # uo_out[0]

_prog = None


async def setup(bench):
    global _prog
    _prog = assemble_file(os.path.join(HERE, "dsi_tx.pasm"))
    cfg = EngineConfig(clkdiv=1301, out_base=DSI_PIN, out_count=1,
                       set_base=DSI_PIN, set_count=1)
    await bench.apply(load_writes(ENGINE, _prog) + config_writes(ENGINE, _prog, 0, cfg))
    await bench.write(A_PIN_SET, 1 << DSI_PIN)          # idle level high
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))


async def _tx_level(bench):
    return ((await bench.read(STATUS, pop=False)) >> 5) & 7


async def send(bench, msg):
    # wait for room in the 4-word TX FIFO (reads are free), then one write
    while await _tx_level(bench) >= 4:
        await bench.run(2000)
    await bench.write(FIFO, int(msg) & 0xFF)


async def finish(bench):
    pull_pc = _prog.labels["pull_here"]
    # done when the FIFO is empty and the engine is stalled on its pull,
    # i.e. the last frame and its stop bits are on the wire
    while True:
        st = await bench.read(STATUS, pop=False)
        pc = await bench.read(PC0, pop=False)
        if ((st >> 5) & 7) == 0 and (st >> 11) & 1 and pc == pull_pc:
            return
        await bench.run(2000)
