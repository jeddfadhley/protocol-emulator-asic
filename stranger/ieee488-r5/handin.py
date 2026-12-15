"""IEEE-488 (GPIB) controller-talker hand-in for Chronium (round 5).

Engine 0 runs gpib_tx.pasm: it drives DIO1-8, ATN, EOI and DAV and follows
the listeners' NRFD/NDAC (three-wire handshake, T1 >= 2 us, END on EOI).
The host only passes the message's fields: one header word
(len(cmd), len(data), end) and then every byte as it is, one word each.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes
from pemu.model import A_PC0, R_STATUS, engine_base

HERE = os.path.dirname(os.path.abspath(__file__))
ENG = 0
A_CTRL, A_PIN_OUT, A_PIN_OE = 0x60, 0x63, 0x64

# pins: 0 NRFD, 1 NDAC (inputs), 2 DAV, 3 EOI, 4 ATN, 5-12 DIO1-8
IDLE_HIGH = 0x1FFC          # DAV, EOI, ATN, DIO1-8 all false (high)
OE = 0x00FC                 # drive uio 2-7; uio 0-1 (NRFD, NDAC) stay inputs

_prog = None


async def setup(bench):
    global _prog
    _prog = assemble_file(os.path.join(HERE, "gpib_tx.pasm"))
    # levels first, then enable the drivers (glitch-free enable, isa.md 1)
    await bench.write(A_PIN_OUT, IDLE_HIGH)
    await bench.write(A_PIN_OE, OE)
    cfg = EngineConfig(clkdiv=0, out_base=5, out_count=8, set_base=3, set_count=2,
                       side_base=2, in_base=0, out_right=True)
    await bench.apply(load_writes(ENG, _prog, 0))
    await bench.apply(config_writes(ENG, _prog, 0, cfg))
    await bench.write(A_CTRL, 1 << ENG | 1 << (4 + ENG))   # enable + restart


async def send(bench, msg):
    cmd = [int(b) for b in msg.get("cmd", [])]
    data = [int(b) for b in msg.get("data", [])]
    end = bool(msg.get("end", False)) and bool(data)
    header = len(cmd) | len(data) << 4 | int(end) << 11
    await bench.send(ENG, [header] + cmd + data)   # polls for FIFO room (reads only)


async def finish(bench):
    """Return once the engine has emptied its FIFO and is back at the header pull."""
    base = engine_base(ENG)
    while True:
        st = await bench.read(base + R_STATUS, pop=False)
        pc = await bench.read(A_PC0, pop=False)
        if (st >> 5) & 7 == 0 and pc == 0 and (st >> 11) & 1:
            return
        await bench.run(200)
