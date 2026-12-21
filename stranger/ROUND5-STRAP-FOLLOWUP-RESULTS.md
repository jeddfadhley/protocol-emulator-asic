# Round 5 strap follow-up: results

Run 21 Dec 2026 under [ROUND5-STRAP-FOLLOWUP-PREREG.md](ROUND5-STRAP-FOLLOWUP-PREREG.md),
which was pushed first (commit `cc3ac017`, 00:52 UTC).

**The Round 5 results stand as published: 65 of 68, spi and wiegand graded
fail.** This file changes no verdict, grade or headline. It is a labelled
follow-up, and what to do with it is the owner's decision.

## Result

With the reset strap applied on the RTL as the hand-ins applied it on the
model, both hand-ins pass judge 4's rule. Without it, both fail exactly as
Round 5 recorded.

| hand-in | arm | STRANGER_STRAP | pins at clock 0 | decoder texts | scenario | RTL equals model, every clock | verdict |
|---|---|---|---|---|---|---|---|
| spi-r5 | control | 0 | `0x00ff` | 13 decoded, 12 expected | ran | yes, 190,707 clocks, 1,344 reads | FAIL, as Round 5 |
| spi-r5 | follow-up | 1 | `0x7fff` | 12 of 12, 0 warnings | ran | yes, 190,707 clocks, 1,344 reads | **PASS** |
| wiegand-r5 | control | 0 | `0x00ff` | not judged | raised: pulse width 3.90 us at clock 0, pulse interval 0.00 us at clock 0 | yes, 56,803,949 clocks, 45,758 reads | FAIL, as Round 5 |
| wiegand-r5 | follow-up | 1 | `0x7fff` | 10 of 10, 0 warnings | ran, limits and host words met | yes, 56,803,949 clocks, 45,758 reads | **PASS** |

Both controls reproduce Round 5's judge 4 failures to the number: the same
texts, the same limit message, the same clock and read counts as
[results-round5/judge2-4/](results-round5/judge2-4/) `spi-r5.rtl.json` and
`wiegand-r5.rtl.json`. So the strap is the only thing that differs between
a FAIL and a PASS here. Neither follow-up is inconclusive.

Result files: [results-round5-strap/](results-round5-strap/) (`strap0/`,
`strap1/`, `lock.txt`, the two tables as printed).

## Record

| step | when (UTC, 21 Dec) | commit / run | result |
|---|---|---|---|
| pre-registration, `STRANGER_STRAP` option, workflow pushed | 00:52 | `cc3ac017` | nothing run |
| dispatch 1 | 00:53 | `0b0e9a46`, run 50703780828 | stopped at the plumbing check, before any pool hand-in ran (below) |
| dispatch 2 | 00:58 to 03:18 | `cae3326d`, run 50704383195 | plumbing check passed, then the four simulations above |

Runs are in the private repository `jeddfadhley/pemu-builds`, branch
`r5-strap`, on the home runner, in an `ubuntu:24.04` container, with
Verilator 5.053 devel from OSS CAD Suite 2026-11-01. The job's checks
passed: `src/` and `sw/pemu/model.py` equal the lock commit `05ab6850`, and
`spi-r5`, `wiegand-r5` and their hidden tests equal Round 5's hand-in commit
`4fa8316d`. Seed: drand quicknet 34729012, as Round 5.

## Deviations from the pre-registration

1. **Dispatch 1 stopped at the plumbing check.** The practice hand-in's
   simulation ran, but its decoder `r5pwb` is not a sigrok decoder and was
   not on the decoder path, so no result file was written. That is the
   workflow step, not the `STRANGER_STRAP` option. As registered, the job
   stopped before any pool hand-in ran. The fix is one line in the workflow
   (`PEMU_SIGROK_DIR` for that step only, `cae3326d`). test/test_stranger_rtl.py
   was not changed after the pre-registration.
2. **Each push also started the repository's `test` workflow.** Both runs
   were cancelled at once (50703780773, 50704383291). They are not part of
   this follow-up.

The plumbing check in dispatch 2 passed its four conditions: a result file,
`strap: 1`, pins 8-14 high at clock 0, RTL equal to the model on all
1,164,003 clocks. The practice hand-in's own verdict under a strap is FAIL
(its protocol idles low). As registered, that is not a result.

## What this supports, and what it does not

- It supports Round 5's deviation 8: the two judge 4 failures came from the
  benches giving different reset levels, not from the chip, the model or
  the firmware's signalling.
- If the owner chose to count the follow-up, spi and wiegand would read
  "pass (strap follow-up)" and the count would be 67 of 68. **That is not
  the published result and this file does not make it so.** The registered
  judge 4 ran each hand-in with no help from the bench, and by that rule
  the two fail.
- The hand-ins did not ask for the strap in a way the RTL bench could
  honour. They reached into the model bench's `core`, because the kit had
  no bench call for the strap. Here the bench made the call for them.
- These are private runs. Judge 2 (sigrok-cli) was not rerun on the RTL
  traces. Two hand-ins, one seed, one simulator.

A labelled correction that these results would support: keep "65 of 68"
and add one sentence beside it, such as "The two RTL failures were a
difference between the judges' benches: with the same reset strap on both,
both hand-ins pass ([follow-up](ROUND5-STRAP-FOLLOWUP-RESULTS.md))". For a
public record, the same four simulations should first be run from the
public repository on GitHub's runners.
