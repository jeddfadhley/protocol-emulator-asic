# Independent task-writer round: pre-registration

This file was pushed to branch `indep-round` of the private repository
(`pemu-builds`) on 21 Dec 2026, before any task-writer session started and
so before any protocol of this round existed. That push is the first seal.
A second push, before any programmer starts, seals the tasks
(`inv-indep/SHA256SUMS-tasks`). Any later change goes in
[INDEP-DEVIATIONS.md](INDEP-DEVIATIONS.md), never into this file. Where this
file is silent (sandboxes, grades, host help), [INVENTED-PREREG.md](INVENTED-PREREG.md)
and [SQUISH-PREREG.md](SQUISH-PREREG.md) hold.

## The question

A mock judge's review (21 Dec) called the blind tests a closed loop: Claude
sessions wrote the task sheets, the hidden tests and the programs, and
Claude-written code judged them. It asked for "one small round where
neither tasks nor judges are Claude's: GPT writes specs and hidden tests
for about 10 protocols outside the 68".

So: when GPT writes the protocols, the hidden tests, both decoders and the
judge, can fresh Claude sessions that have only the manual still program
Chronium to send or receive them?

## Who writes what

| Part | Written by | Notes |
|---|---|---|
| The plan: ten protocol concepts and each one's direction | GPT, one session | sees the envelope and the list of what is taken |
| Each protocol's `SPEC.md` | GPT, five sessions, two protocols each | the spec goes into the task sheet unchanged |
| Each protocol's hidden test `ref.py`: test messages, reference sender, strict decoder, broken senders | the same GPT session | never shown to a programmer |
| Each protocol's second strict decoder `dec2.py` | GPT, five other sessions, from `SPEC.md` alone | |
| Novelty review | GPT, one session | compares with the 68 and the earlier invented specs |
| The judge `gptjudge.py`: record of a run in, PASS or FAIL out | GPT, one session, before any protocol exists | written from the task sheet templates and [indep/JUDGE-RECORD.md](indep/JUDGE-RECORD.md) |
| Host-help and breach review | GPT, one session | |
| The firmware and host code (the hand-ins) | Claude, one fresh session per protocol | `claude -p`, claude-opus-5-5 |
| Everything in "What Claude wrote" below | Claude | protocol-agnostic, sealed before any protocol exists |

All GPT sessions: Codex CLI 0.177.3 (`codex exec`), model gpt-6.3-astra,
effort high, web search off, no network for commands, each with a fresh
`CODEX_HOME`. No GPT session sees the chip, its manual, its RTL, the
project's history or any private memo. What each session's folder holds is
listed in `stranger/indep.py` (`sources`).

### What Claude wrote (the organiser's session, claude-fable-5-2, and earlier rounds)

None of these knows a protocol. All were committed before the first
task-writer session, most of them on 15 Dec for the invented round.

1. **The envelope**, [invented/kit/ENVELOPE.md](invented/kit/ENVELOPE.md),
   unchanged from the invented round: 1 to 4 one-way wires, 50 MHz sampling,
   500 ns between changes on a wire, at least 2 % rate tolerance and 40 ns
   jitter, at most 128 payload bits, 8 to 16 messages. The organiser, who
   knows the chip, wrote it. The task writers choose everything inside it.
2. **The list of what is taken**, [indep/kit/EXCLUDED.md](indep/kit/EXCLUDED.md):
   the 68 sigrok decoder names and the earlier invented round's 18 briefs.
3. **The prompts** of every session, [indep/prompts/](indep/prompts/) (the
   second decoder's and the programmers' are the invented round's, unchanged).
4. **The spec and reference templates and the selftest**
   (`invented/kit/spec_template.md`, `proto_template.py`, `selftest.py`).
5. **The agreement check** (`invented/kit/invcommon.py`): runs the two
   GPT-written decoders on the GPT-written signals and on mechanically
   damaged copies, and reports where they differ.
6. **The task sheet templates** ([send](invented/task_template_tx.md),
   [receive](invented/task_template_rx.md)), unchanged from the invented
   round. They fix the pins, the host interface and the host rule (the
   limits on host words). The GPT judge is written from them.
7. **The bench glue**, [indep/indepjudge.py](indep/indepjudge.py) with
   `invented/kit/txcommon.py` and `receive/rxcommon.py`: runs a hand-in on
   the model or the RTL, records the wires, counts host reads and writes,
   plays the reference sender's signal to a receiver, stops a run past the
   task sheet's clock limits, and writes the record. It does not compare
   messages, apply a limit or run a decoder for the verdict.
8. **The controls' damage** (`invcommon.perturb`, `indep.py` `mutants`): how
   captures and records are damaged. The GPT judge decides each one.
9. **The driver**, [indep.py](indep.py): sandboxes, sessions, audits, copying
   files, the seed, the tables.

The glue also computes, for comparison, the verdict the invented round's
rule would give (`glue_verdict`). It is reported beside the GPT judge's
verdict and decides nothing. A disagreement between the two is reported
first in the results.

## The steps

| Step | What happens | Who |
|---|---|---|
| S0 | The judge-writer session writes `gptjudge.py`. The organiser checks it on practice records (below). First seal: this file and the harness are pushed. | GPT, script |
| S1 | The planner writes ten lines: id, send or receive (five each), name, concept. | GPT |
| S2 | Five writer sessions each write two protocols (`g01`+`g02` ... `g09`+`g10`). A protocol whose selftest fails is dropped. | GPT |
| S3 | Five second-decoder sessions. Agreement check. A protocol that disagrees gets one repair by its writer (session resumed with the failing cases) and a fresh second decoder; if it still disagrees it is dropped. | GPT, script |
| S4 | Novelty review. A NEAR-COPY is dropped. | GPT |
| S5 | Task sheets are made from the template and the spec. Second seal: specs, hidden tests, decoders, task sheets and their hashes are pushed. | script |
| S6 | One fresh Claude programmer per protocol, at most two at a time, 3 h each, blind, one hand-in. | Claude |
| S7 | The reviewer reads every hand-in for host help and breaches. Hand-ins and review are pushed. | GPT |
| S8 | The seed; model verdicts; controls; the RTL rerun. | script |

Dropped protocols are not replaced; they are published with the reason.
The round reports however many protocols enter ("about 10").

**The judge check (S0).** The practice hand-ins of the invented round's kit
(`invented/example/xuart-tx`, `xuart-rx`, organiser-written, public since
15 Dec) are run on the model on two seeds. The GPT judge must pass all
four records and must not pass any of their mutants (other messages, a
bench event, four damaged signals, host counts over the limit, a wrong or
missing returned list). If it does not, the judge-writer session is
resumed once with the failing cases, named but not explained. Result:
`inv-indep/judge/judgecheck.txt`.

## The task

As the invented round. Send: wire k is chip pin k (`uio[k]`); the host
gives each message's values in at most ceil(payload bits / 8) + 4 register
writes, no pin-register writes. Receive: wire k is `ui_in[k]`; with W the
sum over the messages of ceil(payload bits / 8) + 4, at most 4W + 64 host
reads and W + 16 host writes, no read of PIN_IN. The programmer gets
`TASK.md` (the template with the spec), the manual (`docs/isa.md`,
`docs/programming.md` at this branch's base, origin/main `00cf0b27`), the
Python model, the assembler and the runner for its direction. It does not
get `ref.py`, `dec2.py`, the judge, any other task or hand-in, or any
earlier round. Sandbox: the macOS sandbox with reads denied outside its
folder, no network.

## Judging

**Seed.** The drand quicknet round published at the first multiple of 15
minutes that is at least 30 minutes after the hand-ins and the review are
pushed; two relays must agree. Protocol `<pid>` uses
`random.Random("<pid>-indep:<seed>")`.

**Verdict.** `gptjudge.verdict(record)` on the Python model's run:
- Send: the seed draws the messages from the writer's `messages(rng)`. The
  capture of the wires runs from the clock `setup()` returns to 100,000
  clocks after the last message.
- Receive: the seed draws the messages and the timing; the writer's
  `encode()` makes the signal, which plays on the input pins.

What a pass requires is the GPT judge's reading of the task sheet. The
task sheet says: send, both decoders return exactly the messages from the
capture with no problem, and the host rule holds; receive, `receive()`
returns exactly the messages under the host rule (and the played signal
must be proven by both decoders, else **no valid test**). Receive runs at
each timing corner the writer declared are reported outside the verdict.

**RTL.** Every hand-in is rerun on the RTL under Verilator
(`test/wire_rtl.py`), every host access over SPI, the model clocked
alongside and compared on every clock and every host read. The GPT judge
judges the RTL run's record too. `src/` and `sw/pemu/model.py` must equal
the lock commit `05ab6850`. On this Mac, one simulation at a time (the
home runners were busy with other work when the round was set up). No
gate-level run.

| Grade | Meaning |
|---|---|
| pass | PASS on the model and on the RTL, the two in lockstep, no host help |
| pass with host help | a pass where the reviewer finds the host doing the protocol's work; not counted as a pass |
| fail | anything else: FAIL, no hand-in, a crash, a time-out |
| no valid test | the test's own signal failed a decoder, or the judge raised; reported apart, not counted as pass or fail |
| void | a sandbox breach found in the audit or by the reviewer |

A model pass with an RTL fail, or the two out of lockstep, is a chip or
model finding and is reported first.

## Host help

As the invented round: line coding, timing, framing or a check computed on
the host (send); samples, durations or timestamps turned into bits, frame
search, checks or code tables on the host (receive). The GPT reviewer
decides, without knowing any verdict.

## Controls

Every control must be rejected (FAIL or NO VALID TEST) by the GPT judge,
at the judged seed.

| Control | Count |
|---|---|
| Each entered protocol's broken senders (written by its GPT writer), as a send capture with a clean host log | 3 or more per protocol |
| Damaged copies of each passing send capture: dropped pulse, stretch, extra pulse, cut | 12 per pass |
| Damaged copies of the signal in each passing receive record | 4 per pass |
| Each passing record against another seed's messages | 1 per pass |
| Each passing record with a host rule broken, a bench event added or a wrong returned list (the judge check's mutants) | 3 per send pass, 7 per receive pass |

Outside the controls, each entered protocol's reference signal is given to
the judge as a send capture and is expected to PASS. A control that is
accepted is reported with its case; it does not change a verdict.

## Predictions

Made before any protocol exists.

| Quantity | Prediction | Range |
|---|---|---|
| Protocols that enter (of 10 planned) | 9 | 7 to 10 |
| Passes (pass grade), of those entered | 80 % (8 of 10, 7 of 9) | 50 % to 100 % |
| Host help found | 1 | 0 to 3 |
| GPT judge and glue rule disagree | 0 runs | 0 to 1 |
| Controls rejected | all | all |
| RTL against the model | identical in every run | no exception |

Reasoning: Claude programmers passed 27 of 30 invented protocols whose
specs Claude wrote. Specs from another vendor may read less clearly to
them, and a writer that knows nothing of the chip may choose mechanisms
that are awkward for it. The envelope is the same, so the timing should
be in reach.

## What counts

- The sample is every protocol that enters; no hand-in is rerun or
  replaced. A session that stops for a reason outside its own work (API
  error, crash) is resumed with "Continue." up to twice, logged.
- The headline number is passes of entered protocols, model and RTL, with
  the GPT judge's verdict. The glue rule's verdict is shown beside it.
- No GPT programmer arm in this round: GPT sessions wrote the tasks, so a
  GPT programmer would be the same closed loop on the other side.
- At most two sessions at a time; no launch while the load average is
  above 12.

## Published

The plan, every spec, hidden test, decoder, note and transcript, the
judge and its check, the novelty review, the task sheets, the hand-ins,
the audits, the review, the records, the verdicts, the controls, this
file and the deviations log, whatever the result. Nothing in this round
goes to the public repository until the owner reads the result.

## Limits

- Simulation (model and RTL); no gate level, no board.
- About ten protocols, one programmer each.
- GPT wrote inside an envelope, templates and prompts that Claude wrote,
  and the GPT judge reads a record that Claude's bench wrote. The task
  sheet's host rule is the earlier rounds', not GPT's.
- One-way protocols, as the envelope asks.
- One vendor wrote all the tasks; the two decoders of a protocol are both
  GPT's, from separate sessions.
- GPT sessions' reads were audited, not blocked.
