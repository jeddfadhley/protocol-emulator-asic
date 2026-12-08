"""Run a candidate program on the reference model (sw/pemu/model.py), clock by
clock, in the same environment the z3 encoding uses (engine.Env), and return
the same observations: the level of pin P after each tick and the RX pushes.

Timing: the engine is restarted and enabled so that its first tick is clock
c0; tick t is clock c0 + t (CLKDIV = 0). The input pin is driven two clocks
early, so the engine sees env.q[t] at tick t through the synchronizer. A TX
word visible at tick a is written by the host on clock c0 + a - 1. The
RESTART pulse is at c0 - 2. The intervening refill clock does not advance TIME.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))

from pemu import model as M          # noqa: E402

def cfg_regs(cfg, P=8):
    pinmap = cfg["out_base"] | cfg["set_base"] << 4 | cfg["side_base"] << 8 | cfg["in_base"] << 12
    pincfg = (cfg["out_count"] & 15) | cfg["set_count"] << 4 | cfg["side_count"] << 7 \
        | cfg["jmp_pin"] << 12
    shift = (int(cfg["in_right"]) | int(cfg["out_right"]) << 1 | int(cfg["autopush"]) << 2
             | int(cfg["autopull"]) << 3 | (cfg["push_thresh"] & 15) << 4
             | (cfg["pull_thresh"] & 15) << 8)
    prog = cfg["wrap_bottom"] << 4 | cfg["wrap_top"] << 10
    b = M.engine_base(0)
    return [(b + M.R_CLKDIV, 0), (b + M.R_PROG, prog), (b + M.R_TRAP, cfg.get("trap", 0)),
            (b + M.R_PINMAP, pinmap),
            (b + M.R_PINCFG, pincfg), (b + M.R_SHIFT, shift), (b + M.R_CRC, cfg["crc"]),
            (b + M.R_X, cfg["x"]), (b + M.R_Y, cfg["y"])]


def run_model(words, cfg, env, P=8, Q=8, feed=None, stop_on_exit=True, pc_trace=None):
    """feed: optional list of TX words written whenever the TX FIFO has room
    (like a TX DMA), instead of env.tx."""
    core = M.Core()
    bus = []   # (we, addr, data) per clock before the first tick
    bus += [(M.A_IMEM_SEL, 1)] + [(i, w) for i, w in enumerate(words)]
    bus += cfg_regs(cfg, P)
    if env.line0:
        bus.append((M.A_PIN_SET, 1 << P))
    # CTRL at c0 - 3, RESTART at c0 - 2, IQ filled at c0 - 1.
    bus.append((M.A_CTRL, 1 | 1 << 4))
    c0 = len(bus) + 2
    pushes = {c0 + a - 1: w for a, w in env.tx}
    assert all(c >= len(bus) for c in pushes), "TX words must be visible at tick >= 0"
    line, rx = [], []
    total = c0 + env.T
    qin = lambda c: env.q[c - c0 + 2] if 0 <= c - c0 + 2 < len(env.q) else 0
    e = core.engines[0]
    feed = list(feed or [])[::-1]
    for clk in range(total):
        if clk == c0:
            assert e.iv and e.iq == words[0] and e.time == env.time0
        if clk >= c0 and pc_trace is not None:
            pc_trace.append(e.pc)
        ui = (qin(clk) & 1) << (Q - 8) if Q >= 8 else 0
        uio = (qin(clk) & 1) << Q if Q < 8 else 0
        nrx = len(e.rxf)
        if clk < len(bus):
            a, d = bus[clk]
            core.clock(ui_in=ui, uio_in=uio, we=True, addr=a, wdata=d)
        elif feed and clk >= c0 - 1 and len(e.txf) < 3:
            core.clock(ui_in=ui, uio_in=uio, we=True, addr=M.engine_base(0) + M.R_FIFO,
                       wdata=feed.pop())
        elif clk in pushes:
            core.clock(ui_in=ui, uio_in=uio, we=True, addr=M.engine_base(0) + M.R_FIFO,
                       wdata=pushes[clk])
        else:
            core.clock(ui_in=ui, uio_in=uio)
        if clk == c0 - 1 and env.time0:
            e.time = env.time0 & 0xFFFF   # test hook: TIME as if it had been running
        if clk >= c0:
            line.append((core.pin_out >> P) & 1)
            if len(e.rxf) > nrx:
                rx.append((clk - c0, e.rxf[-1]))
            e.rxf.clear()   # the RX FIFO never fills (drained by host/DMA)
            pc = e.pc
            if pc >= len(words):
                return line, rx, False
    return line, rx, True
