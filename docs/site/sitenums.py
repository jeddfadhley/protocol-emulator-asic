"""The one set of headline numbers used by every site page and the meta description.

Each value is shown inside <span class="todo-lock" data-todo="KEY"> so the lock can find and confirm it
(docs/site/PLACEHOLDERS.md). Change a number here and every page follows.
Sources are the lock-candidate documents (README.md, docs/verification.md) unless noted.
"""
from components import REPO

RUNS = f"{REPO}/actions/runs/"

N = {
    # Layout sign-off: gds run 48222617918 (README.md:7 on lock-candidate). Firmware and docs assume 50 MHz.
    "signoff-clock": "66 MHz",
    "signoff-slack": "+0.62 ns",
    "signoff-run": "48222617918",
    "run-clock": "50 MHz",
    "tile": "8 × 4 tiles",
    # Pad-timing proof: docs/verification.md:25, formal/ni_pad_sanity.sh.
    "pad-outputs": "15",
    "pad-neg": "48",
    "pad-run": "48057862405",
    # Blind draws: docs/verification.md:35, stranger/rule8-verdicts.txt. Draw 2 alone: 10/10 model, 9/10 RTL.
    "draw-total": "18 of 20",
    "draw2-model": "10 of 10",
    "draw2-rtl": "9 of 10",
    "draw-run": "47921036859",
    # Lockstep: docs/verification.md:20.
    "seeds": "150",
    "coverage": "34",
    "long-clocks": "20 million",
    "long-run": "48204359849",
    # Chip tests over SPI: docs/verification.md:21 (146 scenarios + 34 directed).
    "chip-tests": "180",
    "firmware-proofs": "Eight",
    "mutants": "81 of 81",
    "eq-points": "2,813",
    "eq-run": "48275250401",
    "outside-tests": "180",
    "outside-pass": "164",
    "outside-fail": "16",
    "gl-clocks": "41,221",
    # FlexRay firmware: one byte every 50 clocks (stranger/flexray/flexray_tx.pasm; writeup.md:35 on lock-candidate).
    "flexray-clocks": "50",
    "spi-write-clocks": "220",
    "protocols": "27",
    # FPGA: basys3 run 48274166148 bitstream; check reads chip ID 0x5045 at 50.000 MHz, selftest PASSED (9 Dec).
    "fpga": "It runs on a Basys 3 FPGA board (bring-up and self-test pass); board timing traces are pending.",
    "fpga-run": "48274166148",
    # Bridge (branch bridge, docs/bridge.md, commit 0d698c6b).
    "bridge-window": "1,984 to 1,989 clocks",
    "bridge-us": "39.68 to 39.78 µs",
    "bridge-frames": "1,160",
}


def t(key, text=None):
    """A number from N (or the given text) marked for confirmation at the lock."""
    return f'<span class="todo-lock" data-todo="{key}">{text if text is not None else N[key]}</span>'


def run(key, label):
    return f'<a href="{RUNS}{N[key]}">{label}</a>'


DESCRIPTION = (f"Chronium is a programmable protocol chip for Tiny Tapeout. A proof on the whole chip shows that data "
               f"cannot move an output edge. Layout signed off at {N['signoff-clock']}; {N['draw-total']} randomly drawn "
               f"protocols accepted in full-chip simulation.")
