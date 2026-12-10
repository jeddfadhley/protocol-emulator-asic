# Examiner notes: sdq (Round 5)

## Sources
- TI bq26100 data sheet, https://www.ti.com/lit/ds/symlink/bq26100.pdf
  (the link the sigrok decoder's docstring gives): sections on SDQ
  communication, Break, writing data, and the SDQ timing table in the
  electrical characteristics. Recalled from memory; no network in this session.
- The common SDQ host rate of 98.425 kbit/s (Apple MagSafe / Lightning /
  battery hosts). The sigrok decoder uses the same default, but I chose it
  because hosts use it, not because the decoder does.
- I read the sigrok decoder (decoder/sdq/pd.py) only to choose the annotation
  class and the texts expected(). TASK.md does not copy anything from it.

## Settings
- Bit rate option fixed at 98425, so one slot = 508.0 clocks at 50 MHz.
- Clock 50 MHz: a shortest frame (1 byte) takes about 100 us, nowhere near
  40M clocks, so the clock is not lowered.
- Pin: uio[0], open drain with pull-up, because SDQ is a single
  wired-AND line that the device also drives (when it replies to reads).
  Trace bit 0.
- Annotation class "byte": one text per data byte, so it carries the whole
  message. "bit" carries the same information split up, and "break" carries
  none. The breaks (message framing) are checked in limits().

## Messages
One message = one host write transaction: a Break, then 1..24 bytes, LSB
first. 10..14 messages per run. Each run always includes: a 2-byte
command-style message starting 0xCC, a 1-byte message (shortest), a
24-byte message (longest), runs of 0x00 (all long lows) and 0xFF (all short
lows), and [01 80 55 AA 0F F0] (bit-order and alternation). The rest are
random lengths and values. Payload = 8 bits per byte, so the host may write
len+4 words.

Read slots and device replies (presence, reads) are left out. The decoder
cannot tell host writes from device-driven data, and a host write is the
part of the protocol the chip produces by itself. So no peers().

## Limits (limits())
The decoder only classifies low widths against the bit time: a 1 is a low of
at most half a bit (5.08 us), a 0 is a low up to 1.2 bits (12.19 us), and
anything longer is a break. limits() checks the transmitter limits it does
not check:
- write-1 low 1.0-3.5 us (tWSTRB .. tWDSU)
- write-0 low 6.0-9.5 us (tWDH)
- bit cycle tc >= 9.0 us, measured falling edge to falling edge
- recovery tREC >= 1.0 us
- Break tB >= 13 us
- break recovery tBR >= 2.0 us
- any other low pulse (glitches, lows between the ranges) fails
- framing: exactly one Break per message, each followed by exactly 8 x len
  bit slots, with no bits before the first Break. Only the count is checked
  here; the decoder checks the byte values.

There is no maximum on idle time between bits, bytes or messages. As with
other open-drain slot buses (1-Wire style), the line may idle high between
slots, so a host that stalls between bytes is still correct.

**Uncertainty.** I could not check the exact numbers in the bq26100 timing
table offline. The values above are my best recollection of the data sheet
and of measured SDQ hosts at 98.425 kbit/s (about 2 us lows for 1, about
7 us for 0, about 14-15 us Break, a 10.16 us slot). I made sure every
waveform inside these limits also decodes correctly at 98425 bit/s:
1-low max 3.5 < 5.08, 0-low range 6.0-9.5 within (5.08, 12.19], and
Break min 13 > 12.19. So the limits can never contradict the decoder. They
are the windows I believe the spec gives, not tighter.

## Clocks
- MAX_CLOCKS 10,000,000 (200 ms). At most 14 messages and about 235 bytes per
  run gives about 1,900 bits x 10.2 us, or about 1.0M clocks of bits.
  Allowing slower slots (up to about 12 us), Breaks, and a few hundred
  microseconds of host time per message gives about 2.3M clocks worst case.
  10M is more than 4x that.
- TAIL_CLOCKS 10,000: the decoder emits a byte on the rising edge of its 8th
  bit, so a short idle tail is enough.

## Broken waveforms
- msb_first: bytes sent MSB first. The decoder shows the wrong byte values.
- fast_bits: 8 us slots (125 kbit/s) with 2 / 6.5 us lows. Decodes correctly,
  but limits fail on tc < 9 us.
- no_break: only the first message has a Break. Bytes decode, but limits
  fail on framing.
- short_break: Break only 12 us low. The decoder reads it as a 0 bit.
- long_one: write-1 low 4.5 us. Still decoded as 1, but outside 1.0-3.5 us
  (a real device would sample 0).
- no_recovery: 10 us write-0 low in a 10.16 us slot. Outside the write-0
  range and tREC.
