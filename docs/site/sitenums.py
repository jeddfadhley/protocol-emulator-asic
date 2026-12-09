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
    # Pad-timing proof: formal-pads run 48342880770 on the lock commit 05ab6850 (48/48 counterexamples), formal/ni_pad_sanity.sh.
    "pad-outputs": "15",
    "pad-neg": "48",
    "pad-run": "48342880770",
    # Blind coverage of sigrok's 68 logic-level decoders (stranger/ROUND3-RESULTS.md on stranger-round3 86728abd).
    # Strict excludes breaches and harness follow-ups; raw 65 of 68 is shown only in the details.
    "blind-strict": "60 of 68",
    # stranger/SWEEP.md pre-registers 7 measurement decoders that never count as protocols; 6 of them passed (jitter broke a rule).
    "blind-split": "54 protocols and 6 measurement decoders",
    "blind-new": "36 protocols and 6 measurement decoders",  # reconciliation: z80 was never shipped
    "blind-shipped": "18",
    "blind-raw": "65 of 68",
    "round3": "19 of 19",
    "round3-breaches": "0",
    "round3-drand": "34676212",
    "round3-run": "48287347261",
    "round3-rev": "86728abd",
    # Draws 1 and 2 rerun on the RTL through the SPI pins (docs/verification.md:35): 18 of 20.
    "draw-rtl-total": "18 of 20",
    "draw2-model": "10 of 10",
    "draw2-rtl": "9 of 10",
    "draw-run": "47921036859",
    # Lockstep: docs/verification.md:20.
    "seeds": "150",
    "coverage": "34",
    "long-clocks": "20 million",
    "long-run": "48377560550",  # lockstep-long on the lock commit 05ab6850, 20 x 50 seeds x 20,000 clocks
    # Chip tests over SPI: test run 48342849103 on the lock commit 05ab6850, TESTS=184 PASS=183 SKIP=1
    # (148 scenarios + 36 directed; test_vga_frame needs VGA_FRAME). docs/verification.md, matrix.
    "chip-tests": "184",
    "chip-tests-pass": "183 of 184",
    "test-run": "48342849103",
    # Assembler timing table: docs/timing-table.md summary, regenerated on release-prep (python3 -m pemu.timing --doc).
    "timing-configs": "71",
    "timing-edges": "210,234",
    "timing-mismatches": "0",
    "timing-fixed": "18",
    "timing-flagged": "28",
    "firmware-proofs": "Eight",
    "mutants": "81 of 81",
    "eq-points": "2,813",
    "eq-run": "48275250401",
    "outside-tests": "180",
    "outside-pass": "164",
    "outside-fail": "16",
    "gl-clocks": "41,221",
    "gl-timed-count": "178 of 178",  # per corner (typ, slow, fast), 3 BERT tests left out
    "gl-timed-run": 48363499661,  # gl-timed on the lock commit 05ab6850 (attempt 2: shard slow 8 rerun after a lost runner)
    # FlexRay drains a 16-bit FIFO word every 100 clocks, LFAST every 160 (docs/writeup.md, Protocol draw results).
    "flexray-clocks": "100",
    "spi-write-clocks": "220",
    "protocols": "27",
    # FPGA: basys3 run 48274166148 bitstream; check reads chip ID 0x5045 at 50.000 MHz, selftest PASSED (9 Dec).
    "fpga": "Runs on a Basys 3 FPGA board: self-tests pass, VGA runs, timing measured with a 5 ns probe (not a scope).",
    # Board probe, 9 Dec (board-probe ca01aff5, docs/board-probe.md; docs/media/board/*.json).
    "reflex-band": "20.0 ns",
    "board-pad": "12.4 ns",
    "bridge-board": "5,000 of 5,000",
    "board-probe-rev": "ca01aff5",
    "vga-fix-rev": "f9ef1c4b",
    "board-capture-run": 48370602267,  # sigrok-cli on the board captures (branch board-capture 4777d9f1)
    "fpga-run": "48274166148",
    # Bridge (branch bridge, docs/bridge.md, commit 0d698c6b).
    "bridge-window": "1,982 to 1,988 clocks",
    "bridge-us": "39.64 to 39.76 µs",
    "bridge-frames": "1,160",
}


def t(key, text=None):
    """A number from N (or the given text) marked for confirmation at the lock."""
    return f'<span class="todo-lock" data-todo="{key}">{text if text is not None else N[key]}</span>'


def run(key, label):
    return f'<a href="{RUNS}{N[key]}">{label}</a>'


MEASUREMENT = {"counter", "guess_bitrate", "jitter", "numbers_and_state", "pwm", "signature", "timing"}  # stranger/SWEEP.md

# The description repeats blind-strict in words; keep them in step.
DESCRIPTION = (f"Chronium is a protocol chip for Tiny Tapeout whose pin timing you can calculate. A proof on the whole chip shows that data "
               f"cannot move an output edge while the program's branches and waits decide the same way. 60 of sigrok's 68 logic-level decoders (54 protocols, 6 measurement decoders) passed blind on the reference model. "
               f"Runs on a Basys 3 FPGA board; layout signed off at {N['signoff-clock']}.")
