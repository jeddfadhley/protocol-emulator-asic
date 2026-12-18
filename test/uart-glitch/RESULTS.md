# Results: uart_rx glitch check and a glitch-rejecting receiver

Pre-registration: `PREREG.md` (commit 89a10b44 on branch `uart-glitch-check`; c8430f25 after the rebase onto main), written and committed before
the counted runs. Simulation only (Python model and RTL, Icarus 12 via cocotb
2.0.1). No RTL change. No board run. All runs 2026-12-18.

## Summary

- **Hypothesis confirmed on the RTL (R2).** On an idle line, one low of a
  single 20 ns clock makes the shipped `uart_rx` push a byte at 1,562,500 Bd
  in 8 of 32 phases; 40 ns in 16 of 32; 80 ns and longer in 32 of 32. Every
  spurious byte is 0xFF with a good stop bit (frame flag clear).
- **Model and RTL agree clock for clock (M1).** 30 of 30 RTL cases ran with
  the model in lockstep; no pin or host-read mismatch on any clock. The
  stand-alone model run agreed on the byte count in 28 of 30; the 2 others
  are a sampling artefact of the pre-registered design, explained below.
- **`uart_rx_glitch` passes every criterion.** Byte-exact at all three board
  rates on the RTL; 0 spurious bytes for every low under half a bit, at every
  rate, on the RTL and the model; the 9 Dec board flow on the model goes from
  4 stray bytes + 1 overflow to 0 + 0.
- **Lows of half a bit or more still make a byte**, as any receiver that
  samples mid-bit must: 16 clocks (exactly half a bit) is still rejected,
  20 clocks and longer always give 0xFF, 17-19 depend on phase.
- **Baud tolerance unchanged** (M5): the same sample ticks and re-arm tick;
  band edges differ by at most one 0.1 % step, which a 64-phase recheck
  shows is phase sampling, not the program.
- Cost: 12 words instead of 11. The timing tool flags nothing in either.

## R1, R3: clean streams on the RTL (lockstep)

Back-to-back 8N1 frames, sender at the XIAO PL011 rate from the board ledger.

| CLKDIV | Chronium rate | sender error | bytes | `uart_rx` | `uart_rx_glitch` | clocks compared (rx / glitch) |
|---|---|---|---|---|---|---|
| 3 | 1,562,500 Bd | -0.0976 % | 32 | byte-exact, flag clear | byte-exact, flag clear | 21,385 / 21,599 |
| 26 | 231,481.5 Bd | +0.0531 % | 16 | byte-exact, flag clear | byte-exact, flag clear | 49,298 / 49,533 |
| 53 | 115,740.7 Bd | -0.0072 % | 16 | byte-exact, flag clear | byte-exact, flag clear | 90,493 / 90,699 |

## R2, R4: glitch trains at 1,562,500 Bd (CLKDIV 3, 32 clocks a bit), RTL

32 lows on an idle line, 640 clocks apart, glitch k shifted by k clocks
(every phase of the 4-clock tick 8 times). Spurious bytes of 32:

| low width | `uart_rx` (shipped) | `uart_rx_glitch` | criterion (glitch) |
|---|---|---|---|
| 1 clock, 20 ns | **8** (all 0xFF) | 0 | 0: pass |
| 2, 40 ns | **16** (0xFF) | 0 | 0: pass |
| 4, 80 ns | **32** (0xFF) | 0 | 0: pass |
| 8, 160 ns | **32** (0xFF) | 0 | 0: pass |
| 12, 240 ns | not run | 0 | 0: pass |
| 15, 300 ns | not run | 0 | 0: pass |
| 16, 320 ns (half a bit) | not run | 0 | documented |
| 17, 340 ns | not run | 8 (0xFF) | documented |
| 18, 360 ns | not run | 16 (0xFF) | documented |
| 20, 400 ns | not run | 32 (0xFF) | documented |
| 24, 480 ns | not run | 32 (0xFF) | documented |
| 32, 640 ns (a whole bit) | not run | 32 (0xFF) | documented |

The shipped counts follow the tick sampling exactly: a low of W < 4 clocks
is seen by `wait 0 pin 0` only if a tick falls inside it (W/4 of phases).
The new program's limit is the same arithmetic shifted by half a bit: the
re-check is 16 clocks after the tick that saw the edge.

## R5: lower rates on the RTL (8 lows, lockstep)

| CLKDIV | low width | `uart_rx` | `uart_rx_glitch` (criterion 0) |
|---|---|---|---|
| 26 (216 clocks a bit) | 4 clocks | 0 of 8 | 0: pass |
| 26 | 107 clocks (half a bit - 1) | 8 of 8 (0xFF) | 0: pass |
| 53 (432 clocks a bit) | 4 clocks | 2 of 8 (0xFF) | 0: pass |
| 53 | 215 clocks (half a bit - 1) | 8 of 8 (0xFF) | 0: pass |

## M1: model vs RTL

- **Lockstep (clock for clock): 30 of 30 cases match** (plus the two M4
  scenario runs, which run without lockstep). `StrangerBench(lockstep=True)`
  compares the RTL's pins and every host read with the model on every clock;
  between 21,385 and 90,699 clocks a case, `first_mismatch` null in all.
- **Stand-alone `ModelBench`, same stimulus: 28 of 30 give the same bytes.**
  The two that differ are shipped `uart_rx` at 4-clock lows on the low rates:
  CLKDIV 26 RTL 0 vs model 2, CLKDIV 53 RTL 2 vs model 1. Cause: the two
  benches start the sender at a different clock relative to the engine's
  tick (the RTL bench loads the program over SPI, the model bench one clock a
  write), and with only 8 lows and a 27- or 54-clock tick, the count depends
  on that offset. Post-hoc check (not pre-registered): moving the stand-alone
  train start through every offset of one tick gives 0 to 2 spurious bytes
  at both rates, so both RTL counts are inside the model's range. At CLKDIV 3
  the 32 lows cover every tick phase, so the counts cannot depend on the
  offset, and all agree. This is a flaw in the M1 stand-alone design, not a
  model-RTL difference; the lockstep result is the clock-for-clock answer.

## M2: all widths, 32 lows, model

Spurious bytes of 32 (all 0xFF where non-zero, frame flag clear in all):

| CLKDIV | width (clocks) | `uart_rx` | `uart_rx_glitch` |
|---|---|---|---|
| 3 | 1 / 2 / 4 / 8 | 8 / 16 / 32 / 32 | 0 / 0 / 0 / 0 |
| 3 | 12 / 15 | not run | 0 / 0 (pass) |
| 3 | 16 / 17 / 18 / 20 / 24 / 32 | not run | 0 / 8 / 16 / 32 / 32 / 32 |
| 26 | 1 / 2 / 4 / 8 / 27 | 1 / 2 / 5 / 9 / 32 | 0 / 0 / 0 / 0 / 0 |
| 26 | 107 | not run | 0 (pass) |
| 26 | 108 / 116 / 135 | not run | 0 / 9 / 32 |
| 53 | 1 / 2 / 4 / 8 / 54 | 1 / 1 / 2 / 4 / 32 | 0 / 0 / 0 / 0 / 0 |
| 53 | 215 | not run | 0 (pass) |
| 53 | 216 / 230 / 270 | not run | 0 / 8 / 32 |

At the lower rates a short low is rarer to catch because the tick is longer
(27 or 54 clocks), which matches the board: stray bytes at 1,562,500 Bd only.

## M3: the 9 Dec board flow on the model

`sw/tests/uart_rx_limits.py` table 2 (`glitch_run`: the reverse harness of
`pemu.xiao_uart`, 512 bytes, lows before the first block), with `uart_rx`
replaced by `uart_rx_glitch` for the second half:

| case | `uart_rx`: stray, overflow, byte errors, GO | `uart_rx_glitch` |
|---|---|---|
| 1,562,500 Bd, no lows | 0, 0, 0, GO | 0, 0, 0, GO |
| 1,562,500 Bd, 6 lows of 40 ns | **4, 1**, 0, NO-GO | 0, 0, 0, GO |
| 1,562,500 Bd, 6 lows of 80 ns | **4, 1**, 0, NO-GO | 0, 0, 0, GO |
| 115,200 Bd, 6 lows of 40 ns | 0, 0, 0, GO | 0, 0, 0, GO |
| 115,200 Bd, 6 lows of 1,200 ns | **4, 1**, 0, NO-GO | 0, 0, 0, GO |

Pass. The shipped rows match `docs/uart-rx-limits.md` (and the board's
4 stray + 1 overflow).

## M4: the repo's UART RX scenarios against the new program

`scenarios.uart_rx` (five bytes, one with a low stop bit: that byte dropped,
flag 0 set) and `scenarios.uart_loopback` (engine 0 `uart_tx` to engine 1),
with `program("uart_rx")` returning `uart_rx_glitch`:

| | model | RTL (`RtlBench`) |
|---|---|---|
| `uart_rx` scenario | pass | pass |
| `uart_loopback` scenario | pass | pass |

## M5: baud tolerance (model, `uart_rx_stream_sweep.py`, 8 phases a rate)

Band = every rate from the lower to the upper limit passes in all 8 phases;
no rate outside it passes.

| CLKDIV | mode | `uart_rx` | `uart_rx_glitch` |
|---|---|---|---|
| 3 | single (4 idle bits) | -5.2 .. +4.4 % | -5.3 .. +4.3 % |
| 3 | stream (back to back) | -5.2 .. +1.3 % | -5.2 .. +1.3 % |
| 53 | single | -5.3 .. +4.4 % | -5.2 .. +4.4 % |
| 53 | stream | -5.2 .. +1.3 % | -5.2 .. +1.3 % |

Criterion (equal within 0.1 %): pass. The back-to-back bands, the ones that
matter for a DMA stream, are identical. (`uart_rx_stream.md` lists +1.4 % for
`uart_rx` at CLKDIV 53 back to back; this run gives +1.3 %, the same kind of
one-step phase effect.) The edges move by one step in both
directions, which points at the 8 random phases, not the program: both
programs sample on the same ticks. Post-hoc recheck at CLKDIV 3, single,
64 phases a rate (passes of 64, `uart_rx` / `uart_rx_glitch`): +4.3 %
64 / 64, +4.4 % 54 / 54, +4.5 % 42 / 41, -5.2 % 64 / 64, -5.3 % 58 / 59,
-5.4 % 36 / 36; at CLKDIV 53, +4.3 % 64 / 64 and +4.4 % 54 / 52 (stopped
there to keep within the load cap). So at the edges both pass the same
share of phases, and both fail some phases from +4.4 % and -5.3 %. The
small differences come from the bench: a 12-word program takes one more
setup write (one clock), so the same seed puts the sender at a different
tick phase. The start-bit check could only matter for a slow sender if the
line were high again 4 ticks after the edge, which needs an error near
50 %.

## T1: timing tool

`cd sw && python3 -m pemu.asm --timing programs/added/uart_rx_glitch.pasm`:

    ; timing: uart_rx_glitch (12 words; config: defaults)
    ; writes no output pins
    ; after restart (first tick = 0):
    ;   line   12 wait 0 pin 0     [3]             waits for pin IN_BASE+0 = 0: from tick 0
    ; after `wait 0 pin 0     [3]` (line 12) completes:
    ;   line   12 wait 0 pin 0     [3]             waits for pin IN_BASE+0 = 0: from tick 5, 79
    ;   line   21 wait 1 pin 0                     waits for pin IN_BASE+0 = 1: from tick 79
    ; after `wait 1 pin 0` (line 21) completes:
    ;   line   12 wait 0 pin 0     [3]             waits for pin IN_BASE+0 = 0: from tick 2

No flag, as for `uart_rx` (which shows the same report without the "tick 5"
re-arm). The input waits are anchors, not flags: a receiver writes no pins,
so there is nothing for data to move. The new re-arm at tick 5 is the
rejected-glitch path. `uart_rx_glitch` is added to the timing tool's
model cross-check (`sw/tests/test_asm_timing.py`, `ADDED_FLAGGED`, not
flagged): passes.

## Deviations from the pre-registration

- The stand-alone half of M1 failed in 2 of 30 cases for the reason above;
  reported, not re-run with a changed design.
- cocotb ran 31 tests for 30 cases: the loop variable left at module level
  held the last test (`glitch_uart_rx_glitch_div53_w215`), so it was
  collected twice. Both runs gave identical records. Fixed after the run
  (`del _n, _t`).
- One RTL case (`glitch_uart_rx_div3_w2`) was run once as a smoke test of
  the bench before the counted run; same result (16 of 32, 0xFF). Not counted.
- The two post-hoc diagnostics (M1 offsets, M5 64 phases) were not
  pre-registered and are labelled as such.
- Added after the counted run: the two M4 RTL scenario tests in
  `test/test_uart_glitch_rtl.py`, and the `ADDED_FLAGGED` entry.

## What this does and does not show

It shows the mechanism exists in the RTL: any low of one clock or more on an
idle line can become a 0xFF byte in the shipped `uart_rx`, far more often at
1,562,500 Bd than at the lower rates, and a 12-word program closes it for
lows under half a bit with no loss of baud tolerance. It does not show that
the board's stray bytes were glitches (nobody captured the pin), and it
says nothing about lows shorter than a clock, which in silicon may or may
not pass the synchronizer. `uart_rx_glitch` has no formal proof; the
shipped `uart_rx` keeps its proof and is unchanged.

## Commands

    # model (M1 stand-alone, M2, M3, M4), about 4.5 minutes
    python3 test/uart-glitch/glitch_model.py all > build/uart-glitch/model.json
    # RTL (R1-R5, M1 lockstep, M4 RTL), about 4 minutes
    cd test && make COCOTB_TEST_MODULES=test_uart_glitch_rtl UART_GLITCH_OUT=../build/uart-glitch/rtl.jsonl
    # tolerance (M5), one per program
    cd sw && for div in 3 53; do for m in single stream; do
        python3 programs/added/uart_rx_stream_sweep.py uart_rx_glitch $div $m -6.0 5.0; done; done
    # timing tool
    cd sw && python3 -m pemu.asm --timing programs/added/uart_rx_glitch.pasm
    cd sw && python3 -m pytest -q tests/test_asm_timing.py -k added

Raw outputs (not committed, `build/` is ignored): `build/uart-glitch/model.json`,
`rtl.jsonl`, `rtl.log`, `rtl_m4.log`, `sweep_uart_rx.txt`, `sweep_uart_rx_glitch.txt`.
