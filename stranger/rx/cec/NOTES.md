# NOTES: cec receive-round hidden test

## Spec relied on
HDMI 1.4b Supplement 1, "Consumer Electronics Control (CEC)" (also unchanged in HDMI 2.x CEC):
- CEC 5.2.1 start bit timing: low 3.7 +- 0.2 ms, period 4.5 +- 0.2 ms.
- CEC 5.2.2 data bit timing: period 2.4 ms nominal, 2.05-2.75 ms; logical 1 low 0.6 +- 0.2 ms,
  logical 0 low 1.5 +- 0.2 ms; safe sample point 1.05 ms.
- CEC 6 / 6.1 frame description: start bit, header block (initiator high nibble, destination low
  nibble), data blocks (first = opcode), each block = 8 bits MSB first + EOM + ACK; at most 16
  blocks per frame (so at most 14 operands). 6.1.2 ACK: initiator sends 1, a directly addressed
  follower pulls a 0; for broadcast the sense is inverted (a 0 = reject).
- CEC 9.1 signal free time: 3 nominal bit periods before a retransmission, 5 for a new initiator,
  7 for the same initiator sending its next frame.
- CEC 10.2 logical addresses (15 = unregistered as initiator, broadcast as destination); polling
  message = header only, used for logical-address allocation with initiator = destination.
I have no copy of the document here; the section numbers are from memory of the 1.3a/1.4 layout
and could be off by a subsection. The numbers themselves agree with the sigrok decoder's limits
(used only to prove the signal) and with the Linux cec-pin framework's constants as I recall them.

## Settings and annotation
- One line `cec` on ui_in[0] (bit 16), idle high. Decoder has no options.
- Annotation `frame`: all blocks of the frame in hex, losslessly. `section` was rejected: it names
  opcodes from a table (unknown opcodes all read "Invalid") so it loses content; the extra ACK/NACK
  it shows is the follower's, not part of the message.
- Message = {initiator, destination, opcode or None, operands}. ACK is not in the message (put there
  by the follower, not the sender). Payload bits = 8 per block.

## Clock and message count
Kept 50 MHz. A slow-corner data bit is 137,500 clocks, a block 10 bits; a 16-block frame alone is
~22 M clocks. 12 messages cannot fit 40 M clocks, so, as the rules ask, I used fewer messages
rather than a lower clock: 5 frames of 1, 2, 3, 3 and 16 blocks (shuffled) = 25 blocks. Worst case
(slow corner, all gaps 7 periods) = 1000 + 5 x 4.7 ms + 25 x 27.5 ms + 4 x 18.0 ms = 39.15 M clocks.
Range covered per seed: max-length frame (14 operands, contains 0x00 and 0xFF), header-only poll
(either allocation poll src = dst, or ping to another device), opcode-only frame, initiator 0 and
15, destination 0 and 15 (broadcast), opcodes 0x00 and 0xFF plus random, random operand bytes.

## Acknowledge
The signal is what a monitor sees with the normal reply: directed frames (and pings to another
address) acknowledged (ACK bit low 1.3-1.7 ms, the follower's 0); broadcast frames ACK bit = 1
(nobody rejects); allocation polls (src = dst) ACK bit = 1 (no device has that address, the normal
outcome of allocation). No frame is NACKed mid-frame, so no aborted frames.

## Timing parameters (ranges in ms; all held 1 clock = 20 ns inside each limit so sample rounding
never crosses it)
| parameter | range | spec |
|---|---|---|
| start low | 3.5-3.9 | 5.2.1 |
| start period | 4.3-4.7 | 5.2.1 |
| logical 1 low (incl. EOM, initiator's ACK) | 0.4-0.8 | 5.2.2 |
| logical 0 low | 1.3-1.7 | 5.2.2 |
| follower ACK-0 low | 1.3-1.7 | 5.2.2 / 6.1.2 |
| data bit period | 2.05-2.75 | 5.2.2 |
| gap after frame end | 5 or 7 x 2.4 + 0..1.2 | 9.1 |
Each frame draws its own setting of every parameter (a sender's timer), then each edge adds
+-0.02 ms jitter, clamped to the limits. The spec gives only a minimum signal free time; real
initiators (e.g. Linux cec-pin) start right after it, so I allow 0 to half a nominal bit period of
extra wait. Frame end = end of the last ACK bit's period. Lead idle: 1000 clocks; after the last
ACK bit period the signal ends idle and TAIL_CLOCKS = 250,000 (5 ms) idle let the decoder close
the frame (it waits 4.1 ms after the last rising edge).

## Corners
- fast: all lows at minimum, all periods at minimum, no extra gap.
- slow: all lows at maximum, all periods at maximum, +1.2 ms extra gap.
- short_low: lows at minimum, periods at maximum (longest high time).
- long_low: lows at maximum, periods at minimum (shortest high time, 0.35 ms after a 0).

## Unsure
- Exact section numbering (see above). Whether senders' bit-period tolerance is really the full
  2.05-2.75 ms (the spec presents it as the range followers must accept); I used the full range,
  which is what a robust receiver must handle anyway.
- The 1.2 ms upper bound on extra inter-frame wait is my choice (spec gives none); it is short to
  keep the signal under 40 M clocks.
