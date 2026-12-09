"""counter (sigrok edge counter) on PEMU.

Engine 0 runs counter_tx.pasm: for each message N it makes N edges on the
DATA pin, then pulses the RESET pin low. The decoder counts any edge on DATA
and a falling RESET edge restarts the count, so each message decodes as the
edge counts "1", "2", ..., "N"."""
import os
import sys

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

DATA = 8                        # uo_out[0]
RESET = 9                       # uo_out[1]
DECODER = "counter"
CHANNELS = {"data": DATA, "reset": RESET}
OPTIONS = {"data_edge": "any", "reset_edge": "falling"}
SAMPLERATE = 50e6
ANNOTATION = "edge_count"


async def scenario(b, rng):
    counts = [rng.randint(1, 40) for _ in range(rng.randint(6, 12))]
    prog = assemble_file(os.path.join(HERE, "counter_tx.pasm"))
    cfg = EngineConfig(clkdiv=1, out_base=DATA, out_count=1, side_base=RESET)
    await b.setup(0, prog, 0, cfg)
    await b.start(1)
    await b.run(20)                         # RESET goes high (rising: ignored)
    await b.send(0, [n - 1 for n in counts])
    await b.run(2 * (sum(counts) * 5 + 40 * len(counts)) + 200)
    return [str(i) for n in counts for i in range(1, n + 1)]
