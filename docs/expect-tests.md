# Expect tests: ASCII waveforms

`sw/tests/test_expect_waves.py` runs real firmware from `sw/programs` on the
Python model, draws the pins as text with `sw/pemu/wave.py`, and compares
the drawing with a committed file in `sw/tests/expect/`. A change in timing
shows up as a diff of the waveform. Each test also asserts the timing rule
it draws, so accepting a new drawing cannot hide a wrong one.

## Reading a waveform

```
# uart_tx, CLKDIV 1, byte 0x4B, 8N1, LSB first. 1 bit = 8 ticks = 16 clocks.
# Clock 0 is the start bit; the byte was pushed at clock -5.
# bits: S start, data bits LSB first, P stop
clock      0    10   20   30   40   50   60   70   80   90   100  110  120  130  140  150  160    (1 column = 2 clocks)
        ...|....|....|....|....|....|....|....|....|....|....|....|....|....|....|....|....|..
bits          S       1       1       0       1       0       0       1       0       P
        ___        ________________        ________                ________        ___________
TX         |_______|               |_______|       |_______________|       |_______|

runs, in clocks, from clock -6:
TX      1x6 0x16 1x32 0x16 1x16 0x32 1x16 0x16 1x22
```

- **Ruler.** Clock numbers are relative to the event named in the header
  (here the start bit). `|` marks a labelled clock, `.` every other clock.
  The unit is on the right: one column per clock, per `scale` clocks
  (UART, CAN), or per half clock (Ethernet, reset).
- **Signals.** Each signal takes two rows. The upper row has `_` while the
  signal is 1, the lower row `_` while it is 0, and `|` in the column where
  it changes. `-` in the lower row means the chip has released the pin
  (`PIN_OE` = 0). `X` marks a column whose clocks disagree (only possible
  when one column covers several clocks).
- **bits.** Labels placed at the clock they describe.
- **runs.** The exact length of every run, in clocks: `0x16` is 16 clocks at
  0, `z` released, `2.5` two and a half clocks. These are the numbers to
  check against the spec.

Half-clock drawings sample each clock twice: before the falling edge, then
after it. That shows `mov pins, x late` (docs/isa.md section 1, half-clock
timing), which moves a pad on the falling edge.

## The tests

| File | Firmware | Timing it shows (and asserts) | Source of the rule |
|------|----------|-------------------------------|--------------------|
| `uart_tx_byte` | `uart_tx`, CLKDIV 1 | 1 bit = 8 ticks = 16 clocks | `uart_tx.pasm`; isa.md 2.1 (a tick every CLKDIV+1 clocks) |
| `spi_master_mode0` | `spi_master`, CLKDIV 0 | SCK 2 clocks high, 2 low; MOSI changes 1 clock before each rise; 0x9F out, 0xA5 in | `spi_master.pasm` |
| `i2c_start_address_ack` | `i2c_master`, CLKDIV 0 | START 4 clocks before SCL falls; SCL low 5, high 7; target ACK in the 9th bit | `i2c_master.pasm`; verification.md (t_HD;STA >= 4, t_LOW >= 5, t_HIGH >= 3) |
| `can_frame_start` | `can_tx`, CLKDIV 1 | 1 bit = 25 ticks = 50 clocks; a stuff bit after 5 equal bits | `can_tx.pasm`; `sw/pemu/can.py` |
| `eth_link_pulse` | `eth_tx` | link pulse 5 clocks (100 ns), every 30 ticks with TIMEOUT 20 | `eth_tx.pasm`; `scenarios.eth_tx_cfg` |
| `eth_preamble` | `eth_tx` | each Manchester half 2.5 clocks (50 ns), each bit 5 | ethernet.md; isa.md 1 (half-clock timing) |
| `pad_release_model` | none (host writes, then reset) | `uio_out[0]` and `uio_oe[0]` clear on the same edge; the pulled-up wire stays high | isa.md 1 (`PIN_OE` resets to 0, reset strap) |
| `pad_release_rtl` | RTL, `test_a16_reset_drive_to_release` | from an Icarus VCD: `uio_oe[0]` clears first and `uio_out[0]` holds through that release edge, clearing one clock later; the pulled-up wire stays high. The model drawing above clears both on one edge; the two differ only in `uio_out[0]` while `uio_oe[0]` is 0, which no pin can show | `test/test.py`, isa.md 1 (release retention) |

The I2C high time is 7 clocks rather than the minimum because the WAIT that
allows clock stretching sees SCL rise 3 clocks after releasing it: one for
the pad, two for the input synchronizer.

## Running and updating

```
cd sw
python -m pytest tests/test_expect_waves.py            # compare
python -m pytest tests/test_expect_waves.py --update   # rewrite the .expected files
git diff tests/expect/                                  # review what changed
```

`--update` only rewrites the drawings. The numeric assertions still run,
so a drawing that breaks a timing rule fails either way.

## Drawing the RTL

`pemu.wave.VcdProbe` reads the same pins from a VCD of the cocotb bench
(`test/tb.v` dumps `tb`), so the RTL can be drawn with the same `render`.
Icarus writes VCD text when the bench is built without `-fst`:

```
cd test
make FST= COCOTB_TEST_FILTER=test_a16_reset_drive_to_release   # VCD text, named tb.fst
cd ../sw
PEMU_WAVE_VCD=../test/tb.fst python -m pytest tests/test_expect_waves.py -k rtl
```

Without `PEMU_WAVE_VCD` the RTL test is skipped. An FST file is converted
with `fst2vcd` (GTKWave) if it is installed.

## Drawing your own

```python
from pemu.bench import ModelBench
from pemu.wave import Probe, pad, render

b = ModelBench()
p = b.monitor(Probe(b.core, b))
# ... set up and run firmware on b ...
print(render(p, [("TX", pad(12))], start=0, end=200, scale=2))
```

Signal getters: `pad(pin)` the wire level (devices and pull-ups included),
`drive(pin)` what the chip drives (released shows as `-`), `oe(pin)`,
`out(pin)` (`PIN_OUT` whether or not enabled).
