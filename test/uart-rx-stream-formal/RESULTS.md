# Results: bounded formal proof of `uart_rx_stream` for back-to-back frames

Pre-registration: [PREREG.md](PREREG.md) (commit 0808e572, pushed with the
job list in 0d37f60e before any counted run). Harness
[`formal/prog/uart_rx_stream_spec.v`](../../formal/prog/uart_rx_stream_spec.v),
runner [`formal/prog/stream.sh`](../../formal/prog/stream.sh), workflow
`.github/workflows/formal-rxstream.yaml` and its job list
`formal/prog/stream_jobs.json` (both only on branch `formal-rxstream`).

Where: GitHub Actions, ubuntu-24.04, Yosys 0.72+30 (dd2fec0f2), Yices 2.8.0
(OSS CAD Suite). Source at the counted run (0d37f60e): `src/` unchanged from
origin/main 337875e9. Blob hashes printed by each job: `src/pe_engine.v`
011437c7, `src/pe_fifo.v` a342945f, `uart_rx_stream.pasm` bd28a10c,
`uart_rx.pasm` 648ae988.

## Verdict

**PASS, as a bounded proof over 2 back-to-back frames.** On the engine RTL at
CLKDIV 3, `uart_rx_stream` receives both bytes of every 2-frame stream in the
pre-registered sender windows: any byte values, any of the 8 start clocks, and
any rate from 3.0 % fast to 4.0 % slow. A low stop bit on the last frame sets
flag 0 and gives no byte. The same holds with any idle gap of 0 to 32 clocks
(0 to 1 bit) between the frames. All four controls failed as required.

The 3- and 4-frame proofs did **not finish** inside the 355-minute job limit,
so nothing is claimed for them.

## Every job

Band A = 3.0 % fast to 4.0 % slow. Run 50402307538 unless stated. Times are
the solver's wall time on one GitHub runner.

| Id | Job | Depth | Result | Time |
|---|---|---|---|---|
| P4 | 4 frames back to back, band A | 1,425 | **did not finish**: stopped at the job limit in step 989, no violation before it | 355 min |
| P3 | 3 frames back to back, band A | 1,091 | **did not finish**: stopped at the job limit in step 1,068, no violation before it | 355 min |
| P2 | 2 frames back to back, band A | 757 | PASS | 2,449 s |
| G2 | 2 frames, band A, gap 0 to 32 clocks | 789 | PASS | 6,334 s |
| E2 | 2 frames, 3.9 % fast to 5.0 % slow (exploratory) | 760 | FAIL (see below) | 98 s |
| V4a, V4b | 4-frame covers | 1,425 | not reached; reached after a runner fix (see Deviation) | 301 s, 316 s |
| V3a, V3b | 3-frame covers | 1,091 | reached, step 1,057 | 33 s, 36 s |
| V2a, V2b | 2-frame covers | 757 | reached, step 723 | 17 s, 14 s |
| K1 | re-arm at tick 79 | 757 | counterexample, as required | 2,133 s |
| K2 | shipped `uart_rx` | 757 | counterexample, as required | 882 s |
| K3 | data sampled 4 ticks early | 757 | counterexample, as required | 103 s |
| K4 | FAST 5.0 % | 757 | counterexample, as required | 120 s |

## Controls: what each counterexample shows

- **K1, re-arm at tick 79** (`jmp pin, good [2]`): frame 0 at +3.2 %
  (edge 10 at 310 clocks), so frame 1's start bit is already low when the
  wait re-arms and frame 1 is timed late. Its stop bit (low, a framing
  error) is sampled after it ends: the receiver pushes frame 1's byte and
  sets no flag. Assertion: a word beyond the good frames (spec line 207).
- **K2, shipped `uart_rx`**: the same failure, frame 0 at +2.9 %.
  This agrees with `docs/uart-rx-limits.md` (the shipped program loses
  back-to-back streams above about +1.27 %).
- **K3, data sampled 4 ticks early**: frame 0's stop sample falls in data
  bit 7; with bit 7 low, flag 0 is set on a good frame (line 213).
- **K4, FAST 5.0 %**: frame 0's stop sample sees frame 1's start bit; flag 0
  is set on a good frame (line 213).

## Deviation: the 4-frame covers (V4a, V4b)

In the counted run, V4a and V4b reported `Unreached cover`. Cause: a runner
bug, not the property. `stream.sh` checked covers only from step
`depth - 40`. The depth assumes every frame at its slowest, but the pinned
cover stream alternates early and late frames, so it reaches its deadline
earlier. For 2 and 3 frames that step (723, 1057) happened to fall inside
the window; for 4 frames it is step 1367, before the window start (1385).
Fix (commit cf41f539): the window starts 10 steps before the pinned
stream's own deadline step. The fix changes only the cover's skip count;
the harness and the proof jobs are unchanged. Rerun of V4a, V4b only: run
50406355265, both reached at step 1367 (84 s, 85 s).

## Exploratory (not counted)

**E2 fails at 3.9 % fast.** The stop sample of frame 0 reads the next frame's
start bit, so flag 0 is set on a good frame. The trace has jittered edges, so
a constant-rate sender was checked separately in Yosys `sim`, on the same
harness, with every edge at exactly +3.9 %. It fails too, but only at an
unlucky phase: with the first edge 0.01 clocks after a clock edge, 1 of the 4
engine-tick phases set flag 0 and lost a byte; with the first edge half a
clock after it, all 4 passed. The model sweep behind "+3.9 %" in
`docs/uart-rx-limits.md` uses 8 random phases a rate and did not hit this.

Three 2-frame jobs were added after E2 failed. They are **not
pre-registered** (run 50406952401, strictly back to back):

| Band | Result | Time |
|---|---|---|
| 3.5 % fast to 4.0 % slow | PASS | 3,325 s |
| 3.8 % fast to 4.0 % slow | PASS | 2,963 s |
| 3.0 % fast to 5.0 % slow | PASS | 2,510 s |

## What this proves and what it does not

- Proved: one hand-over from a frame to the next, then the `flush` path or a
  framing error on the last frame. It is not a proof for longer streams.
- Not covered: 3 or more frames, other CLKDIV values, gaps over 32 clocks, and
  recovery after a framing error in mid-stream.
- The engine's own internal assertions are not part of these jobs.

## Runs before the pre-registration that it does not list

The first try at the 1-frame cover used the encoding of `formal/prog/run.sh`
and was stopped unfinished after several minutes, twice. Loop variables that
had become latches in the harness were fixed, and the encoding was changed.
Two control jobs were also started by mistake while testing the mutation
step; they were stopped within seconds and gave no result.
