# Coverage sweep of serial wire formats: pre-registration

This file was pushed to branch `invented` before the record sweep started.
That push is the seal. Any later change goes in
[sweep-protocols/DEVIATIONS.md](sweep-protocols/DEVIATIONS.md), never into
this file.

## What this is, and what it is not

This is **differential testing against a golden model**, used to measure
how much of a declared space of serial wire formats the instruction set
covers. A script draws thousands of random formats. A deterministic
generator writes Chronium firmware for each one. The firmware runs on the
Python model, and a declared sample also runs on the RTL. A decoder for
each family, written from the format's parameters and not from the
firmware, must recover exactly the frames that were sent.

It is not a blind test. One author wrote the generator, the decoders and
this file. It is not a protocol test either. The formats are points in a
parameter space, not protocols anyone uses. The result is a coverage
statement about the instruction set: which formats it carried, which it
could not, and why.

The script is [tools/protosweep.py](../../tools/protosweep.py).

## The firmware shape

Two engines run every variant.

- **Engine 0, the framer**, runs at full speed. It takes the frame's words
  from the TX FIFO and works out the bit stream. That covers preamble,
  sync word, start and stop bits, parity, the data in its bit order, the
  CRC from the CRC unit and bit stuffing. It hands the line coder one bit at
  a time, through pin 7 and two event flags.
- **Engine 1, the line coder**, runs one bit slot of exactly T ticks per
  bit. It reads the bit and drives the wires with the line code. A clock
  comes from side-set and a select from `set`. After a frame it returns the
  line to idle for at least four bit times.

The host pushes a frame's words, raises flag 3 and waits the frame's
nominal length. Nothing else.

## Parameter space

Variant i is drawn from `random.Random(sha256("protosweep:<beacon>:<i>"))`
by `variant()` in the script.

| Dimension | Values |
|---|---|
| Topology | async one wire (weight 2), sync two wires (clock and data), sync three wires (clock, data, active-low select) |
| Line code, one wire | NRZ, inverted NRZ, NRZI, NRZ-S, Manchester (IEEE and Thomas), FM0, FM1, RZ, three-part PWM |
| Clock modes | CPOL 0 or 1, CPHA 0 or 1 |
| Bit rate | log-uniform, 50 kbit/s to 12.5 Mbit/s |
| Framing | word (UART-like: start, data, parity, stop) for NRZ and inverted NRZ, half the time; otherwise frame |
| Word size | 5 to 16 bits |
| Words per frame | 1 to 4 |
| Bit order | LSB or MSB first |
| Parity (word framing) | none, even, odd |
| Stop bits (word framing) | 1 or 2 |
| Preamble (frame) | 0 to 16 alternating bits (one wire: at least 4), 80 % of variants |
| Sync word (frame) | none, or 4 to 8 random bits |
| CRC (frame) | 60 %: width 3 to 16, random odd polynomial, init all zeros or all ones |
| Bit stuffing (one-wire frame) | 50 %: after R equal bits s, insert not-s, R 3 to 8 |
| Idle level | 0 or 1 (RZ and PWM idle at 0) |

Each variant sends 3 frames of random words.

## Feasibility

A variant is infeasible when the generator cannot meet it. The script
decides this before any simulation, from two rules:

1. **Too fast.** The bit time must be at least 29 clocks. The framer needs
   up to 24 clocks between two bits, and the line coder's slot has a fixed
   overhead of 6 ticks. Each code also needs a minimum ticks per bit (8 for
   NRZ up to 24 for PWM).
2. **No divider.** Some (T, CLKDIV) pair must give the bit time within 1 %
   of nominal, with T at most 64 and divisible by the code's parts.

A third rule exists but should never fire. It applies when the framer
program exceeds 512 words or the line coder exceeds 64.

These limits belong to this generator's two-engine shape, not to the chip.
A one-engine NRZ transmitter runs far faster than 1.7 Mbit/s. The report
gives the infeasible region per code and the reason for each variant.

**Predicted infeasible fraction: 49 %, range 47 % to 51 %.** This was
computed from the rules alone on 20,000 variants drawn with a different
word ("prediction"). Of those, 36 % were too fast and 13 % had no divider.

## The decoders

`decode()` in the script has three parts, one per framing family. Each
uses only the declared format, never the generated programs.

| Family | Method |
|---|---|
| Word | samples at bit centres from each start edge; checks the grid, parity and stop bits |
| Frame, one wire | reads units at unit centres, re-synchronising on each edge near a unit boundary; checks the code's rules, header, stuffing and CRC, and the cumulative rate |
| Clocked | samples data on each sampling clock edge; checks the period, the cumulative rate, data stability around the edge and the select |

Tolerances: the rate within 1.5 % over the frame, each edge within 25 % of
a unit plus 2 clocks. The generator must be within 1 %.

Before each variant runs, its decoder must accept an ideal capture built
from the format alone. If it does not, the variant is a harness fault.

## Sample, seed and the pass rule

<!-- machine-read by .github/workflows/invented.yaml -->
`COUNT=10000` `RTL_SAMPLE=40`

- **Seed.** The drand quicknet round published at the first multiple of 5
  minutes that is at least 10 minutes after this file's push. Two relays
  must agree. It is stored in `sweep-protocols/record/beacon.txt`.
- **Sample.** Variants 0 to 9,999.
- **Pass.** A feasible variant passes when the decoder returns exactly the
  3 frames sent, with no problem reported.
- **RTL.** 40 feasible variants, the first 40 when sorted by
  `sha256("rtl-sample:<beacon>:<i>")`, run on the RTL under Verilator, the
  model in lockstep (`test/test_wire_rtl.py`). Each must pass and match the
  model on every clock.

Every outcome is one of PASS, FAIL, INFEASIBLE and HARNESS. All four are
published.

## Harness faults

A harness fault is a decoder that rejects its own ideal capture, or a
runner exception outside the firmware's behaviour. Harness faults are fixed
and those variants rerun once, labelled in the deviations log. A fix may not
change the declared format or a tolerance. A FAIL is never reclassified.

## Controls

The controls run on the first 30 feasible variants. Every case must be
rejected.

| Control | What changes |
|---|---|
| wrong word | one bit of the expected first word |
| edge moved | one data edge (one wire) or one sampling clock edge, by 40 % of a unit or a bit |
| cut | the capture cut 90 % of the way through |
| wrong bit order | the decoder told the other bit order |
| wrong rate | the decoder told a rate 3 % too high |
| firmware mutant | the line coder's divider made at least 3 % slower, then rerun |

## Coverage report

`protosweep.py report` writes `REPORT.md` with:

- pass and run counts per value of each of 16 dimensions;
- pairwise coverage, the share of drawn value pairs exercised on a feasible
  variant;
- the instruction encodings the generated programs used, and how often;
- the infeasible region, per reason and per code.

## Prediction

| Quantity | Prediction |
|---|---|
| Infeasible | 49 % (47 % to 51 %) |
| Feasible variants that fail | 0 (0 to 10) |
| Harness faults | 0 (0 to 20, all fixed and rerun) |
| Controls rejected | all |
| RTL sample | 40 of 40 pass, all in lockstep |

## Dry run

The off-record dry run used the word `dry-run`. It ran 200 variants and
the controls on 30 feasible ones. Its files are in
`sw/tests/sweep-protocols/dryrun/`.

The first pass found one FAIL, variant 161. It was a generator bug: the
line coder returned to idle two ticks early, so the last bit of each frame
was short. The fix makes the return to idle land at the same slot tick as a
bit's first pin write. The rerun gave 94 passes and 106 infeasible of 200,
with no fail, and every control rejected. Earlier development runs, with the
word `test`, fixed the decoders' frame splitting and rate checks.

## Limits

- Transmit only. The chip receives nothing in this sweep.
- The generator, decoders and this file share one author.
- The space is a declared sample of serial formats, not every protocol.
- The feasibility limits are the generator's. A different firmware shape
  would cover more of the space.
