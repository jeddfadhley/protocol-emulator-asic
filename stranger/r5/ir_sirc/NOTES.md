# ir_sirc examiner notes

## Spec
Sony publishes no formal SIRC standard. The de-facto public description is
SB-Projects, "Sony SIRC Protocol", https://www.sbprojects.net/knowledge/ir/sirc.php:
- Features: 12-, 15- and 20-bit versions; 40 kHz carrier; pulse width modulation.
- Modulation: unit T = 600 us; '1' = 1.2 ms burst + 0.6 ms space; '0' = 0.6 ms
  burst + 0.6 ms space; start burst 2.4 ms followed by a 0.6 ms space.
- Protocol: 7-bit command then 5-bit address (12-bit), 8-bit address (15-bit), or
  5-bit address + 8-bit extended (20-bit); LSB first; frames repeat every 45 ms
  start to start while a key is held.
All TASK.md facts come from these three sections, written from memory (no network).

## Settings
- Signal: the demodulated envelope, active-low, as an IR receiver module (TSOP-style)
  outputs it. That is what a logic analyser sees on a real SIRC receive path, and the
  decoder option `polarity` is fixed to `active-low` (its default). No carrier on the
  pin: the decoder reads the envelope, and a 40 kHz carrier is not demodulated by it.
- Pin: trace bit 8 = uo_out[0]; one-way line, no peers.
- Clock: 50 MHz. The shortest frame (12 bits, all 0) is ~17 ms = ~0.9 M clocks, far
  below 40 M, so no lower clock.

## Annotation class
`command` ("Command: 0xNN"). One class only can be compared. The per-device
`remote` class is "Unknown Device: Unknown" for almost all random addresses (carries
nearly nothing); `address` carries 5 or 8 bits, `command` always 7 bits and appears
on every frame length; `extended` only on 20-bit frames. Command carries the most on
average. To close the gap (address/extended/length would otherwise be unjudged),
limits() decodes the whole frame from the measured pulses and requires the bits to
equal the message (count, field order, LSB first). This is the spec's frame format,
not a firmware choice; it is a content check rather than a pure timing limit, and I
chose to put it there deliberately.

## Messages
9-11 per run: five fixed extremes (12-bit all-zero = shortest frame; 20-bit all-ones =
longest frame; 15-bit address 0xFF with command 0x01; 12-bit command 0x7F/address
0x1F; 20-bit with single MSB/LSB bits set) plus random frames of random length with
uniform field values, shuffled by rng. Fewer than 16 because each frame occupies a
45 ms period (0.5 s of trace per run, ~25 M samples) and the stand-in decoder walks
every sample.
Payload bits = `bits` (12/15/20) -> host may write 6/6/7 words per message.

## Limits (all in limits(), sections from the SB-Projects page)
- Each mark and space within +-10% of nominal (Modulation). **Unsure / decision:** the
  page gives nominal times only, no tolerance. +-10% is my choice: generous for any
  crystal/resonator-clocked transmitter (a chip at 50 MHz can hit the times to the
  clock), but it rejects a unit time off by 20% (e.g. timing computed for the wrong
  clock), which the decoder alone (it accepts about +-30%, receiver-side) would not.
- Frames start >= 45 ms apart, start to start (Protocol), with the same 10% low side:
  >= 40.5 ms. The page's 45 ms is a repeat period for a held key; I read it as the
  minimum spacing of frames, and do not require exactly 45 ms between different
  messages (a remote sends separate key presses whenever pressed).
- Line high between frames and at the end of the trace (idle = no carrier).
- Test rule, not spec: a low run starting at clock 0 (pins 8-14 reset to the reset
  strap level, low on the bench, until setup() drives the pin) is ignored if <= 1 ms.
  The decoder never mistakes such a run for a 2.4 ms start burst (needs > 1.68 ms).
- A frame ends at a space longer than 660 us after a bit mark; the decoder itself
  closes it after ~0.78 ms. TAIL_CLOCKS = 5 ms covers that.

## MAX_CLOCKS
Correct trace: <= 1 ms + 11 x 45 ms + 5 ms tail ~ 0.5 s = 25 M clocks; 2x -> 52 M.

## Broken waveforms
- clock_40mhz: every mark/space 20% short (T = 480 us; timing computed for 40 MHz).
  The decoder still decodes it; limits() rejects it.
- msb_first: each field sent MSB first. Texts differ (fixed commands 0x01 and 0x40
  are not bit palindromes), and limits() rejects the bits.
- back_to_back: frames separated by a fixed 2 ms gap instead of the 45 ms period
  (even the longest frame, 38.4 ms, then starts the next < 40.5 ms later).
  Decoder fine; limits() rejects.
- always_12bit: every message sent as a 12-bit frame (address cut to 5 bits, extended
  dropped). Command texts still match; only limits()' frame-content check rejects it.
- active_high: line driven like an IR LED (high = burst). Decoder output differs.
