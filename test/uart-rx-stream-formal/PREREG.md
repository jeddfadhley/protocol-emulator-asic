# Pre-registration: a bounded formal proof of `uart_rx_stream` for back-to-back frames

Written 2026-12-18 before any counted run. Results go in `RESULTS.md` next to
this file. Nothing here is edited after the counted runs start; a deviation
is reported in RESULTS.md, not fixed here. Formal only (Yosys, yosys-smtbmc,
Yices). No RTL change, no program change.

## Question

`docs/uart-rx-limits.md` says the added program
[`uart_rx_stream`](../../sw/programs/added/uart_rx_stream.pasm) takes
back-to-back 8N1 frames up to 3.9 % fast on the Python model and passed at
3.0 % fast and 4.0 % slow on the RTL, but has no formal proof. The shipped
`uart_rx` proof (`formal/prog/uart_rx_spec.v`) covers one frame. Question: on
the real engine RTL, does `uart_rx_stream` receive every byte of a stream of
back-to-back frames, for every byte value, every start phase and every sender
rate in a stated band?

## Method and tool

- Harness: [`formal/prog/uart_rx_stream_spec.v`](../../formal/prog/uart_rx_stream_spec.v),
  written from `formal/prog/uart_rx_spec.v` (same host configuration writes
  from `sw/pemu/host.py` via `formal/prog/gen.py`, same engine instance, same
  2-flop input synchronizer, same RX pin 11, CLKDIV 3 so a bit is 32 clocks,
  `in_base = jmp_pin = RX`, `in_right`, TIMEOUT 15). The RX FIFO is popped
  whenever it holds a word, so it never fills.
- Runner: [`formal/prog/stream.sh`](../../formal/prog/stream.sh), BMC with
  `yosys-smtbmc -s yices --presat` to the depth it prints. The engine and FIFO
  are read as plain RTL and flattened with memories mapped, the encoding of
  `formal/deep/terminal.sh` (the engine's own internal assertions are
  separate theorems in `formal/run.sh` and are not part of these jobs).
- Where: GitHub Actions, workflow `.github/workflows/formal-rxstream.yaml` on
  branch `formal-rxstream`, ubuntu-24.04, OSS CAD Suite (setup-oss-cad-suite@v4),
  one job per line of `formal/prog/stream_jobs.json`, 355-minute limit per job.
- Source revision: `src/` and both programs are unchanged from `origin/main`
  at 337875e9; each job prints the blob hashes of `src/pe_engine.v`,
  `src/pe_fifo.v` and both `.pasm` files.

## The sender (free inputs)

- The line idles high. Frame 0's start edge falls at ANY clock in the first 8
  after the engine starts.
- NF frames. Each is a start bit, 8 data bits of ANY value (LSB first) and a
  stop bit. Frames 0 .. NF-2 have a high stop bit; the last frame's stop bit
  is ANY (high = good frame, low = framing error).
- Frame f's start edge is at clock S_f (S_0 = 0). Its edge k (k = 1..8 start
  of data bit k-1, k = 9 stop bit, k = 10 end of the stop bit) is at ANY
  clock in S_f + [floor(32k / (1 + FAST)), ceil(32k / (1 - SLOW))].
- Frame f+1's start edge is ANY 0 .. GAP clocks after frame f's edge 10
  (GAP = 0: strictly back to back). After the last frame the line stays high.
- Why this covers a real sender: a sender whose bit is 32/(1+e) clocks for a
  constant e in -SLOW .. +FAST, at any sub-clock phase, is first seen at the
  first clock at or after each edge; those clocks lie inside the windows
  above, relative to the seen start edge. The windows also allow jitter that
  stays inside them and a different rate in every frame, so they are a
  superset (a pass covers more than a constant rate; a fail may come from a
  sender no real constant-rate sender matches, see controls).

## The property (asserted every clock)

1. Every word the RX FIFO gives is, in order, the byte of the next good frame
   in bits [7:0] with bits [15:8] zero; there is no word beyond the good
   frames' bytes.
2. No word for frame f is pushed before frame f's stop bit begins.
3. Flag 0 is set only if the last frame's stop bit is low, and not before that
   stop bit begins.
4. By clock S_{NF-1} + 400 (400 clocks = 12.5 bits after the last start edge,
   after the `flush` trap at tick 92), every good byte has been received and
   flag 0 is set if and only if the last stop bit was low.

## Counted jobs and pass criteria

Band A = FAST 3.0 %, SLOW 4.0 % (the RTL test points). `stream.sh` arguments:
`job NF FAST10 SLOW10 GAP prog-or-stop`.

| Id | Job | What | Pass |
|---|---|---|---|
| P4 | `prove 4 30 40 0 stream` | 4 frames back to back, band A, depth 1,425 | `Status: PASSED`, exit 0, within the job limit |
| P3 | `prove 3 30 40 0 stream` | 3 frames back to back, band A, depth 1,091 | `Status: PASSED`, exit 0, within the job limit |
| P2 | `prove 2 30 40 0 stream` | 2 frames back to back, band A, depth 757 | same |
| G2 | `prove 2 30 40 32 stream` | 2 frames, band A, gap 0 .. 32 clocks (0 .. 1 bit, includes 8N2) | same |
| E2 | `prove 2 39 50 0 stream` | 2 frames back to back, FAST 3.9 % (the model's limit), SLOW 5.0 % | exploratory: PASS or FAIL reported, no criterion |
| V3a, V3b | `cover 3 30 40 0 1`, `cover 3 30 40 0 0` | one concrete 3-frame stream (edges alternately at the window ends) reaches the deadline with every byte in, good and framing-error last frame | `Reached cover` |
| V4a, V4b | `cover 4 30 40 0 1`, `cover 4 30 40 0 0` | the same, 4 frames | `Reached cover` |
| V2a, V2b | `cover 2 30 40 0 1`, `cover 2 30 40 0 0` | the same, 2 frames | `Reached cover` |
| K1 | `control 2 30 40 0 rearm79` | the program with `jmp pin, good [2]`: the start wait re-armed at tick 79 (as in `uart_rx`) instead of 77 | must FAIL: a counterexample with `Assert failed in uart_rx_stream_spec` |
| K2 | `control 2 30 40 0 shipped` | the shipped `uart_rx` in the same harness | must FAIL, as K1 |
| K3 | `control 2 30 40 0 early` | frame 0 sampled 4 ticks early (`set x, 6 [6]` after `start`) | must FAIL, as K1 |
| K4 | `control 2 50 40 0 stream` | the unchanged program, but FAST 5.0 % (past the model's single-frame limit, +4.3 %) | must FAIL, as K1 |

Headline claim, only if K1-K4 all fail as required:
- "a bounded proof over N back-to-back frames" with band A, for the largest
  N in {4, 3, 2} whose P job and both V covers pass, provided no P job with
  a smaller N fails.
- A P job that does not finish within the limit (a timeout, not a fail) is
  reported and does not count either way.
- G2 adds the gap claim only if it passes.
- Any FAIL of P2 or P3 is a FAIL of the proof; its counterexample is reported
  (frame, edge times, the assertion). A P fail is not rerun with changed
  bounds to make it pass; a rerun with a fixed harness bug counts only if the
  bug and its fix are reported in RESULTS.md.
- Merge to main only if the headline claim holds.

## What it does not cover

- Bounded: 2 to 4 frames, not an unbounded stream. Frame 0 starts from the
  program's `start` and the later frames from `good` (re-armed at tick 77,
  push during the start delay); N frames include N-1 such hand-overs.
- One rate setting (CLKDIV 3). The program's timing is in ticks, so other
  CLKDIV values scale, but they are not checked here.
- Framing errors only on the last frame; recovery after a mid-stream framing
  error is not checked.
- Idle gaps longer than GAP; the 1-tick blind spot near a 2-bit gap
  (`uart_rx_stream.md`) is outside every job.
- The engine's own internal assertions are not part of these jobs.

## Runs before this file (not counted)

- Yosys `sim` of the harness with fixed inputs (3 frames, edges all early, all
  late, alternating; band A): the stream program received 3 of 3 bytes in
  each; the shipped `uart_rx` with all-early edges received 2 words and set
  flag 0. Used only to check that the harness elaborates and drives the line.
- `cover 1 30 40 0 1` (one frame): reached in 18 s on the Mac, to check the
  encoding.
- `prove 1 30 40 0 stream` (one frame, depth 423) on the Mac, to estimate
  solver time for the depths above: PASSED in 107 s. A single frame is not
  part of the claim. P4 and V4 were added to the table after this timing.
