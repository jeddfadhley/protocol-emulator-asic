"""The one set of headline numbers used by every site page and the meta description.

Each value is shown inside <span class="num" data-num="KEY">. Change a number here and every page follows;
tools/selfcheck.py checks README.md against these values.
Sources are the lock-candidate documents (README.md, docs/verification.md) unless noted.
"""
from components import REPO

RUNS = f"{REPO}/actions/runs/"

# The one statement of the claim (owner's wording, 9 Dec). Used verbatim as the first sentence of the landing page,
# README, judges page, datasheet, info.yaml, the playground dare and the meta description; tools/selfcheck.py
# flags any other wording.
STORY_SENTENCE = "Chronium runs hardware protocols as firmware. Data decides whether a pin changes, never when, as long as the program's branches and waits decide the same way."
STORY_SHORT = "Data decides whether, never when."
# The canonical limits, pasted verbatim on the landing page, judges page and README (tools/selfcheck.py checks);
# the long list is on Verification (docs/verification.md section 4).
LIMITS = [
    "No silicon. The same RTL runs on a Basys 3 FPGA board. An XIAO RP2040's hardware UART received 1 MiB from it byte-exact at 115,741, 231,481 and 1,562,500 Bd; the other way, 1 MiB arrived byte-exact at all three rates, but 4 stray bytes and 1 RX overflow event at 1,562,500 Bd (cause not found) leave that witness a FAIL. No I²C, SPI or USB device has answered yet.",
    "The timing proof covers digital edges at the pads, not pad delay, glitches, the SPI MISO pin or the memories, and only programs whose branches and waits decide the same way.",
    "The blind tests were transmitters judged in simulation; the agents could read the decoder source.",
    "Through SPI a register write takes about 220 clocks, so FlexRay and LFAST cannot be fed fast enough.",
]

N = {
    # Layout sign-off: gds run 48342849016 on the lock commit. Its GDS equals that of the first sign-off run 48222617918 (f9978367)
    # byte for byte apart from timestamps (compared 9 Dec, sha256 of the timestamp-zeroed stream 9e4d6b2a). Docs assume 50 MHz.
    "signoff-clock": "66 MHz",
    "signoff-slack": "+0.617 ns",
    "signoff-run": "48342849016",
    "run-clock": "50 MHz",
    "tile": "8 × 4 tiles",
    # Pad-timing proof: formal-pads run 48342880770 on the lock commit 05ab6850 (48/48 counterexamples), formal/ni_pad_sanity.sh.
    "pad-outputs": "15",
    "pad-neg": "48",
    "pad-run": "48342880770",
    # Blind coverage of sigrok's 68 logic-level decoders: 60 after round 3 (stranger/ROUND3-RESULTS.md, 86728abd) plus 7 in round 4
    # (jitter, pjdl, st7735, cjtag, qi, swim, ir_rc5; sigrok run 48389448499 on stranger-round4 aaf311b7, drand 34682212; owner
    # approved the count 9 Dec). ir_irmp was not judged by sigrok-cli (harness fault, fixed in ca510af1); its follow-up is not counted.
    "blind-strict": "67 of 68",
    # stranger/SWEEP.md pre-registers 7 measurement decoders that never count as protocols; 6 of them passed (jitter broke a rule).
    "blind-split": "60 protocols and 7 measurement decoders",
    "blind-new": "42 protocols and 7 measurement decoders",  # reconciliation: z80 was never shipped
    "blind-shipped": "18",
    "blind-raw": "67 of 68",
    "round4": "7 of 8",
    "round4-run": "48389448499",
    "round4-drand": "34682212",
    "round4-rev": "aaf311b7",
    "round3": "19 of 19",
    # What the blind agents had (stranger/README.md rules, SWEEP-RESULTS.md); same words on every page.
    "blind-access-short": "written by fresh AI agents; not a hidden test",
    "lockstep-ci": "150 random programs x 3,000 clocks",
    "blind-access": "Fresh AI agents had the manual, the example programs, the assembler, the reference model, the judge and the sigrok decoder's source, and no project history; it is not a hidden test.",
    "round3-breaches": "0",
    "round3-drand": "34676212",
    "round3-run": "48287347261",
    "round3-rev": "86728abd",
    # Draws 1 and 2 rerun on the RTL through the SPI pins (docs/verification.md:35): 18 of 20.
    "draw-rtl-total": "18 of 20",
    "draw2-model": "10 of 10",
    "draw2-rtl": "9 of 10",
    "draw-run": "48377566561",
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
    "timing-configs": "72",
    "timing-edges": "210,234",
    "timing-mismatches": "0",
    "timing-nowrite": "25",
    "timing-fixed": "18",
    "timing-flagged": "29",
    "firmware-proofs": "Eight",
    "mutants": "81 of 81",
    "eq-points": "2,813",
    "eq-run": "48392034294",
    # Layout read-back (docs/layout-eq.md, branch layout-eq c5500813): KLayout extracts the submitted GDS (sha256 620bb361...),
    # matches pnl.v net for net and instance for instance, and formal/gates_eq.sh proves the read-back netlist equal to the RTL.
    "layout-eq-run": "48418705299",
    "layout-eq-nets": "40,492",
    "layout-eq-instances": "94,829",
    "layout-eq-checks": "2,412",
    "layout-eq-faults": "2 of 2",
    "outside-tests": "180",
    "outside-pass": "164",
    "outside-fail": "16",
    "gl-clocks": "41,221",
    "gl-timed-count": "178 of 178",  # per corner (typ, slow, fast), 3 BERT tests left out
    "gl-timed-run": 48388480514,  # gl-timed on the lock RTL with the SDF fix (branch gl-timed-sdffix ab4d648d): 178/178 at typ/slow/fast, 0 SDF errors
    # Power estimate (docs/power.md): power run 48387097837, OpenSTA report_power on gate-level VCDs of the lock layout
    # (gds run 48342849016), typ corner 1.20 V 25 C, 50 MHz. An estimate, not a measurement; pads excluded.
    "power-run": 48387097837,
    "power-typ": "13 mW",
    "power-idle": "12.99",
    "power-uart": "13.13",
    "power-vga": "13.62",
    "power-eth": "14.18",
    # FlexRay drains a 16-bit FIFO word every 100 clocks, LFAST every 160 (docs/writeup.md, Protocol draw results).
    "flexray-clocks": "100",
    "spi-write-clocks": "220",
    "protocols": "27",
    # FPGA: basys3 run 48274166148 bitstream; check reads chip ID 0x5045 at 50.000 MHz, selftest PASSED (9 Dec).
    "fpga": "Runs on a Basys 3 FPGA board: self-tests pass, VGA runs, timing measured with a 5 ns probe (not a scope), ten one-pin protocol captures decode in sigrok-cli; no outside device has answered it yet.",
    # Board probe, 9 Dec (board-probe ca01aff5, docs/board-probe.md; docs/media/board/*.json).
    "reflex-band": "20.0 ns",
    "board-pad": "12.4 ns",
    "bridge-board": "5,000 of 5,000",
    "board-probe-rev": "ca01aff5",
    "vga-fix-rev": "f9ef1c4b",
    # Defined once; README and docs use the same values (tools/selfcheck.py).
    "gds-lock-run": "48342849016",  # gds on the lock commit: gds and precheck green; same metrics.csv as the sign-off run
    "sigrok-replay-run": "48380874842",  # every stranger attempt through sigrok-cli built from source: 68/68 identical
    "sweep-strict": "22 of 28",
    "sweep-raw": "27 of 28",
    "rtl-rerun-clocks": "100.6 million",  # stranger/README.md rule 8: 30 attempts
    "rtl-rerun-attempts": "30",
    "can-rx-line": "42",  # sw/programs/can_rx_line.pasm (can_rx.pasm without the line decoder: 64)
    "can-rx": "64",
    "eth-tx-fcs": "31",
    "eth-rx-line": "31",
    "usb-dev": "346",
    "usb-hid": "363",  # sw/programs/usb_ls_hid.pasm; VID:PID 1209:0002 is a pid.codes test PID
    "sigrok-checks": "28",  # python3 -m pemu.independent: 28/28 (usb_hid_keyboard added)
    "usb-status": "enumerates as a vendor device and as a keyboard in simulation (model and RTL); not yet on real hardware",
    "repro-full": "about 2 hours",
    "repro-run": "48274160339",  # reproduce --full on 269e657b
    "pad-minutes": "28 and 19 minutes",  # formal-pads 48342880770 jobs formal-pads and formal-pads-ct
    "mutate-yosys": "282 of 300",
    "mutate-run": "48342886656",
    "cleanroom": "650 of 650",
    # ISA conformance proof (formal/isa.sh, branch formal-isa 5ccaf573): run 48385506852, BMC + k-induction, 4/4 covers, 15/15 mutations
    "isa-run": "48385506852",
    "isa-mutations": "15 of 15",
    "isa-scope": "one engine's RTL matches a spec written from docs/isa.md, tick by tick from any reachable state, for any instruction word; excluded: clocks where the host or DMA touches that engine, when ticks happen, and pe_core arbitration, packet RAM, DMA and MAC.",
    # Tool-chosen mutants, triaged (docs/verification.md section 4a, branch mut-triage bca862a2): 18 survivors of mutate-run.
    "mutate-survivors": "18",
    "mutate-equivalent": "15",
    "mutate-gaps": "3",
    "mutate-open": "0",
    # Board-run witness folders (test/board/README.md, branch board-witness 0cbeaf73): python3 tools/check_witness.py.
    "witness-folders": "10",
    "witness-recorded-fail": "4",
    # WS2812 on the board (test/board/2026-12-09-capture/README.md): low times outside the datasheet's +-150 ns; fixed in d41a6622,
    # recaptured PASS in test/board/2026-12-09-capture-ws2812 (T0L 835 to 840 ns, T1L 470/475 to 480 ns).
    # XIAO hardware UART (board-witness 9f687732): test/board/2026-12-09-xiao-uart-hw-forward PASS, -reverse FAIL.
    "ws2812-t0l": "955 to 960 ns",
    "ws2812-t1l": "355 to 360 ns",
    "ws2812-fix-rev": "d41a6622",
    "usb-reply-clocks": "117",
    "board-capture-run": 48370602267,  # sigrok-cli on the board captures (branch board-capture 4777d9f1)
    "fpga-run": "48274166148",
    # Bridge (branch bridge, docs/bridge.md, commit 0d698c6b).
    "bridge-window": "1,982 to 1,988 clocks",
    "bridge-us": "39.64 to 39.76 µs",
    "bridge-frames": "1,160",
}


def t(key, text=None):
    """A number from N (or the given text), tagged with its key."""
    return f'<span class="num" data-num="{key}">{text if text is not None else N[key]}</span>'


def run(key, label):
    return f'<a href="{RUNS}{N[key]}">{label}</a>'


MEASUREMENT = {"counter", "guess_bitrate", "jitter", "numbers_and_state", "pwm", "signature", "timing"}  # stranger/SWEEP.md

# The description repeats blind-strict in words; keep them in step.
DESCRIPTION = (f"{STORY_SENTENCE} A proof on the whole chip covers all {N['pad-outputs']} protocol outputs. "
               f"67 of sigrok's 68 logic-level decoders passed blind on the reference model. "
               f"Runs on a Basys 3 FPGA board; layout signed off at {N['signoff-clock']}.")
