# DUPLEX: a two-way invented protocol with a reply deadline: pre-registration

This file was pushed to branch `inv-duplex` of the private repository before
any programmer session started. That push is the seal. Any later change goes
in [DUPLEX-DEVIATIONS.md](DUPLEX-DEVIATIONS.md), never into this file. Where
this file is silent (sandboxes, host rules, grades, publication),
[SQUISH-PREREG.md](SQUISH-PREREG.md) and [INVENTED-PREREG.md](INVENTED-PREREG.md) hold.

## The question

Every invented protocol so far was one-way: the chip sent, or the chip
listened. Can AI agents who have never seen Chronium program **both ends of
a two-way protocol** invented after the design froze: a request, a check,
and a reply that must start inside a deadline on the same wire, with repeats
when it goes wrong?

## The protocol

TALLYHOP, invented on 21 Dec 2026 by a fresh Claude session (`claude -p`,
claude-opus-5-5) that saw only the round's envelope
([duplex/kit/ENVELOPE.md](duplex/kit/ENVELOPE.md)) and a spec template: no
chip, no manual, no earlier protocol. The lock commit `05ab6850` (rtl and
model frozen) is older. Spec: [inv-duplex/SPEC.md](inv-duplex/SPEC.md), the
inventor's text, unchanged; its notes: [inv-duplex/inventor/NOTES.md](inv-duplex/inventor/NOTES.md).

In short: one shared open-drain wire. A frame is a burst: a low mark whose
length names it (ASK 10 us, YES 14 us, NO 18 us), then runs of five lengths
(2 to 6.8 us); each run's base-4 digit is the cyclic hop from the run before.
The asker sends a try number, a tag, 1 to 7 bytes and a check (a fold with
x37 mod 1021). The answerer must start its reply **20 to 100 us after the
ASK's last rising edge**: YES with the sum of the bytes and a check seeded by
the request's own check (mod 251), NO if the request's check fails, silence
if the request is malformed. After NO or no reply the asker repeats with the
try number one higher, 40 to 320 us (after NO) or 160 to 320 us (after
silence) later, three tries in all, then reports ok, refused or silent.

**Disclosure** (goes on every page that reports this round): the envelope
was written by the organiser, who knows the chip; the inventor did not. The
organiser also wrote the two reference devices, how requests get damaged in
the test, and what the answerer hands its host (none of these is in the
spec). One protocol, four hand-ins: a case, not a rate.

## Roles

| Role | Who | Sees | Writes | Limit |
|---|---|---|---|---|
| Inventor | a fresh Claude session (claude-opus-5-5) | ENVELOPE.md, the spec template | SPEC.md, NOTES.md, its own model and check scripts | 2 h |
| Reference | Claude (the organiser's session, claude-fable-5-2; not a programmer) | everything | ref.py: the inventor's codec and decoder (from its model.py, unchanged) plus test scripts, a live asker and a live answerer, 11 broken sessions | - |
| Second decoder | a fresh GPT session (Codex CLI, gpt-6.3-astra, effort high) | SPEC.md and the decoder template only | dec2.py | 1 h |
| Programmers | 2 fresh Claude sessions (`claude -p`, claude-opus-5-5) and 2 fresh GPT sessions (Codex CLI, gpt-6.3-astra, effort high) | TASK.md (with SPEC.md), the manual (docs/), the Python model, the assembler, the runner | handin.py, its programs, NOTES.md | 3 h each |
| Reviewer | a fresh GPT session | the hand-ins, the task sheets, the audits, this file | review.md (host help, breaches) | 1 h |

Two tasks, one Claude and one GPT programmer each, four programmers in all:
- `duplex-answer`: the chip is the **answerer** (reads each request, checks
  it, replies inside the window). The harder role: the deadline is the chip's.
- `duplex-ask`: the chip is the **asker** (sends, reads the reply inside the
  window, repeats, reports the outcome).

At most two sessions run at a time. Programmers are blind: their first
hand-in counts; no one tells them whether they passed. They do not see
ref.py, dec2.py, the inventor's scripts, the other hand-ins, earlier rounds
or the project's history. They get no device for the other end: they write
their own from the spec (`duplex/kit/run_duplex.py` runs it against their
hand-in). Sandboxes as the SQUISH round: Claude in the macOS sandbox with
reads denied outside its folder; GPT in `codex exec`'s workspace-write
sandbox, reads outside the folder forbidden by the prompt and audited, not
blocked.

## Agreement (done before the seal)

Both decoders (the inventor's, in ref.py, and GPT's dec2.py) must, on three
seeds, return exactly the script's exchanges with no problem for every valid
session (random timing, four corners, the nominal one scaled inside
tolerance, and both tasks' live sessions), reject every broken session with
the same exchanges, agree on 24 damaged copies on two seeds, return nothing
for an idle wire, and decode 1,000 random messages. Result:
[inv-duplex/agree.txt](inv-duplex/agree.txt): AGREE.

## The tasks

[tasks/duplex-answer/TASK.md](inv-duplex/tasks/duplex-answer/TASK.md) and
[tasks/duplex-ask/TASK.md](inv-duplex/tasks/duplex-ask/TASK.md). LINE is
`uio[0]`, with the bench's pull-up; the other device is a bench device that
reads the pin every clock and pulls it low.

Host rules (`duplex/kit/dxcommon.py`). Answer: as the receive rule, at most
4W + 64 reads and W + 16 writes, W = the sum over the requests on the wire of
(bytes + 4). Ask: per message at most B = ceil(bits / 8) + 4 writes and
4B + 16 reads. No read of PIN_IN and no pin-register write in either. The
reply, its timing and every repeat must come from firmware.

**Host help** (the reviewer decides): the host computing a check, coding or
decoding runs, timing the window, choosing or starting a reply or a repeat.
Building a lookup table on the host for the firmware counts, as in the
invented round.

## Judging

**Seed.** The drand quicknet round published at the first multiple of 15
minutes that is at least 30 minutes after the hand-ins and the review are
committed and pushed; two relays must agree. All four hand-ins use
`random.Random("duplex:<seed>")`: first the script (`ref.script(rng, role)`),
then one 64-bit number that seeds the other device's timing.

**Script.** 12 messages, 1 to 7 bytes. Every script holds a message that is
accepted at once, one refused once, one refused three times, and (ask only)
one that gets no reply once, one that gets none three times.
- Answer: the reference asker sends each try; a "bad" try has one digit
  changed, so its check fails on the wire. No try goes unanswered.
- Ask: the reference answerer reads the chip's request from the wire. On a
  "lost" try it does not reply. On a "bad" try noise holds LINE low 60
  samples longer at the end of the last run, so the check fails on the wire
  and the answerer says NO (the task sheet says so).

**Verdict** (`duplex/dxjudge.py`, on the Python model), all three:
1. both decoders return exactly the exchanges the script requires from the
   capture of `uio[0]`, repeats included, with no problem. A reply that
   starts before 20 us or after 100 us is a problem ("early", "late");
2. the host was told the right thing: ask, the outcome of every message;
   answer, every good request it said YES to, with its try number;
3. the host rule holds.
The other device's rate (within 2.5 %), edge jitter (within 100 ns), reply
start (anywhere in the window) and gaps are drawn from the seed. The run is
**no valid test** if the two reference devices' own session with the same
script and seed is not accepted by both decoders. Runs at four corners
(nominal; fast: -2.5 %, reply at 20 us, shortest gaps; slow: +2.5 %, reply at
100 us, longest gaps; split: asker fast, answerer slow) are reported outside
the verdict.

Then the RTL rerun: each hand-in on the RTL under Verilator, every host
access over SPI, the model clocked alongside and compared on every clock
(`test/test_wire_rtl.py`); `src/` and `sw/pemu/model.py` must equal the lock
commit. Gate level only if it takes under an hour; otherwise skipped and
logged.

Grades as SQUISH-PREREG.md: pass; pass with host help; fail; no valid test; void.

## Controls (all must be rejected)

| Control | Count |
|---|---|
| ref.py's broken sessions at the judged seed (reply late, reply early, YES to a failing check, NO to a good request, total off by one, reply check not bound to the request, repeat not marked, repeat too soon after NO, repeat too soon after silence, absolute lengths, least significant digit first) | 11, both decoders |
| damaged copies of each passing capture: drop pulse, stretch, extra pulse, cut (2 each, the kit's `perturb`) | 8 per pass |
| the deadline: one reply of each passing capture moved to start 5001, 5200, 999 and 800 samples after the edge | 4 per pass |
| each passing capture against another seed's script | 1 per pass |

Outside the controls, each passing capture is also run with one reply moved
onto the limits, exactly 1000 and exactly 5000 samples: those are expected to
be **accepted** (the spec includes the limits).

## Predictions

| Quantity | Prediction | Range |
|---|---|---|
| Answer passes (of 2) | 1 | 0 to 2 |
| Ask passes (of 2) | 1 | 0 to 2 |
| Passes in all (of 4) | 2 | 1 to 3 |
| Controls rejected | all | all |
| RTL against the model | identical in every run | no exception |

Reasoning: this is harder than any earlier invented task. Each role both
reads and writes run-length digits, folds a check with a multiply and a
modulus the chip has no instruction for, and keeps a deadline or a retry
schedule. The likeliest misses: the check or a table for it done on the
host (host help), a program that does not fit or is not finished in 3 h, and
a corner of the retry rules. The window (20 to 100 us, 1,000 to 5,000 clocks)
is wide for this chip, so a missed deadline is not the expected failure.

## Published

The envelope, the inventor's spec, notes and scripts, ref.py, dec2.py and
its notes, the agreement, the task sheets, the hand-ins, every transcript
and audit, the review, the verdicts, the controls, this file and the
deviations log, and the results whatever they are. Nothing in this round
goes to the public repository until the owner reads the result.

## Limits

- Simulation only (model, RTL, perhaps gates); no board.
- One protocol, four programmers.
- The verdict needs valid captures, so the other device never sends what
  the spec calls an error: no malformed request, no early, late or invalid
  reply. The answerer's silence on a malformed request and the asker's
  handling of a bad reply are not tested.
- The reply window is wide (80 us). The round shows a turnaround with a
  checked reply inside a deadline, not a tight one.
- The organiser wrote the envelope, the reference devices, the harness and
  the controls. GPT sessions' reads were audited, not blocked.
