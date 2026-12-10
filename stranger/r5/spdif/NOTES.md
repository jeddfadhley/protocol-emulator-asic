# Examiner notes: spdif (Round 5)

## Sources
From memory, no network: IEC 60958-1 (interface format: frame, subframe, 192-frame block,
32 time slots, preambles X/Y/Z, biphase-mark channel coding, even parity over slots 4-31),
IEC 60958-3 (consumer channel status layout, sampling-frequency accuracy levels, jitter) and
AES3 (the same frame format; intrinsic jitter). I name the sections by **title** rather than
number in TASK.md because I don't trust my memory of the clause numbers. The channel-status
bit values match the widely used consumer encoding: byte 0 = 0x04 (not copyright), byte 3 =
0x02 (48 kHz, Level II), byte 4 = 0x0B (max 24 bits, length 24).

## Settings
- **48 kHz, 2 channels, 24-bit, consumer, linear PCM, U = 0.** This is the most common
  consumer S/PDIF format (PC, DVD, broadcast). 44.1 kHz is the other common rate; I chose
  48 kHz because it is at least as common and its UI is a simpler fraction of 50 MHz
  (3125/384 clocks, against 15625/1764).
- **Clock: 50 MHz** (one frame is about 1042 clocks, far below the 40 M limit). No standard
  S/PDIF rate is a whole number of clocks at 50 MHz, so the firmware must mix 8- and
  9-clock UIs. That follows from the spec and the fixed clock; I didn't choose it.
- Data on pin 8 = uo_out[0] (output only).

## Message, payload, host words
One message = `{"validity": 0|1, "frames": [[L, R], ...]}` with 1-40 frames and 24-bit words.
Twelve messages make 200-400 frames, so the stream always crosses one 192-frame block boundary
(a second Z preamble, and channel status restarting). The words are drawn as 30% special
values (0, all ones, 0x800000, 0x7FFFFF, ±1, alternating patterns), 15% small values near
zero of either sign, and the rest random. The first message always has validity 0 and the
last has validity 1. Lengths always include a 1-frame and a 40-frame message.
Payload = 48 bits per frame + 1 for validity. U is fixed at 0 because no user-data channel is
in use. Channel status is a fixed setting, not message content.

## How the stream starts and stops (my decision; IEC 60958 doesn't define it)
S/PDIF is a continuous stream. A test, though, needs a defined start and end, and the decoder
needs both:
- **Start.** The decoder recovers the clock from the first pulses. It always skips the
  stream's first subframe and shows every later one. That holds because U = 0, so subframe 1
  always contains a 2-UI pulse, and the third pulse width it needs is found there. So
  `expected()` drops the first audio word. `limits()` checks that word independently.
  I require the line to be steady before the stream: at most one level change (during setup,
  e.g. a reset strap) and then at least one frame time of steady level. With two or more
  changes the decoder's clock recovery fails; I verified this.
- **End.** The decoder only closes a subframe when the edge that ends slot 31 arrives. So the
  stream ends with one closing transition at the next slot boundary, and then the line holds.
  Without it the decoder would never show the last subframe.
- No idle, gap or filler frames are allowed between messages. Filler frames would add an
  unpredictable number of texts, and a gap is a real fault: the receiver loses lock.

## Annotation class
`sample` (one 24-bit audio word per subframe, with the LSB in slot 4) carries the most
message content. V/U/C/P and the preambles appear only in single-bit classes, so `limits()`
checks them instead.

## limits()
1. **Structure** (IEC 60958-1/-3). The transitions are turned back into UI levels and
   compared, UI by UI, with the stream that the messages require. This covers the
   preambles (Z at block start, X/Y), biphase mark, LSB-first audio, V, U = 0, the
   channel-status bits and even parity. It also checks the frame count, the closing edge and
   that nothing follows it. This goes beyond "timing", but the decoder checks none of these
   fields, and a wrong parity or block structure is a real transmitter fault. Every pulse
   must be 1, 2 or 3 UI (within ±0.4 UI).
2. **Rate.** IEC 60958-3 sampling-frequency accuracy, Level II, ±1000 ppm. This is the
   normal consumer level, and channel status bits 28-29 = 00 declare it. It is measured as
   the least-squares slope of edge time against UI index over the whole stream.
3. **Jitter.** I'm least sure of this one. I recall the transmitter intrinsic-jitter limit
   as 0.025 UI peak in AES3 / IEC 60958-4 (professional) and 0.05 UI for consumer
   IEC 60958-3, measured through a 700 Hz high-pass. I used 0.05 UI, the looser of the two
   I remember, so the test isn't tighter than the consumer spec. Even 0.05 UI (8 ns) is
   below one 20 ns sample, so the test can't apply that figure alone. The limit is therefore
   the 0.5-clock sampling error plus 0.05 UI = 0.91 clock. It is checked as the half-span of
   the residuals from a line fitted in each 8192-UI window; about 1.3 ms, which stands in
   for the 700 Hz high-pass. A transmitter that places every edge on the clock nearest its
   ideal time passes (I verified round, ceil, other phases and ±900 ppm). Edges up to about
   one clock off target fail; that is the spec's jitter limit seen at this resolution.

## BROKEN (all FAIL in the selftest)
- `rate_8clk`: every UI is 8 clocks, giving 48.83 kHz (-16960 ppm). Caught by the rate check.
- `bunched_timing`: the right average rate, but the 8 or 9 extra clocks of each subframe go
  to its first UIs (about 0.5 UI of error). Caught by the jitter check.
- `odd_parity`: parity is odd. Caught by structure.
- `msb_first`: the audio word is sent MSB first. Caught by the decoder texts.
- `no_block_start`: X is used where a Z is due. Caught by structure.
- `cs_zero`: channel status is all zero. Caught by structure.
- `underrun_gap`: the line stalls for 300 clocks between messages 0 and 1. Caught by the
  pulse-width check.

## Limits of the test and doubts
- Clause numbers aren't cited; I'm not certain of the consumer jitter figure (0.025 or
  0.05 UI); I went with 0.05.
- MAX_CLOCKS = 2,000,000: 400 frames take 416,667 clocks, plus setup and host time, with more
  than 2x margin. TAIL_CLOCKS = 20,000 (about 19 frames), so a finish() that returns slightly
  early still gets the closing edge recorded.
- Feasibility: one host word takes at least 128 clocks, and a frame needs 3-4 words in
  about 1042 clocks, so continuous streaming is possible. The whole test (up to 1200 words)
  doesn't fit in packet RAM, so the hand-in must stream.
