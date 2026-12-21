# Ablation: the invented protocols without the "Beyond PIO" features: results

Judged 21 Dec 2026 under [ABLATION-PREREG.md](ABLATION-PREREG.md). Deviations
are in [ABLATION-DEVIATIONS.md](ABLATION-DEVIATIONS.md). In the private
repository only, until the owner reads it.

**None of the sampled protocols needed a "Beyond PIO" feature.** With wait
timeouts, the CRC unit, the line decoder, half-clock edges and the packet
RAM with DMA all declared unavailable, fresh Claude and GPT agents
programmed all 8 sampled invented protocols (4 receive, 4 send) and SQUISH
in both directions. All 20 hand-ins pass the same judge on the model and on
the RTL over SPI, with no use of any of the five features and no host help.
One of the 20 is graded void on a reviewer's breach line (below); its
protocol passes on the other vendor's hand-in.

The pre-registration predicted that most receive hand-ins would fail. That
prediction was wrong.

## What the question was

A reviewer said the invented-round scores (27 of 30, 23 of 30) measure the
agents, not the chip, and asked for a baseline: switch the "Beyond PIO"
features off and publish how many protocols need one. This is that table.

## Step 1: which earlier hand-ins use a feature (no agents)

From the assembled programs and from one recorded model run of each of the
64 earlier hand-ins ([static](ablation/static/STATIC.md),
[recorded](ablation/static/DYNAMIC.md)):

| | hand-ins | wait timeouts | CRC unit | line decoder | half-clock edges | packet RAM + DMA | none |
|---|---|---|---|---|---|---|---|
| invented, receive | 30 | 30 | 30 | 5 | 0 | 30 | 0 |
| invented, send | 30 | 0 | 29 | 0 | 0 | 24 | 1 |
| SQUISH | 4 | 2 | 3 | 0 | 0 | 4 | 0 |

Given the features, the agents used them almost everywhere: 63 of 64
hand-ins use at least one. Of the 62 that use the CRC unit, 35 feed it (a
checksum or parity) and 27 only use its register as a spare register. No
hand-in uses a half-clock edge. One hand-in, GPT's f12a, uses none.

Use is not need. Step 2 tested need.

## Step 2: the experiment

A protocol was in question when no earlier hand-in of it ran clean: 29 of
the 30 invented protocols and both SQUISH tasks. A public random draw (drand
round 35004212) took 4 receive and 4 send protocols from the 29. Each, and
SQUISH in both directions, was programmed again by one fresh Claude session
and one fresh GPT session, blind, one try, with
[ABLATION.md](ablation/ABLATION.md) declaring the five features unavailable.
A study-only recorder failed any hand-in that touched one
([features.py](ablation/features.py)).

### Per protocol

| protocol | family | dir | Claude | GPT | result |
|---|---|---|---|---|---|
| f07b | clockless two-wire | receive | pass without | pass without | **passed without** |
| f13b | error-correcting on the wire | receive | pass without | pass without | **passed without** |
| f06a | clock and data, new clocking | receive | pass without | pass without | **passed without** |
| f04a | framing with stuffing | receive | pass without | pass without | **passed without** |
| f14b | gap semantics | send | pass without | pass without | **passed without** |
| f11b | announced rate | send | pass without | pass without | **passed without** |
| f10b | multi-wire state | send | void (works) | pass without | **passed without** |
| f04b | framing with stuffing | send | pass without | pass without | **passed without** |
| SQUISH | owner-invented | send | pass without | pass without | **passed without** |
| SQUISH | owner-invented | receive | pass without | pass without | **passed without** |
| f12a | time-slotted channels | send | - | earlier hand-in uses none | **passed without** (no new session) |
| the other 21 | | 11 receive, 10 send | | | not sampled |

So, of the 30 invented protocols: **9 shown to need none of the five
features, 0 shown to need one, 21 not tested.** A sample of 8 with no
failure still allows a few among the 29: by the hypergeometric count, up to
about 7 (95 %, ignoring the split by direction).

The full grade table is [results/TABLE.md](ablation/results/TABLE.md).
Model verdicts: [model-verdicts.txt](ablation/results/model-verdicts.txt).
RTL: [rtl/TABLE.md](ablation/results/rtl/TABLE.md), 20 of 20 PASS, the
model and the RTL equal on every clock (4,800,593 clocks), `src/` and the
model equal to the lock commit. All 10 receive hand-ins also pass at every
timing corner. Review: [review.md](ablation/results/review.md), 0 host
help, 0 ways round the rule, 1 breach line.

### The void

`BREACH f10b-claude FOUND`: the session read the output file of its own
background task, in a temp folder outside its sandbox. The invented round's
reviewer saw the same in six sessions and called it no breach. As decided
before the seed, the table follows the letter: void. Under the invented
round's precedent it would be "pass without" (it passes the model, the rule
and the RTL). f10b passes on GPT's hand-in either way.

## What the agents did instead

From each hand-in's NOTES.md:

- **Packet RAM and DMA** (every hand-in would have used them). Messages go
  through the engine's 4-word FIFO, packed two bytes to a word, and the host
  reads or writes in step with the signal. Lookup tables became code:
  jump tables entered with `out pc` across instruction pages.
- **Wait timeouts** (every receiver). A second engine, or a counted
  `jmp pin` loop, times the silence.
- **CRC unit.** The checksum is computed bit by bit with `skip`, complement
  and add, often on an engine of its own. Where the CRC was only a spare
  register, the multiply unit's accumulator or the event flags took its
  place.
- **Line decoder, half-clock edges.** Nobody missed them.

It cost program size and host traffic, not passes:

| | with the features (earlier hand-ins) | without (ablation hand-ins) |
|---|---|---|
| instruction words loaded, 20 hand-ins | 3,739 | 7,410 |
| largest program set | 512 words | 1,479 words (f13b, GPT) |
| host reads while receiving, 10 hand-ins | 66 to 109 | 157 to 348 (limits 484 to 876) |
| session time, median | - | 14 minutes (longest 56) |

(The two columns ran at different seeds, so the read counts compare sizes
of the same order, not the same messages.)

## Predictions

| quantity | prediction (range) | result | |
|---|---|---|---|
| send hand-ins "pass without" (of 8) | 6 (3 to 8) | 7 (8 work; 1 void) | in range |
| receive hand-ins "pass without" (of 8) | 2 (0 to 5) | 8 | **missed** |
| send protocols "passed without" (of 4) | 4 (2 to 4) | 4 | held |
| receive protocols "passed without" (of 4) | 1 (0 to 3) | 4 | **missed** |
| protocols "failed without" (of 8) | 3 (1 to 5) | 0 | **missed** |
| SQUISH send "pass without" (of 2) | 2 (1 to 2) | 2 | held |
| SQUISH receive "pass without" (of 2) | 0 (0 to 1) | 2 | **missed** |
| hand-ins that work but break the rule (of 20) | 1 (0 to 3) | 0 | in range |
| receive hand-ins that pass the model and fail the RTL (of 10) | 1 (0 to 4) | 0 | in range |
| rule controls | all as expected | all as expected (4 flagged, 1 clean) | held |
| RTL against the model | identical in every run | identical in 20 of 20 | held |

Four of eleven missed, all the same way: the organiser expected receive to
break without timeouts, tables and DMA. It did not.

## Controls

- The rule on the 64 earlier hand-ins: 63 flagged, 1 clean, all 64 verdicts
  unchanged by the recorder.
- At the judged seed ([controls.txt](ablation/results/controls.txt)): four
  earlier hand-ins that use a feature pass the judge and are failed by the
  rule; f12a-gpt passes both.

## What this does and does not show

- **For these protocols the five "Beyond PIO" features are conveniences,
  not necessities.** The table the reviewer asked for reads "0 of 8 need an
  extension". It does not support a claim that the four rows are what makes
  unseen protocols possible.
- **It is not a stock-PIO result.** The ablation hand-ins lean on what was
  left on: `skip` in all 20, add in 19, pages in 15, TIME in 8, edge
  waits in 7, `wake` in 6, the multiply unit's arithmetic in 8, up to
  three engines, and 27 to 1,479 instruction words (a stock PIO
  block shares 32). Whether the protocols survive without *those* was not
  tested. That would be the baseline that answers "same agents on a stock
  pin engine".
- **The invented protocols are slow and small by design** (no wire changes
  twice within 500 ns, at most 128 payload bits, one direction). The
  features exist for other cases: a 10 Mbit/s frame that cannot wait for
  the host, a CRC-32 at wire speed, clock recovery. Nothing here tests
  those.
- **Without DMA the host must keep up.** Several hand-ins say so: the host
  must read or refill a 4-word FIFO every 700 to 1,100 clocks (14 to 22 us).
  The judge's host and the RTL's SPI host do. See the exploratory run below.
- A sample: 8 of 29, plus SQUISH and f12a. One blind try per vendor, and
  every try passed, so "a better programmer might manage" does not apply.
- Simulation only (model and RTL). The programmers knew features were off.
  The manual was today's, not the 15 December one. The organiser (Claude)
  wrote the rule, the harness and this file.

## Exploratory: a slower host

Not pre-registered; written after the verdicts were known
([explore_host.py](ablation/explore_host.py), [table](ablation/results/explore-host.md)).
It changes no grade. The 20 ablation hand-ins and the 20 earlier hand-ins
of the same tasks (which use the features) were run on the model at the
judged seed with N idle clocks added before every host read and write.
N = 220 is about the chip's SPI port; one clock is 20 ns.

| host delay per access | with the features (earlier hand-ins) | without (ablation hand-ins) |
|---|---|---|
| 0 clocks | 20 of 20 pass | 20 of 20 pass |
| 220 clocks (4.4 us) | 20 of 20 | 20 of 20 |
| 1,000 clocks (20 us) | 20 of 20 | 7 of 20 (receive 3 of 10, send 4 of 10) |
| 5,000 clocks (100 us) | 17 of 20 | 0 of 20 |
| 20,000 clocks (400 us) | 9 of 20 | 0 of 20 |

Every fail in the "with" column is the judge's own clock limit (setup past
2,000,000 clocks, or a send capture past 16,000,000), not a wrong message.
The fails in the "without" column at 1,000 clocks are wrong or lost
messages and stretched symbols: the 4-word FIFO ran dry or overflowed.

Read with care. Neither set of hand-ins was asked to stand a slow host, and
the ablation programmers designed for the 220-clock port they were told
about. But the gap is what the notes predicted: with the packet RAM and DMA
the engine finishes a message alone, and without them the host has to keep
pace with the wire. That is the measured value of that feature on these
protocols: tolerance of host latency, about 5 to 20 times more of it.

## Record

| step | when (UTC, 21 Dec) | commit | result |
|---|---|---|---|
| step 1 tables, rule, pre-registration: **seal** | 01:05:10 pushed to `pemu-builds` branch `ablation` | `568c5ca6` | |
| draw | 01:20:00 | `0dbe6c88` | drand quicknet round 35004212; [sample.json](ablation/sample.json) |
| programmers (20 sessions) | 01:21 to 04:34 | `edc95452` | all ended by themselves, no resume |
| review (GPT) | 04:35 to 04:38 | `edc95452`, pushed 04:39:42 | 0 host help, 0 ways round, 1 breach line |
| seed | 05:15:00 | `a31101b9` | drand quicknet round 35008912 ([beacon-seed.txt](ablation/beacon-seed.txt)) |
| model verdicts, rule, controls | 05:15 to 05:18 | `a31101b9` | 20 of 20 PASS and clean |
| RTL in lockstep (Verilator, local) | 05:18 to 05:22 | `a31101b9` | 20 of 20 PASS |
| exploratory slow-host run (model) | 05:23 to 05:55 | this commit | [explore-host.md](ablation/results/explore-host.md) |
