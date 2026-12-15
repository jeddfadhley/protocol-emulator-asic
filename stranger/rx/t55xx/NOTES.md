# t55xx receive round: examiner's notes

## Sources
- Microchip/Atmel ATA5577C datasheet (Atmel-9187 / Microchip DS70005357), from memory: sections
  "Downlink Data Protocols" (fixed-bit-length protocol: bit `0` = 16-31 FC of field, typ. 24;
  bit `1` = 48-63 FC, typ. 56; > 64 FC without a gap leaves write mode), "Opcode Format"
  (frame layouts), "Write Data Protocol", electrical characteristics (programming time ~5.6 ms).
- Atmel T5557 datasheet (doc 4517), "Writing Data into the T5557" / "Write data decoding" figure:
  Sgap 10-50 FC, Wgap 8-30 FC, the same 16-31 / 48-63 / 64 FC windows.
- The sigrok decoder (`decoder/t55xx`) was read only to see what it measures, so that the
  signal and `expected()` agree. Nothing from it is in TASK.md.
- I had no network; the section titles and numbers are from my memory of those datasheets. The
  numbers above are the ones every T55xx reference I know uses (and the decoder's windows agree).

## What the signal is
The decoder's one line ("data") must have edges all the time the field is on: it finds gaps as
levels held longer than a threshold and measures each bit as the time from the first edge after a
gap to the last edge before the next one. So the line is the reader's carrier as a logic signal
(the antenna-driver square wave, the natural monitor point): toggling at 125 kHz while the field
is on, held low while it is off. Idle = field off = low, which also satisfies the kit's
"1,000 equal samples first, ends idle". The reader then switches the field on, waits for the tag
to power up, and sends frames.

Bit = field-on time between gaps, counted in field clocks. A tag can only count field clocks while
the field is present, so the gap is not part of the bit; this is also how the decoder measures it.
(Some readers, e.g. the Proxmark, quote "write 0/1" times that are shorter on-times; the tag-side
windows are what matter and are what the sheet gives.)

## Settings / options (OPTIONS)
- `coilfreq` 125000: the standard LF RFID carrier and the T55xx's usual field.
- `w_zero_min/max` 16/31, `w_one_min/max` 48/63: the spec windows (also the defaults).
- `start_gap` 10, `w_gap` 8: the spec's minimum Sgap / Wgap. The defaults (20 FC) would reject
  real, spec-legal gaps of 8-20 FC (common readers use ~10-17 FC write gaps), so I lowered the
  thresholds to the spec minima. Carrier half-cycles (~0.5 FC) are far below them.
- `em4100_decode` off: it only adds interpretation annotations, unrelated to the bits.

## Annotation class
`bit_value`: one text ('0'/'1') per received bit, for every frame length. The field classes
(data, password, address...) only appear for 38- and 70-bit frames and carry a subset. So
`expected()` is simply every bit of every frame in order.

## Messages
A message is the frame's bit string. This is exactly what the wire carries: frame length is not
sent, and a 38-bit frame can be a standard write or a password-protected direct read (the tag
tells them apart by its own config), so a field split would be a guess. TASK.md gives the
layouts for context. Payload bits = string length (every bit is information: opcode, password,
lock, data, address; the one fixed `0` in the 6-bit direct read is counted too, small and honest).
10 frames per signal: reset `00`, page read `1p`, direct read (6), AOR wake-up with random
password (34), config-block write (38, addr 0), all-ones data + lock + addr 7 (38), all-zeros data
(38), random protected write (70), protected write with password 0 or FFFFFFFF (70), and one
random 38 or 70; shuffled. Covers every length, every field, all-0 and all-1 runs.

## Timing parameters (stimulus)
| parameter | range | basis |
|---|---|---|
| carrier period | 398-402 clocks (125 kHz +-0.5 %), per signal | spec gives none for the reader; readers make the carrier from a crystal or trimmed MCU clock, well inside 0.5 %. More would push measured times past the decoder's windows, which are fixed at 125 kHz |
| duty (high part) | 45-55 %, per signal | a driver square wave is ~50 %; examiner's allowance |
| edge jitter | +-4 clocks per edge (random timing only) | ~1 % of a period; examiner's allowance |
| bit 0 on-time | 17-31 whole cycles, per bit | spec 16-31 FC. 16 is excluded: the visible on-time is N-1+duty cycles (the last low half looks like the gap), so 16 cycles reads as ~15.5 FC, on the window edge |
| bit 1 on-time | 49-63 whole cycles, per bit | spec 48-63 FC, same reason for 48 |
| Sgap | 10-50 FC (real valued), per frame | T5557/ATA5577 Sgap |
| Wgap | 8-30 FC, per gap | T5557/ATA5577 Wgap |
| power-up before 1st frame | 2.5-4 ms | tag power-up/initialisation before it accepts a start gap; examiner's choice (not sure of the exact datasheet figure) |
| field-on after a write (38/70 bits) | 5.6-7.0 ms | programming time Tprog ~5.6 ms; readers wait at least that |
| field-on after other frames | 0.6-1.0 ms | must exceed 64 FC (0.512 ms) to end write mode; a little more, no padding |
| field off at start / end | 1,000-2,000 clocks | kit needs >= 1,000 idle samples; kept short |

Corners (jitter 0 at every corner):
- `fast`: period 398, duty 45 %, shortest on-times (17/49), shortest gaps (Sgap 10, Wgap 8),
  shortest waits.
- `slow`: period 402, duty 55 %, longest on-times (31/63), longest gaps (50/30), longest waits.
- `short_on_long_gap`: fast carrier and on-times with the longest gaps.
- `long_on_short_gap`: slow carrier and on-times with the shortest gaps.
The last two catch a receiver that measures gap-to-gap periods instead of on-times: under random
timing a 0 with a long gap (31+30 = 61 FC) outlasts a 1 with a short gap (49+8 = 57 FC), and the
corners push on-time and gap lengths to opposite ends.

## Clock and length
50 MHz, one FC = 400 clocks. Signals are ~7.7M (fast) to ~14M (slow) clocks, well under 40M; no
need to lower the clock. Each bit is 25-93 FC = 10k-37k clocks, so a 70-bit frame is up to 2.6M.

## Reply
The tag never replies on the downlink; after a write it programs its EEPROM, after a read it
answers by load modulation, which does not change the reader's drive signal. So the signal is
the reader's carrier alone; nothing waits for the tag.

## Unsure
- Exact section titles / figure numbers in the ATA5577C datasheet (no network).
- Whether the spec's d0/d1 windows are inclusive at 16/48 as measured by a real tag; I stay one
  cycle inside at the low end for that reason and use the decoder's measurement as the referee.
- Carrier tolerance, duty and jitter are not in the tag spec; they are my estimate of real readers.
