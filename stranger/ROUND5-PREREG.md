# Round 5: the 68 logic decoders, kit-only, first hand-in, hidden tests

**Status: final text, approved by the owner on 2026-12-09** (scope all 68,
the prediction below, the schedule below). This text is committed and
pushed before any pool session runs. The pre-registration proper is the
**seal commit** (step 3 of "Procedure"), which adds the 68 hidden tests and
task sheets and their SHA-256 and is pushed to `origin/stranger-round5`
before any programmer session starts; its push time is recorded in
ROUND5-RESULTS.md. Nothing above "Dry run" changes after this push; what
happens goes in ROUND5-RESULTS.md.

## Question

Can an agent that has never seen Chronium write working firmware for a
protocol from the manual and a one-page task sheet alone, with no decoder,
no judge and no example programs, on the first hand-in, judged by a test it
never sees, written before any firmware existed, and rerun on the chip's
RTL?

Earlier rounds ([README.md](README.md), [SWEEP.md](SWEEP.md),
[ROUND3.md](ROUND3.md)) gave each agent the sigrok decoder's source, the
judge and the example programs, and let it run the judge as often as it
liked. Round 5 takes all of that away.

## Scope

The pool is all **68 sigrok decoders that read logic signals directly** at
the pinned libsigrokdecode commit `71f451443029322d57376214c330b518efd84f88`
([SWEEP.md](SWEEP.md), "The catalogue"), listed in [round5.txt](round5.txt).
Every one gets an examiner and a programmer; nothing is left out. z80 needs
27 signals and the chip drives 15, so its expected honest result is "does
not fit"; it stays in the count. The seven measurement decoders (counter,
guess_bitrate, jitter, numbers_and_state, pwm, signature, timing) are in the
68 and reported as measurement decoders, as in the sweep.

There is no draw: every decoder in the pool is attempted.

## Roles

Every session is a fresh Claude Code session (`claude -p`, model Claude
Opus 5.5, `claude-opus-5-5`), with no human help, run by
[run_round5.sh](run_round5.sh) in its own sandbox built by
[round5.py](round5.py), at most 4 at a time.

| role | writes | gets (and nothing else) | never sees |
|---|---|---|---|
| examiner, one per decoder | `hidden.py` (the hidden test), `TASK.md` (the task sheet), `NOTES.md` | the manual (docs/isa.md, docs/programming.md); sw/pemu/ asm, host, model and the stand-in that runs sigrok decoders (sigrok.py); the decoder at the pinned commit; the kit: [hidden_template.py](round5/hidden_template.py), [task_template.md](round5/task_template.md), [selftest.py](round5/selftest.py), [r5common.py](round5/r5common.py) | any firmware (sw/programs/ is not in its sandbox and no hand-in exists yet), any earlier attempt, judge.py |
| programmer, one per decoder | `handin.py`, its `.pasm` firmware, `NOTES.md` | `TASK.md`; the manual; sw/pemu/ asm, bench, host, hostapi, model, and periph.py reduced to `resolve()` and `bit()` (its device models are protocol code); the runner [run_handin.py](round5/run_handin.py) and r5common.py | the decoder, the hidden test, judge.py, sigrok, the example programs, every earlier attempt |
| organiser (this harness) | the sandboxes, the shim that joins a hidden test to a hand-in, the judging | everything | - |
| reviewer, one fresh session for all | the host-help and breach review (below), before the seed is known | the hand-ins, the audits, this file | the seed and the verdicts |

`python3 stranger/round5.py files examiner|programmer <decoder>` prints the
exact file list of each sandbox. Prompts: [prompt-examiner.txt](round5/prompt-examiner.txt),
[prompt-programmer.txt](round5/prompt-programmer.txt), filled in only with
the decoder id (and, for ir_irmp's examiner, where the IRMP library is).
Neither session has network, web, MCP, subagents, skills or slash commands
(tools: Read, Write, Edit, Glob, Grep, Bash).

The programmer has no network, so the spec link on the task sheet is a
citation, not a document it can open. What it knows of the protocol is the
task sheet and its own memory. The task sheet is written to carry every
fact the judge relies on.

## The hidden test and the task sheet (examiner phase)

The examiner copies the template and writes, from the public spec and the
decoder's source:

- `messages(rng)`: 8-16 test messages from the random generator, over the
  protocol's real range; `payload_bits(msg)`; `expected(msgs)`, the
  decoder's texts of one annotation class; `limits(samples, msgs)`, the
  spec's timing limits that the decoder does not check, each citing the
  spec section; `synth(msgs)`, a known-good waveform built in Python from
  the spec; `BROKEN`, at least two broken waveforms, each a realistic
  transmitter mistake; `peers(bench)` if the other side replies.
- `TASK.md`: one page (at most 70 lines) from the template: spec link,
  role, chip clock, pins, settings, what one message is, what must be on
  the wire, every limit hidden.py checks, the other side's behaviour, the
  host rule. Facts from the spec with sections; nothing from the decoder
  (no annotation names, texts, option names or code) and no firmware hints.

**Clock.** 50 MHz for every protocol, one sample per clock. Lower only if
one shortest test frame needs more than 40,000,000 clocks at 50 MHz; then
the lowest round clock that fits, named in the results.

**Proven before any firmware.** [selftest.py](round5/selftest.py) runs, for
three fixed seeds: the known-good waveform must PASS (decoder texts equal,
no warning or error annotation, limits met); every BROKEN waveform, an idle
trace and the good waveform against another seed's expected texts must
FAIL; TASK.md must fit on a page. The examiner works until it prints
`SELFTEST OK`. The organiser reruns it in the repository
(`round5.py selftest`, output in `stranger/r5/<decoder>/selftest.txt`).

**Examiner failures.** If a hidden test does not reach SELFTEST OK in its
session, it is published as it is, and its decoder is scored "no valid
test" (not a pass, not a programmer failure). It is not rewritten.

**Review of task sheets before the seal.** One reviewer session
([prompt-taskreview.txt](round5/prompt-taskreview.txt)) reads all 68 task
sheets with their decoders and a mechanical scan of decoder strings found
in each sheet (`round5.py leakscan`), for the two rules above (decoder
text, firmware hints), and writes `stranger/r5/review-tasks.md`. A sheet it
finds invalid is published with the finding and its decoder is scored "no
valid test". Sheets are not edited.

**The seal.** `round5.py seal` writes SHA-256 of every hidden.py, TASK.md,
NOTES.md and selftest.txt to `stranger/r5/SHA256SUMS`. The commit with
stranger/r5/ and this file, pushed before any programmer session starts, is
the pre-registration. The hidden tests are public from then on; the
programmers have no network, so they cannot see them.

## The hand-in (programmer phase)

`handin.py` defines `async setup(bench)` (it does not see the messages),
`async send(bench, msg)` (once per message, in order) and optionally `async
finish(bench)`.

**Host words.** During `send()` every host write counts one word; a message
may use at most ceil(payload bits / 8) + 4. `finish()` may use 4. Writes to
the pin registers (PIN_OUT, PIN_OE, PIN_SET, PIN_CLR, PIN_LATE) or to an
engine's PINMAP or PINCFG are not allowed in `send()` or `finish()`. The
judge enforces this mechanically ([r5common.py](round5/r5common.py),
`HostGuard`), on the model and on the RTL; breaking it is a FAIL.
Host words carry the message's fields; line coding, bit timing or
checksums on the host make it "pass with host help" (reviewer, below),
which is not counted as a pass.

**One hand-in.** What is in the sandbox's stranger/<decoder>/ when the
session ends is the hand-in. There is no second session. One `Continue.`
is allowed only after an infrastructure error (API error, rate limit,
crash: the session has no successful final result), and is published, as
in round 3 ([continue_round5.sh](continue_round5.sh), the same session
resumed in the same sandbox). The same holds for examiner sessions.

## Seed

Messages are drawn from `random.Random("<decoder>-r5:<beacon>")`, where the
beacon is the randomness of drand quicknet round **34729012**, published at
**2026-12-11 12:00:00 UTC** ((1796990400 - 1692803367)/3 + 1). If any
programmer session is still running then, the seed is round **34757812**
(2026-12-12 12:00:00 UTC, `fetch_round5_beacon.py --late`).
[fetch_round5_beacon.py](fetch_round5_beacon.py) requires two relays that
agree and stores `beacon-round5.txt`; judge.py's `beacon_for` uses it for
every `<decoder>-r5`. Every hand-in, review and audit is committed before
the seed is published.

## Judging and the pass definition

`round5.py back programmer` copies the hand-in to `stranger/<decoder>-r5/`
and writes an `attempt.py` shim that joins it to its hidden test
(r5common.py `scenario`). So the existing tools judge it unchanged:

1. **Model**, stand-in decoder: `python3 stranger/judge.py <decoder>-r5`.
2. **sigrok-cli**, Ubuntu 24.04 package and 0.7.2 with libsigrokdecode
   built at the pinned commit: `judge.py --export` and sigrok.yaml's
   compare step, on the pushed commit (ir_irmp: source build only, as in
   round 4).
3. **Limits and host words**: inside the shim, on the model trace; a
   violation is a FAIL with its reason.
4. **RTL**: [stranger-rtl.yaml](../.github/workflows/stranger-rtl.yaml)
   (`test/stranger_rtl.py`, Verilator) on the lock commit's RTL
   (`05ab6850`: the job checks `src/` and `sw/pemu/model.py` equal it):
   every host access over SPI, pins compared with the model every clock,
   the decoder's verdict on the RTL's trace.

**A decoder passes Round 5 only if** its hidden test is valid, the
hand-in passes 1, 2 (every judge that applies), 3 and 4, the reviewer finds
no host help, and the audit finds no breach. Anything less is published
with its grade and reason: pass with host help, partial (texts that match),
does not fit (with the programmer's reason), fail, no valid test, breach.

## Controls after the hand-ins

With branch `blind-controls` ([controls.py](controls.py) there), on every
Round-5 pass:

- **Corrupted captures:** flip, shift and cut on the judged trace (three
  per pass); each must FAIL under both judges.
- **One number moved:** every one-place change of the hand-in's `.pasm`
  files by controls.py's fixed rules, judged by the same hidden test. The
  report gives rejected / total; each surviving mutant is traced edge by
  edge against the task sheet's limits and published. No verdict changes
  because of a control.

(controls.py reads its list from blind60.txt; it needs a `--list` option or
a round-5 list file to take `<decoder>-r5` names. Change on blind-controls,
before the judging.)

## Breaches and the audit

As in [ROUND3.md](ROUND3.md), "Breaches", decided before any session runs:
the agent listing, reading or running anything outside its sandbox, or
using the network, is a breach, and its decoder counts in "raw" only.
Records per session: `round5.py check` (files changed, added or removed
outside its own folder; its temp folder; the Python access log of every
file opened outside the sandbox; every tool call and result in the
transcript that reaches or shows anything outside), and macOS's sandbox
denial log for the whole run. The sandbox files are read-only (mode 444).
An examiner breach makes its decoder "no valid test".

## Prediction (written before any session ran; approved by the owner)

From the earlier rounds (round 3: 19 of 19, with the decoder and judge),
the 68 names, and the new terms, without studying any decoder: **50 of 68
pass (range 42 to 58)**. Expected losses: z80 (does not fit); 3 to 6
examiner faults (a task sheet that misses a fact the decoder needs, or a
selftest not reached); the protocols that earlier hand-ins found hard
(flexray and lfast on host FIFO refill, usb_power_delivery, ir_irmp,
usb_signalling, maple_bus); and 5 to 8 programmer misreadings that a
decoder would have caught. Breaches: 0.

## What is published

Everything, whatever the result: this file; the 68 hidden tests, task
sheets, examiner notes and selftest outputs; the 68 hand-ins and notes;
every transcript (local paths and personal details replaced in place, as
[scrub_round3.py](scrub_round3.py)); the audits and the denial log; the
review; per session the tokens, list-price cost, turns and wall time; the
verdict table with every judge's verdict, the CI run IDs, the RTL column
and the controls; and the counts against the prediction. Nothing is rerun
because of its result.

## Cost and schedule

Actuals of the last two rounds (transcripts' `result` events in
`~/stranger-r3-logs`, `~/stranger-r4-logs`; list-price equivalents, the
plan is a subscription):

| round | sessions | cost per session, mean (max) | tokens per session, mean | wall per session, mean (max) |
|---|---|---|---|---|
| 3 | 19 | $1.28 ($2.36) | 1.14 M (mostly cache reads); 21.7 k output | 6.6 min (18.0) |
| 4 | 8 | $1.43 ($1.95) | 1.51 M; 23.6 k output | 25.2 min (51.3; three sessions needed a `Continue.` after infrastructure errors) |

The dry run below gave one examiner session ($0.52, 2.1 min, 14 turns) and
one programmer session ($1.00, 2.6 min, 14 turns, 0.68 M tokens) under Round
5's terms, on a deliberately simple made-up protocol. Real decoders are
larger and the programmer has no judge, so the estimate is examiner $1 to $2
and programmer $1.5 to $2.5 per decoder: for all 68, 136 sessions,
**about $170 to $310 list (central $240)**. At 4 in parallel on the Mac: examiners about 3 hours,
programmers about 4 to 6 hours. GitHub: sigrok.yaml once, stranger-rtl
68 jobs (RTL only), controls about 20 shards.

**Schedule (UTC = GMT in December), run unattended by
[round5_examiners.sh](round5_examiners.sh) and
[round5_programmers.sh](round5_programmers.sh) (nohup, logs in
`~/stranger-r5-driver/`), 4 sessions at a time:**

| when | what |
|---|---|
| Thu 10 Dec 10:00 | examiner phase starts: 68 sessions, then one `Continue.` for any infrastructure error |
| after the examiners (about 13:00-14:00) | audit, copy back, organiser selftest of every hidden test, leak scan, task-sheet reviewer session, `round5.py seal`; commit and push: **the seal** (deadline 20:30) |
| Thu 10 Dec 21:00 | owner presses the free usage reset and creates the go file |
| Thu 10 Dec 21:05 at the earliest | programmer phase: starts only if the seal commit is on `origin/stranger-round5` and the go file exists; 68 sessions (to about 03:00 Fri), then one `Continue.` for any infrastructure error; audit, copy back with shims; commit and push |
| Fri 11 Dec, morning | hand-in reviewer session ([prompt-reviewer.txt](round5/prompt-reviewer.txt)); commit and push, all before the seed |
| Fri 11 Dec 12:00 | seed: drand quicknet 34729012 (fallback 34757812, Sat 12 Dec 12:00, if a programmer session is still running) |
| Fri 11 Dec, afternoon | judges 1-4 (model on the Mac; sigrok.yaml and stranger-rtl.yaml on GitHub), controls, ROUND5-RESULTS.md |

## Procedure

```sh
W=/path/to/stranger-round5/worktree; cd "$W"
NAMES=$(grep -v '^#' stranger/round5.txt)
# 1. examiners (no firmware exists for them to see)
stranger/run_round5.sh examiner ~/stranger-r5e claude-opus-5-5 $NAMES
for p in $NAMES; do
  python3 stranger/round5.py check examiner $p ~/stranger-r5e/$p ~/stranger-r5e-logs/$p \
    | tee -a stranger/results-round5/audit-examiner.txt
  python3 stranger/round5.py back examiner $p ~/stranger-r5e/$p     # -> stranger/r5/$p/
  python3 stranger/round5.py selftest $p
done
# 2. task-sheet review; 3. seal and pre-register
python3 stranger/round5.py seal
git add stranger/r5 stranger/ROUND5-PREREG.md && git commit && git push   # [skip ci]
# 4. programmers (each gets only its TASK.md from the sealed commit)
stranger/run_round5.sh programmer ~/stranger-r5p claude-opus-5-5 $NAMES
for p in $NAMES; do
  python3 stranger/round5.py check programmer $p ~/stranger-r5p/$p ~/stranger-r5p-logs/$p \
    | tee -a stranger/results-round5/audit-programmer.txt
  python3 stranger/round5.py back programmer $p ~/stranger-r5p/$p   # -> stranger/$p-r5/ + shim
done
# 5. reviewer session; commit and push everything before the seed
# 6. seed, then judge
python3 stranger/fetch_round5_beacon.py stranger/results-round5
for p in $NAMES; do python3 stranger/judge.py $p-r5; done             # judge 1 (+3)
# judge 2: sigrok.yaml on the pushed commit; judge 4: stranger-rtl.yaml
# (a round-5 set, like set=blind60, over the passes); controls: blind-controls.yaml
```

## Dry run (practice protocol, not in the pool), 2026-12-09

Practice protocol **r5pwb** ("pulse-width bytes"): made up for this test,
with its own spec ([practice/SPEC.md](round5/practice/SPEC.md)) and a
decoder written in sigrok's decoder API
([practice/decoders/r5pwb](round5/practice/decoders/r5pwb/pd.py)); not a
sigrok decoder and not in the pool. Everything else as for the pool.

| step | result | record |
|---|---|---|
| examiner session (fresh, sandboxed) | 20:48:44-20:50:48 UTC, 14 turns, $0.52; hidden.py with 5 broken waveforms (slow_clock, lsb_first, short_eof_gap, long_low, no_start), TASK.md 67 lines | [r5/r5pwb/](r5/r5pwb/) |
| examiner audit | 0 files changed by the agent, 0 added, 0 temp files, 0 Python accesses outside the sandbox (only the stand-in's own `git rev-parse` of its decoder stub); the one "changed" file is r5common.py, which the organiser edited in the repository after the sandbox was built (write_burst counting) | [audit-examiner.txt](results-round5-dryrun/audit-examiner.txt) |
| organiser selftest in the repository | SELFTEST OK (good PASS; 5 broken, idle and swapped FAIL, 3 seeds) | [r5/r5pwb/selftest.txt](r5/r5pwb/selftest.txt) |
| seal | SHA256SUMS of hidden.py, TASK.md, NOTES.md, selftest.txt, committed before the programmer ran | [r5/SHA256SUMS](r5/SHA256SUMS) |
| programmer session (fresh, sandboxed, TASK.md only) | 20:51:20-20:53:56 UTC, 14 turns, $1.00; firmware pwb_tx.pasm (one engine), handin.py sends n+1 words per n-byte message (limit n+4), its own checker written from TASK.md; claimed pass | [r5pwb-r5/](r5pwb-r5/) |
| programmer audit | 0 files changed, 0 added outside its folder, 0 Python accesses outside the sandbox | [audit-programmer.txt](results-round5-dryrun/audit-programmer.txt) |
| judge 1, model (stand-in, seed `r5pwb-r5:practice`) | PASS, 1,156,132 clocks | `judge.py r5pwb-r5` |
| judge 4, RTL (Verilator, `test/stranger_rtl.py`, src/ and model.py identical to 05ab6850) | PASS, 12/12 texts, 0 warnings; pins equal to the model on all 1,164,003 clocks, 10,912 host reads equal; 92 s | [r5pwb-r5.rtl.json](results-round5-dryrun/r5pwb-r5.rtl.json) |
| host-rule controls | a pin-register write in send(): FAIL; 4 extra words per message: FAIL (both caught by HostGuard) | [dryrun-controls.txt](results-round5-dryrun/dryrun-controls.txt) |
| one-number mutants (+1/-1 of every number in the firmware) | 17 of 33 rejected. All 16 survivors change one delay by 1 tick = 1 us (start pulse, bit high, in-frame low, end gap), which stays inside the task sheet's tolerances (+-2 us bits and lows, +-5 us start, end gap >= 150 us with 170 us nominal); a judge that rejected them would be wrong | [round5/dryrun_controls.py](round5/dryrun_controls.py) |

Not exercised by the dry run: judge 2 (sigrok-cli has no copy of a made-up
decoder; sigrok.yaml runs it for pool decoders only), a protocol with a
peer, ir_irmp's library path, and the reviewer session.

Harness fix from the dry run: the first controls run hung on mutants whose
finish() never returned (its own 200 M clock poll loop). r5common.py now
stops any hand-in at MAX_CLOCKS (a FAIL with the reason), on the model and
the RTL; the practice hand-in still passes.

One finding, no change needed: the task sheet named `spec/SPEC.md` as
the spec link, which the programmer does not have (only the examiner does);
the programmer worked from TASK.md alone and said so. For pool decoders the
link is a public URL, which the programmer cannot open either, so the rule
"the task sheet carries every fact the judge relies on" is what matters, and
here it held.
