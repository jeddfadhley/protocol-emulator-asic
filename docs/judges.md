# For judges: ten minutes

<!--
LOCK PLACEHOLDERS (judges page). Fill these before submission; until then the page cites runs on the
lock candidate 05ab6850, not on main. The same keys are listed in docs/site/PLACEHOLDERS.md.
  {{RUN_MAIN_REPRO}}  reproduce.yaml on the tagged main commit (check 5; also reruns 1 to 3)
  {{RUN_MAIN_PADS}}   formal-pads.yaml on main (check 2, whole chip); lock candidate: 48342880770
  {{RUN_MAIN_LONG}}   lockstep-long.yaml on main (check 3); lock candidate: 48377560550
  {{RUN_MAIN_SIGROK}} sigrok.yaml on main (check 4); draw 2: 47897966685
  {{RUN_MAIN_DOCS}}   docs.yaml on main (write-up PDF artifact)
  {{TAG}}             lock tag on main
Expected outputs were measured on release-prep 6eb4ebcf on a Mac (9 Dec 2026; cosim took 13m45s on four cores); rerun them on the tag.
-->

**Chronium is a Tiny Tapeout chip that runs hardware protocols as firmware, and data cannot move its output edges: data decides whether a pin changes, never when, while the program's branches and waits decide the same way.**

## Five checks

Once, from the repository root (Python 3.12; checks 2 and 3 also need yosys, yices, Icarus Verilog and cocotb, all in the [Codespace](https://codespaces.new/jeddfadhley/protocol-emulator-asic?quickstart=1)): `python3 -m venv .venv && . .venv/bin/activate && pip install -r test/requirements.txt`

| Check | Run | You should see | Record |
|---|---|---|---|
| 1. A 6-instruction program sends text on a pin (1 s) | `cd sw && python3 hello_uart.py` | `Hi` | [Program](../sw/hello_uart.py) |
| 2. Data cannot move an edge: proof for runs of any length; weakened versions must fail (1 min) | `./reproduce.sh --only ni` | `PASS  both theorems proved (unbounded), 17/17 weakened versions refuted` | Whole chip: [lock cand.](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770) · main {{RUN_MAIN_PADS}} |
| 3. The RTL equals the Python model on every clock (15 min) | `./reproduce.sh --only cosim -j4` | `PASS  37/37 co-simulations equal, 40 random programs x 3,000 clocks (CI: 150)` | Long run: [lock cand.](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550) · main {{RUN_MAIN_LONG}} |
| 4. A protocol drawn by a public beacon and written blind from the manual passes sigrok (1 s) | `python3 stranger/judge.py maple_bus` | `maple_bus: PASS  (29032 clocks, decoder maple_bus)` | [Draw 2](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47897966685) · main {{RUN_MAIN_SIGROK}} |
| 5. Shipped firmware passes sigrok's protocol decoders (1 min) | `./reproduce.sh --only sigrok` | `PASS  27/27 checks pass, 22 protocols` | main {{RUN_MAIN_REPRO}} |

All checks at once: `./reproduce.sh -j4` (30 to 45 minutes on four cores). [Write-up (PDF)](https://jeddfadhley.github.io/protocol-emulator-asic/writeup.pdf) · [Verification](verification.md) · [Try to move an edge](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html#dare) · [How AI was used](ai-usage.md)

## Limits

- No silicon. The RTL runs on a Basys 3 FPGA board; most protocol results are simulation.
- The guarantee needs the branches and waits to decide the same way for any data. A loop counted by data moves edges; the playground shows one.
- The pad proof covers the digital RTL at the pads, not wire delays, glitches, the SPI MISO pin or the memories.
- The blind programs were transmitters, judged in simulation; their AI authors could read the published decoder source.
- Through SPI a register write takes about 220 clocks, so FlexRay and LFAST cannot be fed fast enough.
