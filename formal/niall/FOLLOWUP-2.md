# Follow-up 2 to the counted ni-all run: 7 UNKNOWN programs, strengthening helpers (declared before it runs)

Written and pushed on 15 Dec 2026, before any follow-up 2 run starts. Not edited after the run starts;
results go in `formal/niall/FOLLOWUP-2-results.md` on branch `timing-proofs`.

## The result of record does not change

The counted run is GitHub run 48915501079 (branch `ni-all`, commit `6ad9b957`, `RULES.md` with
amendments 1-3): **9 PASS, 8 UNKNOWN, 0 FAIL of 17**. Follow-up 1 (pemu-builds run 48994381802) added 0.
Both stay as they are, with their hashes. This follow-up can only add "proved in follow-up 2 (added
helpers)" next to a program that was UNKNOWN, or report a FAIL.

## Why the 8 were UNKNOWN (read from the counted run's logs)

Follow-up 1 showed that depth is not the cause: to 384 half clocks the claim still failed the induction
step. With every helper present, the first helper that fails the induction step (k = 6 and 12) is:

- pdm_mic, prbs_tx, spi_fast, spi_master: `h_e0_rx_count`. Cause found in the RTL: the RX FIFO read is
  two-phase. `host_load` sets the engine register `pop_armed`, and `host_commit` pops only where it is set
  (`src/pe_engine.v`). The harness neither exposed nor constrained `pop_armed`, so an induction start state
  can hold different flags in the two chips with equal RX levels. Then one host commit pops one FIFO only.
  The free host may wait any number of clocks before a load, so no depth removes that state. The greedy
  drop rule then dropped `rx_count`, and after it done, fetch, pc and stalled.
- reflex: `h_e0_fetch` and `h_e0_done`. The candidate is the state in front of `pin_in` on the environment
  pin: the harness's half-clock input register and the core's first synchronizer flop `sync1`. The
  environment assumption constrains only the harness inputs.
- vga_sync, vga_pixels, vga_plasma: `h_e0_y_pc*` (Y helpers guarded by the PC). The cause is not identified.
  A diagnostic trace runs alongside (below); vga_sync is not in this follow-up.

## What changes (and only this)

One generator option, off by default: `NIALL_VARIANT=fu2` (commit 7265477f on branch `timing-proofs`).
Without it, every generated harness is byte-identical to the counted run's (the 8 starting hashes in
`FOLLOWUP-1.md`, checked 15 Dec on the Mac, generation only). With it, `gen.py` adds these helpers. Like
every `h_*`, they are **asserted and proved, never assumed**. A helper false from reset is dropped and
listed:

| helper | where | meaning |
|---|---|---|
| `h_e<e>_pop_armed` | engines whose program uses the RX FIFO | `pop_armed` equal in both chips |
| `h_env_in` | programs with environment pins (reflex) | the harness's registered inputs equal on those pins |
| `h_env_sync1` | the same | the core's `sync1` equal on those pins |
| `h_e<e>_{x,y,crc}_eq` | a register that is not data by the configuration and that no decision reads | equal in both chips |

To read them, `formal/ni_pad.sh` also exposes `pop_armed` (each engine) and `sync1` (the core) as netlist
outputs. Nothing else in the netlist changes. `formal/ni_pad_chip.vh` connects them only when the harness
defines `NI_FU2`, which only fu2 harnesses do. `run.py`, `jobs.py`, `sw/`, the claim and `src/` are
unchanged (`src/` equals tag `v5-final`, `f730c7fc`).

Limits: the counted run's. 300 minutes of `run.py` per program, ladder 6, 12, 24, 48, 96 half clocks, at
most 30 minutes per induction step. The rest is `RULES.md` unchanged: the helper rule (dropped from reset;
from k = 12 dropped as not inductive when every claim holds), the 80-helper cap, the claim-only BMC and
the cover.

**Starting harnesses.** The launcher builds each program's fu2 `h0` and checks its sha256 against this
table before any solver step. A mismatch is ERROR (not a run):

| program | fu2 starting harness `h0.v` sha256 |
|---|---|
| pdm_mic | 6a64d69707128f8924b1c936eea38c17de8c05404983cb8830c418cffadaa8b8 |
| prbs_tx | 60736391da46aa3cacde9eb6adb9d6cd7906c5845600fbf819509f6b645d6f7a |
| reflex | a703b92ae3aa787d2c6d322acbcc41df7fd0defe733bf9511315de8382c165d9 |
| spi_fast | 7aa55f7318c6aa09fcfacdb40d78625078abc3f6b05504914f345863c187b31d |
| spi_master | 284ee60dfd28d2d90cf5fa90ff77d56c92e73593b90b53ebf516856db8e4a8a5 |
| vga_pixels | e10405e59c9d3297314bf301d395c33685459821123ce5888ef813d8aedff1e4 |
| vga_plasma | 3aa5e4052a2b82050b80538fcad7b15c351a35bacfc8a91dde217141e74269b6 |

**Tools.** OSS CAD Suite release 2026-12-11 (Yosys 0.71+234, git sha1 0cf34cb68; Yices 2.8.0), as in
follow-up 1. The launcher checks the Yosys version.

## Where it runs

The private repo's workflow `ni-followup-2.yaml`, on the self-hosted runner `home-pc-2` (owner's PC,
Docker `ubuntu:24.04`, 10 GB container cap). It runs 4 jobs, 2 programs each, in this order: pdm_mic +
prbs_tx, spi_fast + spi_master, reflex + vga_pixels, vga_plasma alone.

## Verdicts

As `RULES.md`, with the limits above:

- **PASS (proved)**: for some k in the ladder, two checks pass on the full property:
  - BMC from reset to depth k, with every remaining assertion;
  - k-induction at depth k, with every remaining assertion (every `claim_*` and every remaining `h_*`
    helper, the added ones included).

  Only `<program>.json` with verdict `PASS` counts. A helper that was dropped weakens nothing, because the
  claim is asserted throughout. Dropped helpers are listed. Report it as "proved in follow-up 2 (added
  helpers, k = ...)".
- **FAIL**: a BMC from reset violates a `claim_*` assertion. Published as it falls, with its trace; never
  rerun.
- **UNKNOWN (not proved)**: neither, within the limits. The program is reported by name as not proved.
- **ERROR** before any solver step: not a run. It may be dispatched again, and the errored attempt is listed.

## Diagnostic (not a verdict)

In the same workflow, one job runs one k-induction step at k = 12 on vga_sync's counted-run starting harness
(no fu2, no helper dropped), with the counterexample VCD. `formal/niall/vcd_diff.py` lists the a/b signal
pairs that differ in its first and last steps. It is used only to design a later helper for the vga programs.

## Which run counts

The first run of `ni-followup-2.yaml` that reaches a verdict for all 7 programs is the result. Per program,
the first verdict reached is the result. Run ID, verdicts, k, seconds, dropped helpers and final harness
sha256 go in `FOLLOWUP-2-results.md`, whatever they are. The write-up changes only with the owner's say-so.
