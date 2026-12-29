# Chronium testbenches

cocotb testbenches for the Chronium chip (code name PEMU). See [../docs/verification.md](../docs/verification.md)
for the overall strategy.

| File | What it does |
|------|--------------|
| `test.py` + `rtl_bench.py` | chip-level tests through the SPI host pins: register access plus every protocol scenario from `../sw/pemu/scenarios.py` |
| `test_cosim.py` + `tb_core.v` | RTL core vs the Python reference model, compared every clock (`make TB=core`) |
| `mutate.py` | mutation testing: plants bugs in the RTL and checks the tests catch them |

Options for the co-simulation: `COSIM_SEEDS`, `COSIM_CYCLES`, `COSIM_SEED0`.

The [v5-final RTL coverage report](coverage/README.md) includes per-file results,
the classified gaps and instructions to reproduce both measurements.

cocotb's Makefile cannot cope with spaces in the project path; run from a path
without spaces (a symlink works).

## How to run

To run the RTL simulation:

```sh
make -B
```

The RTL tests and the co-simulation also run on Verilator (5.036 or later),
a second simulator that is about 1.5-2x faster here (the Python device
models and reference model, not the simulator, take most of the time).
Icarus stays the reference; `.github/workflows/verilator.yaml` checks that
every test gives the same result and the same clock count on both:

```sh
make SIM=verilator              # chip tests
make SIM=verilator TB=core      # co-simulation
make SIM=verilator WAVES=1      # with a waveform (tb.fst)
make SIM=verilator VERILATOR_RAND=2 VERILATOR_SEED=5   # random starting state
```

Verilator cannot build in a directory whose path has a space (even through
a symlink); copy the repository elsewhere.

To run gatelevel simulation, first harden your project and copy `../runs/wokwi/results/final/verilog/gl/{your_module_name}.v` to `gate_level_netlist.v`.

Then run:

```sh
make -B GATES=yes
```

If you wish to save the waveform in VCD format instead of FST format, edit tb.v to use `$dumpfile("tb.vcd");` and then run:

```sh
make -B FST=
```

This will generate `tb.vcd` instead of `tb.fst`.

## How to view the waveform file

Using GTKWave

```sh
gtkwave tb.fst tb.gtkw
```

Using Surfer

```sh
surfer tb.fst
```


## First five minutes

Run the commands from the repository root.

1. In the browser, no install: the [playground's UART example](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html#uart).
2. On a laptop with Python 3.10 or later and nothing else: `(cd sw && python3 -m pemu.asm programs/uart_tx.pasm)` prints the 6 program words; `(cd sw && python3 hello_uart.py)` runs them on the cycle-exact model and decodes `Hi` from `uo_out[4]` ([sw/hello_uart.py](../sw/hello_uart.py)).
3. On the Tiny Tapeout demo board: [docs/tt-demoboard.md](../docs/tt-demoboard.md), then `import chronium; chronium.hello()`.
4. Six checks with one command each and what to expect: [Check it yourself](../docs/writeup.md#check-it-yourself). On clean Ubuntu 24.04 machines the first five took 15 to 23 minutes in all, setup included ([record](../docs/repro-check.md)). One of them reruns a protocol a fresh agent wrote blind, from the repository root: `python3 stranger/judge.py maple_bus`.

## Reproduce

From a fresh clone (macOS or Ubuntu 24.04), or in a [Codespace](https://codespaces.new/jeddfadhley/protocol-emulator-asic?quickstart=1):

```bash
python3.12 -m venv .venv && . .venv/bin/activate && pip install -r test/requirements.txt && ./reproduce.sh -j4
```

The quick run takes 30–45 minutes on four cores. The simulation stages need Icarus Verilog 12. Homebrew now ships Icarus 13, which rejects the RTL, so on macOS they run in the Codespace ([record](../docs/repro-check.md)). Native tools, `--full`, `--pads` and single checks: [Running the checks locally](#running-the-checks-locally). Pins and electrical use: [datasheet](../docs/info.md). Manual: [docs/isa.md](../docs/isa.md).

## Running the checks locally

```bash
python3.12 -m venv .venv && . .venv/bin/activate && pip install -r test/requirements.txt && ./reproduce.sh -j4
export PYTHONPATH=$PWD/sw          # so `from pemu import ...` works from any folder
```

Native tools first: macOS `brew install python@3.12 yosys yices2 node` (proofs and model checks only); Ubuntu `sudo apt install python3-venv python3-pip python3-dev build-essential git iverilog nodejs`, plus [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build/releases) at the end of `PATH` for the proofs. The simulations need Icarus Verilog 12, except `test/stranger_rtl.py`, which defaults to Verilator 5.036 or later (`--sim icarus` for Icarus; Verilator is in OSS CAD Suite and `brew install verilator`): Icarus 13 (Homebrew's current `icarus-verilog`) rejects the RTL with "Unable to bind wire/reg/memory" errors. OSS CAD Suite carries its own `iverilog`, so it must not come first on `PATH`. Homebrew no longer ships Icarus 12, and Icarus 12 does not build from source with the current macOS SDK, so on a Mac run the simulations in the Codespace or the dev container (`.devcontainer/`). `sigrok-cli` is optional (`brew install sigrok-cli` pulls about 50 Homebrew formulae; `apt install sigrok-cli` is quick): without it the `sigrok-cli` stage reports SKIP, and every verdict comes from sigrok's decoders run in-process by the stand-in. CI runs the real `sigrok-cli` on every push.

The quick run takes 30–45 minutes on four cores (40 co-simulation seeds, 12 sampled mutations). `--full` adds 150 seeds, every mutation and the program proofs (about 5 hours in CI, [52476868002](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/52476868002)). `--pads` adds the whole-chip pad proof (28 and 19 minutes for its two jobs in CI, [48342880770](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770)).

Single checks:

```bash
(cd sw && python -m pytest -q -n 4 tests)      # model, assembler, firmware: 28 min on one core in CI, -n 4 splits it
(cd sw && python -m pemu.asm programs/uart_tx.pasm)
python3 stranger/judge.py maple_bus            # one blind-draw verdict on the model
```

`stranger/judge.py` judges with sigrok's decoders run in-process by the stand-in (`sw/pemu/sigrok.py`); the real `sigrok-cli` judges only the traces it exports with `--export OUT` (see the docstring at the top of `stranger/judge.py`). It takes protocol names only.

For direct cocotb `make` commands, use a path without spaces; `reproduce.sh` handles spaces itself.

