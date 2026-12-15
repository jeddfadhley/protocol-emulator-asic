# Reflex latency on the bench

This page measures one input-to-output delay of Chronium on the Basys 3
with the R&S RTB2004 scope, first with the host bus idle, then with the
host bus as busy as the link allows. The claim being tested is proved in
[`formal/lat_reflex.v`](../formal/lat_reflex.v) (docs/isa.md section 2.1,
"Reflex latency"):

> Engine 0 runs `wait 0 pin 0` then `set pins, 1` at CLKDIV 0. OUT goes
> high exactly at rising edge k + 3, where k is the edge that first samples
> IN low. Host traffic and the other engines do not move it. Each host write
> to engine 0's own instruction memory that lands in the two clocks after
> edge k moves that edge one clock later.

An asynchronous input falls somewhere in the clock before edge k, so on a
scope triggered on IN, OUT's rising edge lies in a **band exactly one clock
wide: 60 to 80 ns at 50 MHz**, plus a fixed input and output delay of the
FPGA's pads and routing (a few ns to about 15 ns). The band must not move or
widen under host traffic.

**Status.** The script and the expected numbers are checked on the Python
model (`sw/tests/test_reflexbench.py`: 1,409 falling edges under `hammer`
traffic, all exactly 3 clocks; under `imem`, 7 of 1,856 moved by one clock and
none by more) and on the RTL with an asynchronous input
(`test/test.py::test_reflex_latency_band`: 200 edges, 60.05 to 79.98 ns).
The current bitstream has been measured on a Basys 3 once, with a XIAO
RP2040 as a 5 ns sampled edge timer instead of this page's RP2350 bench:
the band was 20.0 ± 0.3 ns wide and did not move under `hammer` or `imem`
traffic ([board-probe.md](board-probe.md)). This page's own bench has not
been run. If step 2 fails, stop and use the fallback at the end.

## What you need

- Basys 3 with the `pemu_basys3.bit` bitstream (step 1), USB cable.
- RP2350 board with MicroPython, as the input signal source. Its crystal is
  independent of the Basys 3's, so its edges fall at every phase of the
  Chronium clock, which is what fills the band.
- RTB2004, two 10:1 passive probes, short ground leads.
- Three male–male jumper wires.

## 1. Load the design

```bash
gh run download 48274166148 --repo jeddfadhley/protocol-emulator-asic -n pemu_basys3
openFPGALoader -b basys3 pemu_basys3.bit
```

(basys3 workflow run 48274166148, commit 269e657b: the same chip RTL as this
branch. docs/fpga.md sections 4 and 5 give the details.)

## 2. Check the link

From the `sw` folder:

```bash
python3 -m pemu.fpga check
```

Expect `Chronium clocked at 50.000 MHz` and chip ID 0x5045, version 5. If the ID
does not read, stop here: the board is not running the design, and the
measurement below cannot be made.

## 3. Wiring

| Signal | From | To | Scope |
|---|---|---|---|
| IN (pin 11, `ui_in[3]`) | RP2350 GPIO 15 | Basys 3 **JC3** | **CH1** tip on JC3 |
| OUT (pin 9, `uo_out[1]`) | Basys 3 **JB2** | — | **CH2** tip on JB2 |
| Ground | RP2350 GND | Basys 3 **JC5** | both ground leads on **JB5**/**JC5** |

Pmod pins 5 and 11 are ground, 6 and 12 are 3.3 V: connect nothing to 3.3 V.
Engine 1 toggles pin 10 (**JB3**) the whole time, if you want to see it on
CH3.

## 4. The input signal (RP2350, MicroPython REPL)

```python
from machine import Pin, PWM
p = PWM(Pin(15)); p.freq(97_000); p.duty_u16(32768)
```

A 97 kHz square wave: each level lasts about 5 µs, far longer than the
response. Any frequency between 10 kHz and 1 MHz works; avoid round
multiples of 1 MHz.

## 5. Scope settings

- CH1 and CH2: 1 V/div, 10:1 probes, DC coupling.
- Trigger: edge, CH1, **falling**, level 1.65 V, normal mode.
- Horizontal: **20 ns/div**, trigger point two divisions from the left
  (the screen shows about -40 to +160 ns).
- Display: **persistence infinite**.
- Measurement (if available): Delay CH1 falling to CH2 rising, with
  statistics on (min, max, count). Otherwise use the two time cursors on
  the earliest and latest CH2 crossings of 1.65 V.

## 6. Measurements

Clear the persistence (and the statistics) at the start of each run, let it
accumulate for at least 30 s, then save a screenshot and write down min,
max and width.

| Run | Command | Expected | Save as |
|---|---|---|---|
| a. idle | `python3 -m pemu.reflexbench --traffic none` | one band, CH2 rising 60–80 ns after CH1 falls, plus the fixed pad delay; width 20 ns | `reflex-idle.png` |
| b. host hammering | `python3 -m pemu.reflexbench --traffic hammer --seconds 120` | the same band: same min, same max (within the 0.4 ns sample interval), same width | `reflex-hammer.png` |
| c. IMEM writes to engine 0 | `python3 -m pemu.reflexbench --traffic imem --seconds 120` | the same band, plus a few faint traces exactly 20 ns later (80–100 ns + pad delay), never further | `reflex-imem.png` |
| d. (optional) CLKDIV 3 | `python3 -m pemu.reflexbench --clkdiv 3 --traffic none` | a band four clocks wide, 120–200 ns + pad delay | `reflex-div3.png` |

`--traffic none` sets the chip up and exits; the program keeps running.
Run b and c start by setting it up again. `hammer` sends, in a loop:
packet-RAM write bursts (256 words) and read bursts, words to engine 0's own
TX FIFO, X and Y, STATUS and TIME reads, flag writes, pin 14 set/clear,
PIN_IN reads, and writes to engine 1's program memory. None of it may move
the band (theorem variant A). `imem` adds writes to engine 0's program
memory (unused words), which may move a single edge by exactly one clock
(variant B).

The serial link limits the traffic to about one SPI word per thousand
clocks, far below the chip's limit of one per 128. The proof covers any
rate, up to one access every clock.

**Pass:** run a's width is 20 ns (± 1 ns); runs a and b show the same min and
max; run c adds traces only at +20 ns. Write the numbers into the table in
docs/verification.md ("Latency").

## Fallback without the board: timed gate-level run

`test/test.py::test_reflex_latency_band` runs the same setup on the
routed netlist with the layout's own cell delays (SDF), drops IN at random
picosecond offsets inside the clock while the SPI host streams packet-RAM,
FIFO, register and program-memory traffic, and prints the delay histogram.
It fails if the band is wider than one clock (+0.1 ns) or starts before
3 clocks.

```bash
gh workflow run gl-timed.yaml --ref reflex-proof -f gds_run_id=48222617918 \
  -f corners=typ,slow,fast -f shards=1 -f filter=test_reflex_latency_band
```

Results: see docs/verification.md ("Latency").
