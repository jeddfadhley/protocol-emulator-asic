# SPI controller (transmit side) on PEMU

**Claimed grade: pass**

Judge's last output line: `spi: PASS  (3458 clocks, decoder spi)`

## What it does

- Firmware: `spi_tx.pasm`, **5 instructions**, on engine 0. It drives SCK and CS#
  through side-set (2 bits, pins 8 and 9) and MOSI with `out pins, 1` (pin 10).
  The decoder runs in mode 0 (CPOL 0, CPHA 0), MSB first, 8-bit words, with CS# active low.
  Each bit takes 2 ticks: MOSI changes while SCK is low, then SCK is high for 1 tick.
  CLKDIV is 2, which gives an 8.33 MHz SCK.
- Each message is one CS# transfer of 1 to 16 random bytes, and there are 8 messages.
  CS# falls on the first bit and rises one tick after the last SCK falling edge.
  If the FIFO runs dry in the middle of a transfer, the engine stalls with SCK low
  and CS# still low. That is legal SPI.
- The annotation checked is `mosi-data`, the byte value in hex.
- Extra checks: 200 other seeds all pass with my own copy of the judge loop
  (`.tmp/seeds.py`). `mosi-transfer` shows one transfer per message, with the right
  bytes.

## What the host does besides feeding data

- Framing only. For each message it pushes a word holding (bit count − 1), then
  the bytes packed two to a 16-bit word, MSB first. The firmware sends every bit,
  counts the bits and drives CS#. The host computes nothing the protocol needs.
- Before starting the engine, the host sets CS# idle high with one `PIN_SET` write,
  the same way the UART example sets its idle level.

## Notes and things that were unclear

- Pins 8 to 14 come out of reset at 0 unless the `ui_in[7]` strap is high (section 1, Pins).
  So CS# reads low for the first few clocks of the trace, until the host's
  `PIN_SET`. The decoder then reports one empty `mosi-transfer` ("") at the
  start. That has no effect on `mosi-data` and raises no warning. I decided not to
  model the strap, because I could not see from the bench API how to drive `ui_in[7]`
  during reset.
- I could not run the second judge (the real sigrok-cli): `sigrok-cli` is not
  installed in this sandbox (`FileNotFoundError`). The export file was written, in
  `.tmp/exp`. The signal is plain mode-0 SPI with clean, well-separated edges
  (3 clocks per level at minimum), so I expect the same result there. I have not
  verified this.
- The manual was enough for this protocol. One small point: programming.md
  lists `spi_master.pasm` as an example, but that file has been removed from
  `sw/programs/`. jtag.pasm and i2s.pasm showed the same side-set pattern.
  In isa.md §2.4, it was not obvious at first that an explicit `pull` sets the
  OSR count to 0, so `out x, 16` straight after it does not autopull. The PULL
  entry in §3 says so ("The OSR count is cleared").
