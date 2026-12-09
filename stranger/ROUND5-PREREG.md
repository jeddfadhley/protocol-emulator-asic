# Round 5: the 68 logic decoders, kit-only, first hand-in, hidden tests

**Status: DRAFT, not yet pre-registered.** This file becomes the
pre-registration in the commit that seals the hidden tests (step 3 of
"Procedure"); the time that commit is pushed to `origin/stranger-round5` is
the pre-registration. Until then the owner may change anything here. After
it, nothing above "Results" changes; what happens goes in
ROUND5-RESULTS.md.

**Owner decisions still open** (delete this block at the seal):
1. Scope: all 68 (recommended, below) or a drawn subset ("Scope").
2. Examiner phase on Thursday 10 December before the usage reset; programmer
   phase from 21:00 UTC that day, after it ("Schedule").
3. The prediction ("Prediction"), written now; the owner may replace it
   before the seal, not after.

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

Alternative, if the owner chooses it: a drawn subset of 24, drawn from
round5.txt by drand quicknet round 34710412 (2026-12-10 20:30:00 UTC) with
[draw.py](draw.py)'s method, after the 68 hidden tests are sealed and before
any programmer runs. Only the programmer phase would shrink; the examiners
still write all 68 hidden tests before the draw, so no test is written
knowing it will be used.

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

**Review of task sheets before the seal.** One reviewer pass over the 68
task sheets for the two leak rules above (decoder text, firmware hints).
A sheet that breaks one is published with the finding; the decoder is
scored "no valid test". Sheets are not edited.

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
crash), and is published, as in round 3.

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

## Prediction (written before any session ran)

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

The dry run below gives one examiner and one programmer session under
Round 5's terms. Estimate for all 68: 136 sessions at $1.5 to $2.5, so
**$200 to $340 list**. At 4 in parallel on the Mac: examiners about 3 hours,
programmers about 4 to 6 hours. GitHub: sigrok.yaml once, stranger-rtl
68 jobs (RTL only), controls about 20 shards.

**Schedule (UTC = GMT in December):**

| when | what |
|---|---|
| Thu 10 Dec, from ~10:00 | examiner phase, 68 sessions, 4 at a time (before the usage reset) |
| Thu 10 Dec, by ~20:30 | organiser's selftest reruns, task-sheet review, `round5.py seal`, commit and push: the pre-registration |
| Thu 10 Dec, 21:00 | owner presses the free usage reset |
| Thu 10 Dec, from ~21:05 | programmer phase, 68 sessions, 4 at a time (to about 03:00 Fri) |
| Fri 11 Dec, morning | back, build, audit, reviewer session; commit and push all hand-ins |
| Fri 11 Dec, 12:00 | seed: drand quicknet 34729012 |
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

## Dry run (practice protocol, not in the pool)

See "Dry run" in ROUND5-RESULTS.md once written; the record of the
pre-registration dry run is below.
