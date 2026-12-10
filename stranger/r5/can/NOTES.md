# Examiner notes: can (Round 5)

## Sources
- Bosch, *CAN Specification Version 2.0* (1991), Part B (Part A for base frames):
  3.2.1 Data frame (SOF, arbitration, control, data, CRC, ACK, EOF fields; the
  "ID-28..ID-22 not all recessive" rule), 3.2.2 Remote frame, 3.2.5 Interframe
  spacing (3-bit intermission), 6 Coding (bit stuffing), 9 Bit timing
  requirements (hard sync / resynchronisation on recessive-to-dominant edges),
  10 Increasing CAN oscillator tolerance (1.58 % maximum).
- ISO 11898-1:2015 (Classical CAN frames are the same): bus integration (a node
  joins only after 11 consecutive recessive bits). I could not check the clause
  number without the document, so TASK.md names the concept, not a number.
- CRC-15/CAN parameters (poly 0x4599, init 0, no reflection, no xorout); I
  checked my crc15() against the standard check value 0x059E for "123456789".
- Section numbers are from memory of the Bosch document's table of contents.
  I am confident of 3.2.x and 6; less so that the 1.58 % figure is stated in
  section 10 rather than only in Bosch's later bit-timing application note.

## Settings
- Classical CAN, 500 kbit/s: the most common high-speed CAN rate (automotive
  powertrain/body, CANopen, J1939 uses 250k/500k). 100 clocks per bit at
  50 MHz, so SAMPLERATE stays 50e6 (a frame is < 16,000 clocks).
- CAN FD not tested: it is a different frame format (ISO 11898-1:2015 FD frames);
  the common device sends classical frames.
- Decoder options: nominal_bitrate 500000, sample_point 75 %. Not the CiA 87.5 %:
  with the 1.58 % tolerance I allow, a fast transmitter can drift 10 x 1.58 =
  15.8 % of a bit between resynchronising edges, and a receiver sampling at
  87.5 % would then sample the wrong bit (needs SP < 1 - 10 x df = 84.2 %).
  75 % is a common sample point and keeps the judge consistent with its own
  limit. The peer node samples at the same 75 %. fast_bitrate unused (no FD).
- One wire on uio pin 0, open-drain, pulled up: the bus line as seen through a
  transceiver (TX and RX merged by wired-AND). It must be a uio pin because the
  other node drives the ACK slot.

## Annotation class
"data" (one text per data byte, "Data byte i: 0xNN"): carries up to 64 of a
frame's up to 99 payload bits, more than any other class. Identifier, frame
format, RTR, DLC and CRC are therefore checked by limits() instead, which
rebuilds every frame from the message and compares it edge for edge. This is
also needed because the pinned decoder never checks the CRC
(is_valid_crc() returns True), so a wrong CRC would otherwise pass.

## Messages
12 per test: fixed corners plus random ones, shuffled by rng:
id 0 base with 8 x 0x00 (maximum stuffing), extended id 0x1FBFFFFF with
8 x 0xFF, base id 0x7EF with DLC 0, extended id 0 with 1-7 bytes, one base and
one extended remote frame, six random frames (either format, 0-8 bytes, ids
including 0 and the maximum, bytes biased to 00/FF/55/AA/0F/F0/80/01/7F/FE).
Restrictions and why:
- Base ids (and the top 11 bits of extended ids) <= 0x7EF: the spec forbids
  ID-10..ID-4 all recessive (and the decoder warns on it).
- DLC 0..8 only: classical frames may send DLC 9..15 (meaning 8 bytes), but the
  decoder flags DLC > 8 as a warning.
- Remote frames have DLC 0: the spec allows any DLC in a remote frame, but the
  pinned decoder reads DLC x 8 data bits even in a remote frame and would
  misdecode. With DLC 0 both agree.
Payload bits: id width (11/29) + 1 (format) + 1 (RTR) + 4 (DLC) + 8 per byte;
max 99 bits -> 17 host words.

## Limits (limits())
Every frame is rebuilt from its message (destuffed fields, CRC-15, stuffing,
delimiters, ACK slot dominant, EOF) and matched edge by edge:
- content: each edge must have the expected direction at the expected bit
  (3.2.1, 3.2.2, 6). A wrong bit, missing stuff bit, wrong CRC or a NACK fails.
- bit time (9, 10): each edge within DF x elapsed + 1 clock of nominal, elapsed
  counted from the last recessive-to-dominant edge (where every receiver
  resynchronises), DF = 1.58 %. The +1 clock is the trace resolution (a
  98.5-clock average bit shows a 2-clock error after one bit). Checked: 98.42,
  98.5, 101.5, 101.58 clocks/bit pass; 97 and 104 fail.
- 11 recessive bit times before the first SOF (ISO 11898-1 bus integration).
- next SOF >= 3 bit times after EOF (3.2.5), counted from the transmitter's own
  last falling edge (the ACK edge is the peer's and is timed by the peer).
- nothing after the last frame; the bus recessive at trace start.
Uncertain: the spec has no single transmitter bit-time tolerance; it bounds the
oscillator by the bit-timing configuration, whose maximum over all
configurations is 1.58 %. I used that maximum (any smaller number would come
from a configuration I invented). Edge jitter is judged by the same rule.

## The other side (peers)
CanNode: hard sync on SOF, resync on every falling edge (unlimited SJW),
samples at 75 %, destuffs, parses IDE/RTR/DLC to find the CRC end, and drives
the ACK slot low for exactly 100 clocks if the CRC and CRC delimiter are right
(3.2.1 ACK field). It sends no error/overload frames (simplification: a broken
frame simply fails the limits). After an error it waits for 11 recessive bits.
I checked it against a transmitter-only trace: at 100 clocks/bit, the bus it
produces equals synth() exactly; at +-1.58 % it still ACKs all 12 frames.
Untested: the real bench's device API (bench.gpio, step(wires) returning the
pins pulled low) is used as the template describes; I could not run it.

## Timing budget
Longest frame ~160 bits incl. intermission = 16,000 clocks; 12 frames < 0.2M.
Host words (>= 128 clocks each over SPI) for loading firmware and 17 words per
message add < 0.5M. MAX_CLOCKS = 4,000,000 (> 6x). TAIL_CLOCKS = 3,000
(30 bit times; the decoder closes a frame at the last EOF bit's sample point).

## Broken waveforms
- slow_bit_time: 103 clocks per bit (485 kbit/s, +3 %); decodes, limits reject.
- crc_over_stuffed_bits: CRC computed over the stuffed stream (a classic
  mistake); the peer does not ACK; the decoder does not see it, limits reject.
- no_bit_stuffing: decoder texts differ.
- no_intermission: SOF straight after EOF; limits reject.
- data_lsb_first: data bytes LSB first; decoder texts differ.
