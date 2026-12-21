# Round 5 strap follow-up: pre-registration

Written 21 Dec 2026, committed and pushed before either hand-in is run.
This is a labelled follow-up to Round 5. It is not part of Round 5.

**The Round 5 results stand as published.** [ROUND5-RESULTS.md](ROUND5-RESULTS.md)
says 65 of 68, with spi and wiegand graded fail. Nothing here changes a
verdict, a grade or that headline. The Round 5 files (pre-registration,
results, deviations, hand-ins, hidden tests, seed) are not edited. Whether
any labelled note is added to the published results is the owner's
decision, taken after reading the results of this follow-up.

## Why

[ROUND5-DEVIATIONS.md](ROUND5-DEVIATIONS.md) section 8 found that judge 1
(model) and judge 4 (RTL) gave the spi and wiegand hand-ins different reset
levels. Both hand-ins ask for the reset strap (ui_in[7] high during reset,
so pins 8-14 start high; docs/isa.md section 1). The kit of 10 Dec had no
bench call for it, so each hand-in reset the model bench's core directly:
`bench.core.reset(strap=1)` when `bench.cycles == 0`
(spi-r5/handin.py lines 30-32, wiegand-r5/handin.py lines 33-38). The RTL
bench has no `core`, so on judge 4 the request did nothing and the pins
started low. Section 8 left the rerun "for a decision".

Since then both benches have the same documented call,
`await bench.reset(strap=1)` (commit `c3c35e43`; ModelBench.reset is exactly
`core.reset(strap=strap)` before the first clock, RtlBench.reset is a
strapped reset of the RTL before the first clock, and the RTL harness
resets its lockstep model the same way). test/test.py
`test_bench_reset_strap_model_and_rtl` checks that path.

## Question

With the strap applied on the RTL as the hand-ins applied it on the model,
and nothing else changed, what is judge 4's verdict on spi-r5 and wiegand-r5?

## What runs

Hand-ins: `spi-r5` and `wiegand-r5` only. They are the only two Round 5
hand-ins that call `core.reset(strap=1)`; seven others mention the strap in
a comment and only write the pin registers. The other 66 are not rerun.

Unchanged: the hand-ins (handin.py, .pasm, attempt.py shim), the hidden
tests in stranger/r5/, the seed (drand quicknet 34729012,
beacon-round5.txt), the judge (test/stranger_rtl.py, Verilator, one
attempt per simulator run, every host access over SPI). The job first
checks that `src/` and `sw/pemu/model.py` equal the lock commit `05ab6850`,
and that the two hand-in folders and `stranger/r5/spi`, `stranger/r5/wiegand`
equal Round 5's hand-in commit `4fa8316d`.

One harness change, in test/test_stranger_rtl.py: with `STRANGER_STRAP=1`
the bench calls `await b.reset(strap=1)` after `start_clock()` and before
the hand-in's `setup()`. With `STRANGER_STRAP` unset nothing changes. The
result file records `strap` and the pins at clock 0.

Four simulations, each run once:

| arm | hand-in | STRANGER_STRAP | role |
|---|---|---|---|
| control | spi-r5 | 0 | must reproduce Round 5's FAIL: 13 texts decoded, 12 expected |
| control | wiegand-r5 | 0 | must reproduce Round 5's FAIL: the limit error at clock 0 |
| follow-up | spi-r5 | 1 | the answer |
| follow-up | wiegand-r5 | 1 | the answer |

The controls are there because the harness and sw/pemu/ have changed since
Round 5's judge 4 run (commit `1e2ef45b`). If a control does not reproduce
its Round 5 failure, something other than the strap has changed, and that
hand-in's follow-up result is reported as inconclusive.

Before the four runs, the same job runs the practice hand-in `r5pwb-r5`
(not in the pool) with `STRANGER_STRAP=1`, as a plumbing check of the new
option: a result file must exist, record `strap: 1`, show pins 8-14 high at
clock 0, and the RTL must equal the model on every clock. If it fails, the
job stops before any pool hand-in runs, the harness is fixed, and the fix is
recorded in the results. The practice verdict itself is not a result.

Where: the private repository's CI, on the home runner (workflow
`.github/workflows/r5-strap-followup.yaml` on branch `r5-strap`), with the
OSS CAD Suite release Round 5 used (2026-11-01). These runs are private. If
the owner wants a public record, the same four simulations can be run again
on GitHub's runners from the public repository.

## What counts

A follow-up arm is PASS by judge 4's own rule, all of:

- the stand-in decoder's texts on the RTL trace equal the hidden test's
  expected list, with no warning or error annotation;
- the scenario does not raise (the hidden test's spec limits and the
  host-word rule are inside it);
- the RTL's pins equal the lockstep model's on every clock, and every host
  read matches.

Anything else is FAIL, published with its reason.

## What does not count, and limits

- This is not judge 4 as registered. Judge 4 ran the hand-in with no help
  from the bench. Here the bench makes one call on the hand-in's behalf.
  The hand-ins asked for the strap through a model-bench internal, not
  through a documented call, because no documented call existed.
- On the model, wiegand-r5 also held ui_in[7] high until its first write
  landed. On the RTL, the bench holds ui_in[7] high for 2 clocks after
  reset. Both give pins 8-14 high from clock 0.
- Judge 2 (sigrok-cli) is not rerun on the RTL traces.
- Two hand-ins, one seed, one simulator.

## Rules

- Every outcome is published in ROUND5-STRAP-FOLLOWUP-RESULTS.md, FAIL and
  inconclusive included.
- No rerun because of a verdict. One rerun is allowed after an
  infrastructure fault (no result file: runner lost, download failed),
  and is labelled.
- The results file reports what the Round 5 headline would be if the owner
  chose to count the follow-up, and does not change it.
