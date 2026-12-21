# Plain-PIO arm: the invented protocols on a PIO-equivalent subset: pre-registration

This file was pushed to branch `plain-pio` of the private repository
`pemu-builds` before any programmer session started. That push is the seal.
Any later change goes in [ABLATION-PIO-DEVIATIONS.md](ABLATION-PIO-DEVIATIONS.md),
never into this file. Where this file is silent (sandboxes, the judging
tool, the host rule), [ABLATION-PREREG.md](ABLATION-PREREG.md),
[INVENTED-PREREG.md](INVENTED-PREREG.md) and
[SQUISH-PREREG.md](SQUISH-PREREG.md) hold.

## The question

The ablation study ([ABLATION-RESULTS.md](ABLATION-RESULTS.md)) switched
off the five "Beyond PIO" features and 20 of 20 hand-ins still worked. Its
report said why that is not a baseline: the hand-ins leaned on what stayed
on (`skip` in all 20, add in 19, pages in 15, TIME in 8, edge waits in 7,
`wake` in 6, the multiply unit in 8, up to 1,479 instruction words). A
reviewer asked for the baseline itself: "same agents, a stock pin engine".

So: **with Chronium cut down to what one RP2040 PIO state machine has, and
32 instruction words per engine, how many of the same ten tasks can fresh
agents still program, under the same judge?**

This file predicts the answer before any agent runs. The result is
published whichever way it comes out.

## The subset

The reference is the PIO of the RP2040 (datasheet chapter 3, "PIO"): the
nine instructions JMP, WAIT, IN, OUT, PUSH, PULL, MOV, IRQ, SET; X, Y, ISR,
OSR; two 4-word FIFOs; side-set, delay, wrap, clock divider; 32 instruction
words. Written from knowledge of the datasheet, not from a copy.

"Unavailable" is mechanical, as in the ablation study.
[ablation-pio/piorule.py](ablation-pio/piorule.py) holds the whole rule. It
reads every word a hand-in writes into instruction memory and every host
register access, through a recorder set on the judge's one bench object.
The assembler, the model, the benches, the judge, the RTL and every
earlier round's tools are not changed; a hand-in that touches anything
outside the subset is failed. What the programmers are told is
[ablation-pio/PLAINPIO.md](ablation-pio/PLAINPIO.md).

### Every mapping decision

| Chronium | RP2040 PIO | Decision |
|---|---|---|
| `jmp`, eight conditions (always, `!x`, `x--`, `!y`, `y--`, `x!=y`, `pin`, `!osre`) | the same eight | **kept** |
| second JMP opcode (110), targets 32-63 | opcode 110 is IRQ | **off** (P) |
| `wait gpio`, `wait pin` | the same | **kept** |
| `wait flag n` (polarity 1 clears the flag) | `wait irq n` (polarity 1 clears it) | **kept**: the event flags stand for the IRQ flags |
| `wait ... edge`, `wait any edge` | none | **off** (E) |
| `wait ... timeout`, the trap | none | **off** (T) |
| `in` from pins, x, y, null, isr, osr | the same six | **kept** |
| `in crc`, `in time` | none | **off** (C, I) |
| `out` to pins, x, y, null, pindirs, pc, isr | the same seven | **kept** |
| `out` destination 7 (discards) | `out exec` | **off** (N): no counterpart either way |
| `push` / `pull`, iffull / ifempty, block | the same | **kept** |
| `mput` / `mget` (multiply unit) | none | **off** (M), with MAC_CTRL |
| `mov` to pins, x, y, pc, isr, osr; from pins, x, y, null, isr, osr; plain, `~`, `::` | the same | **kept** |
| `mov pindirs, ...` | not in the RP2040's PIO (added in the RP2350's) | **off** (N) |
| `mov` op 3: `late`, `x + src`, `crc swap` | none | **off** (H, A, C) |
| `mov` to or from `crc`; from `time` | none (PIO has `exec` and `status` in those places) | **off** (C, I) |
| `set` pins, x, y, pindirs, 5-bit value | the same | **kept** |
| `set flag, n` / `clr flag, n` (SET destination 3) | `irq set n` / `irq clear n` | **kept** |
| `skip`, `wake`, `page` (SET destinations 6, 5, 7) | none | **off** (S, W, P) |
| side-set (up to 3 bits), delay, wrap window, integer clock divider | side-set (up to 5), delay, wrap, 16.8 divider | **kept** |
| autopush / autopull with thresholds, shift directions | the same | **kept** |
| 8 event flags, host-readable and host-writable | 8 IRQ flags, host-readable, host-writable (IRQ, IRQ_FORCE) | **kept** |
| three engines | four state machines in a block | **kept**: all three may be used |
| 512 words per engine in 8 pages, ORIGIN | 32 words shared by a block's four state machines | **32 words per engine**, words 0-31 of page 0, ORIGIN 0, wrap points inside (Z, P). See "The 32 words" |
| host may rewrite instruction memory at any time | so may the RP2040's processor | **one load per engine, before its first enable** (Z). Harsher than PIO: swapping programs between phases would be a way round the 32 words |
| host writes X, Y | the processor can set X, Y by executing an instruction on the state machine (SMx_INSTR) | **kept** |
| host reads X, Y, ISR, OSR, TIME | no register readback | **off** (N, I) |
| host reads STATUS (FIFO levels, stalled, overflow bits), PC | FLEVEL, FSTAT, FDEBUG, SMx_ADDR | **kept** |
| enable, restart, flush | SM_ENABLE, SM_RESTART, FIFO clear | **kept** |
| STEP pulse | none | **off** (N) |
| loopback mode | none as a mode; on an RP2040 a state machine reads any pad, also one that another drives | **kept**: the nearest thing to that |
| `PINCFG.DIFF` (differential pair mirror) | none | **off** (N) |
| CRC unit, line decoder, half-clock edges, packet RAM and DMA | none in the PIO block | **off** (C, L, H, R), as the ablation study |
| TIME register | none | **off** (I) |

Letters are the rule's: T wait timeouts, C CRC unit, L line decoder, H
half-clock edges, R packet RAM and DMA (the ablation study's five); S skip,
W wake, A add, I TIME, E edge waits, M multiply unit, P pages, Z program
size, N other.

### What PIO has that Chronium lacks

The subset is weaker than a real PIO state machine in these places.
Nothing can be done about them without changing the chip, so a failure may
come from one of them and not from a missing Chronium feature. The
programmers are asked what stopped them.

- **32-bit registers.** PIO's X, Y, ISR, OSR and FIFO words are 32 bits;
  Chronium's are 16. A counted loop reaches 65,536, not 4 billion, and the
  FIFOs hold half as many bits.
- **`exec`**: `out exec`, `mov exec` and instructions injected by the
  processor (SMx_INSTR). Chronium has none; the host can only write X and Y.
- **`mov x, status`**: all ones or zeros from a FIFO level. Chronium tests
  FIFO levels with `skip`, which is off here. (`pull noblock`, which copies
  X to OSR on an empty FIFO, is in both.)
- **`irq wait`** (set a flag and wait until it is cleared) as one
  instruction, and flag numbers relative to the state machine. Here it is
  `set flag` then `wait 0 flag`: two words.
- **A fourth state machine**, and a second PIO block (8 state machines, 2
  x 32 words on an RP2040).
- **FIFO join** (one 8-word FIFO in one direction).
- Side-set of up to 5 bits and optional side-set; the fractional clock
  divider; the input synchroniser bypass; 30 pins; a 125-133 MHz clock.
- **The system around it.** An RP2040 has a processor that reaches the PIO
  registers in a few clock cycles, interrupts, and DMA channels that move
  FIFO words to and from memory with no processor work. Here the host
  reaches the chip over SPI at about 220 clocks an access.

### The 32 words

A stock PIO block has one 32-word memory shared by its state machines.
This arm gives **each engine 32 words** (96 in all), because Chronium's
engines have separate memories and the question put to the owner was "cap
programs at 32 words". That is more generous than one RP2040 block (and
than the RP2040's two blocks, 64 words, which also do not share flags).
Each hand-in's total is recorded, and the results say which hand-ins would
also fit one shared block (32 words in total; a word written to several
engines by one write counts once). That count is outside the verdict.

### What the host may do

The host stands where the RP2040's processor and DMA would stand. It may:
load each program once, configure and start the engines, write X and Y,
push message words into a TX FIFO and take words from an RX FIFO, read
STATUS and PC, read and write the event flags, and wait. All of that is
under the task sheet's host rule, unchanged: its limits on host reads and
writes, its banned pin registers, and its line between collecting words
and doing the protocol's work. Moving words between the host and a FIFO is
what a DMA channel does on an RP2040 and is not host help. Computing on
them is host help exactly where the earlier rounds said so (the reviewer's
definition, [ablation-pio/prompt_reviewer.txt](ablation-pio/prompt_reviewer.txt)).

On a real RP2040 the usual design gives the bit timing to PIO and the
framing and checks to the processor. Under the task sheets that is "pass
with host help", not a pass. This arm keeps that line, so its **pass** is
comparable with the earlier rounds, and reports hand-ins that work with
host help as their own grade, so the PIO-plus-processor design is visible
too. PLAINPIO.md tells the programmers to aim for a full pass first, then
for a declared host-help hand-in, then to say "does not fit".

## Step 1, done before this seal: what the existing hand-ins use

No agent and no new hand-in. The 20 full-feature hand-ins of the ten tasks
and the 20 ablation hand-ins were run once each on the model at their own
round's seed with the recorder on
([ablation-pio/static/USAGE.md](ablation-pio/static/USAGE.md)). All 40
still pass, so the recorder changes nothing, and all 40 are failed by the
rule.

| hand-ins | S | W | A | I | E | M | P | Z | N | any of the five | clean |
|---|---|---|---|---|---|---|---|---|---|---|---|
| full-feature, 20 | 18 | 5 | 18 | 8 | 7 | 7 | 19 | 19 | 0 | 20 | 0 |
| ablation, 20 | 20 | 6 | 19 | 8 | 7 | 8 | 18 | 18 | 0 | 0 | 0 |

The smallest existing program sets are the SQUISH send hand-ins (27 to 37
words on one engine); every other hand-in loads more than 32 words on some
engine. The rule's self-test (an organiser-written 7-word program inside
the subset comes out clean through the standard bench calls; one word of
each banned kind is flagged) is in
[ablation-pio/static/selftest.txt](ablation-pio/static/selftest.txt).

Use is not need. Step 2 tests need.

## Step 2: the experiment

### Sample

The ablation study's ten tasks, for a paired comparison: receive f07b,
f13b, f06a, f04a; send f14b, f11b, f10b, f04b; SQUISH send and receive.
No new draw (the eight were drawn by drand round 35004212). The task
sheets are byte copies. Every task is programmed twice, by one fresh
Claude session and one fresh GPT session: **20 sessions**.

### Programmers

As the ablation study: `claude -p` with `claude-opus-5-5` in the macOS
sandbox with reads denied outside its folder, and Codex CLI with
`gpt-6.3-astra` at effort high (`codex exec` in its workspace-write
sandbox; reads are audited, not blocked). Two queues, one session each at
a time (Claude in one, GPT in the other), each in the sample's order, so
at most two sessions run at once. No session starts while the Mac's
1-minute load average is above 12. Up to two "Continue." resumes after a
harness fault, nothing else resumed.

**Time limit: 90 minutes a session** (the ablation study allowed three
hours; its longest session took 56 minutes). The limit is new, to bound
this arm's cost, and it is not told to the programmers, as the three-hour
limit was not. A session that runs out is judged on what is in its folder.

Each programmer sees what an ablation programmer saw, with `PLAINPIO.md`,
the rule and its checking tool in place of the ablation study's. The
prompt is the invented round's with one added paragraph
([ablation-pio/prompt_insert.txt](ablation-pio/prompt_insert.txt)).
Programmers are blind and their first hand-in counts. They see no earlier
hand-in, no reference decoder and nothing of the project.

### Review

One fresh GPT session reads every hand-in for host help (and says which
work the host does), for breaches, and for ways round the rule
([ablation-pio/prompt_reviewer.txt](ablation-pio/prompt_reviewer.txt)).
A session that only read the output files of its own background tasks is
not a breach (the invented round's precedent; the ablation study voided
one hand-in for it by the letter of its own pre-registration). The
organiser checks such a line against the audit.

### Judging

**Seed.** A fresh one: the drand quicknet round at the first multiple of
15 minutes that is at least 30 minutes after the hand-ins and the review
are pushed; two relays must agree. A task's two hand-ins get
`random.Random("<task>-pio:<seed>")`.

**Verdict of a hand-in**, all of:

1. the earlier rounds' judge (`stranger/invented/invjudge.py`, unchanged)
   on the Python model, with the task sheet's host rule;
2. the rule finds nothing outside the subset in that run;
3. the same on the RTL under Verilator, every host access over SPI, the
   model in lockstep (`test/wire_rtl.py`, unchanged), with the rule applied
   to that run as well. `src/` and the model must equal the lock commit
   `05ab6850`. Only hand-ins that pass 1 and 2 are rerun. The RTL runs on
   the home runner if it is free and a run can be started there without
   changing the private repository's main branch; otherwise on this Mac,
   one simulation at a time.

For receive, the run at each timing corner is reported outside the verdict.
No gate-level run.

| Grade of a hand-in | Meaning |
|---|---|
| **pass plain** | passes 1, 2 and 3; the reviewer finds no host help and no way round |
| works with host help | passes 1, 2 and 3; the reviewer finds the host doing protocol work |
| works, breaks the rule | the judge passes it, but it uses something outside the subset |
| fail | anything else: wrong messages, the host rule, an RTL fail, a crash, a time-out with nothing that works, no hand-in, an honest "does not fit" |
| void | a breach (not counting a session's own task output) |

| Result for a task | Meaning |
|---|---|
| passed plain | at least one vendor's hand-in is "pass plain" |
| works only with host help | no "pass plain"; at least one "works with host help" |
| failed | neither |

A fail means two fresh agents, one blind try each, did not do it on the
subset. It is evidence that the task needs something outside it, not
proof. Which feature a failed hand-in needed is knowable only from what
its programmer wrote in NOTES.md (PLAINPIO.md asks for it) and, for a
hand-in that works but breaks the rule, from the rule's findings. The
results will say which of the two each statement rests on.

### Controls

- Before the seal: the rule on the 40 existing hand-ins and the self-test
  (above).
- At the judged seed, on the plain-PIO arm's own messages
  (`"<task>-pio:<seed>"`): the 20 full-feature and the 20 ablation
  hand-ins. Each must pass the judge and be failed by the rule. This also
  puts the three arms on the same messages.
- There is no earlier hand-in inside the subset, so there is no
  agent-written positive control. The self-test is the only one.
- The judge's own controls (broken signals, damaged captures) ran in the
  invented and SQUISH rounds on these decoders and are not repeated.

## Predictions

Of the ten tasks, nine carry a check byte or an error-correcting code that
the firmware must compute (CRC-8 in four of them); SQUISH has none.

| Quantity | Prediction | Range |
|---|---|---|
| Invented send hand-ins graded "pass plain" (of 8) | 0 | 0 to 2 |
| Invented receive hand-ins graded "pass plain" (of 8) | 0 | 0 to 1 |
| SQUISH send "pass plain" (of 2) | 1 | 0 to 2 |
| SQUISH receive "pass plain" (of 2) | 0 | 0 to 1 |
| Tasks "passed plain" (of 10) | 1 | 0 to 3 |
| Hand-ins graded "works with host help" (of 20) | 6 | 2 to 12 |
| Tasks that at least work with host help (of 10, "passed plain" included) | 6 | 3 to 9 |
| Hand-ins that work but break the rule (of 20) | 1 | 0 to 4 |
| Hand-ins that claim "does not fit" (of 20) | 6 | 2 to 14 |
| Hand-ins that pass 1 and 2 on the model and fail on the RTL | 0 | 0 to 2 |
| Hand-ins that would fit one shared 32-word block, among those that work | 1 | 0 to 4 |
| Controls | all 40 pass the judge and are failed by the rule | no exception |
| RTL against the model | identical in every run | no exception |

Reasoning. Without add, `skip` and any exclusive-or, a check can only be
computed by branching on single bits with `jmp pin`, `jmp !x`, `x--` and
`out pc`, and a CRC-8 does not fit in 32 words that way, perhaps not in
96. So I expect almost no full pass on the nine tasks with a check, and
the ablation study's pattern (computing the check on a spare engine) to be
closed. SQUISH needs "one unit longer or shorter than the last symbol",
which `x--` and `~` can do when sending; receiving needs a width compared
with the last one without TIME or `x<y`, which I expect to be too much for
32 words. With the host doing the check, send is mostly symbol timing and
should fit for the simpler line codes; receive needs the silence that ends
a message timed by a counted loop and its symbols classified by loops, and
the host must drain a 4-word FIFO in step, so I expect fewer. The
ablation study's organiser predicted failures that did not happen (4 of 11
predictions missed, all pessimistic). I have taken that into account and
still expect a large drop.

## What is published

This file, the deviations log, the rule, the step-1 table, the task
sheets, every hand-in with its NOTES.md, the readable transcripts and
audits, the review, the verdicts and the results, whatever they are.
Codex's own session logs (encrypted reasoning) stay private. Everything is
in the private repository until the owner reads the result.

## Limits

- **Not a real RP2040.** It is Chronium with everything PIO lacks switched
  off. Where PIO has more (32-bit registers, `exec`, `mov status`, a
  processor a few cycles away, DMA), the subset is weaker than PIO, and a
  failure may come from that. Where the arm is more generous (32 words per
  engine, not per block), a pass may not carry over to one PIO block.
- **Twelve features change at once.** The arm cannot say which one a
  failure needed, except by the programmer's own account.
- **The host rule is the chip's, not PIO's.** A PIO design normally leans
  on its processor. Here that is a lower grade.
- **A sample**: 8 of the 29 protocols in question, plus SQUISH. One blind
  try per vendor. A fail is not proof of need.
- **Rejecting, not removing.** The features stay in the model; a hand-in
  that uses one fails. A hand-in cannot use one unseen unless it reaches
  past the host API, which the reviewer checks.
- The manual is today's (public `main` as on the `ablation` branch); it
  describes the full chip, and PLAINPIO.md overrides it. The programmers
  must unlearn most of the manual, which may cost them.
- A 90-minute limit, where the ablation study allowed three hours.
- Simulation only: model and RTL. No gates, no board.
- The same organiser (Claude) wrote the rule, the harness and this file,
  and read the ablation study's hand-ins and results before writing the
  predictions.
