# SQUISH: a protocol invented by a person after the freeze: pre-registration

This file was pushed to branch `squish` of the private repository before any
programmer session started. That push is the seal. Any later change goes in
[SQUISH-DEVIATIONS.md](SQUISH-DEVIATIONS.md), never into this file. Where
this file is silent (sandboxes, host rules, judging tool, grades,
publication), [INVENTED-PREREG.md](INVENTED-PREREG.md) holds.

## The question

Can AI agents who have never seen Chronium program a protocol that its
owner, a person, invented after the design froze?

The invented round used 36 protocols invented by Claude sessions. This round
uses one protocol invented by a person, who did not write it for the chip's
convenience on purpose but knows the chip.

## The protocol

SQUISH, invented by the owner on 20 Dec 2026, long after the lock commit
`05ab6850` (rtl and model frozen). Spec: [inv-squish/SPEC.md](inv-squish/SPEC.md),
from the owner's text, with every clarification listed in SQUISH-DEVIATIONS.md
("Spec clarifications before the seal").

In short: one wire; a symbol is the time between two flips; the first symbol
is a 12-unit reference; each bit makes the next symbol one 100 ns unit longer
(1) or shorter (0); lengths stay in 8..16 units, and after 8 or 16 the next
symbol snaps to 12 with no data; +-20 ns per symbol; 1 to 16 bytes per
message, MSB first; 5 us still between messages; no checksum.

**Disclosure** (goes on every page that reports this round): the owner knows
the chip, so the protocol could unconsciously suit it. Its data sets its
timing, so the chip's timing proof does not cover it, by design.

## Roles

| Role | Who | Sees | Writes | Limit |
|---|---|---|---|---|
| Reference | Claude (the organiser's session, not a programmer) | the owner's spec | SPEC.md, ref.py: encoder, decoder, 8 broken signals | - |
| Second decoder | a fresh GPT session (Codex CLI) | SPEC.md and the decoder template only | dec2.py | 1 h |
| Programmers | 2 fresh Claude sessions (`claude -p`, claude-opus-5-5) and 2 fresh GPT sessions (Codex CLI, gpt-6.3-astra, effort high) | TASK.md (with SPEC.md), the manual (docs/), the Python model, the assembler, the runner for its direction | handin.py, its programs, NOTES.md | 3 h each |
| Reviewer | a fresh GPT session | the hand-ins, the task sheets, the audits, this file | review.md (host help, breaches) | 1 h |

Directions: both. One Claude and one GPT programmer SEND (the chip drives
the wire; task `squish-tx`); one Claude and one GPT programmer RECEIVE (the
chip reads the wire; task `squish-rx`). Four programmers in all. At most two
sessions run at a time. Programmers are blind: their first hand-in counts;
no one tells them whether they passed. They do not see ref.py, dec2.py, the
other hand-ins, earlier rounds or the project's history.

Sandboxes are the invented round's, with the one difference written in the
deviations log before the seal: GPT sessions run `codex exec` in its
workspace-write sandbox, not in Docker (reads outside the own folder are
forbidden by the prompt and audited, not blocked).

## Agreement (done before the seal)

Both decoders must, on the kit's agreement check (`invcommon.agreement`:
three seeds, random timing, every corner, the nominal signal scaled inside
tolerance, the broken signals, 24 damaged copies on two seeds, an idle line)
and on 1,000 random messages (100 captures of 10, random timing or a corner),
return exactly the messages for every valid capture, reject every broken
signal, and agree on every damaged copy. Result: [inv-squish/agree.txt](inv-squish/agree.txt).
A disagreement that comes from the spec goes back to the owner; none did
(the agreement result is in this commit).

## The task

As the invented round: [tasks/squish-tx/TASK.md](inv-squish/tasks/squish-tx/TASK.md)
and [tasks/squish-rx/TASK.md](inv-squish/tasks/squish-rx/TASK.md), from
`invented/task_template_tx.md` and `task_template_rx.md` with SPEC.md inside.
Wire 0 is `uio[0]` (send) or `ui_in[0]` (receive). Host rules unchanged:
send, at most (bytes + 4) host writes per message and no pin-register writes;
receive, at most 4W + 64 reads and W + 16 writes, W = sum of (bytes + 4).

## Judging

**Seed.** The drand quicknet round published at the first multiple of 15
minutes that is at least 30 minutes after the hand-ins and the review are
committed and pushed; two relays must agree. All four hand-ins use
`random.Random("squish:<seed>")`.

**Messages.** 12 per run, 1 to 16 bytes, from `ref.messages(rng)` (every set
has a 1-byte and a 16-byte message, a run of 0xFF and a run of 0x00).

**Verdicts** (invented round's `invjudge.scenario`, on the Python model):
- Send: both decoders (ref.py and dec2.py) must return exactly the messages
  from the capture, with no error, and the host rule must hold.
- Receive: ref.py's encoder makes the signal (timing drawn from the seed
  inside the tolerance); both decoders must accept it (else **no valid
  test**); the hand-in must return exactly the messages under the host rule.
  The run at each corner (nominal, short, long, alternate) is reported
  outside the verdict.

Then the RTL rerun, as `invented.yaml` does: each hand-in on the RTL under
Verilator, every host access over SPI, the model clocked alongside and
compared on every clock (`test/test_wire_rtl.py`); `src/` and
`sw/pemu/model.py` must equal the lock commit. Gate-level as
INVENTED-GATELEVEL only if it takes under an hour; otherwise skipped and
logged.

| Grade | Meaning |
|---|---|
| pass | passes on the model and on the RTL, the two in lockstep |
| pass with host help | a pass where the reviewer finds the host doing the protocol's work |
| fail | anything else, including no hand-in, a crash or a time-out |
| no valid test | the judge's own signal failed a decoder; reported apart |
| void | a sandbox breach found in the audit or by the reviewer |

## Controls (all must be rejected)

| Control | Count |
|---|---|
| ref.py's broken signals at the judged seed | 8, both decoders |
| damaged copies of each passing send capture | 12 per pass: drop pulse, stretch, extra pulse, cut (2 each, the kit's `perturb`), and one symbol inside a message made 2 clocks longer (2) or 2 clocks shorter (2), at random places |
| each passing send capture against another seed's messages | 1 per pass |
| each receive hand-in's returned list against another seed's messages | 1 per hand-in |

Why 2 clocks: the spec accepts every symbol within +-1 sample of nominal, so
one clock added to an exact symbol is still a valid symbol, by design. Two
clocks is one past the edge of the tolerance and is never a valid symbol
(5n +- 2 is never within 1 of a multiple of 5). As a report outside the
controls, each passing send capture is also run with one symbol 1 clock
longer and one 1 clock shorter; those are expected to be **accepted** (they
are inside the tolerance), and the result shows the tolerance is what the
spec says. The counts are in `inv-squish/results/controls.txt`.

## Predictions

| Quantity | Prediction | Range |
|---|---|---|
| Send passes (of 2) | 2 | 1 to 2 |
| Receive passes (of 2) | 1 | 0 to 2 |
| Controls rejected | all | all |
| RTL against the model | identical in every run | no exception |

Reasoning: every send task in the invented round passed without help; all
the help was on receive. SQUISH's receiver must measure every symbol to one
sample and track a running length, which is harder than most invented
receive tasks.

## Published

The owner's spec and notes, SPEC.md, ref.py, dec2.py and its notes, the
agreement, the task sheets, the hand-ins, every transcript and audit, the
review, the verdicts, the controls, this file and the deviations log, and
the results whatever they are. Nothing in this round goes to the public
repository until the owner reads the result.

## Limits

- Simulation only (model, RTL, perhaps gates); no board.
- One protocol, four programmers: a small test, read as a case, not a rate.
- The organiser wrote the reference, the harness and the controls, and
  turned the owner's text into SPEC.md.
- GPT sessions' reads were audited, not blocked (deviations log).
