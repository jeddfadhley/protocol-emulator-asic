# Examiner notes: i2c (Round 5)

Spec relied on: NXP UM10204 "I2C-bus specification and user manual", Rev. 7.0
(1 Oct 2021): 3.1.1 (SDA/SCL, open drain, pull-ups), 3.1.3 (data validity),
3.1.4 (START/STOP), 3.1.5 (byte format, MSB first), 3.1.6 (ACK/NACK), 3.1.9
(clock stretching is optional for targets), 3.1.10 (7-bit address + R/W),
3.1.12 + Table 3 (reserved addresses), 6.1 Table 10 + Figure 38 (Standard-mode
timing). Written from memory (no network); the Table 10 Standard-mode values
used are the long-standing ones (unchanged since Rev. 3).

## Choices

- **Role and mode.** The chip is the single controller doing write transfers,
  Standard-mode (<= 100 kHz), 7-bit addressing: the base case of the spec and
  what most targets (EEPROMs, sensors) accept. Reads are left out: the bytes
  would come from the peer, not from the message, so they carry none of the
  message content; 10-bit addressing and general call are rare and are left out.
- **Pins.** SCL = uio 0, SDA = uio 1, both open drain on uio pins (pulled up), as the
  bus is wired in practice. The target drives SDA (ACK). It does not stretch SCL:
  stretching is optional for targets (3.1.9) and most targets cannot stretch.
- **Clock.** 50 MHz. One shortest frame (S, address, P) is about 100 us = 5,000 clocks.
- **Annotation class: `data-write`.** It carries the data bytes, which are most of
  the message. The address (shown in another class) is therefore checked in
  limits() by an independent edge-level parse of the trace: one START..STOP per
  message, 9 clocks per byte, address byte = addr<<1 with R/W = 0, data bytes,
  ACK after every byte, no repeated START, no SCL pulses outside transfers. Without
  this a firmware that sent the wrong address, or an unshifted address with an even
  value, would pass. This goes slightly beyond "timing only" in limits(); I decided
  that the address is part of the message and must be judged somewhere.
- **Messages.** 14 per run: addresses 0x08..0x77 (Table 3 reserves 0000xxx and
  1111xxx; 11110xx would also turn into 10-bit addressing), always including 0x08
  and 0x77. Lengths 0, 1, 2, 16, one of 40..64, nine of 1..16. Patterns: one all
  0x00, one all 0xFF, one 0xAA/0x55, the rest random with 0x00/0x01/0x7F/0x80/0xFE/0xFF
  planted. The zero-length message is an address-only transfer (bus scan /
  quick command); it adds no data-write text and is judged only by limits().
- **Payload bits.** 7 + 8 x data bytes (the R/W bit is fixed, not information).
- **MAX_CLOCKS = 4,000,000.** Worst case: 14 + 227 bytes x 9 clocks x 10 us
  = 1.08 M clocks at 100 kHz, plus per-message overhead (synth: ~0.85 M). More than 3x.
  **TAIL_CLOCKS = 20,000** (400 us): the decoder closes a transfer on STOP, at once.

## Limits (Table 10, Standard-mode, all on the wire, 20 ns resolution)

fSCL <= 100 kHz (rise-to-rise and fall-to-fall periods >= 10 us inside a transfer);
tLOW >= 4.7 us; tHIGH >= 4.0 us; tHD;STA >= 4.0 us; tSU;DAT >= 250 ns;
tVD;DAT / tVD;ACK <= 3.45 us; tHD;DAT >= 0 (SDA never changes on an SCL rising
clock or while SCL is high, except S/P); tSU;STO >= 4.0 us; tBUF >= 4.7 us.
Boundary values were tested: 235 clocks low passes, 234 fails; 172 clocks to an
SDA change passes, 173 fails; and so on. Rise/fall times (tr, tf), spike
suppression (tSP) and bus capacitance are analog and cannot be seen in a digital
trace; not checked. tSU;STA is not checked because a repeated START is already
an error here.

Unsure points / decisions:
- tVD;DAT is applied to every low period that precedes a clocked bit, including
  the first one after START. It is not applied to the low period before STOP (SDA
  going low to prepare STOP is not a data bit). Note tLOW >= 4.7 + tVD <= 3.45
  makes tSU;DAT >= 1.25 us anyway for bits.
- Note 2 of Table 10 (a device must internally provide 300 ns hold) concerns analog
  thresholds; on a digital trace the table's tHD;DAT min of 0 is used.
- The 300 ns internal hold the target model uses (ACK_DELAY 15 clocks) is my choice
  within tVD;ACK.
- tBUF is checked only between a STOP and the next START, not from power-up.
- No lower bound on SCL frequency (the spec has none); MAX_CLOCKS bounds it.

## Broken waveforms (each FAILs on all three seeds)

- `scl_125khz`: 4.0 us low + 4.0 us high (tHIGH's minimum used for both halves):
  fSCL and tLOW fail; the decoder's texts are still right.
- `lsb_first`: bytes shifted out LSB first: texts wrong.
- `address_not_shifted`: the 7-bit address sent as the whole byte (no R/W bit
  appended): odd addresses look like reads, even ones are caught by limits().
- `data_set_at_clock_rise`: SDA set one clock before SCL rises: tSU;DAT and tVD;DAT.
- `bus_free_too_short`: next START 1 us after STOP: tBUF.
- `start_hold_too_short`: SCL falls 1 us after START: tHD;STA.
- `repeated_start_chaining`: messages joined by repeated START instead of STOP:
  texts are right, limits() rejects.
