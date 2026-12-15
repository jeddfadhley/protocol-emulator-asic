"""Minimal reproducers for the disagreements diff.py found between the
official model and model2. Each case is a host-op list, one op per clock,
run on both models; the first differing clock is printed.

    python3 sw/indep/repro.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from indep.diff import Pair  # noqa: E402

W = lambda a, v: ("w", a, v)  # noqa: E731

CASES = {
    # D1. Host pushes a 5th word into a full TX FIFO in the clock the engine
    # pulls one out. Program: `pull` (0x80A0) at address 0.
    "D1_tx_push_while_engine_pulls": [
        W(0x00, 0x80A0), W(0x4F, 1), W(0x4F, 2), W(0x4F, 3), W(0x4F, 4),
        W(0x60, 0x01),        # enable; the engine pulls in the next clock
        W(0x4F, 5),           # ... the same clock as this push
        None,
    ],
    # D2. A FIFO-port read is loaded in the clock the engine pushes the first
    # word into an empty RX FIFO, and committed in the next clock.
    # Program: `push` (0x8020) at address 0, wrapping on itself.
    "D2_rx_read_load_while_engine_pushes": [
        W(0x00, 0x8020), W(0x41, 0x0000),  # PROG: wrap 0..0
        W(0x60, 0x01),        # enable: engine pushes from the next clock on
        ("load",),            # load in the clock of the first push
        ("commit",),
        None,
    ],
    # D3. FLUSH acts in the clock after the CTRL write; the host pushes a TX
    # word in that clock. Does the flush discard it?
    "D3_flush_and_host_push_same_clock": [
        W(0x60, 0x100), W(0x4F, 7), None,
    ],
    # D4. Divider phase while disabled. CLKDIV = 2, program `jmp 0` (0x0000).
    # Enable without restart, disable after two clocks, enable again.
    "D4_divider_phase_across_disable": [
        W(0x00, 0x0000), W(0x40, 2), W(0x60, 0x01), None,
        W(0x60, 0x00), W(0x60, 0x01), None, None, None, None,
    ],
    # M1. A stalled `wait 1 edge 0` (0x20E0) has seen its pin low; the host
    # moves IN_BASE to a pin that is high. isa.md: a fresh observation, so
    # the wait must not complete. (Frozen model2 completed it.) Pads 0x0002.
    "M1_inbase_change_restarts_edge_wait": [
        W(0x00, 0x20E0), W(0x60, 0x01), None, None, None,
        W(0x42, 0x1000), None, None, None,
    ],
    # M2. The host rewrites a stalled, armed `wait 1 edge 0` into
    # `wait 0 edge 0` (0x2060) with the pin low. isa.md: the new condition
    # starts fresh, so it must not complete. (Frozen model2 completed it.)
    "M2_rewritten_edge_wait_starts_fresh": [
        W(0x00, 0x20E0), W(0x60, 0x01), None, None, None,
        W(0x00, 0x2060), None, None, None,
    ],
}
PADS = {"M1_inbase_change_restarts_edge_wait": 0x0002}


def run(name, ops, readings=None):
    p = Pair(readings=readings)
    for op in ops:
        d = p.clock(PADS.get(name, 0), op)
        if d:
            print(f"{name}: clock {p.t} op {op}: official vs model2 {d}")
            return d
    print(f"{name}: no difference")
    return None


if __name__ == "__main__":
    for n, ops in CASES.items():
        run(n, ops)
    print("-- with the official model's reading selected in model2:")
    for n, ops in CASES.items():
        run(n, ops, dict(tx_full_at_start=True, rx_arm_at_start=True,
                         div_reset_disabled=True, flush_after_host=True))
