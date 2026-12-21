# Independent task-writer round: results

Pre-registration: [INDEP-PREREG.md](INDEP-PREREG.md). Deviations:
[INDEP-DEVIATIONS.md](INDEP-DEVIATIONS.md). 21 Dec 2026.

## Read this before the number

The round was pre-registered with **Claude** programmers. After the first
seal and before any programmer started, the owner asked for Claude usage
to be kept to a minimum, and every programmer session ran on **GPT**
instead. So this round has GPT writing the protocols, the hidden tests,
both decoders and the judge, and GPT programming the chip. No Claude
session programmed anything. It answers "are the tasks and the judge
someone other than Claude's?" It does not answer "do Claude's programmers
pass tasks Claude did not write?"

## Result

**10 of 10 pass**, on the model and on the RTL, the two identical on every
clock. Ten protocols were planned, ten entered.

| | Protocol | Task | Model (GPT judge) | Glue rule | RTL | Lockstep | Host help | Session |
|---|---|---|---|---|---|---|---|---|
| g01 | Pocket Argument | send | PASS | PASS | PASS | same, 163,035 clocks | none | 4 min |
| g02 | Change Portrait | receive | PASS | PASS | PASS | same, 460,119 clocks | none | 10 min |
| g03 | Shingle Ring | send | PASS | PASS | PASS | same, 194,043 clocks | none | 4 min |
| g04 | Threaded Scan | receive | PASS | PASS | PASS | same, 500,599 clocks | none | 13 min |
| g05 | Last Standing | send | PASS | PASS | PASS | same, 166,911 clocks | none | 4 min |
| g06 | Common Read | receive | PASS | PASS | PASS | same, 1,186,991 clocks | none | 18 min |
| g07 | Crosshatch | send | PASS | PASS | PASS | same, 212,199 clocks | none | 6 min |
| g08 | Trailheads | receive | PASS | PASS | PASS | same, 197,538 clocks | none | 9 min |
| g09 | Even Halves | send | PASS | PASS | PASS | same, 212,607 clocks | none | 6 min |
| g10 | Patch Panel | receive | PASS | PASS | PASS | same, 287,501 clocks | none | 12 min |

By programmer vendor: GPT 10 of 10. Claude: no session ran.

Each test had 16 messages. The five receive hand-ins also passed at every
timing corner their writer declared (nominal, fast, slow), outside the
verdict. Specs: `inv-indep/g01/SPEC.md` to `g10/SPEC.md`; plan:
[inv-indep/plan/PLAN.txt](inv-indep/plan/PLAN.txt); verdicts:
[model-verdicts.txt](inv-indep/results/model-verdicts.txt); RTL:
[rtl/table.txt](inv-indep/results/rtl/table.txt).

## Prediction against result

| Quantity | Prediction (range) | Result | |
|---|---|---|---|
| Protocols that enter (of 10) | 9 (7 to 10) | 10 | in range |
| Passes | 80 % (50 to 100 %), made for Claude programmers | 10 of 10, GPT programmers | top of range; not the same quantity |
| Host help found | 1 (0 to 3) | 0 | in range |
| GPT judge and glue rule disagree | 0 (0 to 1) | 0 of 25 model runs, 0 of 10 RTL runs | as predicted |
| Controls rejected | all | 182 of 182 | as predicted |
| RTL against the model | identical | identical, 3,581,543 clocks | as predicted |

## Controls

All rejected by the GPT judge ([controls.txt](inv-indep/results/controls.txt)).

| Control | Rejected |
|---|---|
| The writers' broken senders | 42 of 42 |
| Damaged copies of the passing send captures | 60 of 60 |
| Damaged copies of the signal in the passing receive records | 20 of 20 |
| Another seed's messages | 10 of 10 |
| Host rule broken, bench event added, wrong returned list | 50 of 50 |

Outside the controls, all ten reference signals passed as send captures.
Before any protocol existed, the judge passed 4 of 4 practice records and
rejected 40 of 40 mutants ([judgecheck.txt](inv-indep/judge/judgecheck.txt)).
The two decoders of each protocol agreed on every case of the agreement
check on the first run (766 cases in all).

## Who wrote what

GPT (Codex CLI 0.177.3, gpt-6.3-astra, effort high), 24 fresh sessions:
the judge (1), the plan (1), the ten specs with their hidden tests (5),
the ten second decoders (5), the novelty review (1), the ten hand-ins
(10), the host-help review (1).

Claude (the organiser's session, and earlier rounds' files), none of it
knowing a protocol: the envelope, the list of what is taken, every
prompt, the spec and reference templates and the selftest, the agreement
check, the two task sheet templates with the host rule, the bench glue
(`indep/indepjudge.py`, `txcommon.py`, `rxcommon.py`: runs a hand-in,
records the wires, counts host accesses, stops a run past the clock
limits, writes the record), how controls are damaged, the driver
(`indep.py`), and these three documents. No Claude-written code produced
a verdict; the glue rule's verdict was computed for comparison and agreed
in every run.

## Limits

- GPT on both sides. The specs, tests, judge, programmers and reviewer
  are one vendor's model. Shared habits between a GPT writer and a GPT
  programmer may make the tasks easier for it; the round cannot tell.
- The task writers chose slow, plain signalling: clocked cells, Manchester
  and 8N1 with 1 to 4 us units, the difficulty in the data layout and the
  checks. Nothing here presses the chip's timing.
- One programmer per protocol, ten protocols, one seed.
- The reviewer was one GPT session lasting two minutes. All five receivers
  use the signal length given to the host to mark the end of the signal;
  it cleared that.
- GPT sessions' reads were audited, not blocked.
- Claude wrote the envelope, templates, prompts and task sheet rules, and
  the bench that writes the record the judge reads.
- Simulation: model and RTL. No gate level, no board.
- Nothing here is public. The owner decides what goes to the public
  repository.
