# Live reload replayed on the RTL, 15 Dec 2026

`test/test_swap3_rtl.py` replays the [live-reload run](../board/declarations/2026-12-14-swap3.md) on the RTL core. Engine 0 sends UART and engine 1 sends SPI. The host reloads engine 2's program between WS2812 and I²C while they run.

All three seeds passed. This is simulation, not a board run. The board run is [here](../board/2026-12-14-lab/swap3/README.md).

## Result

| Seed | Reloads | Clocks | Verdict | freeze1 caught at clock | imem7 caught at clock | Log |
|---|---|---|---|---|---|---|
| 1 | 4 | 114,895 | PASS | 48,403 | 46,531 | [seed1.log](seed1.log), [xml](seed1.results.xml) |
| 5 | 6 | 147,703 | PASS | 46,705 | 44,755 | [seed5.log](seed5.log), [xml](seed5.results.xml) |
| 9 | 6 | 147,150 | PASS | 46,874 | 44,924 | [seed9.log](seed9.log), [xml](seed9.results.xml) |

The three runs make 16 reloads together.

## What is compared

1. The reference model runs the host program of `sw/pemu/swap3.py` and records every clock's bus inputs and pins. The RTL gets the same inputs clock for clock. Its `pin_out`, `pin_oe` and every bus read must equal the model's on every clock.
2. On the RTL, pins 8, 9, 10 and 12 carry engines 0 and 1. They must equal a run of the same seed with no reloads, on every clock.
3. The model's trace must pass the board checker's GO rule.
4. Two deliberate faults must be caught. `freeze1` freezes engine 0 for one clock. `imem7` writes IMEM_SEL = 7, so the reload lands on every engine. Each must move pins 8, 9, 10 or 12 away from the no-reload run, from the same clock on the model and on the RTL, and must fail the GO rule.

The test fails on the first clock that breaks any of these.

## How it was run

```
cd test
SWAP3_SWAPS=4 SWAP3_SEED=1 make TB=core COCOTB_TEST_MODULES=test_swap3_rtl
SWAP3_SWAPS=6 SWAP3_SEED=5 make TB=core COCOTB_TEST_MODULES=test_swap3_rtl
SWAP3_SWAPS=6 SWAP3_SEED=9 make TB=core COCOTB_TEST_MODULES=test_swap3_rtl
```

- Commit: `38bc4261` (main, 15 Dec 2026). `src/`, the test and the model files it uses are unchanged since `53759731`.
- Simulator: Icarus Verilog 12.0 (stable), cocotb 2.0.1, Python 3.12.10, macOS on Apple silicon.
- One run at a time. Each took 45 to 59 s of wall time inside cocotb.
- The logs are the unedited output of `make`. Each `.results.xml` is cocotb's own result file.

## Limits

- The replay proves the match for these inputs only: three seeds, 4 or 6 reloads each. The model run in the declaration used 20 reloads.
- The checker in step 3 is the model's Python GO rule, not the XIAO firmware.
- The RTL is the core (`TB=core`), without the SPI host front end or the pads.
