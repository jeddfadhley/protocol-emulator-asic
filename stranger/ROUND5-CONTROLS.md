# Round 5 controls: does the judge reject wrong answers?

**Status: pre-registered.** The owner approved these controls on 14 Dec 2026.
This file, the script and the workflow are committed and pushed to branch
`round5-controls` before any control runs. That pushed commit is the seal.
Nothing below "Deviations" changes after it. Anything that departs from it
is added under "Deviations", with the time.

## Why

Judge 1 passed all 68 Round 5 hand-ins
([ROUND5-RESULTS.md](ROUND5-RESULTS.md)). A judge that passes everything would
give the same count. These controls feed the same judge answers that are
known to be wrong. Each one should fail.

## The judge, unchanged

The judge is the Round 5 rule of [ROUND5-PREREG.md](ROUND5-PREREG.md),
judges 1 and 3. A trace passes when all three hold.

1. The decoder's texts of the judged class equal the expected list exactly.
2. No annotation is named warning or error.
3. The hidden test's `limits(samples, msgs)` reports nothing.

Hand-in faults also run the host-word rule and `MAX_CLOCKS`, inside
`r5common.scenario`, as judge 1 did. Two decoders judge each trace. The
stand-in (`sw/pemu/sigrok.py`) runs locally and on GitHub. sigrok-cli 0.7.2,
with libsigrokdecode built at the pinned commit, runs on GitHub only. The
limits are Python and the same for both.

`stranger/judge.py`, `sw/pemu/`, `r5common.py`, the hidden tests and the
hand-ins are not changed. [controls.py](controls.py) is copied unchanged from
branch `main`. The new script is [round5/r5controls.py](round5/r5controls.py).

## Before any control counts

For each hand-in, `judge.py --export` writes the judged trace and the
expected texts. The script draws the hidden test's messages again from the
judge's own seed. They must give the same expected texts. The unchanged
trace, read back from the export, is then judged by the rule above. It must
pass. A judge counts for a hand-in only if it passes this clean trace.

## The controls

Nine per hand-in, so 612 for the 68 hand-ins.

| group | control | what is wrong |
|---|---|---|
| wire | flip | one bit cell inverted near the middle of the trace |
| wire | shift | one data edge near the middle moved later |
| wire | cut | the busiest wire held idle from its middle edge to the end |
| message | field | the judge is told one value of the middle message was different |
| message | drop | the judge is told the middle message was never sent |
| hand-in | 3 numbers | the firmware with one number moved by +1 or -1, three times |
| hand-in | 1 swap | the firmware with two adjacent instructions swapped |

**Wire faults** use `faults()` from [controls.py](controls.py), unchanged.
Its docstring gives the exact placement. On one wire, the flip inverts one
unit interval T, and the shift moves an edge by 0.6 T. On several wires, the
flip inverts the data wire across two clock edges, and the shift moves a data
edge past two clock edges. The rules never look at the decoder.

**Message faults** judge the unchanged trace against a changed message list.
The new expected texts come from the hidden test's own `expected()`. The
limits run with the changed list.

- *field*: the middle message is `msgs[len // 2]`. Its int, bool and text
  values are listed in order. `random.Random("r5-controls-field:<decoder>")`
  picks one. An int `v` becomes `v ^ 1`, and a bool flips. In a text, one
  character becomes another character found in the messages. The same
  generator picks both.
- *drop*: the middle message is removed.

If `expected()` raises on the changed list, the control is "not made". It is
listed, and it is not counted.

**Hand-in faults** use `pick_mutants()` from [controls.py](controls.py),
unchanged. It lists every one-place change of the hand-in's `.pasm` files.
A number in an instruction or `.define` moves by +1 or -1. Two adjacent
instructions swap. The order is fixed by
`random.Random("program-controls:<decoder>-r5")`. The first three number
changes and the first swap that assemble to a different program are kept.
Each runs through `judge.py`'s `judge()` on a copy of the hand-in. A run with
no verdict within max(600 s, 6 times the clean run) counts as rejected. It is
counted separately.

## The pass rule

A control **holds** when the judge says FAIL. With two judges, it holds when
any counting judge says FAIL, as in [blind-controls](../docs/blind-controls.md)
on `main`. The results also give the count that every judge rejected, and
list every disagreement.

## Reading every accepted control

Every control the judge accepts is listed with what the records show. The
script records whether the decoder's output changed at all, and for a
hand-in fault how the wires changed. A person then reads each one and files
it in one of three classes, in `results-round5/controls/notes.txt`.

| class | meaning |
|---|---|
| ignored | the fault landed where the protocol or the judged class carries nothing |
| tolerance | the change stays inside the task sheet's limits; a real receiver accepts it too |
| weakness | the signal or hand-in is wrong by the spec, and the judge passed it |

## Prediction

Written before any control ran. It rests on the blind controls on `main`:
150 of 178 wire faults and 118 of 238 program changes rejected.

| group | run | predicted rejected | range | expected misses |
|---|---:|---:|---|---|
| wire | 204 | 172 | 155-190 | a flip or shift the decoder never samples; a change in a class the judge does not read |
| message, field | 68 | 58 | 50-66 | a value that does not appear in the judged texts, such as a flag in another class |
| message, drop | 68 | 68 | 66-68 | none expected |
| hand-in | 272 | 136 | 110-165 | one-tick delay changes inside the task sheet's tolerance; changes after the last message |
| **total** | **612** | **434** | **390-480** | |

Round 5 adds the spec limits to the judge, so a few more timing faults may
fail than on `main`. Some message-field controls may be "not made" if the
changed value is outside its field's range.

## Where it runs, and what is published

- **Locally**, stand-in only: `r5controls.py pool`, at most 4 at a time, a new
  one only while the load average is under 10.
- **On GitHub**, both judges: `gh workflow run stranger-rtl.yaml --ref
  round5-controls -f set=r5controls`, which calls
  [r5-controls.yaml](../.github/workflows/r5-controls.yaml) in 34 shards.
- **Results**: [ROUND5-CONTROLS-RESULTS.md](ROUND5-CONTROLS-RESULTS.md) is
  written by `r5controls.py report` from the records, with the notes merged
  in. It is published whatever it shows. Local records come first. The
  GitHub records replace them when that run ends, and the local ones stay as
  a cross-check.
- **No verdict changes** because of a control (ROUND5-PREREG.md).

## Departures from ROUND5-PREREG.md, declared before running

The pre-registration's "Controls after the hand-ins" planned these controls
differently. Each change is decided here, before any control runs.

| pre-registration | here | why |
|---|---|---|
| run on branch `blind-controls` | branch `round5-controls`, from `stranger-round5` | the owner's instruction; `stranger-round5` stays as judged |
| on every Round 5 pass | on all 68 hand-ins that pass judge 1 | judges 2 and 4 are still running |
| every one-place change of the `.pasm` files | four per hand-in, drawn as on `main` | every change would be thousands of runs |
| flip, shift, cut, judged by the decoders | the same three, judged by the full Round 5 rule, limits included | the Round 5 judge includes the limits |
| none | two message faults added | the owner asked for them |

## Deviations

Recorded after the seal (`2382952a`, pushed 15 Dec 2026 01:04:39 UTC). The
controls, the judge and the pass rule are unchanged.

1. **Local run slowed for load, 15 Dec 01:16 UTC.** The Mac's load average
   reached about 90 from other work. On the coordinator's instruction the
   local run went from 4 workers to 2, with no new start while the load is 12
   or more. The cec run, started at 01:05, was stopped before it wrote a
   record and was started again from the beginning at 01:25. The pool also
   had a bug in its longest-first ordering (it read the wrong column of
   `times.txt`); it ran alphabetically until the restart. Neither changes what
   a control is or how it is judged.
2. **Tools added for reading, after the seal.** `r5controls.py explain`
   rebuilds one hand-in fault and prints where each wire differs and which
   decoder classes changed. The report gained a count of accepted controls
   by reading, and one label was corrected (a hand-in fault with no exported
   trace is a judge.py FAIL, by timeout or because the decoder raised, not
   only by timeout). `r5controls_results.sh` writes the results file. None
   of these judge anything.
3. **Results published while the run goes on.** ROUND5-CONTROLS-RESULTS.md
   is first published from the hand-ins finished locally. It is regenerated
   when the local run ends and again from the GitHub records. Accepted
   controls without a reading show "(not yet read)".
4. **GitHub run** [49435013498](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/49435013498)
   was dispatched at 01:04:54 UTC and was still queued at 01:18.
5. **GitHub run finished, 15 Dec 09:48 UTC.** Run 49435013498 ended green:
   35 jobs succeeded (the 34 control shards and the report job). Three jobs
   of `stranger-rtl.yaml` were skipped by design: `plan`, the per-decoder
   matrix and `summary` run only when the set is not `r5controls`. Both
   judges (stand-in and sigrok-cli) counted on all 68 hand-ins, and every
   clean trace passed both. 514 of 607 controls were rejected, all of them by
   every judge, with no disagreement; the 93 accepted controls are the same
   ones as in the local run. As planned above, ROUND5-CONTROLS-RESULTS.md is
   now written from the GitHub records (`results-round5/controls/github/`),
   and the local records stay as a cross-check.
