# Ablation: the invented protocols without the "Beyond PIO" features: pre-registration

This file was pushed to branch `ablation` of the private repository
`pemu-builds` before any programmer session started. That push is the seal.
Any later change goes in [ABLATION-DEVIATIONS.md](ABLATION-DEVIATIONS.md),
never into this file. Where this file is silent (sandboxes, host rules, the
judging tool, grades), [INVENTED-PREREG.md](INVENTED-PREREG.md) and
[SQUISH-PREREG.md](SQUISH-PREREG.md) hold.

## The question

The invented round (Claude 27 of 30, GPT 23 of 30) and the SQUISH round (4
of 4) have no baseline. A reviewer's objection: those scores show that AI
agents can write assembly for a pin engine, not that this chip's additions
matter. His test: run the invented protocols with the "Beyond PIO" features
switched off and publish how many need one.

So: **when the features the write-up lists as "Beyond PIO" are declared
unavailable, how many of the invented protocols can fresh agents still
program, under the same judge?**

This file predicts the answer before any agent runs. The result is
published whichever way it comes out.

## The features

The write-up's "At a glance" table has four "Beyond PIO" rows: wait
timeouts; CRC + decoder; half-clock edges; packet RAM + DMA. The reviewer's
list is timeouts, CRC, line decoder, packet RAM/DMA. The study switches off
the union, five features:

| | Feature | Manual |
|---|---|---|
| T | wait timeouts and the trap | isa.md 2.2 |
| C | the CRC unit, and with it the CRC register | isa.md 2.3 |
| L | the receive line decoder | isa.md 2.6 |
| H | half-clock ("late") pin writes | isa.md section 1 |
| R | the packet RAM and DMA, and with them the multiply unit's packet-RAM commands | isa.md 3a, 8.3 |

"Unavailable" is mechanical. [ablation/features.py](ablation/features.py)
holds the whole rule. It reads two things: every word a hand-in writes into
instruction memory, and every host register access the hand-in makes. The
judge's bench is the shared one, with a recorder set on that one bench
object ([`features.attach`](ablation/features.py)); every access still
happens on the same clock. The assembler, the model, the benches, the judge
and every earlier round's tools are not changed, and the chip is not
changed: the features are still in the model and the RTL, and a hand-in
that touches one is failed.

What the programmers are told is [ablation/ABLATION.md](ablation/ABLATION.md).
They get the rule and a tool that applies it to their own runs.

What stays: three engines, 512-word instruction memories with pages, X, Y,
ISR, OSR, TIME, the FIFOs, edge waits, `skip`, `wake`, add, the event
flags and the multiply unit's arithmetic. A stock RP2040 PIO block has
none of these either (it has 32 shared instruction words and no TIME,
skip, wake or add). **So this is not a stock-PIO baseline.** It measures
the five named features and nothing else.

## Step 1, done before this seal: which earlier hand-ins use a feature

No agent and no new hand-in. Two passes over the 60 invented-round hand-ins
and the 4 SQUISH hand-ins:

- static: each program assembled and decoded, and the text of `handin.py`
  ([ablation/static/STATIC.md](ablation/static/STATIC.md));
- on the model: each hand-in run once at its own round's seed with the
  recorder on ([ablation/static/DYNAMIC.md](ablation/static/DYNAMIC.md)).
  All 64 still pass, so the recorder changes nothing. The two passes agree
  on 63 of 64 (the static text search over-counts one line-decoder use).

| | hand-ins | T | C | L | H | R | none of the five |
|---|---|---|---|---|---|---|---|
| invented, receive | 30 | 30 | 30 | 5 | 0 | 30 | 0 |
| invented, send | 30 | 0 | 29 | 0 | 0 | 24 | 1 |
| SQUISH | 4 | 2 | 3 | 0 | 0 | 4 | 0 |

Of the 62 hand-ins that use C, 35 feed the CRC (a checksum or a parity) and
27 use the CRC register only as a spare register. Half-clock edges are used
by none. One hand-in, GPT's f12a (send), uses none of the five and passed
its round.

Use is not need. A programmer who is given a feature uses it. Step 2 tests
need.

## Step 2: the experiment

### Population

A protocol is **in question** when no earlier hand-in of it runs clean of
the five features. That is 29 of the 30 invented protocols (15 receive, 14
send) and both SQUISH tasks. f12a is not in question: GPT's earlier hand-in
already passed without any of the five, so f12a is recorded as "passed
without" with no new session.

### Sample

All 29 would cost as much as the invented round (58 sessions). The study
takes a random sample, fixed by public randomness after this seal:

- The drand quicknet round published at the first multiple of 5 minutes
  that is at least 10 minutes after this push; two relays must agree. With
  `B` its value, the in-question invented protocols of each direction are
  sorted by `sha256("B:ablation:<id>")`.
- The first **4 receive** and the first **4 send** protocols enter.
- **SQUISH send and SQUISH receive** enter as well, as a fixed case outside
  the sample (it is the round the site shows).
- Every entered task is programmed twice, by one fresh Claude session and
  one fresh GPT session: **20 sessions**.

The whole order is published ([ablation/sample.json](ablation/sample.json)),
so the sample can later be extended down the same list without a new draw.

### Programmers

As the invented round: `claude -p` with `claude-opus-5-5` in the macOS
sandbox with reads denied outside its folder, and Codex CLI with
`gpt-6.3-astra` at effort high. GPT runs as in the SQUISH round (`codex
exec` in its workspace-write sandbox; reads are audited, not blocked).
Three hours each, at most two sessions at a time, up to two "Continue."
resumes after a harness fault, nothing else resumed.

Each programmer sees what an invented-round programmer saw (the task sheet,
byte for byte the earlier one; the manual; the model; the assembler; the
runner for its direction) plus `ABLATION.md`, the rule and the tool that
applies it. The prompt is the invented round's with one added paragraph
([ablation/prompt_insert.txt](ablation/prompt_insert.txt)). Programmers are
blind and their first hand-in counts. They see no earlier hand-in, no
reference decoder and nothing of the project.

### Review

One fresh GPT session reads every hand-in for host help and breaches, as
in the SQUISH round, and for ways round the rule that a register-level
check could miss ([ablation/prompt_reviewer.txt](ablation/prompt_reviewer.txt)).

### Judging

**Seed.** The drand quicknet round at the first multiple of 15 minutes that
is at least 30 minutes after the hand-ins and the review are pushed. A
protocol's two hand-ins get `random.Random("<id>-abl:<seed>")`.

**Verdict of a hand-in**, all of:

1. the earlier rounds' judge (`stranger/invented/invjudge.py`, unchanged) on
   the Python model: send, both decoders return exactly the messages and
   the host rule holds; receive, the hand-in returns exactly the messages
   under the host rule on a signal both decoders accept;
2. the rule finds no use of any of the five features in that run;
3. the same on the RTL under Verilator, every host access over SPI, the
   model in lockstep (`test/wire_rtl.py`, unchanged), with the rule applied
   to that run as well. `src/` and the model must equal the lock commit
   `05ab6850`. Only hand-ins that pass 1 and 2 are rerun.

For receive, the run at each timing corner is reported outside the verdict.
No gate-level run.

| Grade of a hand-in | Meaning |
|---|---|
| pass without | passes 1, 2 and 3, and the reviewer finds no host help |
| pass without, with host help | passes 1, 2 and 3; the reviewer finds the host doing the protocol's work |
| works, breaks the rule | the judge passes it, but it uses a feature |
| fail | anything else: wrong messages, host rule, RTL fail, a crash, a time-out, no hand-in, an honest "does not fit" |
| no valid test / void | as the invented round |

| Result for a protocol | Meaning |
|---|---|
| passed without | at least one vendor's hand-in is "pass without" |
| passed without, only with host help | the best hand-in is "pass without, with host help" |
| failed without | neither vendor passes |
| not sampled | in question, not drawn |

"Failed without" means two fresh agents, one blind try each, did not do it
without the features. It is evidence that the protocol needs one, not
proof: a better programmer might manage. "Passed without" is proof that it
does not.

### Controls

- The rule on the 64 earlier hand-ins (above): 63 flagged, 1 clean, every
  verdict unchanged.
- At the judged seed, through the same shim: four earlier hand-ins known to
  use a feature (f09a-claude, f05a-gpt, f17a-claude, squish-rx-gpt) must
  pass the judge and be failed by the rule; f12a-gpt must pass both.
- The judge's own controls (broken signals, damaged captures) ran in the
  invented and SQUISH rounds on these same decoders and are not repeated.

## Predictions

| Quantity | Prediction | Range |
|---|---|---|
| Send hand-ins graded "pass without" (of 8, sample) | 6 | 3 to 8 |
| Receive hand-ins graded "pass without" (of 8, sample) | 2 | 0 to 5 |
| Send protocols "passed without" (of 4) | 4 | 2 to 4 |
| Receive protocols "passed without" (of 4) | 1 | 0 to 3 |
| Protocols "failed without" (of 8) | 3 | 1 to 5 |
| SQUISH send "pass without" (of 2) | 2 | 1 to 2 |
| SQUISH receive "pass without" (of 2) | 0 | 0 to 1 |
| Hand-ins that work but break the rule (of 20) | 1 | 0 to 3 |
| Receive hand-ins that pass on the model and fail on the RTL (of 10) | 1 | 0 to 4 |
| Rule controls | all as expected | no exception |
| RTL against the model | identical in every run | no exception |

Reasoning. Send without the packet RAM is the earlier Round 5 situation:
the host pushes words through the 4-word FIFO, and the write limit allows
it. The checks need a CRC or parity computed with X, Y, add and skip, which
is slower to write but possible. Receive loses three things at once: the
timeout that ends a message on an idle line, the lookup tables that turned
measured times into symbols, and the DMA that stored results while the
host was away. Over SPI a host read takes about 200 clocks, so a 4-word
FIFO must be drained in step with the signal inside the read limit. I
expect most receive hand-ins to fail or to say "does not fit".

## What is published

This file, the deviations log, the rule, the two step-1 tables, the draw,
the task sheets, every hand-in with its NOTES.md, the readable transcripts
and audits, the review, the verdicts and the results, whatever they are.
Codex's own session logs (encrypted reasoning) stay private, as in the
SQUISH round. Everything is in the private repository until the owner reads
the result.

## Limits

- **Not a stock-PIO baseline.** Skip, wake, add, TIME, edge waits, pages,
  three 512-word memories and the multiply unit's arithmetic stay on.
- **A sample**: 8 of 29 protocols, plus SQUISH. The rate has a wide margin.
- **One blind try per vendor.** A fail is not proof of need.
- **Rejecting, not removing.** The features stay in the model; a hand-in
  that uses one fails. A hand-in cannot use one unseen unless it reaches
  past the host API, which the reviewer checks.
- The packet-RAM rule also removes the multiply unit's table lookups, and
  the CRC rule removes a spare register. Both follow from removing the
  hardware, and both make the ablation harsher than "no checksum, no DMA".
- The manual is today's (public `main`), not the one of 15 December. It
  has gained clarifications since, which favours the ablation arm.
- The programmers are told features are off. That may itself change how
  they work (more care, or giving up sooner).
- Simulation only: model and RTL. No gates, no board.
- The same organiser (Claude) wrote the rule, the harness and this file.
