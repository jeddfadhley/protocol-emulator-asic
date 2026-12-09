# PEMU testbenches

cocotb testbenches for the PEMU chip. See [../docs/verification.md](../docs/verification.md)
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
