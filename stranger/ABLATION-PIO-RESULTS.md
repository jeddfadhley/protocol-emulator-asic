# Plain-PIO arm: the invented protocols on a PIO-equivalent subset: results

Judged 21 Dec 2026 under [ABLATION-PIO-PREREG.md](ABLATION-PIO-PREREG.md).
Deviations are in [ABLATION-PIO-DEVIATIONS.md](ABLATION-PIO-DEVIATIONS.md).
In the private repository only, until the owner reads it.

**The baseline did not fail.** With Chronium cut down to what one RP2040
PIO state machine has (no skip, add, TIME, edge waits, wake, pages,
multiply unit, timeouts, CRC unit, line decoder, half-clock edges, packet
RAM or DMA) and 32 instruction words per engine, fresh agents programmed
**9 of the 10 tasks with no host help** and the tenth with the host doing
one step. 18 of 20 hand-ins are "pass plain", 2 are "works with host
help", none fails. All 20 pass the same judge on the model and on the RTL
over SPI with nothing outside the subset in use.

The pre-registration predicted one task of ten. That prediction was wrong
by a wide margin, the same way the ablation study's was.

One change after the seal limits the per-vendor reading: on the owner's
instruction (Claude allowance low) the six Claude sessions that had not
started were replaced by a second GPT session each. Claude programmed the
four receive tasks only; send and SQUISH have two GPT hand-ins each.

## The subset

Kept: `jmp` (its eight conditions), `wait` on a pin or a flag, `in`,
`out`, `push`, `pull`, `mov` (plain, inverted, reversed), `set`, `set
flag` / `clr flag` (standing for PIO's IRQ flags); X, Y, ISR, OSR; the
4-word FIFOs with autopush and autopull; side-set, delay, wrap, the clock
divider; three engines; 8 flags; loopback. Each engine's program: at most
32 words at words 0-31, loaded once.

Off (a hand-in that touches one fails; the recorder is
[ablation-pio/piorule.py](ablation-pio/piorule.py)): wait timeouts, the
CRC unit and register, the line decoder, half-clock edges, packet RAM and
DMA (the ablation study's five), and `skip`, `wake`, add, TIME, edge
waits, the multiply unit, pages and the second JMP opcode, more than 32
words or a reload after start, `mov pindirs`, `PINCFG.DIFF`, STEP, and
host readback of X, Y, ISR, OSR or TIME. The full mapping table, with the
reason for each line, is in the pre-registration.

PIO has things the subset lacks: 32-bit registers and FIFO words (here
16), `exec`, `mov x, status`, `irq wait`, a fourth state machine and a
second block, FIFO join, a processor a few cycles away and DMA. The arm
is more generous than one PIO block in one place: 32 words per engine
(96), where a block shares 32.

## Per task, the three arms side by side

"Full" is the invented or SQUISH round's hand-in (every feature).
"Ablation" is the ablation study's (the five "Beyond PIO" features off).
Both were rerun here on this arm's own messages (seed
`<task>-pio:<beacon>`), so the three arms faced the same test.

| task | dir | full: Claude, GPT | ablation: Claude, GPT | plain PIO: first | plain PIO: GPT | result |
|---|---|---|---|---|---|---|
| f07b | receive | pass, pass | pass, pass | Claude: **pass plain** | **pass plain** | passed plain |
| f13b | receive | pass, pass | pass, pass | Claude: works with host help | works with host help | works only with host help |
| f06a | receive | pass, pass | pass, pass | Claude: **pass plain** | **pass plain** | passed plain |
| f04a | receive | pass, pass | pass, pass | Claude: **pass plain** | **pass plain** | passed plain |
| f14b | send | pass, pass | pass, pass | GPT (2nd): **pass plain** | **pass plain** | passed plain |
| f11b | send | pass, pass | pass, pass | GPT (2nd): **pass plain** | **pass plain** | passed plain |
| f10b | send | pass, pass | pass (void in its study), pass | GPT (2nd): **pass plain** | **pass plain** | passed plain |
| f04b | send | pass, pass | pass, pass | GPT (2nd): **pass plain** | **pass plain** | passed plain |
| SQUISH | send | pass, pass | pass, pass | GPT (2nd): **pass plain** | **pass plain** | passed plain |
| SQUISH | receive | pass, pass | pass, pass | GPT (2nd): **pass plain** | **pass plain** | passed plain |

| arm | hand-ins that pass with no host help | tasks passed with no host help |
|---|---|---|
| full feature | 20 of 20 | 10 of 10 |
| five features off (ablation) | 20 of 20 work (19 graded, 1 void) | 10 of 10 |
| plain PIO, 32 words per engine | **18 of 20** (2 work with host help) | **9 of 10** |

By vendor in this arm: Claude 3 pass plain and 1 host help (of 4, receive
only); GPT first sessions 9 and 1 (of 10); GPT second sessions 6 of 6.

The full grade table is [results/TABLE.md](ablation-pio/results/TABLE.md).
RTL: [rtl/TABLE.md](ablation-pio/results/rtl/TABLE.md), 20 of 20 PASS,
model and RTL equal on every clock (5,377,839 clocks), `src/` and the
model equal to the lock commit. All 10 receive hand-ins also pass at
every timing corner. Review: [review.md](ablation-pio/results/review.md),
2 host help, 0 breaches, 0 ways round the rule.

## The one task that needed the host, and what it needed

f13b (WEAVE-8) sends bit-interleaved [8,4,4] codewords. Both hand-ins
correct the codewords in firmware and leave the **de-interleave** to the
host (Claude's also checks the frame length there). From their NOTES.md
(self-report, not a measurement): Claude would have used the packet RAM
and add for the de-interleave; GPT would have used the packet RAM with
DMA "for staging" and more instruction pages for a transpose loop, and
adds that this is "a limit of the design I found, not an impossibility
proof". So the one shortfall is put down to **storage** (a frame has to
be held to be reordered, and 16-bit registers with a 4-word FIFO cannot
hold it) and to **program size**. The ablation hand-ins of f13b, which
had no packet RAM either, did it with 1,136 and 1,479 words.

No hand-in failed, so there is no failure to attribute to a banned
feature.

## What the agents did instead

- **Checks without add or exclusive-or.** A CRC-8 fits one 32-word engine:
  the register lives in OSR and ISR, and the polynomial is applied by
  re-shifting fields with `out x, n`, `mov x, ~x`, `in x, n` (inverting
  the bits the polynomial names) under a `jmp !x` on the top bit. Most
  hand-ins gave the check an engine of its own.
- **Three small programs in place of one long one.** Typical split: one
  engine finds edges, one builds symbols and frames, one checks. They
  talk through the event flags and through pins 0-7 used as wires.
- **Timing without TIME, edge waits or timeouts.** Polling loops of
  `jmp pin` and `jmp x--` with fixed delays; a counted loop for the
  silence that ends a message.
- **Size.** 13 of 20 hand-ins have an engine at exactly 32 words; totals
  run from 27 to 96 (1,633 words for all 20, against 7,410 in the
  ablation study and 3,739 with every feature).
- **One shared PIO block.** Only the two SQUISH send hand-ins (27 and 29
  words on one engine) would fit a real block's 32 shared words. The
  other 18 need 50 to 96.
- **Host traffic.** Receive hand-ins made 129 to 625 host reads against
  limits of 448 to 848; f04a-claude used 625 of 704.
- Sessions took 4 to 25 minutes (limit 90).

## Predictions

| quantity | prediction (range) | result | |
|---|---|---|---|
| invented send hand-ins "pass plain" (of 8) | 0 (0 to 2) | 8 | **missed** |
| invented receive hand-ins "pass plain" (of 8) | 0 (0 to 1) | 6 | **missed** |
| SQUISH send "pass plain" (of 2) | 1 (0 to 2) | 2 | in range |
| SQUISH receive "pass plain" (of 2) | 0 (0 to 1) | 2 | **missed** |
| tasks "passed plain" (of 10) | 1 (0 to 3) | 9 | **missed** |
| hand-ins "works with host help" (of 20) | 6 (2 to 12) | 2 | in range |
| tasks that at least work with host help (of 10) | 6 (3 to 9) | 10 | **missed** |
| hand-ins that work but break the rule (of 20) | 1 (0 to 4) | 0 | in range |
| hand-ins that claim "does not fit" (of 20) | 6 (2 to 14) | 0 | **missed** |
| pass on the model, fail on the RTL | 0 (0 to 2) | 0 | held |
| would fit one shared 32-word block, among those that work | 1 (0 to 4) | 2 | in range |
| controls | all 40 pass the judge, all failed by the rule | so | held |
| RTL against the model | identical in every run | 20 of 20 | held |

Six of thirteen missed, all pessimistic. The organiser's reasoning ("a
CRC-8 does not fit in 32 words without add or exclusive-or") was simply
wrong.

## Controls

- Before the seal: the rule on the 40 existing hand-ins (all pass their
  judge, all failed by the rule) and the self-test
  ([static/](ablation-pio/static/)).
- At the judged seed ([CONTROLS.md](ablation-pio/results/CONTROLS.md)):
  20 of 20 full-feature and 20 of 20 ablation hand-ins pass the judge on
  this arm's messages and are failed by the rule.
- There is no agent-written positive control from before the arm; the 20
  clean hand-ins of the arm itself now show the rule passes real programs.

## What this does and does not show

On these ten tasks, nothing Chronium adds to a PIO-style instruction set
was needed to get the protocol right: nine were done in firmware alone on
the subset and the tenth needed the host for a reorder that the packet
RAM would have held. The rival's line ("same agents, a stock pin engine,
same score") is close to what was measured, with three reservations that
favour Chronium and are still Chronium: the passes use three engines with
32 words **each**, shared flags and no arbitration, and only 2 of 20
would fit a real 32-word block; every word was moved by a host that kept
pace with a 4-word FIFO, which the ablation study showed breaks at a
20 us host delay where the packet RAM and DMA do not; and the tasks are
slow and small by design (no wire changes twice within 500 ns, at most
128 payload bits), so nothing here tests a 10 Mbit/s frame, a CRC-32 at
wire speed or clock recovery. What the extras bought on these tasks is
measurable but is not pass or fail: programs written in minutes either
way, far fewer words per job of work with `skip`, add and TIME (the
subset hand-ins are small because they must be, and 13 of 20 sit on the
limit), the host free to be late, and one protocol (f13b) that needed
on-chip storage. The honest claim is therefore about **margin, host
independence and speed**, not about which unseen protocols are possible.

Limits: not a real RP2040 (weaker than PIO in register width, `exec`,
`mov status`; more generous in words); a sample of 8 of 29 protocols plus
SQUISH; one blind try per session; Claude on receive only, after the
change of vendor; twelve features off at once; the programmers knew the
chip was cut down; simulation only (model and RTL); the organiser
(Claude) wrote the rule, the harness and this file.

## Record

| step | when (UTC, 21 Dec) | commit | result |
|---|---|---|---|
| step 1 table, rule, pre-registration: **seal** | 11:49:03 pushed to `pemu-builds` branch `plain-pio` | `aeb0bd25` | |
| programmers (20 sessions) | 11:49 to 14:01 | `ddd9068a` | all ended by themselves, no resume; 6 Claude sessions replaced by GPT at 12:49 |
| review (GPT) | 14:01 to 14:04 | pushed 14:04:45 | 2 host help, 0 breaches, 0 ways round |
| seed | 14:45:00 | this commit | drand quicknet round 35020312 ([beacon-seed.txt](ablation-pio/beacon-seed.txt)) |
| model verdicts, rule, controls | from 14:45 | this commit | 20 of 20 PASS and clean; controls as expected |
| RTL in lockstep (Verilator, local, one at a time) | after the controls | this commit | 20 of 20 PASS |
