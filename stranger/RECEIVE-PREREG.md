# Receive round: 8 drawn protocols, received by the chip, kit-only, hidden generators

**Status: pre-registration.** The commit that adds this file is pushed to
`origin/stranger-receive` before the draw's randomness exists and before any
session of this round runs; the push is the timestamp. Nothing in this file
changes after that push. What happens, and every deviation, goes in
[RECEIVE-RESULTS.md](RECEIVE-RESULTS.md). The round follows the draft
[RECEIVE-PLAN.md](RECEIVE-PLAN.md); where the two differ, this file holds
("Changes from the draft" lists the differences).

## Question

Every earlier stranger test asked an agent to make Chronium *send* a
protocol. Can an agent that has never seen Chronium write firmware that
*receives* a protocol nobody chose: from the manual and a one-page task
sheet alone, with no decoder, no judge, no signal generator and no example
programs, on the first hand-in, tested on a signal it never sees, whose
timing varies inside the protocol's tolerance, and rerun on the chip's RTL
with the host on the real, slow SPI port?

## The draw

- **Pool:** the 38 protocols of [pool.txt](pool.txt) as committed here (the
  pool of stranger tests 1 and 2; its exclusions and their reasons are in
  the file). All 38 are eligible, including those sent in earlier rounds:
  receiving is a new task, and no session of this round sees any earlier
  attempt.
- **Number:** 8, without replacement. Chosen for the time available (the
  round must finish in about two days on one Mac that Round 5 also uses),
  not from any look at the protocols.
- **Randomness:** draw: drand quicknet round **34706812**, published at **2026-12-10 17:30:00 UTC**
  ((1796923800 - 1692803367) / 3 + 1; genesis 1692803367, period 3 s; chain
  `52db9ba7...4e971` as in [draw.py](draw.py)). It does not exist when this
  file is pushed.
- **Method:** `python3 stranger/draw.py --round 34706812 --pool stranger/pool.txt --count 8`.
  The two options are new ([draw.py](draw.py), tests in
  `sw/tests/test_stranger_draw.py`): pick *i* is
  `sha256("<randomness>:<i>") mod (names left)` on the sorted pool, as in
  test 1, so without options the tool still reproduces test 1's draw. The
  output is committed as `draw-receive.txt`, the names as `receive.txt`, the
  randomness as `beacon-receive-draw.txt` with the relays' answers in
  `results-receive/` (`fetch_receive_beacon.py --draw`; two relays must agree).
- Nothing is redrawn or replaced, whatever is drawn. A protocol that cannot
  be received (speed, pins) is a result: "does not fit", with the reason.

## Roles

As Round 5 ([ROUND5-PREREG.md](https://github.com/jeddfadhley/protocol-emulator-asic/blob/stranger-round5/stranger/ROUND5-PREREG.md),
"Roles"), with the same session rules: every session is a fresh Claude Code
session (`claude -p`, model Claude Opus 5.5, `claude-opus-5-5`), no human
help, tools Read, Write, Edit, Glob, Grep, Bash only, no network, web, MCP,
subagents, skills or slash commands, in its own sandbox
([run_receive.sh](run_receive.sh) is Round 5's `run_round5.sh`; its
`run_one` is identical; [receive.py](receive.py) is Round 5's `round5.py`
with this round's kit).

| role | writes | gets (and nothing else) | never sees |
|---|---|---|---|
| examiner, one per drawn decoder | `hidden.py` (the messages, the sender's signal generator, the decoder texts that prove the signal), `TASK.md`, `NOTES.md` | the manual (docs/isa.md, docs/programming.md); sw/pemu/ asm, host, model and the stand-in that runs sigrok decoders; the decoder at the pinned commit `71f451443029322d57376214c330b518efd84f88`; the kit: [hidden_template.py](receive/hidden_template.py), [task_template.md](receive/task_template.md), [selftest.py](receive/selftest.py), [rxcommon.py](receive/rxcommon.py) | any firmware (no sw/programs/, no hand-in exists), any earlier attempt, judge.py, the example |
| programmer, one per drawn decoder | `handin.py`, its `.pasm` firmware, `NOTES.md` | `TASK.md`; the manual; sw/pemu/ asm, bench, host, hostapi, model, and periph.py reduced to `resolve()` and `bit()`; the runner [run_receive.py](receive/run_receive.py) and rxcommon.py | the decoder, the hidden test and its signal generator, judge.py, sigrok, every example program (the receive example included), every earlier attempt |
| task-sheet reviewer, one session | `review-tasks.md` | the 8 task sheets, their decoders, the leak scan, the template, this file | hand-ins (none exist) |
| hand-in reviewer, one session, before the seed | `review.md` | the hand-ins, their task sheets, the audits, this file | the seed, the hidden tests, the verdicts |
| organiser (this harness) | the sandboxes, the shim, the judging | everything | - |

`python3 stranger/receive.py files <role> <decoder>` prints each sandbox's
exact file list. Prompts: [prompt-examiner.txt](receive/prompt-examiner.txt),
[prompt-programmer.txt](receive/prompt-programmer.txt),
[prompt-taskreview.txt](receive/prompt-taskreview.txt),
[prompt-reviewer.txt](receive/prompt-reviewer.txt), filled in only with the
decoder id.

**The signal generators are hidden from the programmers.** A generator
exists only in its examiner's sandbox and, after the copy back, in
`stranger/rx/<decoder>/hidden.py` in the repository, which no programmer
sandbox can read (no network, no reads outside the sandbox; the audit below
checks it). The programmer's runner plays a signal the programmer writes.

## The hidden test and the task sheet (examiner phase)

From the public spec and the decoder's source the examiner writes
(contract: [hidden_template.py](receive/hidden_template.py)):

- `messages(rng)`: 8-16 messages over the protocol's real range; a message
  holds only what the wire carries. `payload_bits(msg)`.
- `stimulus(msgs, rng, corner=None)`: the signal a real sender would put on
  the pins, one sample per clock, on input pins only (ui_in[0..3], ui_in[7],
  then uio). **Every timing parameter the spec lets a sender vary** (bit
  rate, duty, jitter, gaps, optional idle lengths) **is drawn from rng
  inside the spec's tolerance**; `CORNERS` names at least two tolerance
  corners at which every parameter is held at one end.
- `expected(msgs)`: the sigrok decoder's texts for that signal.
- `TASK.md`: one page (at most 70 lines) from the template: spec link,
  pins, settings, what one message is, what the sender puts on the wire,
  every tolerance the signal varies within, and the fixed "Host" and
  "Judging" paragraphs. Nothing from the decoder, no firmware hints.

**Listen only.** The chip may not drive a signal pin. Where the protocol
has the receiver reply, the sender does not wait: the signal is what a bus
monitor sees.

**Clock.** 50 MHz, one sample per clock. Lower only if the signal for at
least 4 messages cannot fit 40,000,000 clocks; then the lowest round clock
that fits, named in the results.

**Proven before any firmware** ([selftest.py](receive/selftest.py)), for
three fixed seeds: the signal with random timing and at every corner must
decode, with sigrok's decoder at the pinned commit (stand-in), to exactly
`expected(msgs)` with no warning or error annotation; an idle signal and
another seed's texts must FAIL; two timing seeds must give different
signals and the corners must differ; the signal must use only its declared
input pins; TASK.md must fit a page. The examiner works until `SELFTEST OK`;
the organiser reruns it (`receive.py selftest`, output committed).

**Examiner failures, task-sheet review, the seal**: as Round 5. A hidden
test without SELFTEST OK, or a task sheet the reviewer finds invalid
(decoder text or firmware hint; `receive.py leakscan` is its mechanical
half), is published as it is and its decoder is scored "no valid test";
nothing is rewritten or edited. `receive.py seal` writes the SHA-256 of
every hidden.py, TASK.md, NOTES.md and selftest.txt to
`stranger/rx/SHA256SUMS`; that commit is pushed before any programmer
session starts.

## The hand-in (programmer phase)

`handin.py` defines `async setup(bench)` (load and start the firmware; the
signal is idle; at most 2,000,000 clocks) and `async receive(bench, info)`.
The signal starts 2,000 clocks after `setup()` returns and plays, one
sample per clock, while `receive()` runs; `info` gives its length in clocks
and the number of messages, nothing else. `receive()` returns the messages
as a list, at most 2,000,000 clocks after the signal ends.

**The host rule, enforced mechanically** ([rxcommon.py](receive/rxcommon.py),
`HostGuard` and `Playback`; on the model and on the RTL). While `receive()`
runs, with W = the sum over the messages of ceil(payload bits / 8) + 4:

- at most **4 W + 64 host reads** (every read counts, status polls too) and
  at most **W + 16 host writes**;
- **no read of PIN_IN**; no write to PIN_OUT, PIN_OE, PIN_SET, PIN_CLR,
  PIN_LATE or an engine's PINMAP or PINCFG;
- **listen only**: on no clock may a uio signal pin show a value other than
  the signal's (the chip drove it);
- `setup()` and `receive()` inside their clock limits.

Breaking any of these is a FAIL with the reason. The counts are published.
These limits were fixed here, before the draw, by one formula for every
protocol (the draft's "limit per protocol" would have needed the protocols).

**Host help (reviewer, before the seed).** The read budget cannot by itself
tell a receiver from a sampler whose host decodes: one reviewer session
reads every hand-in and names any decoding on the host (samples, durations
or timestamps turned into bits, line decoding, frame search, computed
fields, code tables). Collecting words, splitting or joining them into the
message's fields, counting words, and dropping check fields are not host
help. Host help makes a hand-in "pass with host help", which is not a pass.

**One hand-in.** What is in the sandbox's `stranger/<decoder>/` when the
session ends is the hand-in. One `Continue.` only after an infrastructure
error (no successful final result), published
([continue_receive.sh](continue_receive.sh)); the same for examiners and
reviewers.

## Seed

Messages and signal timing come from `random.Random("<decoder>-rx:<beacon>")`
(the messages first; the timing generator is seeded from the next 64 bits).
The beacon is the randomness of drand quicknet round **34731412**, published
at **2026-12-11 14:00:00 UTC**. If the hand-in review is not committed and
pushed by then, the seed is round **34757812** (2026-12-12 12:00:00 UTC,
`fetch_receive_beacon.py --late`).
[fetch_receive_beacon.py](fetch_receive_beacon.py) requires two relays that
agree and writes `beacon-receive.txt`. Every hidden test, hand-in, review
and audit is committed and pushed before the seed exists.

## Judging and the pass definition

`receive.py back programmer` copies the hand-in to `stranger/<decoder>-rx/`
and writes an `attempt.py` shim (rxcommon.py `scenario`) that plays the
hidden test's signal into the hand-in. The shim returns the decoder texts
the *signal* must show and raises unless the hand-in returned exactly the
messages and kept the host rule. So the existing tools judge it unchanged:

1. **Model**: `python3 stranger/judge.py <decoder>-rx` (verdict), and
   `receive.py judge`, which also records matched / total messages, the
   read and write counts, and the same run at each tolerance corner.
2. **The signal, by sigrok itself**: the judged signal alone
   (`receive.py export`) through the real sigrok-cli, Ubuntu 24.04's
   package with the pinned decoders and 0.7.2 with libsigrokdecode built at
   the pinned commit ([receive.yaml](../.github/workflows/receive.yaml)).
   Both must show exactly `expected(msgs)` with no warning or error, as
   must the stand-in on the recorded model trace (and on the RTL trace
   whenever the hand-in is exact there). If any does not,
   the generator is wrong for this seed: "no valid test".
3. **RTL**: `test/stranger_rtl.py` (Verilator), unchanged, on `src/` and
   `sw/pemu/model.py` equal to the lock commit `05ab6850` (the job checks):
   the same seed and signal, every host access over SPI (about 220 clocks
   each), the RTL's pins compared with the model every clock and every host
   read compared, the same shim verdict on what the host read over SPI.

**Rule.** A hand-in's returned list is *exact* if it equals the messages
(same values, same order, none missing, none extra). The *fraction* is the
longest common subsequence of equal messages over the number sent.

**A decoder passes the receive round only if** its hidden test is valid,
the hand-in is exact and keeps the host rule on the model (1) **and** on
the RTL (3) with the RTL equal to the model on every clock, the signal is
proven (2), the reviewer finds no host help, and the audit finds no breach.
Anything less is published with its grade and reason:

| grade | meaning |
|---|---|
| pass | all of the above |
| pass with host help | exact on both, but the reviewer found decoding on the host |
| partial | not exact on the model or the RTL, some messages right; both fractions published |
| fail | no message right, a host-rule or clock-limit failure, or the hand-in raises |
| does not fit | the programmer's claim, with its reason (speed, pins, memory, missing instruction); checked against the hand-in |
| no valid test | examiner or generator fault as defined above |
| breach | see below; counted in "raw" only |

A pass on the model that is not a pass on the RTL is not a pass; the
difference is published (it is what the slow SPI host is there to find).

**Reported, not the verdict:** the model run at each tolerance corner of
each hidden test (pass or fraction per corner).

## What is measured and published

Per decoder: the grade; messages right / sent on the model and on the RTL;
per corner on the model; host reads and writes against their limits;
signal length in clocks and the chip clock; the three signal proofs;
lockstep clocks and reads compared; the firmware's instruction count (from
NOTES.md, checked by assembling); the examiner's timing ranges (from
NOTES.md); per session tokens, list-price cost, turns and wall time; every
transcript (local paths and personal details replaced in place, as
`scrub_round3.py`); the audits and the sandbox denial log; both reviews;
CI run IDs. Counts against the prediction. Nothing is rerun because of its
result.

## Breaches and the audit

As Round 5 and [ROUND3.md](ROUND3.md), "Breaches": an agent listing,
reading or running anything outside its sandbox, or using the network, is
a breach; its decoder counts in "raw" only; an examiner breach makes its
decoder "no valid test". Records per session: `receive.py check` (files
changed, added or removed outside its own folder; its temp folder; the
Python access log of every file opened outside the sandbox; every tool
call and result in the transcript that reaches outside), and macOS's
sandbox denial log for the whole run. Sandbox files are read-only.

## Prediction (written before the draw and before any session)

Receiving is harder than sending and nothing like it has been tried, so
the range is wide: **3 of 8 pass (range 1 to 5)**. Expected losses: 0 or 1
examiner or generator faults; 1 to 3 receivers that are exact at nominal
timing on the programmer's own signal but lose messages on the hidden
signal's timing; 1 or 2 that pass on the model and lose data on the RTL
because the host cannot empty the FIFO over SPI in time; 0 to 2 "pass with
host help" or "does not fit" (speed). Breaches: 0.

## The example and the kit's tests (run before this push)

`example_uart_rx` (UART is not in the pool) is written by the organiser,
not by sessions: [rx/example_uart_rx/hidden.py](rx/example_uart_rx/hidden.py)
(8N1 at 115,200 baud, sender's rate within +-2 %, edge jitter, 0 to 3 bit
times between bytes), its task sheet, and a hand-in with the shipped
`uart_rx.pasm` ([example_uart_rx-rx/](example_uart_rx-rx/)). It is not
given to any session of the round.

| check | result |
|---|---|
| selftest of the example's hidden test | SELFTEST OK ([selftest.txt](rx/example_uart_rx/selftest.txt)) |
| the example hand-in on the model | PASS, 12/12 messages, 86 reads (limit 304); also 12/12 at the "fast" and "slow" corners |
| the judge's negative controls (`sw/tests/test_receive_kit.py`) | each FAILS as it must: returns nothing; one message wrong, missing, extra or rotated; host reads PIN_IN; too many reads; a pin-register write; too many writes; never returns (polling, or waiting); raises; drives a signal pin |
| a generator whose timing does not vary | SELFTEST FAILED, as it must |
| draw options (`sw/tests/test_stranger_draw.py`) | test 1's draw unchanged; `--count` gives a prefix of the same draw; `--pool` reads a named file; bad counts and duplicate names refused |
| both sandboxes built and the kit run inside them | examiner: SELFTEST OK inside the sandbox; programmer: `run_receive.py --slow 220` 12/12 inside the sandbox; the programmer's file list is the task sheet, the manual, six sw/pemu modules and the two kit files (tested) |
| the example on the RTL (Verilator, GitHub, [receive.yaml](../.github/workflows/receive.yaml) job `kit`) | run on the harness commit `9220b874`; its result is recorded in RECEIVE-RESULTS.md |

One finding from the example, published because it is a fact about the
shipped receiver: at the nominal divider `uart_rx.pasm` is not ready for
the next start bit when a sender 2 % fast leaves no idle between bytes; it
falls further behind each byte and lost every message at the "fast"
corner. The example hand-in therefore runs the receiver 2.4 % fast (the
reason is in its source). No session of the round sees the example.

Not exercised before this push: a full dry run with fresh sessions (Round
5 did one on a made-up protocol; this round reuses Round 5's session
runner unchanged and tests only the new kit), and a signal on uio pins on
the RTL (the example uses ui_in[0]; the model control covers uio).

## Changes from the draft (RECEIVE-PLAN.md)

| draft | here | why |
|---|---|---|
| 5 protocols | 8 | more than a handful, and still two days |
| receiver agents see the decoder, judge, example and `sw/programs/`, and return decoder texts | Round 5's terms: task sheet and manual only; the hand-in returns the messages, the judge compares values | the owner asked for Round 5's rules; decoder text formats would leak the decoder |
| a separate generator agent, accepted by a round trip | the examiner writes the generator with the task sheet, proven by the selftest (stand-in) and, on the judged signal, by both sigrok-cli builds | Round 5's examiner role, reused |
| `stimulus.play()` called by the attempt | the signal plays while `receive()` runs | the host may need to empty a FIFO during the signal; this is what the RTL rerun tests |
| read limit set per protocol before the draw | one formula for all, fixed here | no per-protocol choice by the organiser |
| a real capture from sigrok-dumps as a second, reported stimulus | not in this round | no resampling harness built or tested in the time; the gap it covers (a misreading shared by generator and receiver) is named in "Limits" |
| `Playback` in sw/pemu/periph.py; `judge_rx.py`, `gen_check.py` | `Playback` in the kit (rxcommon.py); judge.py unchanged plus `receive.py judge/export`; selftest.py | fewer new files; periph.py is withheld from programmers |

## Limits of this round (known now)

- The generator and the task sheet come from one examiner. A misreading of
  the protocol that the examiner puts in both, and that sigrok's decoder
  shares or tolerates, is invisible to this judge. No real-device capture
  is played.
- The signal is ideal logic levels with timing variation: no noise, slow
  edges or glitches.
- Listen only: no protocol is judged on replying (acknowledges, handshakes).
- 8 protocols is a sample, not the catalogue; the result is a count with
  its draw, not a rate for all protocols.
- Simulation only (reference model and RTL); nothing here runs on silicon.

## Schedule (UTC = GMT), run unattended by [receive_driver.sh](receive_driver.sh)

Logs in `~/stranger-rx-driver/`; pause and resume with
[receive_pause.sh](receive_pause.sh) (each use is published). Round 5's
programmer phase resumes on the same Mac at 20:00 on 10 Dec, 4 sessions at
a time; this round's runner starts a batch only when the Mac's 1-minute
load is under 8 and fewer than 4 Round 5 sessions are running, one session
at a time while any Round 5 session runs and 4 otherwise. This changes
when sessions run, never what they get.

| when | what |
|---|---|
| Thu 10 Dec 17:30 | the draw (round 34706812); `draw-receive.txt`, `receive.txt` committed and pushed |
| then | examiner phase: 8 sessions, one `Continue.` for infrastructure errors; audit, copy back, organiser selftest, leak scan; task-sheet reviewer session; seal, commit, push |
| after the seal is on origin | programmer phase: 8 sessions (fewer if a decoder has no task sheet), `Continue.`, audit, copy back with shims, commit, push; expected during the night of 10 to 11 Dec, behind Round 5 |
| then | hand-in reviewer session; commit, push |
| Fri 11 Dec 14:00 | seed: round 34731412 (fallback 34757812, Sat 12 Dec 12:00); model verdicts and corners on the Mac; the push starts the RTL reruns and both sigrok-cli builds on GitHub |
| by Sat 12 Dec evening | RECEIVE-RESULTS.md with every grade |

Cost estimate from Round 5's actuals so far (examiner median 7 min,
programmer median 10 min per session): 18 sessions (8 + 8 + 2 reviewers),
about $25 to $45 list. GitHub: one RTL job per hand-in (up to 5 h each),
two sigrok-cli jobs.
