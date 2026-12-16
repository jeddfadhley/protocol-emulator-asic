# SPI host-port proofs on the lock commit's RTL: pre-registration (16 Dec 2026)

Status: committed 16 Dec 2026, before the counted run. Owner approved the plan ("yes start the plan", 16 Dec).
This file is not edited after the run. Results go in a new file, `docs/spi-proofs-results.md`.

## Why

The SPI host-port proofs in this folder ran once, on 9 Dec 2026 (ledger: [`theorems.md`](theorems.md), [`attempts.tsv`](attempts.tsv)).
They are in no workflow, and `docs/verification.md` does not cite them.
This run repeats them, unchanged, on the RTL of the lock commit `05ab6850`, in a public workflow.

`src/pe_spi.v` is the same file at `65634bd`, at the lock commit and on main (git blob `21b8b364f2a1e9cab7e5ee75a15d8c5dce3cef72` in all three).
`git diff 05ab6850 HEAD -- src/` is empty on main at `148c3758`.

## What will be run

Workflow [`.github/workflows/formal-spi.yaml`](../../.github/workflows/formal-spi.yaml), job `prove`, on GitHub's `ubuntu-24.04` runner with the OSS CAD Suite (Yosys, `yosys-smtbmc`, Yices).
These proofs take seconds to about a minute each (ledger), so they do not need the home runner.

1. A gate: no prover runs unless `src/` equals the lock commit's `src/` exactly. `spi_readback.sh` runs even if `run.sh` fails.
2. [`run.sh`](run.sh), unchanged, default settings. It proves:
   - `dma_window`: DMA descriptor address windows (BMC 64, induction 12, covers);
   - `spi_words`: command and word bit counts, the write strobe and the read-commit strobe, with SCK, CS and MOSI free (BMC 64, induction 12);
   - `spi_words_rated`: covers at the rated SCK (one eighth of the system clock);
   - `spi_payload`: direction, address, burst address increment, fixed FIFO and RAM addresses, and the 16-bit write word, from free SCK, CS and MOSI (BMC 64, induction 12);
   - `spi_burst`: covers for two-word read and write bursts.
3. [`spi_readback.sh`](spi_readback.sh), unchanged, default settings. It proves:
   - `spi_readback`: a mode-0 read burst at a fixed SCK rate. Each MISO bit is the matching bit of the bus word loaded on the read strobe; the prefetch, load and commit strobes fall on the right clocks (BMC 1,024, induction 192, covers);
   - `spi_readback_variable`: the same with variable SCK. The host may launch on either clock edge and hold each SCK level for any number of clocks once a four-clock minimum is met (BMC 320, induction 32, covers).

Each script stops at the first prover call that does not pass.
The job runs each script under `sh -x`, so the log shows every prover call next to its status.
[`spi_results.py`](spi_results.py) reads the logs and writes one JSON record per prover call, with the tool versions and the commit.

## What counts as a pass

- The `src/` gate passes, and both scripts exit 0.
- Every `yosys-smtbmc` call in the two logs reports `PASSED`: every BMC, every induction step and every cover.
- The covers are the check that the assumptions are not vacuous.

Any other outcome is published as it is: a FAILED call, a timeout or an error in a prover call counts as not proved.

## Which run counts

The first `workflow_dispatch` run of `formal-spi.yaml` on `main` after this file is on main.
If that run stops in setup before any prover starts (checkout, tool install), the stop is recorded in a deviation note and the next dispatch counts.
Runs started by later pushes to `src/pe_spi.v` or the SPI proof files are regression checks, not this result.

## What a pass would say, and what it would not

It would say the SPI host port of the lock commit's RTL meets these properties for all time, under the stated host assumptions.
The proofs are on RTL, not on the netlist or the layout.
The read-back proofs model a read burst. Writes are covered by `spi_payload`.
The variable-rate proof assumes each SCK level lasts at least four system clocks.
