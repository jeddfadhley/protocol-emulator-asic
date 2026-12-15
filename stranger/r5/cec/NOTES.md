# Examiner notes: cec (HDMI-CEC initiator)

## Sources
HDMI Specification 1.4b, Supplement 1 "Consumer Electronics Control" (CEC 1.4), from
memory (no network): CEC 4 (electrical: open-drain line with pull-up), CEC 5.2.1 (start
bit), CEC 5.2.2 (data bit), CEC 6 / 6.1 (frame, header and data blocks, EOM, ACK, max 16
blocks), CEC 9.1 (signal free time), CEC 10 (logical addresses), CEC 15/17 (opcodes and
their operands; only used to choose realistic messages). I am fairly sure of the numbers
but not completely of the section numbering in every revision (1.3a vs 1.4); the
numbers are the same in both.

## Settings
- Decoder `cec`, channel `cec` = trace bit 0 (uio pin 0). CEC is a single shared
  open-drain line that the follower also pulls (ACK), so it goes on a uio pin.
- No decoder options exist. CEC has one bit timing, so there is nothing to choose.
- Clock 50 MHz. A shortest frame (polling message: start + 1 block, about 30 ms) is
  1.5 M clocks, far below 40 M, so the clock is not lowered.

## Annotation class: `section`
`frame` gives the raw bytes; `section` gives initiator and destination names (a 1:1
mapping of the nibbles 0-15), the opcode name, every operand in hex and the ACK result,
and "PING" for a header-only frame with EOM=1. It therefore checks the follower's ACK
and the polling EOM too. It loses information only for opcodes the decoder does not
know (shown as "Invalid"), so messages use only spec opcodes that the decoder names
(all real CEC opcodes; real devices send nothing else). Operands are arbitrary bytes.

## Messages (10 per run, shuffled)
Always: a polling message (header only, directly addressed); a broadcast from
Unregistered (15 -> 15, REPORT_PHYSICAL_ADDRESS); a 16-block frame (opcode + 14
operands, starting 0xFF, 0x00); an opcode-only directed frame; FEATURE_ABORT (opcode
0x00) from address 14; a broadcast STANDBY from the TV (address 0). Plus 4 random
messages: src 0-15, dst 0-15 (dst != src), a random spec opcode, 0-6 operands within
the opcode's realistic count. Operand bytes are 0x00 / 0xFF with 15 % chance each.
src == dst is avoided: that is the logical-address allocation poll, which is meant to be
NACKed, and my follower model ACKs every directed frame.
Payload bits: 8 for the header (two 4-bit addresses) + 8 per data byte.

## Limits (limits()) and why
The decoder checks: the low time of start bits and data bits (+-0.2 ms windows) and the
period of data/EOM bits (2.05-2.75 ms), and only the minimum period of ACK bits. Not
checked by it, so checked by limits():
1. Start bit period 4.3-4.7 ms (CEC 5.2.1).
2. ACK bit period at most 2.75 ms when another block follows (CEC 5.2.2). This is where
   an initiator that waits for the follower's release and then adds a full high time
   goes wrong.
3. Signal free time (CEC 9.1): >= 7 bit periods for the present initiator's next frame,
   >= 5 for a new initiator (first frame). The 3-period value is for retransmissions,
   which never occur here. Counted from the end of the last bit period: the ACK bit's
   falling edge + 2.4 ms (nominal). So fall-to-fall >= 19.2 ms between frames; the first
   start bit's falling edge >= 12 ms after clock 0 (the chip joins the bus at power-up
   and is a new initiator). Exact comparison, no extra tolerance: the spec gives none.
4. EOM = 1 on the last block of every frame (CEC 6.1). Not a timing limit, but the
   decoder does not catch a missing EOM on any frame but the last (the next start bit
   closes the frame silently), and the spec requires it.
Unsure: whether "end of the previous frame" means the nominal end of the last bit
period or the last rising edge. I chose the nominal bit end; the alternative (rising
edge) would be looser by about 0.9-1.8 ms. TASK.md states the rule exactly.

## The other side (peers)
`CecFollower` on uio pin 0: classifies pulses by low time (start > 2.75 ms, "1" <= 1.05
ms), reads the header, and on the falling edge of every ACK bit of a directly addressed
frame pulls the line low for 1.5 ms (a logical 0, CEC 6.1). Broadcast: no pull. Checked
(.tmp/peer_check.py) that feeding it the initiator-only waveform reproduces synth()
exactly (or within 1 clock if it sees the line one clock late). synth() includes these
ACKs.

## Timing budget
MAX_CLOCKS = 2 x (12 ms + 10 x (4.7 + 2.75 + 16.8 ms) + 62 blocks x 10 bits x 2.75 ms)
= 195,950,000 clocks; 62 blocks is the most messages() can draw. synth() traces are
63-74 M clocks. TAIL_CLOCKS = 30 ms: the decoder closes a frame 4.1 ms after the last
ACK rising edge; 30 ms also covers a last block still in flight when finish() returns.

## Broken waveforms
- `start_bit_short`: start bit high part 0.5 ms, period 4.2 ms (< 4.3). limits() 1.
- `gap_retry_time`: frames 3 bit periods apart (the retry value). limits() 3.
- `lsb_first`: bytes LSB first. Texts differ.
- `ack_driven_zero`: initiator sends its ACK bit as a 0: broadcasts read NACK. Texts.
- `ack_bit_stretched`: after the follower releases the ACK bit the initiator waits a
  full 1.8 ms, period 3.3 ms. limits() 2.

## Selftest
Takes about 10 minutes (traces of about 70 M samples, decoded in Python).
