# maple_bus receive round: examiner's notes

## Sources
- Marcus Comstedt, "Maple bus", http://mc.pp.se/dc/maplebus.html: the frame format (one header word,
  then N data words, then a checksum byte), the header word layout (bits 31-24 command, 23-16
  recipient address, 15-8 sender address, 7-0 number of data words), the command/error codes
  (1..14, and -5..-1 = 0xFB..0xFF), the address layout (port in bits 7-6, main unit bit 5,
  sub-units bits 4-0), and the checksum (XOR of all bytes of the frame).
- Marcus Comstedt, "Maple wire protocol", http://mc.pp.se/dc/maplewire.html: two lines SDCKA and
  SDCKB, both pulled high; the start pattern (SDCKA low, 4 SDCKB pulses, SDCKA high), the
  alternating phases (SDCKA clocks / SDCKB data, then SDCKB clocks / SDCKA data, sampled at the
  clock's falling edge), byte order (each 32-bit word least significant byte first, bits MSB
  first), the end pattern (SDCKB low, two SDCKA pulses, SDCKB high), and the ~2 Mbit/s rate.
- I had no network: these are from memory of those pages. The decoder (decoder/maple_bus/pd.py)
  agrees on every structural point (byte 0 = size, 1 = source, 2 = destination, 3 = command, size
  = data words, XOR checksum, 4-pulse start, 2-pulse end), which is the independent check.

## Settings and annotation
- DECODER maple_bus, no options, no stack. CHANNELS: sdcka = ui_in[0] (bit 16), sdckb = ui_in[1]
  (bit 17). Both idle high.
- ANNOTATION = "data": one text per data byte ("Data: XX"), so it carries 4N of the 4N+5 bytes
  of a frame, far more than any other class (size/source/dest/command/checksum are one byte each).
  The header fields and checksum are therefore not in expected(); check.py (scratch, beside
  hidden.py) decodes every class and confirmed size, source, dest, command and checksum texts
  match the messages for random timing and both corners, with exactly one start and one end per
  frame and no error annotations. Note: the decoder's frame-error annotation is filed under the
  "source" class (index 7, an upstream quirk), so the selftest's error-name scan would not see
  it; check.py's per-class counts show none occur.
- Normal start pattern (4 pulses) only. The CRC start (6 pulses, light gun) and occupancy/reset
  patterns are not frames that carry messages; leaving them out keeps the message definition clean.

## Messages
- 12 frames. Lengths: always one 0-word, one 255-word (the maximum the length byte allows) and one
  1-word frame, plus 9 drawn from 2-8 or 2-48 words; shuffled.
- command: every third frame any 0-255, otherwise a defined code (1-14, 0xFB-0xFF).
  recipient/sender: uniform 0-255 (every bit pattern is a legitimate address: port, main-unit and
  sub-unit bits), with one frame 0x00/0xFF and one 0xFF/0x00 for the extremes.
- Data words: random 32-bit, ~10 % from {0, 0xFFFFFFFF, 0x80000001, 0x7FFFFFFE, 0x55AA55AA}.
- Message = {"command", "recipient", "sender", "data": [words]}. The length byte equals len(data),
  so it is not a separate field; the checksum is a check field and is dropped.
- payload_bits = 32 (header word) + 32 per data word: the header carries 3 address/command bytes
  plus the length byte. W per frame = 4 + 4N + 4 words.

## Timing (the spec gives ~2 Mbit/s and no tolerance; these are my choices)
- Bit time (clock fall to the next clock fall): 480-1000 ns. 2 Mbit/s (500 ns) is the Dreamcast's
  nominal rate (maplewire.html); I allowed slightly faster (480 ns, ~2.08 Mbit/s, the host's rate
  is commonly measured a little above 2 Mbit/s) and down to 1 Mbit/s because peripherals are
  bit-banged by microcontrollers and are known to send noticeably slower than the host. Unsure
  of exact real-world figures; this is the decision.
- Per frame a nominal bit time is drawn in the range (each frame may come from a different
  sender); each bit varies by up to ±10 % from it, clamped to 480-1000 ns (MCU senders jitter).
- Hold: after each clock fall, the old clock line takes the next bit's level and the old data line
  goes high, 25-50 % of the bit time later (per frame, ±5 % per bit, clamped). Shortest level is
  25 % x 480 ns = 120 ns = 6 clocks. The spec gives no figure; a sender that changes the lines in
  the first half of the bit leaves the second half as set-up time, which is what the waveforms on
  maplewire.html show (unsure: drawn from memory).
- Start and end pattern pulses: each level half a bit time (240-500 ns).
- Idle between frames: 2 µs to 200 µs, log-uniform (short command->reply turnarounds and longer
  pauses). Not padded to the 60 Hz polling interval: the rules say no padding, and the gap is
  between frames as a monitor sees them. Lead-in 2,000 clocks idle, tail 500 clocks idle.
- Edges are quantised to the 20 ns clock (one sample per clock, round to nearest).

## Corners
- fast: every bit 480 ns, hold 25 %, pattern levels 240 ns, gaps 2 µs.
- slow: every bit 1000 ns, hold 50 %, pattern levels 500 ns, gaps 200 µs.
- Corners are jitter-free (jitter would leave the range at its ends).

## Clock and length
- 50 MHz. Signals are ~0.27 M clocks (fast) to ~0.8 M clocks (slow), far under 40 M.

## Monitor view / replies
- Maple has no acknowledge bit; replies are full frames from the other side. The signal is a
  sequence of frames as a monitor would see them; nothing waits for anything.
