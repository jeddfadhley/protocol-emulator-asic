# Data and edge times on the timed netlist

The timing guarantee says that data cannot move a pin change to another
clock. The proofs show this on the RTL. This test checks it on the
signed-off routed netlist, with the layout's own cell and wire delays.

The result: for all 17 qualifying programs, at all three corners, the data
moved no pin edge. The control program moved edges, so the test can fail.

## What was tested

| Item | Setting |
|---|---|
| Netlist | Final netlist of gds run [48342849016](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016), lock commit `05ab685`. The sha256 of every input is in [inputs.txt](../test/gl-claim-results/inputs.txt) |
| Delays | Cell delays and wire delays from the sign-off SDF. The cells' setup, hold and width checks stay on |
| Corners | Typical, slow and fast |
| Clock | 20 ns (50 MHz). Engines run at CLKDIV 0, so one tick is one clock. The VGA pairs keep their shipped 8:1 rate ratio |
| Simulator | Icarus Verilog from git master, as in the `gl-timed` wires mode |
| Programs | The 17 configurations that drive pins and that the [timing tool](timing-table.md) does not flag |
| Control | The UART that branches on each bit ([scrolly_branchy.pasm](site/scrolly_branchy.pasm)). The tool flags it |
| Data | 8 patterns per program: all 0x0000, all 0xFFFF, 0x5555, 0xAAAA and 4 seeded random streams |

The 17 are dac, dshot, i2s, irda_tx, irda_tx_min, pdm_mic, prbs_tx, reflex,
sd_cmd, spi_fast, spi_master, uart_tx, uart_tx_min, vga_pixels, vga_plasma,
vga_sync and ws2812. vga_pixels and vga_plasma run beside vga_sync, whose
flags they wait on.

"Data" means what the timing tool calls data. That covers transmit words,
input bit streams read by `in`, and host-set values such as a PRBS seed.
Everything else is the same in every pattern. The host writes the same
registers on the same clocks, and pins that waits read get the same levels.

The harness ([test_gl_claim.py](../test/test_gl_claim.py)) records every
change of `uo_out[6:0]`, `uio_out` and `uio_oe` in picoseconds. It runs
first on the RTL, which also records the clocks where the engines may write
each pin. The checker ([gl_claim.py](../test/gl_claim.py)) then pairs each
gate-level change with its RTL change.

## Pass rule

The rule was written down before the first gate-level run. A program passes
at a corner when all three checks hold for all 8 patterns.

1. Each gate-level change pairs one to one with an RTL change of the same
   pin and value. It lands less than one clock after it. A glitch or an X
   has no partner and fails.
2. On the RTL, the clocks where a pin may change are the same for all 8
   patterns.
3. No gate-level change falls on a clock where the first pattern has no
   write. The checker calls these off-grid edges.

The test passes only if all 17 pass at all three corners and the control
shows off-grid edges at every corner. The spread of delays across patterns
is reported separately.

## Result

**All 17 programs pass at all three corners, 51 of 51.** Off-grid edges are 0
everywhere. The full table is in
[summary.md](../test/gl-claim-results/summary.md).

**The control moved 263 edges at each corner.** Its gate-level edges follow
its RTL edges exactly. The RTL itself moves them, because the program
branches on each bit. With all-0 or all-1 bytes no edge moves, since every
bit takes the same branch.

**The delay never depends on the data.** For each pin and direction, the
delay from the clock edge has one value across all 8 patterns. The spread is
0 ps. Rise and fall differ by up to 220 ps on one pin at the slow corner.
That difference is the same for every data value.

| Pin | Typical (ps) | Slow (ps) | Fast (ps) |
|---|---|---|---|
| `uo_out[0]` rise / fall | 1590 / 1550 | 2450 / 2420 | 1070 / 1060 |
| `uo_out[1]` rise / fall | 1490 / 1540 | 2290 / 2380 | 1020 / 1060 |
| `uo_out[2]` rise / fall | 1500 / 1510 | 2300 / 2350 | 1020 / 1040 |
| `uio_out[0..7]`, all edges | 1590-1970 | 2480-3040 | 1090-1350 |
| `uio_oe[0..7]`, rising | 1400-1800 | 2160-2780 | 970-1240 |

The largest delay is 3,040 ps, well under half the 20 ns clock.

**The data reached the pins.** In 15 programs the 8 patterns gave 7 or 8
different waveforms. pdm_mic and reflex gave one each. pdm_mic's data only
enter its receive buffer, and reflex has no data path. For those two the
test shows only that data cannot disturb their timing.

**Timing checks.** Each simulation reported 13 to 20 timing-check messages.
They fall into two classes, which the `gl-timed` wires mode already accepts.

- Power-up: messages in the first 2 ns, before the first clock edge.
- The input synchroniser's first stage (`u_core.sync1`): one message per
  reset release, 9 per simulation at the typical and slow corners. The
  bench releases reset on a clock edge.

None falls inside a pattern's measured window. The lists are in
[timing-checks/](../test/gl-claim-results/timing-checks/).

## Limits

- **Simulation, not silicon.** The SDF gives one fixed delay per timing arc
  and corner. It does not model metastability, noise, crosstalk, IR drop,
  jitter or variation within a corner. A 0 ps spread means no
  data-dependent logic path, not zero jitter on a real chip.
- **Ports, not pads.** The test stops at the project's ports. Tiny
  Tapeout's pads, IO ring, multiplexer and board traces are not simulated.
  Their delay adds per pin, the same for all data.
- **Memories untimed.** The SRAM macros run as behavioural models, as in
  every gate-level run here. Their timing rests on static timing analysis.
- **A test, not a proof.** It used one clock, three nominal corners and 8
  patterns per program. Runs last 600 to 6,000 clocks after start. Pin maps
  are generic and some settings are shortened, such as short VGA tables.
- **No late writes.** None of the 17 uses a half-clock `late` write, so
  that path was not exercised.
- **Synchronous inputs.** Inputs change just after the falling clock edge.
  Asynchronous input timing is outside the claim.
- **Two runs.** The first full run stopped after 1 h 51 min, when its
  runner dropped out. It uploaded nothing. The workflow was split into one
  job per corner and run again. The harness and pass rule did not change.
- **Private runner.** Both runs used a private self-hosted runner, so their
  run pages are not public. The second, private run 48801714147, took
  6 h 23 min. Its inputs, raw edges and trimmed logs are in
  [test/gl-claim-results/](../test/gl-claim-results/README.md).

## Rerun it

Check the table from the recorded edges. This needs only Python.

```sh
mkdir -p /tmp/glc && tar -xzf test/gl-claim-results/edges.tar.gz -C /tmp/glc
python3 test/gl_claim.py /tmp/glc --json /tmp/glc/summary.json
cmp /tmp/glc/summary.json test/gl-claim-results/summary.json
```

Rerun the simulations on GitHub's own runners. Each job runs one program at
one corner and needs up to a few hours.

```sh
gh workflow run gl-claim.yaml                     # 18 jobs x 3 corners
gh workflow run gl-claim.yaml -f corners=typ -f jobs="uart_tx uart_tx_branchy"
```

The workflow ([gl-claim.yaml](../.github/workflows/gl-claim.yaml)) takes the
netlist and SDFs from gds run 48342849016. It checks their sha256 against
`inputs.txt` before it starts.
