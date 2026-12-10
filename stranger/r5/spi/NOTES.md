# Examiner notes: spi

## Spec relied on
SPI has no standards-body spec. The de-facto reference is Motorola/Freescale
(NXP) "SPI Block Guide V03.06" (S12SPIV3/D): 4.4 Transmission Formats
(4.4.1 clock phase and polarity, 4.4.2 CPHA = 0 transfer format with the
timing figure defining tL, tT, tI), 4.5 baud rate generation; plus the HCS12
device data sheets' "SPI Master Mode Timing" table (enable lead time,
enable lag time, SCK high/low time, each 1/2 tSCK for a master). Quoted from
memory with no network: the section numbers may be off by one between
revisions of the block guide; the content (CPHA = 0 = data out before the
first edge, sampled on leading, changed on trailing edges; tL/tT/tI) is
standard.

## Settings
- Mode 0 (CPOL 0, CPHA 0), MSB first, 8-bit words, CS# active low: the most
  common SPI configuration (default of most controllers and of almost every
  serial flash/EEPROM/sensor).
- SCK <= 1 MHz. SPI has no standard rate; 1 MHz is a common, conservative
  default that every SPI peripheral supports. Judged as an upper bound
  (high and low >= 500 ns), because SPI is fully synchronous: a slower
  clock is legal. MAX_CLOCKS bounds how slow a hand-in can be overall.
- Clock 50 MHz (a frame is at most ~2,100 us = ~105k clocks, far below 40 M).
- Pins: SCK 8, MOSI 9, CS# 10 (uo_out[0..2]); only the controller drives them.
  No MISO: the task is a transmitter and there is no peer.

## Annotation
`mosi-transfer`: one text per CS# assertion with every byte of the message
("9F 00 00 00"). It carries the whole message and also pins down the
transfer boundaries (an extra CS# pulse adds a text; a CS# release between
bytes splits a text). Per-byte `mosi-data` would not see CS# framing.

## Messages
12 transfers per run, shuffled: one 1-byte (0x00/0xFF/0x80/0x01), one
260-byte flash page program (0x02 + 3 address + 256 data, the longest
common single SPI transaction), all-zeros, all-ones, bit-order detectors
(80 01 7F FE ...), alternating 55 AA, a JEDEC-ID style 9F 00 00 00, and
random transfers of 2, 3-8, 9-32, 33-64, 65-128 bytes. Payload bits = 8/byte.

## Limits (hidden.py limits())
- SCK high/low >= 25 clocks (500 ns): f_SCK <= 1 MHz, 4.5 / data sheet tWSCK.
- tL >= 500 ns (CS# low to first SCK edge), tT >= 500 ns (last SCK edge to
  CS# high), tI >= 500 ns (CS# high between transfers): 4.4.2 figure,
  data sheet lead/lag = 1/2 tSCK. tI's value is my decision: the block guide
  gives tI as a minimum without a number I can recall for the master; I used
  the same 1/2 tSCK as tL/tT. Only checked between transfers.
- MOSI hold: no MOSI change while SCK high during CS# low (CPHA = 0: data
  changes on the trailing edge). A change on the clock of the falling edge
  is allowed.
- MOSI setup >= 13 clocks (>= 250 ns = tSCK/4) before each rising edge. The
  spec's master shifts on the trailing edge, giving a half period (500 ns)
  of setup; peripheral setup times are tens of ns. tSCK/4 is my choice:
  it allows firmware a few hundred ns of delay after the falling edge
  while still rejecting data changed on or near the sampling edge. Unsure
  item; it is lenient relative to the ideal half-period.
- SCK low when CS# changes (CPOL = 0 idle level).
- Not checked: SCK activity while CS# is high (legal on shared buses, the
  decoder ignores it); MOSI level while idle.

## Broken waveforms
- lsb_first: bytes LSB first (texts differ).
- cpha1_shift_on_sample_edge: MOSI changes on the rising edge (mode-1 habit)
  -- decoder still reads right bytes, the setup limit fails.
- sck_2mhz: 12/13-clock SCK halves (2x too fast).
- no_cs_lead_time: first SCK edge 60 ns after CS# low.
- short_cs_gap: CS# high only 80 ns between transfers.

## Uncertainties
- Power-up: uo_out pins reset low unless the reset strap (ui_in[7]) is
  high. If the judge's recording starts while CS# is still low, the decoder
  sees an extra empty transfer and the hand-in fails. This is a real SPI
  fault (a spurious select), so I kept it and told the programmer in
  TASK.md, pointing to isa.md section 1. Whether their bench lets them set
  the strap, or the recording begins only after setup(), I cannot see.
- MAX_CLOCKS = 4,000,000: wire time of a drawn run at 1 MHz is ~0.2 M
  clocks (12 x 260 bytes would be 1.25 M); 4 M leaves >2x margin for host
  write overhead and firmware gaps.
- TAIL_CLOCKS = 1000: the decoder emits a transfer on the CS# rising edge,
  so nothing extra is needed after the last message.
