# sda2506 receive round: examiner's notes

## Sources
- Siemens data sheet "SDA 2506-5 Nonvolatile Memory 1-Kbit E2PROM"
  (sections: Pin description, Functional description: read / write /
  erase, timing diagrams). No network in this session: I worked from
  memory of that data sheet. Where I am unsure (see below) I chose the
  reading that the sigrok decoder (the judge) also uses, and I recorded it here.
- The decoder (decoder/sda2506/pd.py) was used only to prove the signal;
  nothing of it is in TASK.md.

## Settings
- Pins: CLK ui_in[0] (bit 16), DATA ui_in[1] (bit 17), CE# ui_in[2] (bit 18).
- No decoder options exist. 50 MHz chip clock: the longest signal (slow
  corner) is about 5 M clocks, well under 40 M.
- Annotation class: `databyte`. It carries the address, the control bit,
  the write data and the read data byte (the `cmd` class shows no data for
  reads), so it holds the most message content. Per command the texts are
  write: data, addr, CB; erase: addr, CB; read: addr, read (= address
  again), CB, data byte (ordered by start sample, as the stand-in sorts).

## Message
- `{"op": "read"|"write"|"erase", "addr": 0..127, "data": 0..255}` (no data
  for erase). Read data is the memory's reply: a monitor sees it on the bus,
  so the signal carries the normal reply.
- 12 messages: at least 3 of each kind (3 random extra), addresses 0x00 and
  0x7F always present, data 0x00, 0xFF and 0x55 or 0xAA forced onto the first
  three data-carrying commands, others random; order shuffled.
- Payload bits: C (1) + address (7) + data (8); + 1 selector bit for C = 1
  (write/erase are told apart by DATA at the CE# edge, which is information
  on the wire). read 16, write 17, erase 9.

## Wire decisions (and doubts)
- Idle: CE# high, CLK low, DATA high (open data line with pull-up). CE# high
  is the shift-in state, CE# low executes; the decoder needs CE# high
  between commands, which is also how the data sheet's diagrams start.
- Bit order LSB first, 16-bit write word D0..D7 A0..A6 C, 8-bit read/erase
  word A0..A6 C. Doubt: whether erase is sent as 8 or 16 bits; I chose 8
  (its data byte is meaningless) so that the message holds only real fields.
- Write vs erase chosen by DATA level at the falling CE# edge (low = write,
  high = erase), held while CE# is low. Doubt: from memory, consistent with
  the decoder.
- Read: one byte per command (8 CLK pulses with CE# low). The memory drives
  each bit 0.5-2 us after the rising edge and holds it through the falling
  edge and the following low phase. Doubt: the exact output-valid point.
  I made the bit valid from well before the falling edge until the next
  rising edge, so a receiver sampling at the falling edge or later in the
  low phase is right; the decoder (at 50 MHz its "skip" wait is 0 samples)
  samples at the falling edge.

## Timing parameters (each drawn per pulse / per command)
| parameter | range | fast | slow |
|---|---|---|---|
| CLK high | 5-20 us | 5 | 20 |
| CLK low (incl. CE#->CLK, CLK->CE#) | 5-20 us | 5 | 20 |
| DATA change point in CLK low phase | >= 1 us after fall, >= 1 us before rise | latest (1 us setup) | earliest (1 us hold) |
| memory output delay (read) | 0.5-2 us after rise | 2 | 0.5 |
| CE# high between commands | 5-100 us | 5 | 100 |
| programming time (CE# low) | 5-10 ms | 5 | 10 |
- The data sheet gives minimum times only; I recall 100 kHz-class clocking
  (minimum ~5 us high/low). Real controllers (4-bit/8-bit MCUs in TVs and
  radios) bit-bang it, so I let periods vary up to 4x slower (20 us) and
  per pulse. Setup/hold 1 us and the 0.5-2 us output delay are my choice of
  realistic values inside those minimums. Programming time 5-10 ms: typical
  EEPROM programming times of that generation; the controller times it by
  holding CE# low. These are the main uncertainties.
- Corners: "fast" = every time at its short end (and the data change as late
  as allowed, the output delay longest); "slow" = the opposite.
