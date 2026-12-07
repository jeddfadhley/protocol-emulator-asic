"""Run the real uart_tx firmware on PEMU's Python reference model (sw/pemu)
once per random byte and record the TX pin every clock.

Configuration as `lab uart-random` at 115,741 baud on a 50 MHz clock:
CLKDIV 53, 8 ticks a bit = 432 clocks = 8.64 us per bit.
Output: JSON with, per byte, the clock of every edge (relative to the clock
the engine was started), plus a check that every edge is on the bit grid.
"""
import json, random, sys
from pathlib import Path

REPO = Path(sys.argv[1])
sys.path.insert(0, str(REPO / "sw"))
from pemu.model import Core, A_PIN_SET, A_CTRL, R_FIFO, engine_base  # noqa: E402
from pemu.host import ModelHost, EngineConfig, setup_writes, ctrl  # noqa: E402
from pemu.scenarios import program, UART_TX_PIN  # noqa: E402

DIV = 53
CPB = 8 * (DIV + 1)          # 432 clocks per bit
N = int(sys.argv[3]) if len(sys.argv) > 3 else 160
rng = random.Random(20261205)


def run(byte):
    core = Core()
    h = ModelHost(core)
    cfg = EngineConfig(clkdiv=DIV, out_base=UART_TX_PIN, set_base=UART_TX_PIN,
                       set_count=1, out_right=True, x=7)
    h.apply(setup_writes(0, program("uart_tx"), 0, cfg))
    h.write(A_PIN_SET, 1 << UART_TX_PIN)
    h.write(engine_base(0) + R_FIFO, byte)      # byte waiting before the start
    h.write(A_CTRL, ctrl(enable=1, restart=1))
    t0 = None
    level, edges = None, []
    for t in range(12 * CPB):
        core.clock()
        uio, oe, uo = core.outputs()
        v = (uo >> (UART_TX_PIN - 8)) & 1
        if level is not None and v != level:
            edges.append(t)
        level = v
    return edges


bytes_ = [0x50, 0x45] + [rng.randrange(256) for _ in range(N - 2)]   # 'P', 'E', then random
out = []
for b in bytes_:
    e = run(b)
    out.append({"byte": b, "edges": e})
first = out[0]["edges"][0]
starts = {o["edges"][0] for o in out}
off = sum(1 for o in out for x in o["edges"] if (x - first) % CPB)
nedges = sum(len(o["edges"]) for o in out)
grid_used = sorted({(x - first) // CPB for o in out for x in o["edges"]})
print(f"{len(out)} bytes, {nedges} edges, start edge clocks {sorted(starts)}, off-grid edges {off}, grid lines used {grid_used}")
assert off == 0 and len(starts) == 1
json.dump({"cpb": CPB, "clk_hz": 50e6, "start": first, "traces": out,
           "edges": nedges, "off_grid": off}, open(sys.argv[2], "w"))
