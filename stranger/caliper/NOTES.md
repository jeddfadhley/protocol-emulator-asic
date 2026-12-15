# caliper on PEMU

**Claimed grade: pass**

Judge's last output line (stand-in decoder, local run, rng seed "dry-run"):

    caliper: PASS  (124577 clocks, decoder caliper)

I also ran the same scenario with seeds 0-4 through the stand-in decoder.
All five matched, with no warning annotations.

`sigrok-cli` is not installed in this sandbox, so the second judge
(`pemu.sigrok_cli compare`) could not be run here. The export step itself
succeeded.

## Firmware

- `caliper_tx.pasm`: **8 instructions** (engine 0, `.side_set 1`).
  CLK = pin 8 (side-set), DATA = pin 9 (`out pins, 1`, `out_right` so LSB
  first). One bit = 6 ticks: DATA changes while CLK is low (3 ticks), then
  CLK is high for 3 ticks. The decoder samples DATA on the rising edge.
  `CLKDIV = 49` makes a tick 1 us, so a bit takes 6 us (about 167 kHz) and a
  24-bit packet takes about 150 us. That is far inside the decoder's 10 ms
  inter-bit timeout.
- Each packet is two `pull`s: 16 value bits from the first word, then 8 flag
  bits from the low byte of the second word.

## Host

The host does nothing except set up the engine and push two words per
packet: the raw 16-bit value and the flag byte. It computes no checksum
and no bits. There is no reply direction, because the caliper protocol is
one-way.

The messages are 16 random packets: value = `rng.randrange(65536)`, and the
sign flag (bit 4) and inch flag (bit 7) are each set with probability 1/2.
The other flag bits are 0. The expected text is `{number}{unit}`: the value,
negated if the sign flag is set, divided by 2000 with unit `in`, or by 100
with unit `mm`. This is the decoder's own Python formatting with the
default options (`unit=keep`, `changes=no`), so a float such as `-123.45mm`
or `6.1725in`. A negative zero prints as `0.0`, the same as in the decoder.

## Manual notes / decisions

- The manual was clear enough for this protocol. The UART worked example in
  programming.md and the `spi_master.pasm` side-set clock pattern were all I
  needed.
- I could not find a description of the `HostApi` helpers (`setup`,
  `start`, `send`) in the manual (programming.md "Host side" shows only
  `load_writes`/`config_writes`). I read them from `sw/pemu/hostapi.py`.
- Decision: CLK idles low and data is sampled on rising edges. The decoder
  only looks at rising edges, so the idle polarity is free. Low matches
  `PIN_OUT`'s reset value, so the line shows no false edge at start-up.
- Decision: packets are sent back to back with no gap. The decoder resets
  after every 24 bits, and a gap is only needed for real hardware.
- Pins 8-14 are always driven, so no `PIN_OE` write is needed.
