"""Stimuli and cases for test/uart-glitch (PREREG.md), shared by the model
script (glitch_model.py) and the RTL test (test/test_uart_glitch_rtl.py)."""
import importlib.util
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PROGS = os.path.join(ROOT, "sw", "programs")
PROG_PATH = {"uart_rx": os.path.join(PROGS, "uart_rx.pasm"),
             "uart_rx_glitch": os.path.join(PROGS, "added", "uart_rx_glitch.pasm")}

_spec = importlib.util.spec_from_file_location(
    "uart_rx_stream_sweep", os.path.join(PROGS, "added", "uart_rx_stream_sweep.py"))
SWEEP = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(SWEEP)
FracUart = SWEEP.FracUart

RX_PIN = 9          # ui_in[1], the board's pin
# CLKDIV -> sender error (XIAO PL011 rate / Chronium rate - 1, board ledger)
RATES = {53: 115_732.4 / (50e6 / 432) - 1,
         26: 231_604.3 / (50e6 / 216) - 1,
         3: 1_560_975.6 / 1_562_500 - 1}
S = 200
Q = {3: 1, 26: 7, 53: 13}


def cpb(div):
    return 8 * (div + 1)


def clean_data(div, seed):
    n = 32 if div == 3 else 16
    rnd = random.Random(seed)
    data = [0x00, 0xFF, 0x55, 0xAA] + [rnd.randrange(256) for _ in range(n - 4)]
    rnd.shuffle(data)
    return data, 50 + rnd.random() * cpb(div)


def clean_source(div, seed):
    data, t0 = clean_data(div, seed)
    return data, FracUart(data, cpb(div) / (1 + RATES[div]), 0, t0)


class GlitchTrain:
    """Idle-high line with G lows of W clocks; glitch k starts at S + k*P + k*Q."""

    def __init__(self, div, w, g):
        self.w = w
        self.p = 20 * cpb(div)
        self.starts = [S + k * self.p + k * Q[div] for k in range(g)]
        self.end = self.starts[-1] + self.p
        self.n = 0
        self.i = 0

    def step(self, wires):
        n = self.n
        self.n += 1
        while self.i < len(self.starts) and n >= self.starts[self.i] + self.w:
            self.i += 1
        if self.i < len(self.starts) and self.starts[self.i] <= n:
            return 0
        return 1


WIDTHS = {  # (div, prog) -> (widths with a 0-spurious criterion, documented widths)
    (3, "uart_rx"): ([], [1, 2, 4, 8]),
    (3, "uart_rx_glitch"): ([1, 2, 4, 8, 12, 15], [16, 17, 18, 20, 24, 32]),
    (26, "uart_rx"): ([], [1, 2, 4, 8, 27]),
    (26, "uart_rx_glitch"): ([1, 2, 4, 8, 27, 107], [108, 116, 135]),
    (53, "uart_rx"): ([], [1, 2, 4, 8, 54]),
    (53, "uart_rx_glitch"): ([1, 2, 4, 8, 54, 215], [216, 230, 270]),
}
RTL_LOW_WIDTHS = {26: [4, 107], 53: [4, 215]}
