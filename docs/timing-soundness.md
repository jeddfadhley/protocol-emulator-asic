# What the timing tool's verdict rests on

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
- the pins that `wait` and `wake pin` read are at the same levels. The
  tool checks this for the pins the program writes itself, below;
- other engines write the flags on the same clocks;
- the host sets the same X, Y and CRC before the start;
- the configuration is the one the tool is told (below, "Configuration").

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

A program is also flagged when a wait (or an armed `wake pin`) reads a pin
whose written level can differ between the copies. The level of a pin the
program writes is not the environment's alone. A bidirectional pad reads
its own output back through the 2-flop synchroniser. An open-drain bus reads
back the direction written, after the bus's rise time. LOOPBACK feeds every
output back. A written level can differ in two ways:

- the value is data: an `out` to pins or pindirs, which always carries TX
  data, or a `mov` to pins or pindirs from a register that can hold data;
- the write runs while the copies differ, after a data decision (new, round
  10). Data then decides whether, when or which constant is written. A
  `skip pin` over `set pins, 1`, equal-length branches that write 0 and 1,
  and X set under a skip and then copied by `mov pins, x` are all of this
  kind. The two-copy search collects every pin group and every register
  either copy writes while they differ. A wait on one of those pins, or on a
  pin a `mov` writes from one of those registers, is flagged.

A constant written with no data decision before it is written on the same
tick with the same value in both copies, so that pin reads back the same.
The tool takes the pin map from the configuration (IN_BASE, OUT_BASE,
OUT_COUNT, JMP_PIN, DIFF). Without it, every pin may be every other pin. SET
and side-set pins are not in the pin map, so they may be any pin. The line
decoder is a path inside the chip (new, round 10). With LINECFG.EN, a wait
on pins 12-14 reads RX_PIN, and RX_PIN + 1 with SE0. The tool takes LINE_EN
and RX_PIN from the configuration. Left out, the decoder counts as on and
RX_PIN as any pin. A `jmp pin`, `skip pin` or `in pins` needs no new rule,
because the tool already treats those reads as data.

On any tick where the path has not stopped, the engine's own changes to
flags, FIFOs and the MAC have been identical so far, and so have the
environment's. So both copies see the same flags, FIFO levels and MAC state.
Every decision on an event (a wait, a blocking `pull`/`push`, autopull,
autopush, `skip txdata`, `skip flag`) therefore goes the same way in both,
and the tool takes it jointly. Decisions on data are followed both ways. A
decision on a host-set value is taken jointly only while both copies hold the
same value. A host value can sit in four places: X, Y, CRC and ISR (OSR,
TIME, pins and MAC results are always data to the tool; `pull noblock` on an
empty FIFO copies X into OSR, which the tool also treats as data). From the
tick the copies first differ, the tool keeps, for each of those four in each
copy, which register's value at that tick it now holds and how many times it
has been decremented since (`mov y, x` gives Y X's entry; `mov isr, x` gives
ISR X's entry; `jmp x--` adds one). Equal entries mean equal values. Any
other write (`~`, `::`, an add, a CRC feed, a CRC read under CRC_FCS, a
value from the FIFO or the pins) leaves no known relation between the
copies: they are never merged while such a value is live, and decisions on
it go both ways. Copies merge only when their states and entries are equal,
so a merge never joins different values.

The entries are updated from one table, `_moves` in
[`timing.py`](../sw/pemu/timing.py): for each instruction word, which of
the four registers it writes, and whether the write is a plain copy or a
decrement. Every register is handled by the same rule, so a hole cannot come
from a register or a move being left out of a hand-kept list, which is what
rounds 5 and 6 were. The table is checked against the model for all 65,536
instruction words (`test_moves_table_matches_the_model`): a register the
table does not list keeps its value, a copy gets its source's value, a
decrement its value minus 1. Listing a write that does not happen only makes
the tool more cautious; missing one would be a hole, and the test would fail.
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
(n1 to n4). The entries now carry the base register. In round 6 the same
root came back through ISR: the round-5 entries covered X, Y and CRC but not
ISR, so `mov isr, x; jmp x--; skip pin; mov isr, x; mov y, isr; jmp x!=y`
merged the copies and moved an edge by 8 ticks (m1; m3 with side-set, m5
through `wake`). A fourth program (m4) needs CRC_FCS, under which `mov y, crc`
reads bitrev16(~V), not V; the tool had no such setting and assumed a plain
copy. Now all four registers are tracked by one table checked against the
model, CRC_FCS is a configuration field, and the verdict on the shipped
programs is also backed by two checks that share no code with the tool
(below).

| Round | Holes found | Kind |
|---|---|---|
| 2 | 2 (CE1, CE2) | a data `skip` changed a flag or a FIFO level |
| 3 | 3 (CE-A, CE-B, CE-C) | `wake` result, `jmp` under `page`, running past the end |
| 4 | 4 programs (ce1-ce6) | merged `~x`/`::x`, word-63 jump, side-set data loop |
| 5 | 4 (n1-n4) | two registers sharing one host symbol |
| 6 | 4 (m1, m3, m4, m5) | the same through ISR; CRC_FCS not modelled |
| 7 | 2 (t0, t2) | `pull_thresh=0` taken literally (the hardware reads 16); round 6's ISR root reaching an `mput` |
| 8 | 2 (a7, t1b) | found on the frozen commit and closed since: round 6's ISR root again; a threshold of 0 moving an RX push |
| 9 | 2 (ov, i2c_stream) | a wait on a pin the program writes with data; the shipped `i2c_stream`, counted as qualifying until then, is one |
| 10 | 8 programs (x1-x3, x5, x6, x8, x10, lc) | a constant pin write whose occurrence or value data decides, then a wait on that pin; the line decoder reading an output back through pins 12-14 |

Every review round from 2 to 10 found new holes, so more may exist. All of
those listed are closed on main: the ISR root by the shared table,
CRC_FCS by a configuration field, thresholds of 0 are read as 16, and a
wait on a data-written pin is flagged. Since round 10 that includes a pin
written while the copies differ, and a pin read through the line decoder.
Round 10 changed no shipped verdict, so the count stays at 17. Round 9 dropped the count of
qualifying programs from 18 to 17. In `i2c_stream`, `out pindirs, 2` writes
SCL's direction from the TX word and `wait 1 pin 1` then waits for SCL. A
clock symbol releases SCL one tick before the wait, and a START or STOP
symbol leaves it high. So the wait ends later for a clock symbol whenever
the rise plus 2 clocks is longer than a tick. On the model this moves later
symbols by up to 2 ticks at CLKDIV 1, and at 400 kHz with a 300 ns rise
(`test_tx_data_moves_symbols_through_scl`). A
configuration the tool does not model (an unknown field, a threshold outside
0..16, an X, Y or CRC outside 16 bits, a flag value other than 0 or 1) is
refused: the CLI prints `INCOMPLETE: no guarantee` and exits 2. The pass line
itself says "Tested, not proved" and points here.

All of them are files in [`sw/tests/timing_ce/`](../sw/tests/timing_ce/)
(rounds 4 to 10) or programs in the test file (rounds 2 and 3), and each one
is run by the oracle (below) and checked to be flagged. Round 10's `lc` is
also run on the whole-chip model with the line decoder on
(`test_line_decoder_feedback`). Two programs the judge tried that the data
does not move are in `timing_ce/not_holes/`.

## Every piece of engine state

From [isa.md](isa.md) section 2 and the model's `Engine` fields
([`sw/pemu/model.py`](../sw/pemu/model.py)):

| State | Can data make the copies differ? | What reads it | How the tool handles it |
|---|---|---|---|
| PC, delay counter, ANNUL, PAGE | yes, through a data decision | fetch, jumps, side-set | tracked in each copy; a `jmp` counts as no decision only if its full 9-bit target, in its own page and in every page a `page` just before it can arm, is the next word (new); with side-set, different PCs on a tick both evaluate are flagged (new) |
| X, Y, CRC (V and H), ISR contents | yes (`out`, `in`, `mov`, CRC feed, `mov crc, crcswap`, `mget`) | `jmp`, `skip`, `wake`, `mov pc`, `mput`, and `mov` into a register one of those reads | constant, host-set symbol, or data; a decision on data goes both ways; once the copies differ, each host-set value carries its base register and decrement count, from one table checked against the model, and only equal entries count as equal (new: ISR, round 6); copies with a host-derived value of no known relation are not merged |
| OSR contents | yes | `out`, `mov` | always data (`pull noblock` on an empty FIFO copies X; also treated as data) |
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

## Configuration

The verdict is for one configuration, printed in the report's first line
and in the "not flagged" line. The fields that can change timing are
modelled: autopull, autopush, the two thresholds (0 means 16, as in the
hardware), CRC_IN, CRC_OUT, CRC_FCS (new, round 6: the source CRC reads
bitrev16(~V), so `mov y, crc` is not a copy), and the X, Y and CRC the host
sets (or any value). `NOT_MODELLED` in `timing.py` lists the rest and why
each is safe. The shift directions change only the bits of ISR and OSR,
which the tool treats as data after `in` or `out`. CRC32 and the
polynomials change only the CRC's value after a feed or a swap, also data.
The SET and side-set bases are taken as unknown, so those pins may be any
pin. The timeout is part of the environment. IN_BASE, OUT_BASE, OUT_COUNT,
JMP_PIN and DIFF are modelled (new, round 9). They decide whether a wait
reads a pin the program writes. LINE_EN and RX_PIN (LINECFG.EN and
LINECFG.RX_PIN) are modelled too (new, round 10). Left out, all of these are
taken as unknown, and every overlap counts. The shipped table gives
`i2c_stream` its pin map, the only qualifying program until round 9 with a
pin wait and a data pin write. LOOPBACK is not a field: the tool assumes
every written pin reads back. The shipped table uses each program's
configuration from the scenarios (eth_tx_fcs now with CRC_FCS).

## An independent check

The shipped verdict does not rest on the tool alone.
[`sw/pemu/oblivious.py`](../sw/pemu/oblivious.py) shares no code with it and
checks a stronger, syntactic condition that can be argued in a few lines:

1. A register is tainted if some instruction anywhere in the program can
   write it from data (OSR always; ISR after `in` from a tainted source; a
   `mov`, `out`, `mget` or CRC feed from a tainted source), to a fixpoint,
   ignoring order.
2. No decision reads a tainted register or a data pin: no `jmp` on X or Y
   or the pin, no `skip`/`wake` on X, Y or the pin, no `out pc`, no `mov pc`
   from a tainted source, no MAC timing command with a tainted value, and
   (new, round 9) no `wait` on a pin, GPIO or edge that the program writes
   with data (an `out` to pins or pindirs, or a `mov` there from a tainted
   source). Its own pin-overlap code reads the same configuration fields.
   With the line decoder on or unknown, a wait on pins 12-14 also reads
   RX_PIN and RX_PIN + 1 (new, round 10).
3. Then, by induction on ticks, two runs that differ only in data have the
   same PC, delay, skip, wake, page, bit counts, untainted registers, FIFO
   levels and flags on every tick (in the same environment), so they
   evaluate the same instruction on every tick and write the same pin
   groups. A constant write then happens on the same tick with the same
   value in both runs. This step needs rule 2: with no data decision, data
   cannot decide whether or which constant is written.

All 17 shipped configurations that write pins and that the tool does not
flag pass this check (the count is in the summary of
[timing-table.md](timing-table.md), and
`test_shipped_unflagged_programs_pass_the_oracle` also runs each of them on
the oracle). Both checks now agree on the 17. That agreement did not
protect the count before: until round 9 both passed `i2c_stream`, and
closing that hole in both dropped the count from 18 to 17. A hole the two
checks share can still change it. The tool is still needed for programs
outside the shipped set and for the per-tick table.

On 16 Dec 2026 a review found that both checks read an `in` instruction's source from the wrong bits. The fix changed no shipped verdict ([dated note](timing-soundness-2026-12-16-oblivious-fix.md)).

## The tool and Theorem P

Theorem P ([verification.md](verification.md), section 2) assumes that every
value a branch or wait reads is equal in both chips. The tool checks a
different condition, and neither one contains the other.

| | The tool | Theorem P's premise |
|---|---|---|
| A data `jmp` whose two paths take equal time | passes, argued by hand | excluded |
| A data `skip` that cancels a write | passes, the data chooses whether the write happens | excluded |
| A wait on a pin the environment drives | assumed equal in both runs | assumed equal in both chips |
| A wait on a pin the program writes with data | flagged (new, round 9) | excluded |
| A wait on a pin written with a constant after a data decision | flagged (new, round 10) | excluded |
| A `jmp pin` on an environment pin | treated as data, so it can be flagged | allowed |

So an unflagged program is not, by that alone, covered by Theorem P. The
17 qualifying configurations meet a narrower condition: the independent
check finds no branch, skip, wake, computed jump or pin wait that reads
data. In the same environment, every decision in them then reads equal
values in both runs, which is Theorem P's premise for their own decisions.
### Per-program proofs

**Follow-up, 15 December:** a declared follow-up proved all 8 of the programs this run left unproved, using added helper invariants that are themselves proved. Both negative controls failed as required. See [ni-all2-results.md](ni-all2-results.md). The run below is unchanged.

A [separate run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48915501079) (commit `6ad9b957`) checked all 17 configurations
without assuming that their program decisions agree. It proved the timing
claim end to end for 9 of 17 (7 programs and 2 shortened variants of them,
`irda_tx_min` and `uart_tx_min`). The other 8 are not proved. For six of
them the induction step failed at every depth up to the deepest one tried,
96 half clocks, within 66 minutes of a 300-minute budget, so more solver
time would not help. For `vga_pixels` and `vga_plasma` the step at that
depth ran out of its 30-minute cap. No counterexample from reset was found.
[`ni-all-results.md`](ni-all-results.md) has one row per program with its
depth, times and job log.

| Verdict | Programs |
|---|---|
| Proved | `dac`, `dshot`, `i2s`, `irda_tx`, `irda_tx_min`, `sd_cmd`, `uart_tx`, `uart_tx_min`, `ws2812` |
| Inconclusive | `pdm_mic`, `prbs_tx`, `reflex`, `spi_fast`, `spi_master`, `vga_pixels`, `vga_plasma`, `vga_sync` |

The [rules](../formal/niall/RULES.md)
specify the host schedule, external inputs and memory assumptions. The
generator and runner are in [`formal/niall/`](../formal/niall/), unchanged
from commit `6ad9b957` of branch `ni-all`, where the run happened. A green
workflow job means the check ran. Its log gives the solver verdict.

## The oracle

`oracle` in [`sw/tests/timing_enum.py`](../sw/tests/timing_enum.py) is a
brute-force check that only runs the model: for a program and
configuration it runs every data value of a domain in fixed environments
and compares the per-tick record (pin groups written, and with side-set the
instruction evaluated; flags set and cleared; TX pops; RX pushes; MAC
commands). The quick domain (used by the enumeration) has 16 values: the
first two TX words each 0x0000, 0xFFFF, 0x0001 or 0x8000, with the data pins
changing with them. The wide domain (used by the tests) has 1,024: the same
TX words times the data pins at one of 4 levels in each of the first three
4-tick segments. When the configuration leaves X, Y or CRC to the host, the
oracle also tries three more host settings. Since round 9 there are five
environments. In the last two, pins 0-7 read the engine's own outputs back
two ticks late: push-pull, and open drain with a 3-tick rise. The oracle
runs one engine, without the line decoder. Every
counterexample of rounds 4 to 10 is seen by the oracle (the data changes the record) and flagged by
the tool; m4 under the configuration without CRC_FCS is neither (the data
moves nothing there, and the tool agrees).

Run with the round-6 tool on a Mac on 10 Dec: the regs family again (all
26,244 programs, 157,464 variants, now with the host sweep: 112,584 not
flagged, 21.6 million model runs) and 2,000 random programs of the new prov
family (20,000 variants, 14,336 not flagged, 2.75 million model runs). The
data changed the record in none. The round-5 tool, given the m1 program in
the prov layout, passes it and the oracle shows the change. The exhaustive
prov run (157,464 programs) ran on GitHub on 11 December (table below).

## How it is tested

- [`sw/tests/test_timing_sound.py`](../sw/tests/test_timing_sound.py) runs
  each of Judge 3's counterexamples (rounds 2 to 7: CE1, CE2, CE-A, CE-B,
  CE-C, CE-T, and the 31 files of rounds 4 to 10 in `sw/tests/timing_ce/`) on
  the model, shows that the data moves an edge, and checks that the tool
  flags it. It also checks the `_moves` table against the model for every
  instruction word, and runs the 17 unflagged shipped configurations on the
  oracle. `test_pin_feedback` checks 14 small pin-feedback cases, 5 of them
  correct programs the tool must not flag. `test_constant_write_under_data`
  checks 7 round-10 shapes, 3 of them correct programs. Seven small cases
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
  land on. For each variant the tool does not flag, it runs the model in
  fixed environments (3 in the runs below, 5 since round 9) (TX words before the start and later, RX pops, flag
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
  program and the round-4 `~x`/`::x` program. The workflow can also run
  full N = 3, reduced N = 4 and micro N = 5 (100 jobs each); no result is
  recorded for those lengths. Run on a Mac at 2 processes on 10 Dec (commit 0dae4733 and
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
  **prov** (round 6, 10 words) is the same idea for a host value carried
  through ISR or CRC. **fb** (round 10, 8 words, 3,500 programs) is a
  constant pin or register write under a data decision, then a wait on the
  pin it drives; only the two feedback environments can show its holes.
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

## The GitHub runs of 11 December

A bounded exhaustive check ran 3,738,048 program variants built from six instruction sets. The timing tool passed 2,384,378 of them, and the data changed the timing of none. The tool could not finish 52,992 variants, and those count as not qualified.

The same check ran on GitHub overnight, at commit `f614ebc7`, over all six instruction sets. A variant is one program in one layout and one timing configuration. A hole is a variant the tool passes in which the data changes the per-tick record.

| Instruction set | Length | Programs | Variants | Passed by the tool | Not finished | Model runs | Holes | Run |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| fb | 8 | 3,500 | 21,000 | 9,100 | 0 | 1,836,800 | 0 | [48676541472](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48676541472) |
| regs | 9 | 26,244 | 157,464 | 112,584 | 0 | 36,026,880 | 0 | [48676546147](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48676546147) |
| prov | 10 | 157,464 | 1,574,640 | 1,130,160 | 0 | 361,651,200 | 0 | [48676551217](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48676551217) |
| full | 2 | 17,956 | 215,472 | 107,976 | 3,245 | 13,224,960 | 0 | [48676555437](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48676555437) |
| reduced | 3 | 32,768 | 589,824 | 316,344 | 49,747 | 33,184,320 | 0 | [48676560287](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48676560287) |
| micro | 4 | 65,536 | 1,179,648 | 708,214 | 0 | 135,524,800 | 0 | [48676564344](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48676564344) |
| **all six** | | **303,468** | **3,738,048** | **2,384,378** | **52,992** | **581,448,960** | **0** | |

"Not finished" means the tool's search stopped at its state limit. The tool then reports `INCOMPLETE: no guarantee`, and the variant counts as not qualified. Such a variant is not run and is not a hole. The other variants write no pins or are flagged. Of the variants the tool passed, 567,350 read no data and need no run. The totals are in [summary.json](media/overnight-2026-12-11/summary.json).

These runs bound the tool on short programs from fixed sets. They do not prove it.

## What is assumed, not shown

- **The environment.** The claim holds only if the environment is the same in
  both runs. The tool flags a wait on a pin whose written level data can
  change, read back through the pad, the bus, LOOPBACK or the line decoder.
  For a receiver, the line its waits read is the environment by
  definition. So for such a program the claim says only that its own pin
  writes follow the received line, not the TX data. It cannot see three
  other feedback paths, all outside the engine. A board wire from an
  output pin to a different input pin is one. Another engine that drives a
  pin from its data, which this engine waits on, is another. A device that
  answers the data, such as an I²C target that stretches the clock only for
  some bytes, is the third. Each one makes the environment depend on the
  data. The tool does not model the outside world.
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
- **The bounds.** The exhaustive check so far covers free-alphabet programs
  of 2, 3 or 4 instructions and three fixed-shape families of 8, 9 and 10
  instructions (`fb`, `regs`, `prov`), with 16 data values, 5 environments
  and 64 ticks. Longer programs, other operands, other data values and longer runs
  are covered only by the argument above and the random fuzz. In the check
  the tool's state limit is 4,000 (its own is 200,000), so programs with long
  constant loops stop as INCOMPLETE and are counted, not checked.
- **The tool is cautious.** It can flag a program that is in fact fine, for
  example equal-length branches that touch different FIFOs on the same tick.
