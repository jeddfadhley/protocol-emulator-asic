# Examiner notes: tlc5620

Spec relied on (from memory, no network): TI datasheet SLAS081, TLC5620C/TLC5620I
"Quadruple 8-bit digital-to-analog converters",
https://www.ti.com/lit/ds/symlink/tlc5620.pdf:
- Principles of operation, "Data interface": with LOAD high, DATA is clocked
  in on each falling edge of CLK; after all bits, LOAD pulsed low transfers the
  word; if LDAC is low the output updates on LOAD's falling edge, else when
  LDAC is later pulsed low.
- Table 1 (serial input decode): word A1 A0 RNG D7..D0, MSB first; 00=A .. 11=D.
- Table 2 / output equation: Vo = REF x CODE/256 x (1 + RNG).
- Recommended operating conditions, timing requirements (VDD = 5 V):
  tsu(DATA-CLK) 50 ns, tv(DATA-CLK) 50 ns, tsu(CLK-LOAD) 50 ns,
  tsu(LOAD-CLK) 50 ns, tw(CLKH) 50 ns, tw(CLKL) 50 ns, tw(LOAD) 250 ns,
  tw(LDAC) 250 ns, CLK frequency max 1 MHz.

## Choices
- **Mode: LDAC held low** ("LOAD-controlled update", the datasheet's first
  timing figure, and how most boards wire it). One message = one 11-bit word +
  one LOAD pulse. The LDAC-controlled mode would need a second kind of message
  and only adds a strobe; I kept one message kind. LDAC is mapped (pin 11) so
  the decoder sees it low; if the hand-in drove it high, the decoder would put
  the text in the register-write class and the test fails.
- **Annotation: `voltage-update`** (the class used when LDAC is low). It carries
  the DAC name and REF x value/256 x gain; the per-field classes carry only one
  field each. The all-DAC update class only fires on LDAC falling edges, which
  this mode does not have. Limitation: RNG is invisible when value = 0, and
  (value, x2) equals (2 x value, x1); a wrong RNG bit still changes the voltage
  for any nonzero value, so all three fields are checked in practice.
- **REF = 3.3 V** on all four (decoder default, and within the datasheet's REF
  range for VDD = 5 V). At 3.3 V one code step is 12.9 mV > 10 mV, so the
  two-decimal text distinguishes every code (2.5 V would not). Real x2 outputs
  above VDD would clip; that is analog and does not matter for the wire.
- **Clock 50 MHz**: a word at 1 MHz is ~12 us, far below the 40M-clock limit.
- **Messages**: 12 per run: 8 fixed (all DACs, both RNG values, codes 0, 1,
  0x7F, 0x80, 0x55, 0xAA, 255 twice), shuffled, plus 4 random (code 1..255).
  Payload bits: 11 (2 address + 1 RNG + 8 code) -> host may write 6 words.
- **MAX_CLOCKS 2,000,000**: a 1 MHz hand-in needs ~600 clocks per word,
  ~8k for 12; even a 10x slower clock plus slow RTL host writes stays far below
  1M, so 2M is > 2x margin. TAIL 10,000: the decoder emits on LOAD's fall, so
  any tail closes the frame.

## limits()
All from the timing-requirements table, converted to whole 20 ns clocks
rounding up (50 ns -> 3 clocks, 250 ns -> 13, 1000 ns -> 50): DATA setup and
hold around every CLK fall, CLK high/low widths, CLK fall-to-fall and
rise-to-rise >= 1000 ns (1 MHz), CLK fall -> LOAD fall, LOAD rise -> CLK fall,
LOAD low width. Plus, from "Data interface": no CLK fall while LOAD is low.
Not checked: bit count beyond 11 (the datasheet's 8-bit-byte figure shows
extra leading clocks are allowed, and the DAC keeps the last 11; fewer than 11
is caught by the decoder); tw(LDAC) (LDAC never pulses in this mode); idle
level of CLK (either is fine as long as the falling edges are right).

## Broken waveforms
- `value_lsb_first`: code sent D0..D7 (bit order mistake) -> wrong texts.
- `rng_bit_missing`: 10-bit word without RNG -> decoder says too short, no texts.
- `clock_5mhz`: SPI-style 5 MHz CLK -> CLK frequency limit (and hold).
- `load_pulse_100ns`: LOAD strobe 100 ns < tw(LOAD) 250 ns.
- `data_hold_20ns`: DATA changes 20 ns after each CLK fall (shifting on the
  same edge) -> tv(DATA-CLK) 50 ns; the decoder alone would accept it.

## Unsure
- The exact datasheet numbers are from memory. The 1 MHz CLK maximum in
  particular: if the real table allows faster, the test is tighter than the
  spec, but every correct 1 MHz transmitter passes either way, and the task
  sheet states the limit explicitly.
- tv(DATA-CLK) is read as a hold time after the CLK falling edge.
