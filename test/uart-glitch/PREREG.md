# Pre-registration: uart_rx glitch check and a glitch-rejecting receiver

Written 2026-12-18 before any counted run. Results go in `RESULTS.md` next to
this file; nothing here is edited after the runs start (a deviation is
reported in RESULTS.md, not fixed here). Simulation only: Python model
(`sw/pemu/model.py`) and RTL (`src/*.v`, Icarus via cocotb, the full chip
`test/tb.v` loaded over the SPI host port). No RTL change. No board run.

Before this file was written, two things were run that are not counted: the
assembler's timing report for both programs (`python3 -m pemu.asm --timing`),
and an earlier model probe (`gl.py`, 40 random phases, 20/40 ns lows) that
motivated the check.

## Question

The 9 Dec board record (`test/board/2026-12-09-xiao-uart-hw-reverse`) saw 4
stray bytes and 1 RX overflow before one block at 1,562,500 Bd. Hypothesis: a
short low on the idle RX line becomes a byte, because `uart_rx` does
`wait 0 pin 0` and never checks the start bit again. Expected value 0xFF
(all data samples high, stop high).

## Programs

- `sw/programs/uart_rx.pasm` (shipped, 11 words), unchanged.
- `sw/programs/added/uart_rx_glitch.pasm` (new, 12 words, not shipped):
  `wait 0 pin 0 [3]`, then `jmp pin, start` at tick 4 (mid start bit), then
  `set x, 7 [6]`; the rest is `uart_rx`. Same sample ticks (12, 20 ... 68,
  stop 76) and the same re-arm tick (79).

Config for both: `in_base = jmp_pin = RX pin`, `in_right`. RX pin 9 (ui_in[1],
the board's pin). 50 MHz clock (20 ns).

## Rates (as on the board, `pemu.lab.uart_divider`)

| Chronium rate | CLKDIV | clocks a bit | XIAO PL011 rate (ledger) | sender error |
|---|---|---|---|---|
| 115,740.7 Bd | 53 | 432 | 115,732.4 Bd | -0.0072 % |
| 231,481.5 Bd | 26 | 216 | 231,604.3 Bd | +0.0531 % |
| 1,562,500 Bd | 3 | 32 | 1,560,975.6 Bd | -0.0976 % |

## Stimuli

- **Clean stream:** `FracUart` (`sw/programs/added/uart_rx_stream_sweep.py`),
  8N1 frames back to back (no idle gap), bit time = clocks-a-bit/(1+error)
  with the sender error above, first edge at a random sub-bit phase. Data:
  00 FF 55 AA plus random bytes, shuffled, seed fixed per case. 32 bytes at
  CLKDIV 3, 16 bytes at CLKDIV 26 and 53 (RTL run time).
- **Glitch train on an idle line:** line high, except G lows of W clocks.
  Glitch k (k = 0 .. G-1) starts at clock S + k*P + k*Q after the sender is
  released (S = 200). Since P is a multiple of 4, the k*Q term walks the
  glitch through every phase of the 2-flop synchronizer and the engine tick.
  - CLKDIV 3: G = 32, P = 640 (20 bits; a spurious frame is 10 bits), Q = 1,
    so the phases are 0 .. 31 clocks, i.e. every phase of the 4-clock tick 8
    times and every phase of a bit once.
  - CLKDIV 26 and 53: G = 32 on the model, P = 20 bits, Q = 7 and 13 clocks
    (coprime to the tick of 27 and 54 clocks); RTL G = 8, same P and Q.
  - Seeds: none (deterministic); the clean-stream seeds are 1..N by case.
- Widths W (clocks of 20 ns):
  - shipped `uart_rx`, CLKDIV 3: 1, 2, 4, 8.
  - `uart_rx_glitch`, CLKDIV 3: 1, 2, 4, 8, 12, 15 (all under half a bit = 16),
    and 16, 17, 18, 20, 24, 32 (half a bit and over; documented, no criterion).
  - CLKDIV 26 (half bit 108): shipped 1, 2, 4, 8, 27; new 1, 2, 4, 8, 27, 107,
    and 108, 116, 135 documented.
  - CLKDIV 53 (half bit 216): shipped 1, 2, 4, 8, 54; new 1, 2, 4, 8, 54, 215,
    and 216, 230, 270 documented.
  - RTL at CLKDIV 26 and 53: W = 4 and half-bit-1 only, both programs.

## Checks and pass criteria

R1. **Shipped `uart_rx`, RTL, clean stream, CLKDIV 3.** Pass: received bytes
equal sent bytes, flag 0 clear.

R2. **Shipped `uart_rx`, RTL, glitch trains at CLKDIV 3, W = 1, 2, 4, 8.**
Measured: spurious bytes and their values. The hypothesis is CONFIRMED on the
RTL if at least one W gives one or more spurious bytes and every spurious
byte is 0xFF. Prediction (from the tick sampling): about W/4 of 32 for
W < 4, and 32 of 32 for W >= 4. The prediction is not a criterion.

M1. **Model vs RTL, clock for clock.** For every RTL case (R1-R5), the model
runs in lockstep (`StrangerBench(lockstep=True)`, `test/test_stranger_rtl.py`):
every clock the RTL's pins and every host read must equal the model's. Also
the same stimulus on the stand-alone `ModelBench` must give the same received
bytes as the RTL. Pass: no mismatch in any case.

R3. **`uart_rx_glitch`, RTL, clean stream at all three rates** with the
sender errors above. Pass: byte-exact, flag 0 clear. (The shipped program is
run on the same three streams as a baseline; same criterion.)

R4. **`uart_rx_glitch`, RTL, glitch trains at CLKDIV 3**, W = 1 .. 15. Pass:
0 spurious bytes at every W. W = 16 .. 32: count and values documented.

R5. **Low rates on the RTL**, both programs, W = 4 and half-bit-1, G = 8.
Measured, and for `uart_rx_glitch` pass = 0 spurious bytes.

M2. **Model, all widths above**, both programs, G = 32. For `uart_rx_glitch`
pass = 0 spurious bytes for every W under half a bit at every rate. Shipped
counts are measured (expected non-zero at CLKDIV 3, smaller at the lower
rates).

M3. **Board harness on the model** (`sw/tests/uart_rx_limits.py` table 2,
`glitch_run`, the 9 Dec reverse flow): its five cases with the shipped
program (expected as in docs/uart-rx-limits.md: six 40-80 ns lows give
stray bytes and an overflow), and the same five with `uart_rx_glitch`
substituted. Pass for `uart_rx_glitch`: stray_bytes 0, rx_overflow_blocks 0,
byte_errors 0, go true in every case.

M4. **Existing UART RX scenarios against the new program**:
`scenarios.uart_rx` (includes a bad-stop frame; framing flag must set) and
`scenarios.uart_loopback`, with `program("uart_rx")` replaced by
`uart_rx_glitch`, on the model and on the RTL bench. Pass: both scenarios
pass on both.

M5. **Baud tolerance**, model, `sw/programs/added/uart_rx_stream_sweep.py`
(8 phases a rate, 0.1 % steps, -6.0 .. +5.0 %), both programs, CLKDIV 3 and 53,
modes single and stream. Reported: the passing band. Criterion: the new
program's band equals the shipped one's, within 0.1 %; any difference is
reported, not hidden.

T1. **Timing tool**: `python3 -m pemu.asm --timing` on both, reported as is.
Receivers wait on the input, so anchors are expected; any flag is reported.

## Limits of this check

Glitches are whole clocks, synchronous to the 50 MHz clock, in simulation. A
real glitch shorter than a clock may or may not be caught by the synchronizer;
this check says nothing about that. It does not prove the board's stray bytes
came from glitches; it shows the mechanism exists in the RTL and that the new
program closes it for lows under half a bit.
