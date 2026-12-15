# Examiner notes: qi (receive round)

## Sources
WPC Qi "System Description Wireless Power Transfer, Volume I: Low Power,
Part 1: Interface Definition" v1.1 / v1.2, Communications Interface chapter
(v1.1 sections 6.2-6.3, v1.2 sections 5.2.x; I had no network, so these
section numbers are from memory and may be a little off):
- bit encoding: differential bi-phase, f_CLK = 2 kHz +/- 4 %, a transition
  at every cell start, an extra one mid-cell for a ONE;
- byte encoding: start 0, 8 data bits LSB first, odd parity, stop 1;
- packet: preamble 11..25 ONE bits, header, message, checksum = XOR of
  header and message bytes; message-size table by header range.
I checked all of this against the sigrok decoder (decoder/qi/pd.py): its
bit width is 1/2 kHz, it uses the same size table, LSB-first bytes, odd
parity, and XOR checksum.

## Settings
- Channel `qi` on ui_in[0] (bit 16). Idle low = unmodulated. The decoder
  accepts either idle level. There are no decoder options.
- SAMPLERATE 50 MHz. The worst case (slow corner, longest headers drawn)
  is about 37.3 M clocks. Seeds selftest-1..3 give 24-35 M. So no lower
  clock is needed.
- Annotation `byte-data`: one hex text per byte, header to checksum. That
  carries every bit of the message. The packet-level class loses data
  (unknown/proprietary headers show no bytes, Configuration drops byte 2,
  Identification masks a bit), so I did not use it.

## Messages (10 per test)
A message is [header] + message bytes, with no checksum. Payload bits =
8 x len. Each test draws:
- an extreme of the 1-byte range (0x00 or 0x1F), two named 1-byte packets
  (0x01 SS, 0x02 EPT, 0x04 RP, 0x05 CS), two random 0x00-0x1F headers;
- an extreme of the 2..7 range (0x20 or 0x7F), 0x51 or 0x71, and a random
  0x20-0x7F header;
- 0x80 or 0xDF (8 or 19 bytes), and 0xFC-0xFF (27 bytes, the longest).
Data bytes are random, with a raised chance of 0x00 and 0xFF. Then shuffle.

Headers 0x03, 0x06 and 0x81 are never drawn. This is a judge limitation,
not a protocol one. 0x06 and 0x81 make this decoder raise (a format bug in
its text code). 0x03 produces the text "Control Error", which the selftest
counts as a decoder error. A byte receiver does not depend on header
meaning, so dropping them costs little. TASK.md still says any header may
occur.

## Timing (stimulus) and corners
| parameter | range | source | fast | slow |
|---|---|---|---|---|
| f_CLK, drawn per packet | 1920-2080 Hz | spec, +/-4 % | 2080 | 1920 |
| preamble ONEs, per packet | 11-25 | spec | 11 | 25 |
| edge jitter, per edge | +/-5 us uniform | not in spec, see below | alternating +/-5 us | alternating +/-5 us |
| silence between packets | 2-8 ms | my choice, see below | 2 ms | 8 ms |

- Jitter: as far as I recall, the spec gives only the f_CLK tolerance. A
  real sender is a timer-driven MCU or PMIC, with a few us of jitter. I use
  +/-5 us (1 % of t_CLK). At the corners every edge moves to the limit with
  alternating sign, so half-cells alternate short and long. That is the
  worst case for duty and jitter.
- Gaps: I recall only phase timers from the spec (e.g. t_next <= 21 ms
  between packets in identification/configuration, control error interval
  about 250 ms). These are upper bounds that make the line quiet for longer.
  They do not make receiving harder, and the 40 M clock budget cannot hold
  them. I took 2-8 ms: always more than 1.25 bit cells of quiet, which the
  decoder needs to drop back to idle, and short enough not to pad. I am
  not sure the spec allows gaps this short. A real receiver in power
  transfer phase sends packets back to back from a few ms apart.
- The packet end needs a decision. A bi-phase cell is bounded by
  transitions, and the decoder needs the closing transition after the last
  stop bit. The line ends high after an even number of bytes, so the
  sender then releases modulation t_CLK/2 later: one lone edge, then
  quiet. I chose t_CLK/2 because the decoder ignores it, and a receiver
  that waits for a start bit after a preamble also ignores it. TASK.md
  states it.
- No reply exists on this path, so nothing in the signal waits.

## Unsure
- Exact spec section numbers, and whether the spec states a transition
  jitter (I remember none) or a minimum inter-packet silence.
- The release half a cell after the closing edge is my reading of "stop
  modulating"; real hardware may release at the closing edge itself, which
  then must carry the level back to idle.
