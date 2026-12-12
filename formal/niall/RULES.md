# Per-program solver certificates: the rule (declared before the first counted run)

Written and committed on 11 Dec 2026, before any counted run. Not edited after the counted run starts;
results go in `docs/ni-all-results.md`, not here.

## What is checked

For each of the 17 programs the timing tool (`sw/pemu/timing.py`) does not flag and that write pins
(`docs/timing-table.md`, "Data can move a write" = no: dac, dshot, i2s, irda_tx, irda_tx_min, pdm_mic,
prbs_tx, reflex, sd_cmd, spi_fast, spi_master, uart_tx, uart_tx_min, vga_pixels, vga_plasma, vga_sync,
ws2812), `formal/niall/gen.py` generates the `formal/ni_uart.v` harness for that program:

- two whole chips (the RTL of `src/` at the run's commit, frozen since `v5-final`; the netlist
  `formal/ni_pad.sh` builds from it), stepped in half clocks (both clock edges);
- the program's real words and the real host configuration writes (`pemu.host.config_writes`), with the
  configuration of the gate-level claim test (`test/test_gl_claim.py`, branch `gl-claim`); vga_pixels and
  vga_plasma run on engine 1 beside vga_sync on engine 0, whose flags they wait on;
- after the start, a free host that on the same clocks in both chips pushes TX words (each chip its own
  value), reads the RX FIFO, or sets and clears flags (the same value). The host-set registers that the
  gate-level test treats as data (prbs_tx CRC, reflex X and Y, vga_sync Y, vga_plasma X and CRC) are free
  per chip. Every input pin is free per chip, except the pins the program's waits read (reflex: pin 11),
  which are the same in both: that is the timing tool's environment. TX DMA is not set up: host pushes at
  any clocks include every schedule a DMA ring gives. The memories' read data and the MAC and line
  decoder outputs are free per chip, as in `ni_uart.v`.
- Nothing about the program's decisions is assumed.

**The claim** (assertions named `claim_*`): on every clock both chips have the same pin opportunities
(`opp_pos`, `opp_neg`, `opp_oe`, `formal/ni_pad_chip.vh`), and every pad and output enable of either chip
changes only in a half clock and on a pin in that one set. So data cannot move a pin edge to another half
clock; it only chooses values and, through a `skip`, whether a listed write happens.

**Helper invariants** (`h_*`: timing state, configuration, FIFO levels and the X, Y, CRC values the
tool says hold no data agree) are asserted, never assumed. A helper that a BMC from reset shows false is
dropped and the run continues without it; every dropped helper is listed in the results.

## Verdicts

**Amendment before the counted run (11 Dec, after pipeline smoke run 48849550139 on uart_tx, not a
verdict).** In that smoke run the induction step failed at every depth on helper invariants that are not
inductive (`h_pin_late` at k = 12 and 24; an engine-2 FIFO level at 48), never on the claim alone, and
one step took 17 minutes. So: from k = 12 on, a helper that fails the induction step while every claim
assertion holds is dropped and the step retried at the same k (the base case of fewer assertions is
implied by the one already proved); these are listed separately as "not inductive". One induction step
gets at most 30 minutes; one that runs out moves on to the next k. A claim assertion that fails an
induction step only means "not proved at this k".

**Amendment 2 before the counted run (11 Dec).** Smoke run 48849550139 did not reproduce the known
`ni_uart.v` proof of uart_tx (k-induction at depth 6). The generated harness differed from `ni_uart.v` in
two ways: it asserted extra helpers that are not inductive (PIN_OE, PIN_LATE, FLAGS, idle engines' FIFO
levels and data registers, the decision and footprint vectors), and its free host also read the RX FIFO and
wrote flags for programs that read neither. Now the helper core is exactly `ni_uart.v`'s set (generic over
engines), with RX FIFO levels and ISR count added only for a program that uses the RX FIFO, wait state only
for one that waits, and FLAGS only where a program reads or writes flags (and for the vga pairs). The host's
RX reads and flag writes are offered only where a program uses them; TX pushes always. The claim is
unchanged. Smoke runs on uart_tx (and the flagged program `edges`, witness mode) test this before the
counted run; they are not verdicts.


**Amendment 3 before the counted run (12 Dec).** Diagnostic run 48895345135 crossed `ni_uart.v` with the
generated harness: `ni_uart.v`'s host with the generated assertions proves uart_tx (k-induction at depth 6),
and the generated host with `ni_uart.v`'s assertions does not (induction step fails on PROG and PC). The cause
is in the pipeline, not in the host model or the claim: Yosys's `proc_rom` turns the case tables (the host
script, and for longer programs the program words) into ROM memories, and `write_smt2` leaves a memory's
contents free in the induction step. In `ni_uart.v` that table carries no data flag, so a free entry still
gives both chips the same write; the generated script has a "this write carries per-chip data" bit, so a
free entry let the two chips write different values into a configuration register in a state no run
reaches. `run.py` now runs `proc -norom` before `prep`, so the tables are constants in every step. The BMC
and the claim are unchanged (the ROM was already fixed by its initial value in every run from reset); only
the induction step loses spurious unreachable states. A smoke run on uart_tx checks this before the
counted run; it is not a verdict.

Per program, with yosys-smtbmc and Yices (OSS CAD Suite on a GitHub-hosted ubuntu-24.04 runner):

- **PASS**: for some depth k in the ladder 6, 12, 24, 48, 96 half clocks, BMC from reset to depth k with
  every remaining assertion passes, and k-induction at depth k passes. The claim then holds in every
  reachable state, for all data, unbounded.
- **FAIL**: a BMC from reset reaches a state that violates a `claim_*` assertion (or any assertion not
  named `h_*`), in the base case of the ladder or in the claim-only search below. That is a counterexample
  to the timing tool's verdict on the RTL. A FAIL is published as it falls, with its trace, and the
  program is **never rerun** for this item.
- **UNKNOWN (not proved)**: neither, within the time limit: induction does not close at depth 96, a
  solver step runs out of time, or more than 80 helpers are dropped. Then a claim-only BMC (one step per
  clock, depth = host script + 66 clocks, at most 40 minutes) looks for a counterexample; none found keeps
  the verdict UNKNOWN, with the depth reached. UNKNOWN programs are listed by name as not proved; they are
  not hidden and not counted as passes.
- **ERROR**: the harness or tools did not run (a generator or Yosys error). Not a verdict: fixed and run
  again, and the errored run is listed.

**Time limit**: 300 minutes of run.py per program (one GitHub job each, job timeout 345 minutes), of which
20 minutes are kept for the reachability cover. A job killed by GitHub before it reports is UNKNOWN.

**Reachability cover** (reported, not part of the verdict): one step per clock, at most 20 minutes: a pad
changes after the start, and, for programs whose data reach the pins, the two chips' pads differ. A cover
not reached is listed beside the verdict.

## Which run counts

A run starts when a push to branch `ni-all` changes `formal/niall/run.json` (programs, counted flag,
budget). Pipeline smoke runs (`"counted": false`, uart_tx only, the program `ni_uart.v` already proves) may
run first to test the workflow; they are not verdicts. The **counted run** is the first run of
`.github/workflows/ni-all.yaml` with `"counted": true`, all 17 programs and `"budget_min": 300`. Its run ID, every program's
verdict, solver seconds, k, the generated harness's sha256 and the dropped helpers are published in
`docs/ni-all-results.md`.

## Stretch: the 31 flagged programs (bounded witness search)

For each program the tool flags (`docs/timing-table.md`, "yes"), the same generator builds the harness
with the tool's shipped configuration (`timing.SHIPPED_CONFIG`; pins not given there at EngineConfig's
defaults), host-set X, Y and CRC the same in both chips, and the pins its waits read the same in both
(the tool's environment; with a wait on pins 12-14 the line decoders' outputs are tied too). Only the
`claim_opp_*` assertions are kept; a BMC from reset, one step per clock, depth = host script + 122 clocks,
at most 45 minutes:

- **WITNESS**: a counterexample: data that gives the two chips different pin opportunities. The tool's
  flag is confirmed by the solver.
- **NO WITNESS**: none within the bound or the time: "flagged with caution" (the flag may be
  conservative, or the witness deeper, or it needs feedback from the program's own output pins, which
  this harness does not model: input pins are free, not the pad's read-back).

These runs use `"witness": true` in `run.json` and count the first run that includes the program.

## What it does not give

A certificate covers the program and configuration it was generated for. A program nobody has run it on
has only the tool's word. The pads are RTL pads: pad delay and glitches are the gate-level test's subject.
