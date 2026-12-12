# Timing tool cross-check: pre-registered rule

Written and pushed before the declared run. The harness is
`sw/tests/test_timing_tool_crosscheck.py`. Results go in
`TIMING-TOOL-CROSSCHECK-RESULTS.md`, whatever they are.

## Question

The timing tool (`pemu.timing.analyse`, the "not flagged" verdict) claims:
for a program it does not flag, in a fixed environment, the ticks at which
the program can write pins do not depend on the data. Data chooses only the
values written and, through a `skip`, whether a listed write happens. With
side-set, both runs also evaluate the same instruction on every tick they
both evaluate (docs/timing-soundness.md, "The claim"). Does the Python model
ever show an unflagged program whose pin-change instants depend on data?

## Independence

The harness imports the tool only to get its verdict. It does not use
`sw/tests/timing_enum.py`, the tool's `own_groups`, or any other tool code.
It decodes which pins an instruction can write from the ISA (docs/isa.md)
itself, and checks that decoder against the model's actual writes on every
tick (a mismatch is a harness bug and fails the run). It uses the model
(`pemu.model.Engine`, `Effects`, `Mac`) and the assembler's `Program` and
`disassemble` (to give the tool line text) only.

## Programs

- Seed 20261212, 20,000 programs, numbered 0..19,999; program i uses
  `random.Random(20261212 * 100003 + i)`.
- 3 to 12 instructions (uniform). Each word is drawn by opcode class
  (jmp 20%, wait 12%, in 9%, out 13%, push/pull 10%, mput/mget 3%, mov 15%,
  set 18%) with random fields. jmp targets are 0..n (n is one past the end,
  1 in 20), occasionally op 6 (upper 32 words). set covers pins, pindirs, X,
  Y, flag set/clear, `wake` and `skip` on all 16 condition selects and their
  negations, and `page`. Waits cover gpio, pin, flag, and edge sources, both
  polarities, with and without timeout. Delays: 0 for 70% of words, else
  random within the field. Words that `disassemble` shows as `.word`
  (reserved encodings) are redrawn.
- Side-set count 0 (50%), 1 (30%) or 2 (20%), side_pindir 1 in 5.
  WRAP_TOP is the last word (80%) or a random earlier word; WRAP_BOTTOM is 0
  (80%) or random up to WRAP_TOP. The trap address is 0 or a random word.
- Configuration given to the tool and to the model: autopull, autopush
  (50% each), each threshold 16 (50%) or uniform 0..16, CRC_IN, CRC_OUT,
  CRC_FCS (25% each), X, Y, CRC each host-set to a random value (50%) or
  left to the host (`None`; the environment then picks a value). Pin map:
  random OUT_BASE, SET_BASE, SIDE_BASE, IN_BASE, OUT_COUNT, SET_COUNT,
  JMP_PIN, DIFF (1 in 5). In half the programs the tool is told the pin map
  (IN_BASE, OUT_BASE, OUT_COUNT, JMP_PIN, DIFF, line decoder off); in the
  other half it is told nothing about pins.

## Environment (fixed across the data runs) and data (enumerated)

Per program, 3 environments, each drawn at random from the program's seed:

- E0: external pins, no feedback.
- E1: push-pull feedback: a pin whose OE is on reads the engine's own
  output 2 ticks late (the synchroniser); others read the outside level.
- E2: open drain: a pin is pulled low while OE is on and OUT is 0; a
  released pin reads the outside level, a 0 to 1 change after 3 ticks.

Each environment fixes: TX words loaded before the start (0 to 4) and the
ticks of later host pushes (the values are data), the RX pop period, flag
0-7 set/clear events, the level trace of every environment pin, the wait
timeout, host X, Y, CRC where the configuration leaves them, the shift
directions, and the MAC RAM (the MAC is attached when the program has
`mput`/`mget`).

Environment pins (equal in all runs, as the claim assumes): every pin a
`wait` can read (gpio index; IN_BASE + index for pin; IN_BASE + index mod 8
for edge) and JMP_PIN if the program has a `wake` on the pin condition. All
other pins are data pins.

Data domain, enumerated exhaustively in every environment (256 values):
the first two TX words popped, each from {0x0000, 0xFFFF, 0x0001, 0x8000}
(later words follow from them), times the data-pin level in ticks 0-5 and
in ticks 6 onwards, each from {0x0000, 0xFFFF, 0x5555, 0xAAAA}. Each run is
80 ticks at CLKDIV 0 (one tick per clock). So 768 model runs per program.

## Comparison

Per run and tick, record (a) the write opportunities: the (channel, half)
pairs the evaluated instruction can write, where a channel is one pin's
value or one pin's OE and the half is the rising or falling (`mov ... late`)
edge; side-set on every evaluated tick, the instruction's own pins when it
completes or is cancelled by a `skip`, mirrored by DIFF; (b) the observed
changes of the 32 output channels and their half; (c) with side-set, the PC
evaluated.

For an unflagged program, a **counterexample** is any of:

1. **Edge moved** (the headline): some data value gives an output change at
   a (tick, half, channel) where another data value, in the same
   environment, has no write opportunity.
2. **Opportunities differ**: two data values give different opportunity
   records, though no edge is seen to move.
3. **Side-set instruction differs**: with side-set, two data values
   evaluate different instructions on a tick both evaluate.

Every counterexample is published as found, with the program, the
configuration, the environment and the two data values, then a minimal
reproduction. If the tool's search stops at its limit it counts as flagged
(that is the tool's own rule). Programs the tool says write no pins are
counted and not run.

Also reported, as a description of how cautious the tool is (not a pass
or fail): of the flagged pin-writing programs, the share in which the
enumeration sees no dependence of type 1, 2 or 3.

## Assumptions of the model claim, and which are kept

Kept: the same host FIFO pushes and pops, flag writes and X, Y, CRC on the
same ticks in both runs; the host does not react to data; the same levels
on the pins waits read (except where the program itself drives them, E1/E2,
which the tool must catch); one configuration per verdict.

Not exercised: CLKDIV > 0 (ticks only; step 1 of verification.md section 2
covers clock to tick), other engines (their flag writes are the environment
flags), the line decoder (Engine only; the tool is told it is off or
nothing), DMA, instruction-memory writes while running, input
synchroniser metastability, the RTL (the model only; lockstep ties them).

## Runs

- CI default (`pytest sw/tests/test_timing_tool_crosscheck.py`): the first
  150 programs of the same sequence.
- Declared run: `TTX_FULL=1 pytest -n 4 sw/tests/test_timing_tool_crosscheck.py`,
  all 20,000 programs in 40 shards. On the Mac at 4 processes; on GitHub
  Actions instead if the estimate is over 1.5 h.
- Development before the declared run used seed 1 only, on at most 300
  programs, to debug and time the harness; it is not part of the count.
