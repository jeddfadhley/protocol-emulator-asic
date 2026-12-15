# Examiner notes: sda2506 (Round 5)

## Sources
- Siemens SDA 2506-5 data sheet ("Nonvolatile Memory 1-Kbit E2PROM", Siemens
  Semiconductor Group): Pin description, Functional description (shifting in, erase,
  write, read) and AC characteristics. No network in this session, so I worked from
  what I know of that document and could not re-check it. **The section names and the
  timing numbers below are from memory and are the least certain part of this test**
  (see "Unsure").
- The sigrok decoder (decoder/sda2506/pd.py). I used it only to confirm which wire
  conventions the judge's decoder expects. TASK.md copies no names, texts or code from it.

## Protocol as tested
- Three lines: CLK, DATA, CE. While CE is high, bits go into the device's shift
  register on CLK rising edges, each field LSB first: write = D0..D7, A0..A6, control
  bit; erase = A0..A6, control bit. Control bit 1 = erase/write, 0 = read. When CE falls,
  the operation starts. During a CE-low pulse with control bit 1, the DATA level picks
  the mode (low = write, high = erase). CE low lasts for the programming time, and the
  operation ends when CE rises.
- Because the device keeps only the most recent bits, an erase may also be sent as a
  full 16-bit word. TASK.md allows that, and the judge accepts it.

## Choices
- **Operations: write and erase only, no read.** A read needs the EEPROM to drive
  DATA, so it would need a peer model and a bidirectional uio pin. In the chosen
  annotation class a read shows only the bare word "read", with no address and no
  data, so the test would gain almost nothing. The read data would also come from my
  peer model, not the hand-in. The test still exercises every field the controller
  sends: data, address, control bit, the erase/write select and the programming pulse.
  The read code (control bit 0) is only described in TASK.md.
- **Annotation class `cmd`.** It shows "Write to AA: DD" or "Erase: AA": the operation,
  the address and the data, all in one text. The text appears only after CE rises,
  so the whole programming pulse is needed. The `databyte` class splits the same
  content into field texts and has no explicit erase/write word.
- **Pins:** CLK 8, DATA 9, CE 10 (uo_out[0..2]). Only the chip drives them because no
  reads are tested.
- **Clock:** 50 MHz. One frame takes about 10.2 ms, roughly 0.5M clocks, far below the
  40M-clock limit.
- **Settings:** the decoder has no options. The bit rate is the controller's choice
  within the limits. synth() uses 100 kHz (5 us / 5 us) and puts the DATA change in the
  middle of the low phase.
- **Messages:** 12-16 per run, about 65 % writes. Every run includes the extremes:
  addr 0 and 127, data 0x00 and 0xFF, alternating 0x55/0xAA patterns, single-bit values
  (1, 64, 0x01, 0x80), and erases at 0 and 127. The rest are uniform random. The order
  is shuffled.
- **Payload bits:** 7 address bits + 1 bit for the operation, plus 8 data bits for a
  write. That is 16 per write (6 host words) and 8 per erase (5 host words).
- **MAX_CLOCKS = 20M** (400 ms). A correct run of 16 messages needs about 8.2M clocks,
  so this gives more than 2x margin. **TAIL_CLOCKS = 10,000**: the decoder emits the
  text as soon as CE rises.

## Limits (AC characteristics; from memory)
| limit | value |
|---|---|
| CLK high / CLK low | >= 4 us each (about 125 kHz max) |
| DATA setup before CLK rise / hold after | >= 1 us / >= 1 us |
| last CLK fall to CE fall | >= 4 us, and CLK must be low when CE falls |
| DATA (mode select) setup before CE fall | >= 1 us, and DATA stable while CE is low |
| programming time (CE low) | >= 10 ms, no CLK edges during it |
| CE rise to next CLK rise | >= 4 us |
| end of trace | not inside a CE-low pulse |

A CE-low stretch at the start of the trace (power-up, before setup raises CE) is not
treated as a programming pulse. A DATA change on the same sample as CE rises counts
as after the pulse.

## Broken waveforms
- `msb_first`: fields shifted MSB first. The decoded address and data are wrong.
- `short_prog`: the CE programming pulse lasts 2 ms. Caught by the 10 ms limit.
- `fast_clock`: a 400 kHz clock (1.24 us phases). Caught by the CLK high/low limits.
- `select_left_at_last_bit`: DATA is left at the last shifted bit (control bit = 1)
  when CE falls, so every write decodes as an erase.
- `no_data_setup`: DATA changes on the same clock as the CLK rising edge. The decoder
  still reads the new value, but the setup limit catches it.

## Unsure
- The exact AC numbers (4 us, 1 us, 10 ms) are my best recollection of the data sheet.
  They are typical for that device family and era, but I could not verify them. If
  the real sheet differs, these are the numbers to correct.
- I assume the programming time is set by the controller through CE. This is
  consistent with the decoder, which closes a write only when CE rises. I also assume
  DATA must stay at the mode level for the whole pulse, which is the conservative
  reading.
- No official URL could be given (no network). TASK.md names the document instead.
