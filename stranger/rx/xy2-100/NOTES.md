# Examiner notes: xy2-100 (receive round)

## Sources
- XY2-100 interface description (General Scanning / GSI Lumonics digital
  galvo interface), as published at http://www.newson.be/doc.php?id=XY2-100.
  No network here, so I relied on what I know of it; the parts used are
  its signal list (CLOCK, SYNC, CHAN1..3, STATUS as RS-422 pairs), the data
  frame format (3 control bits 001, 16 data bits MSB first, even parity,
  20 bits) and the timing diagram (2 MHz clock, data set on the rising
  edge and latched on the falling edge, SYNC low only for the last bit,
  frames continuous at 100 kHz). The document has no numbered sections
  that I can cite reliably, so I name these parts descriptively.
- The sigrok decoder was read only to check that the signal is decoded
  (falling edge samples DATA/SYNC, the next rising edge closes the bit).

## Settings and channels
- clk = ui_in[0] (bit 16), sync = ui_in[1] (17), data = ui_in[2] (18).
  One axis channel only: the decoder decodes one data line, and the
  selftest allows only CHANNELS bits in the signal, so a second axis line
  cannot be carried. STATUS is driven by the galvo (the receiver) and the
  decoder does not need it: left out.
- No decoder options exist. Annotation class: `position` (the decoded
  16-bit value, the whole content of the frame; type is constant and
  parity is a check field).
- Only standard 16-bit position frames. The 18-bit (XY2-100-E) and
  command frames are extensions; the decoder always adds a warning
  annotation to those (and its 18-bit value extraction reads only 16 bits),
  so they cannot pass the selftest's "no warning" rule. The standard
  XY2-100 only defines the 001 position frame anyway.

## Messages
- One message = the 16-bit position as an unsigned int 0..65535 (what the
  wire carries). The decoder prints it as signed two's complement;
  expected() converts. 12..16 messages per test; always 0x0000, 0xFFFF,
  0x8000, 0x7FFF (extremes, signed boundary, both parity values), three
  more from a pool of patterns (0x0001, 0xFFFE, 0x5555, 0xAAAA, 0x00FF,
  0xFF00, 0x8001, 0x7FFE), the rest uniform random; shuffled.
- Fixed-length frames: "varied lengths" does not apply to this protocol.
- Payload bits = 16 per message (control bits and parity are framing).

## Clock
- 50 MHz. A signal is ~7,000-10,000 clocks (16 frames x 10 us + idle).

## Idle, start and end (my decision; the spec has no idle, the clock
runs continuously in a real system)
- Idle: CLK high, SYNC low, DATA low. The selftest wants the signal to
  start and end in the same idle state, so the clock idles high: the
  sender first drops CLK for one low phase, then the first rising edge
  starts frame 1. This leading falling edge has no preceding rising edge
  and carries no bit (the decoder ignores it too); TASK.md says so. SYNC
  is low there, as after a parity bit. After the last parity bit, one more
  rising edge (needed by the decoder to close the bit, and natural for a
  sender starting its next cycle), then CLK stays high and SYNC/DATA go
  low. No partial frames, no gaps between frames (spec: continuous).

## Timing parameters (spec gives 2 MHz, square clock, no tolerance)
| parameter | range | drawn | spec / basis |
|---|---|---|---|
| clock period | 476-526 ns (2 MHz +/-5 %) | once per signal | timing diagram: 2 MHz; tolerance is my choice for real senders (FPGA/crystal ones are within 100 ppm, microcontroller ones generate approximate 2 MHz from their own clocks); receivers clock on the CLK line so frequency is not critical |
| high fraction | 45-55 % | once per signal | square clock nominal 50 %; +/-5 % for real output drivers / dividers |
| edge jitter | +/-10 ns per edge | per edge | real-sender jitter; same order as the 20 ns sampling |
| DATA/SYNC skew after rising edge | 0-30 ns | per edge | timing diagram: data changes on the rising edge; clock-to-output delay of the sender |
| idle before | 1,000-1,500 samples | per signal | not in spec; selftest needs >= 1,000 |
| idle after | 100-500 samples | per signal | not in spec |
| gap between frames | none | - | spec: frames continuous |

Resulting phase widths at 50 MHz: 9-15 clocks high or low, 22-28 per period.

## Corners
- `fast`: 2.1 MHz, high 45 %, jitter held at +10 ns on rising and -10 ns
  on falling edges (shortest high phase, 9 clocks), skew 30 ns, shortest idles.
- `fast_short_low`: 2.1 MHz, high 55 %, jitter shortening the low phase
  (9 clocks), skew 30 ns, shortest idles.
- `slow`: 1.9 MHz, high 55 %, no jitter, skew 0, longest idles.
- `slow_short_high`: 1.9 MHz, high 45 %, no jitter, skew 0, longest idles.
Jitter has no single "end", so in the fast corners it is held at the
signs that shrink the short phase, and in the slow ones at zero.

## Unsure
- The exact clock tolerance: the public spec gives none I know of; +/-5 %
  is a judgement call, stated in TASK.md.
- Whether SYNC is described as low for the last bit or for the first; I
  used low for the parity bit (bit 20), which is also what the decoder reads.
- Section names of the spec are descriptive, not numbered.
