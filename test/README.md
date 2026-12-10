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


## Running the checks locally

```bash
python3.12 -m venv .venv && . .venv/bin/activate && pip install -r test/requirements.txt && ./reproduce.sh -j4
export PYTHONPATH=$PWD/sw          # so `from pemu import ...` works from any folder
```

Native tools first: macOS `brew install python@3.12 yosys yices2 node` plus Icarus Verilog 12 (below); Ubuntu `sudo apt install python3-venv python3-pip python3-dev build-essential git iverilog nodejs`, plus [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build/releases) at the end of `PATH` for the proofs. The simulations need Icarus Verilog 12: Icarus 13 (Homebrew's current `icarus-verilog`, and the one inside OSS CAD Suite) rejects the RTL with "Unable to bind wire/reg/memory" errors, so OSS CAD Suite must not come first on `PATH`. `sigrok-cli` is optional (`brew install sigrok-cli` pulls about 50 Homebrew formulae; `apt install sigrok-cli` is quick): without it the `sigrok-cli` stage reports SKIP, and every verdict comes from sigrok's decoders run in-process by the stand-in. CI runs the real `sigrok-cli` on every push.

### Icarus Verilog 12 on macOS

Homebrew ships only Icarus 13. Build 12 once (about 3 minutes):

```bash
brew install autoconf bison
cd ~ && curl -sSL https://github.com/steveicarus/iverilog/archive/refs/tags/v12_0.tar.gz | tar -xz
(cd ~/iverilog-12_0 && export PATH="$(brew --prefix bison)/bin:$PATH" && sh autoconf.sh && ./configure --prefix="$HOME/iverilog-12" && make -j4 && make install)
export PATH="$HOME/iverilog-12/bin:$PATH"    # add this line to ~/.zshrc to keep it
```

The quick run takes 30–45 minutes on four cores (40 co-simulation seeds, 12 sampled mutations). `--full` adds 150 seeds, every mutation and the program proofs (about 2 hours in CI, [48274160339](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48274160339)). `--pads` adds the whole-chip pad proof (28 and 19 minutes for its two jobs in CI, [48342880770](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770)).

Single checks:

```bash
(cd sw && python -m pytest -q -n 4 tests)      # model, assembler, firmware: 28 min on one core in CI, -n 4 splits it
(cd sw && python -m pemu.asm programs/uart_tx.pasm)
python3 stranger/judge.py maple_bus            # one blind-draw verdict on the model
```

`stranger/judge.py` judges with sigrok's decoders run in-process by the stand-in (`sw/pemu/sigrok.py`); the real `sigrok-cli` judges only the traces it exports with `--export OUT` (see the docstring at the top of `stranger/judge.py`). It takes protocol names only.

For direct cocotb `make` commands, use a path without spaces; `reproduce.sh` handles spaces itself.

