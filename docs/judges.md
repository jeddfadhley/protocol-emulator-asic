# For judges: ten minutes

**Chronium runs hardware protocols as firmware. Data decides whether a pin changes, never when, as long as the program's branches and waits decide the same way.**

## Five checks

Once, from the repository root (Python 3.12; check 2 also needs yosys and yices, both in the [Codespace](https://codespaces.new/jeddfadhley/protocol-emulator-asic?quickstart=1)): `python3 -m venv .venv && . .venv/bin/activate && pip install -r test/requirements.txt`

| Check | Run | You should see | Record |
|---|---|---|---|
| 1. A 6-instruction program sends text on a pin (1 s) | `(cd sw && python3 hello_uart.py)` | `Hi` | [Program](../sw/hello_uart.py) |
| 2. Data cannot move an edge, for one engine: the engine proof for runs of any length; 17 weakened versions must fail (1 min) | `./reproduce.sh --only ni` | `PASS  both theorems proved (unbounded), 17/17 weakened versions refuted` | The whole-chip version (all 15 outputs at the pads, 48 broken versions, 47 min): [CI run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770) |
| 3. The RTL equals the Python model on every clock (in CI; 15 min locally with `./reproduce.sh --only cosim -j4`) | open the run | lockstep, 150 random programs x 3,000 clocks per CI run; 20 million random clocks in the long run | [Long run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550) |
| 4. A protocol drawn by a public beacon and written by a fresh AI agent passes sigrok (1 s) | `python3 stranger/judge.py maple_bus` | `maple_bus: PASS  (29032 clocks, decoder maple_bus)` | [sigrok-cli replay](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48380874842) |
| 5. Shipped firmware passes sigrok's protocol decoders (1 min) | `./reproduce.sh --only sigrok` | `PASS  28/28 checks pass` | [sigrok run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48380874842) |

Also proved or measured in CI, on the lock commit's RTL or netlist:

- One engine conforms to the manual: one engine's RTL matches a spec written from docs/isa.md, tick by tick from any reachable state, for any instruction word; excluded: clocks where the host or DMA touches that engine, when ticks happen, and pe_core arbitration, packet RAM, DMA and MAC. [Run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48385506852)
- The routed netlist equals the RTL: 2,813 comparison points. [Run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48392034294)
- Tool-chosen bugs: 282 of 300 Yosys mutants killed; the 18 survivors are 15 equivalent and 3 gaps since covered. [Table](verification.md#4a-the-tool-chosen-mutants-that-survived)

All checks at once: `./reproduce.sh -j4` (30 to 45 minutes on four cores). [Write-up (PDF)](https://jeddfadhley.github.io/protocol-emulator-asic/writeup.pdf) · [Verification](verification.md) · [Try to move an edge](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html#dare) · [How AI was used](ai-usage.md)

## Limits

- No silicon. The same RTL runs on a Basys 3 FPGA board; no outside device has answered it yet.
- The timing proof covers digital edges at the pads, not pad delay, glitches, the SPI MISO pin or the memories, and only programs whose branches and waits decide the same way.
- The blind tests were transmitters judged in simulation; the agents could read the decoder source.
- Through SPI a register write takes about 220 clocks, so FlexRay and LFAST cannot be fed fast enough.

[All limits](verification.md#4-known-limits)
