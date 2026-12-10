# Why the timing tool's verdict holds

The timing tool ([`sw/pemu/timing.py`](../sw/pemu/timing.py)) says a program
is **not flagged** when no data value can move its pin writes. This page
states that claim, what it assumes, and why it holds. The argument is by
hand, from a list of every piece of engine state. It is tested, not proved.

## The claim

Run one engine twice with the same program and configuration. Only the
**data** differs between the runs: the TX FIFO word values and the input
pins that no `wait` reads. The **environment** is the same in both runs:

- the host's FIFO pushes and pops, flag writes and DMA happen on the same
  clocks, and the host does not react to the data;
- the pins that `wait` and `wake pin` read are at the same levels;
- other engines write the flags on the same clocks;
- the host sets the same X, Y and CRC before the start.

If the tool does not flag the program, then on every tick both runs can
write the same pin groups, and change flags, FIFO levels and the MAC in the
same way. Data chooses only the values written and, through a `skip`,
whether a listed write happens. With side-set, every evaluated tick writes
pins, so this says little; for those programs the claim is stronger: on
every tick both runs evaluate the same instruction, so the side-set values
written are the same too. A program that can run past its last word is
always flagged, because the engine would then run whatever instruction
memory holds.

## The argument

The tool runs two abstract copies of the engine tick by tick. It stops a
path with a flag at the first tick on which the copies differ in any of
these:

- the pins they can write;
- the event state they change: a flag set or cleared (by `set`/`clr flag`
  or a wait's auto-clear), a FIFO word taken or pushed, or an `mput` whose
  value sets the MAC's busy time or owner;
- whether they reach a wait;
- with side-set, the instruction they evaluate;
- the `wake` condition armed at a wait they both reach, and its result in
  each copy: a condition on constants or on the OSR count must give the same
  result in both, one on host-set X and Y must read equal values, and one on
  data is flagged.

A program is also flagged when any path can run past its last word.

On any tick where the path has not stopped, the engine's own changes to
flags, FIFOs and the MAC have been identical so far, and so have the
environment's. So both copies see the same flags, FIFO levels and MAC state.
Every decision on an event (a wait, a blocking `pull`/`push`, autopull,
autopush, `skip txdata`, `skip flag`) therefore goes the same way in both,
and the tool takes it jointly. Decisions on data are followed both ways. A
decision on a host-set value is taken jointly only while both copies hold the
same value. From the tick the copies first differ, the tool keeps, for each
of X, Y and CRC in each copy, which register's value at that tick it now
holds and how many times it has been decremented since (`mov y, x` gives Y
X's entry; `jmp x--` adds one). Equal entries mean equal values. A value
derived by `~`, `::` or an add has no known relation between the copies: the
copies are never merged while one is live, and decisions on it go both ways.
Copies merge only when their states and entries are equal, so a merge never
joins different values.
By induction on ticks, the copies write pins on the same ticks for as long
as the tool raises no flag. Judge 3's counterexamples broke steps of this
argument. In round 2, a data `skip` changed a flag (CE1) or the TX FIFO level
(CE2) in one copy only, and the tool then took the event decision jointly.
In round 3: the tool compared only the `wake` condition's code, not its
result in each copy, so `wake osre` or `wake x==y` after a data `skip` could
end the wait in one copy only (CE-A); it treated a `jmp` whose low target
bits name the next word as no decision, even under an armed `page` that sends
it to another page (CE-B); and running past the last word was only a warning
(CE-C). In round 4: two different values derived from the host's X (`~x` and
`::x`) had the same symbol, so the copies merged and a later `jmp x!=y` was
taken jointly; the next-word test still compared 6 bits at word 63, where the
next word is 64 but the jump stays in page 0; and a side-set program whose
pulse width is a data loop count was not flagged, because every tick is a
write. In round 5: the tool counted decrements per register but not which
register's value it counted from, and reset the counts whenever the copies
were equal. After `mov y, x; jmp x--` X and Y both carried the host's X with
no decrements recorded, though X = Y - 1; a data `skip` over a second
`mov y, x` then left the copies looking equal, they merged, and a `jmp x!=y`,
`jmp !y`, `wake x==y` or side-set program moved an edge by 8 ticks unflagged
(n1 to n4). The entries now carry the base register.

## Every piece of engine state

From [isa.md](isa.md) section 2 and the model's `Engine` fields
([`sw/pemu/model.py`](../sw/pemu/model.py)):

| State | Can data make the copies differ? | What reads it | How the tool handles it |
|---|---|---|---|
| PC, delay counter, ANNUL, PAGE | yes, through a data decision | fetch, jumps, side-set | tracked in each copy; a `jmp` counts as no decision only if its full 9-bit target, in its own page and in every page a `page` just before it can arm, is the next word (new); with side-set, different PCs on a tick both evaluate are flagged (new) |
| X, Y, CRC (V and H) | yes (`out`, `mov`, CRC feed, `mov crc, crcswap`) | `jmp`, `skip`, `wake`, `mov pc`, `mput` | constant, host-set symbol, or data; a decision on data goes both ways; once the copies differ, each host-set value carries its base register and decrement count, and only equal entries count as equal (new); copies with a host-derived value of no known relation are not merged (new) |
| ISR, OSR contents | yes | `mov`, `out pc`, `mput` | OSR: always data. ISR: data after an `in`, constant 0 after `mov isr, null` or a `push`, and after `mov isr, x` it keeps X's host-set symbol **without** the base-and-decrement entry X, Y and CRC carry (a known hole, below) |
| ISR and OSR bit counts | yes (a cancelled `in`, `out`, `pull`, `push`) | autopush, autopull, `ifempty`, `iffull`, `osre` | tracked in each copy wherever read (now also for non-blocking `ifempty`/`iffull`) |
| WAKE | yes (a cancelled `wake`; `wake` on X or Y) | the next wait | tracked in each copy; a different condition, a different result in the two copies, or a data-valued `wake` at a wait is flagged (new: the result) |
| TX, RX FIFO levels | yes (CE2) | blocking `pull`/`push`, autopull, autopush, `txdata`, `rxfull` | a FIFO access in one copy only is flagged (new) |
| Flags 0-7 | yes (CE1) | `wait flag`, `skip`/`wake flag`, other engines | a flag change in one copy only is flagged (new) |
| MAC busy time and owner | yes (`mput` CFG, BIAS, RUN or GIVE with a data value) | `mput`, `mget` stalls | flagged (new) |
| TIME | no (it counts ticks, the same in both) | `mov`, `in`, `mput` | data when read (more than needed) |
| Wait timeout counter, edge state | no: both clear on every completion, and both copies reach a wait on the same tick or are flagged | the wait | needs no tracking |
| TIMED_OUT, RX/TX_OVERFLOW, STALLED | yes | the host only; no instruction reads them | not compared (the host does not react) |
| Divider, configuration | no | timing | fixed |
| Instruction memory past the program | not part of the program | fetch, if the PC gets there | any path there is flagged (new) |

## Known holes (10 December)

A review on 10 December found two kinds of program that the tool does not
flag although data moves a pin write on the model. Neither is fixed in the
tool yet, so for programs of these shapes its verdict cannot be relied on.

1. **A host-set value parked in ISR.** After the copies differ, X, Y and CRC
   each carry which register's value they hold and how often it has been
   decremented; ISR does not. A program that copies X into ISR, decrements X,
   lets a data `skip` cancel a second `mov isr, x` in one copy only, and then
   compares (`mov y, isr`, `jmp x!=y`) is taken as one joint decision, but the
   two copies hold different values. In the 7-instruction example the pin
   write lands on tick 6 with one data value and tick 14 with the other. The
   timing table still lists both ticks; what fails is the claim above that
   both runs can write on the same ticks.
2. **`SHIFT.CRC_FCS` is not modelled.** With that bit set, reading CRC
   returns the bit-reversed complement of the value written, so `mov y, crc`
   then `mov crc, y` changes CRC while the tool's label for it stays the same.
   The tool's configuration has no field for the bit.

The reviewer read the 18 shipped configurations that qualify and reported
that none has a data decision before a host-valued ISR is read and none
uses `CRC_FCS`, so the count of 18 should not rest on either hole. That was
a reading of the programs, not a tool run. The enumerations below did not find these
programs: their register alphabets have no ISR letter and their programs
are shorter than six instructions. This is the fifth review round to find a
program the tool wrongly passes, which is why the tool is described
everywhere as tested, not proved.

## How it is tested

- [`sw/tests/test_timing_sound.py`](../sw/tests/test_timing_sound.py) runs
  each of Judge 3's counterexamples (rounds 2 to 5: CE1, CE2, CE-A, CE-B,
  CE-C, CE-T, the four round-4 programs and the four round-5 programs) on the model, shows that the
  data moves an edge, and checks that the tool flags it. Seven small cases
  cover the other rows marked new; two of them check that the tool does not
  flag a correct program.
- **Bounded exhaustive check**
  ([`sw/tests/timing_enum.py`](../sw/tests/timing_enum.py), run on GitHub by
  `fuzz-programs.yaml` with `suite=timing-enum`). It takes every program of
  exactly N instructions over an alphabet, in every variant: side-set 0 or 1;
  three layouts (the letters from word 0; the letters at words 62, 63, 64,
  ... across the page boundary, with jump targets moved with them; the
  letters followed by a wait and a pin write); and three timing
  configurations (autopull, autopush, thresholds, CRC feeds, host X and Y
  set or left to the host). With a `page 1` letter, page 1 holds code to
  land on. For each variant the tool does not flag, it runs the model in 3
  fixed environments (TX words before the start and later, RX pops, flag
  changes, wait-pin pulses, timeouts of 3, 7 and none, host X, Y and CRC)
  with all 16 data values (the first two TX words each 0x0000, 0xFFFF,
  0x0001 or 0x8000; the data pins change with them) for 64 ticks, with the
  MAC attached, and the per-tick record (pin groups written, and with
  side-set the instruction evaluated; flags set and cleared; TX pops; RX
  pushes; MAC commands) must not change with the data. The alphabets:
  **full**, 142 letters, every opcode with small operands (all 8 `jmp`
  conditions to every word including one past the end, the wait kinds with
  and without timeout, `in`/`out`/`mov` to and from every register class,
  `mov x, ~x`, `::`, adds, every `push`/`pull` form, `mput` with timing and
  other commands, `mget`, every `skip` and `wake` condition and its
  negation, `page 0`/`page 1`, delays); **reduced**, the letters that carry
  data into timing; **micro**, 16 letters chosen for the round-3 `wake osre`
  program and the round-4 `~x`/`::x` program. The workflow is set for
  full N = 3, reduced N = 4 and micro N = 5 (100 jobs each); those runs have
  not run yet. Run on a Mac at 2 processes on 10 Dec (commit 0dae4733 and
  later, same check): full N = 2 (134 letters, 17,956 programs), reduced
  N = 3 (32 letters, 32,768 programs) and micro N = 4 (65,536 programs), in
  all 1,984,944 program variants. The tool did not flag 1,154,068 of them
  that write pins; 590,078 of those were run (28.3 million model runs; the
  others read no data), and the data changed the record in none. Of the
  rest, 530,499 write no pins, 247,385 are flagged, and 52,992 stopped at
  the check's state limit (below).
  **regs** (added for round 5) is not a free alphabet but one letter list
  per word, for the shape the free alphabets are too short to reach: two
  host-register moves (`mov y, x`, `mov x, y`, `jmp x--`, `jmp y--`,
  `mov x, ~x`, `mov y, ::y`, `mov x, ::x`, `set y, 0`, `nop`), a data
  `skip pin` or `skip !pin`, a third move, a decision on X or Y (`jmp x!=y`,
  `jmp !x`, `jmp !y`, `jmp x--`, `jmp y--`, `skip x==y`, `skip !x<y`,
  `wake x==y`, `wake x<y`), `nop [7]` or `wait 1 flag 1`, then a pin write.
  All 26,244 programs, in 157,464 variants, ran on a Mac at 4 processes on
  10 Dec: the tool did not flag 112,584, all were run (5.4 million model
  runs), and the data changed the record in none. Before the round-5 fix,
  800 random programs of this set held 20 holes.
  Run on the tool before these fixes, the same check (random samples of
  the alphabets, and programs from them in each counterexample's shape)
  finds holes of every round-3, round-4 and round-5 kind (running past the end, `wake osre`, `jmp` under
  `page`, the word-63 jump, merged `~x`/`::x`, a side-set data loop, two registers sharing one host symbol).
- The same file holds a differential fuzz. It generates random small
  programs and configurations. For each pin-writing program the tool does
  not flag, it runs the model with 3 environments and 6 data values each and
  compares the traces tick by tick. In two runs of 2,500 programs (seeds 11
  and 12), 2,336 were pin-writing programs that the tool did not flag. The
  data moved none of them. Of the 1,678 flagged programs, the data was seen to
  move 1,194. Run against the old tool, the same fuzz finds 2 pin-timing holes
  in 400 programs, one of them shaped like CE1. The test runs 250 programs
  each time.
- The existing model cross-check (`--check`) and the shipped-program tests in
  [`sw/tests/test_asm_timing.py`](../sw/tests/test_asm_timing.py) still pass.

## What is assumed, not shown

- **The environment.** The claim holds only if the environment is the same in
  both runs. If a program waits on a pin that it also drives, through open
  drain or loopback, the data can change what the wait sees. The tool does not
  model the outside world.
- **Each instruction's rules.** `step_info` is written by hand from
  [isa.md](isa.md). It is tested against the model (cross-check, fuzz), and the
  model is tested against the RTL by lockstep. It is not proved against the RTL.
- **The MAC.** The random fuzz runs without a MAC; the exhaustive check runs
  the model's MAC with this engine as owner and the RAM port always granted.
  Other engines' MAC use and RAM contention are argued from isa.md section
  8.3 ("BUSY depends only on the commands, n, CFG and the grants"), not
  tested.
- **The state list.** It comes from reading the ISA reference and the model.
  Nothing checks by machine that it is complete.
- **Programs that write no pins** are not checked. Their flag and FIFO changes
  are part of the environment of the engines that read them.
- **The bounds.** The exhaustive check so far covers programs of 2, 3 or 4
  instructions over its alphabets, 16 data values, 3 environments and 64
  ticks. Longer programs, other operands, other data values and longer runs
  are covered only by the argument above and the random fuzz. In the check
  the tool's state limit is 4,000 (its own is 200,000), so programs with long
  constant loops stop as INCOMPLETE and are counted, not checked.
- **The tool is cautious.** It can flag a program that is in fact fine, for
  example equal-length branches that touch different FIFOs on the same tick.
