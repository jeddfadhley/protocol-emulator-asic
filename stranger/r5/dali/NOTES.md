# NOTES: examiner's choices for dali (Round 5)

## Spec relied on
- IEC 62386-101:2014 (edition 2.0, DALI-2), clause 8: bi-phase bit
  encoding (1 = low->high mid-bit, 0 = high->low, bus idle high), forward
  frame = start bit + bits MSB first, stop condition, transmitter and receiver
  bit timing tables, settling-time table.
- IEC 62386-102:2014 clause 7 (and 11.x): address byte forms (0AAAAAAS short,
  100GGGGS group, 1111111S broadcast, 1111110S broadcast unaddressed,
  101CCCC1/110CCCC1 special commands).
- Edition 1 (IEC 62386-101:2009) for comparison only: 1200 bit/s +-10 %,
  2 stop bits, forward-to-forward settling >= 22 TE (9.17 ms).
  No network here: all from memory; clause and table numbers cited only to
  clause level on purpose (see "unsure").

## Settings
- 1200 bit/s, 16-bit forward frames, from an application controller. That is
  what every DALI controller sends (24-bit frames for control devices are
  edition-2 only, and the decoder does not handle them; backward frames are
  sent only by gear as replies, so they are not part of a controller's job).
- Pin 8 = uo_out[0]: a real controller has a separate TX line to the bus
  driver (and an RX line from it); with no replies in this test only TX
  exists, driven only by the chip. Level = bus level (high idle), decoder
  option polarity=active-low (its default; the bus idles high).
- Clock 50 MHz: a frame is ~14 ms = 0.7 M clocks, far below 40 M.

## Annotation class
`raw`: per frame it carries the start bit and both bytes in hex, i.e. all 16
payload bits. The `command`/`address` classes interpret the bytes and drop
information (e.g. the selector bit, broadcast vs. short address).

## Messages (12, every seed)
{"address", "data"} bytes. Drawn by category so every address form appears:
short address 0 and 63 (both selector bits), a random short address with
DAPC, group 0/15 and a random group, broadcast 0xFE/0xFF, broadcast
unaddressed 0xFC/0xFD, two special commands (from the 102 list), one
bit-order sentinel (asymmetric bytes 0x01/0x03/0x41, 0x01/0x0F/0x80/0xF0) and
one fully random frame. Data includes 0x00, 0xFF (all double half-bits at
byte edges), 0x55/0xAA (all half-bits). Shuffled. Payload = 16 bits ->
6 host words per message.

## Limits (limits())
- Transmitter bit timing (101:2014 cl. 8): every level inside a frame is
  400.0-433.3 us (half-bit) or 800.0-866.7 us (double half-bit). The decoder
  accepts much worse (it only splits at 1.5 half-bits), so this must be
  checked here.
- Stop condition >= 2.4 ms idle before the first frame and after the last.
- Settling time forward->forward >= 13.5 ms, last edge to next first edge
  (priority-1 minimum, the shortest any transmitter may use). No upper bound:
  longer settling (lower priority, host latency) is legal.
- Frame segmentation: high > 1.0 ms (longer than the receiver's longest
  double half-bit, 1000 us) ends a frame. A leading low run at trace start
  (output reset state before setup() sets idle high) is ignored.
- MAX_CLOCKS 50 M (1.0 s): a frame is 14.2 ms, a slow valid gap ~26 ms
  -> ~40 ms x 12 = 24 M; > 2x margin. TAIL_CLOCKS 250 k (5 ms) > the 2.4 ms
  stop condition; the decoder closes a frame after ~2.5 half-bits of idle.

## Broken waveforms
- bitrate_1000: half-bit 500 us (1 ms bit). Decodes fine; limits reject it.
- lsb_first: each byte LSB first. Wrong bytes.
- manchester_inverted: IEEE 802.3 convention (1 = high->low). Decodes as garbage.
- short_settling: 9.2 ms between frames (edition-1 style 22 TE). Decodes
  fine; the 13.5 ms settling limit rejects it.

## Unsure (decided, with reasons)
- Transmitter half-bit tolerance: I recall the 2014 edition's transmitter
  table as 400.0-433.3 us / 800.0-866.7 us (receiver 333.3-500 / 666.7-1000).
  Edition 1 said 1200 bit/s +-10 %. I used the edition-2 transmitter numbers,
  the current standard; at 50 MHz the nominal 416.67 us is 20833 clocks, so a
  correct transmitter is nowhere near either bound.
- Settling time: edition 2 measures it between frames (last edge to first
  edge) with priority windows 13.5-14.7 ms (p1) ... ~21 ms (p5). I check only
  the 13.5 ms minimum. Edition 1's 22 TE (9.17 ms) after the stop bits would
  be ~10.8 ms from the last edge; a transmitter following edition 1 only
  fails, which is deliberate: edition 2 is the current spec.
- Stop condition length: 2.4 ms (edition 2); edition 1 had 2 bit times
  (1.67 ms). It only matters at the trace's ends since settling dominates.
- Commands that require "send twice" (config commands) or that expect a
  reply (queries) may appear; the transmitter just sends each message once,
  as given. No backward frame follows (no peer), which DALI reads as "no".
