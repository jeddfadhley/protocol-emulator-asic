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
whether a listed write happens. A program that can run past its last word
is always flagged, because the engine would then run whatever instruction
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
and the tool takes it jointly. Decisions on data are followed both ways.
By induction on ticks, the copies write pins on the same ticks for as long
as the tool raises no flag. Judge 3's counterexamples broke steps of this
argument. In round 2, a data `skip` changed a flag (CE1) or the TX FIFO level
(CE2) in one copy only, and the tool then took the event decision jointly.
In round 3: the tool compared only the `wake` condition's code, not its
result in each copy, so `wake osre` or `wake x==y` after a data `skip` could
end the wait in one copy only (CE-A); it treated a `jmp` whose low target
bits name the next word as no decision, even under an armed `page` that sends
it to another page (CE-B); and running past the last word was only a warning
(CE-C).

## Every piece of engine state

From [isa.md](isa.md) section 2 and the model's `Engine` fields
([`sw/pemu/model.py`](../sw/pemu/model.py)):

| State | Can data make the copies differ? | What reads it | How the tool handles it |
|---|---|---|---|
| PC, delay counter, ANNUL, PAGE | yes, through a data decision | fetch, jumps | tracked in each copy; a `jmp` counts as no decision only if its target, in its own page and in every page a `page` just before it can arm, is the next word (new) |
| X, Y, CRC (V and H) | yes (`out`, `mov`, CRC feed, `mov crc, crcswap`) | `jmp`, `skip`, `wake`, `mov pc`, `mput` | constant, host-set symbol, or data; a decision on data goes both ways |
| ISR, OSR contents | yes | `mov`, `out pc`, `mput` | always data |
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

## How it is tested

- [`sw/tests/test_timing_sound.py`](../sw/tests/test_timing_sound.py) runs
  Judge 3's two programs on the model, shows that the data moves an edge,
  and checks that the tool flags both. Seven small cases cover the other
  rows marked new; two of them check that the tool does not flag a correct
  program.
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
- **The MAC.** The fuzz runs one engine without a MAC, so the MAC row is argued
  from isa.md section 8.3 ("BUSY depends only on the commands, n, CFG and the
  grants"), not tested.
- **The state list.** It comes from reading the ISA reference and the model.
  Nothing checks by machine that it is complete.
- **Programs that write no pins** are not checked. Their flag and FIFO changes
  are part of the environment of the engines that read them.
- **The tool is cautious.** It can flag a program that is in fact fine, for
  example equal-length branches that touch different FIFOs on the same tick.
