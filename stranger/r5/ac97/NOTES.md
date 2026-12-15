# Examiner notes: ac97 (round 5)

Spec relied on (from memory, no network): Intel, *Audio Codec '97 Component
Specification*, Revision 2.3 (2002): sec. 5.1 (AC-link signals), 5.2 (AC-link
serial protocol: 256-bit frames at 48 kHz, BIT_CLK 12.288 MHz from the codec,
outputs driven on rising and sampled on falling BIT_CLK, SYNC raised one bit
before slot 0 bit 15, high for the 16-bit tag phase), 5.2.1.1 (slot 0 TAG:
valid-frame bit, 12 slot-valid bits, reserved bit 2, codec ID bits 1-0),
5.2.1.2 (slot 1 command address: R/W bit 19, register index 18-12, 11-0
reserved 0), 5.2.1.3 (slot 2 command data: 19-4 data, 3-0 zero, all zero on a
read), 5.2.1.4 (slots 3-12, 20-bit, invalid slots stuffed with 0), and the
"AC Timing Characteristics" tables (BIT_CLK 12.288 MHz, high 36-45 ns; SYNC
48 kHz, high 1.3 us, period 20.8 us; SDATA_OUT/SYNC setup >= 10 ns and hold >=
10 ns to the falling BIT_CLK edge). Section numbers differ between revisions
(2.1 vs 2.2/2.3); the titles are what I am sure of.

## Choices

- **Role / pins.** The chip is the AC '97 controller (drives SYNC, SDATA_OUT).
  BIT_CLK is driven by the codec, so it is on uio pin 0 with a device model
  (`peers`, `Codec`) driving it push-pull from clock 0. SYNC = uo_out[0]
  (trace bit 8), SDATA_OUT = uo_out[1] (bit 9). SDATA_IN and RESET# are not
  used: the decoder ignores RESET#, and SDATA_IN would only add codec-driven
  annotations that test nothing of the transmitter.
- **Clock.** 50 MHz. A frame is 256 x 81.4 ns = 20.8 us = 1042 clocks.
- **BIT_CLK model.** 12.288 MHz cannot be exact on a 20 ns grid. Rising edge k
  is at clock ceil(k x 3125/768) (periods of 4 and 5 clocks, mean 4.069), high
  for 2 clocks (40 ns, inside 36-45 ns), low 2-3 clocks. This is deliberate: a
  transmitter that free-runs at 4 clocks per bit (12.5 MHz) instead of
  following BIT_CLK drifts ~18 clocks per frame and fails.
- **Settings.** The only ones AC '97 has: 12.288 MHz, 48 kHz, 256-bit frames.
  The decoder has no options.
- **Annotation class.** `slot-out-raw`: the raw hex of every output slot of
  every frame (13 texts per frame: tag as 4 hex digits, slots 1-12 as 5). It
  carries every bit of the frame, unlike the per-slot classes (one slot each,
  only when valid) or the tag class (tag only).
- **Consequence: no idle frames.** Because the raw class annotates every frame,
  an idle (all-zero) frame would add texts. So the test fixes: exactly one
  frame per message, back to back (256 BIT_CLKs apart, the spec's 48 kHz),
  link quiet (SYNC low) before the first and after the last. A real controller
  keeps SYNC running forever with empty frames; stopping the link outside the
  test window is my simplification, stated plainly in TASK.md. The host's SPI
  (16 bits per 128 clocks at best) is slower than a full frame (238 bits per
  1042 clocks), so a hand-in must buffer (packet RAM / FIFOs) before starting
  the link; that is a firmware design matter and is possible within the
  host-word rule (finish() exists). I did not say this in TASK.md (firmware hint).
- **Message.** `{"cmd": None | {codec, read, reg, data}, "pcm": [10 x None |
  20-bit]}`. The tag is derived from it by the spec's rules, so the programmer
  must know the tag layout, the slot 1/2 layouts, zero-stuffing, and the
  secondary-codec rule.
- **Secondary codec rule (unsure).** My memory of rev 2.2/2.3: on a secondary
  codec access the controller puts the ID in slot 0 bits 1-0 and leaves the slot
  1 and 2 tag bits 0 (so the primary codec ignores it), with the frame-valid bit
  set. I used that and wrote it explicitly into TASK.md, so the programmer is
  told the rule either way.
- **Read command, slot 2 (unsure).** Slot 2 is all zero on a read (spec says
  "stuffed with 0's"); I also make its tag bit 0 on a read (a read has no valid
  command data). Stated in TASK.md.
- **Frame-valid bit** = 1 if there is a command or any valid PCM slot; empty
  message -> tag 0x0000 (one such frame is always in the test).
- **Message ranges.** 12-15 messages per seed: always a write with all 10 PCM
  slots, a primary read, a secondary write and read (IDs 1-3), stereo only, an
  empty frame, slot 3 + slot 12, all-ones (reg 0x7E, data 0xFFFF, PCM 0xFFFFF),
  all-zero values with every slot valid and codec ID 3; plus 3-6 random frames.
  Values drawn from extremes (0, max, 0x80000, 0x7FFFF, 1, 0xAAAAA, 0x55555)
  and random; registers include 0x00 and 0x7E. Order shuffled.
- **Payload bits.** 12 (slot-valid flags) + 20 per valid PCM slot + 10 for a
  command (codec ID 2, R/W 1, register 7) + 16 for write data. 12..238 bits,
  so 6..34 host words.
- **MAX_CLOCKS = 1,000,000.** Frames: <= 16 x 1042 = 17k clocks. Host: <= 34
  words x ~140 clocks x 16 messages = 76k, plus firmware loading over SPI
  (~40k) and tail: ~135k worst case; 1M is >7x. Far below 40M, so 50 MHz.
- **TAIL_CLOCKS = 2000.** The decoder emits slot 12 at the BIT_CLK rise after
  the last bit (<= 5 clocks); 2000 is about two frame times of slack.

## Limits (hidden.limits), each from "AC Timing Characteristics" / sec. 5.2

1. Setup >= 10 ns and hold >= 10 ns of SYNC and SDATA_OUT to falling BIT_CLK.
   Every edge in the trace lies on a 20 ns boundary, so the exact discrete form
   is: no SYNC/SDATA_OUT change on the clock at which BIT_CLK falls (0 ns);
   one clock away is 20 ns, which meets both. (A `late` pad write moves an edge
   by 10 ns, still >= 10 ns.) Not tighter or looser than the spec on this grid.
2. SYNC high for exactly 16 BIT_CLKs (counted as the codec samples it, on
   falling edges): the tag phase, Tsync_high = 1.3 us.
3. Frame period exactly 256 BIT_CLKs (Tsync_period 20.8 us, 48 kHz) between
   consecutive frames; number of SYNC pulses == number of messages. A SYNC
   level before its first sampled low (reset-strap start-up) is ignored.
Not checked: output valid delay after the rising edge (only setup/hold matter
to the codec), rise/fall times (analog), reset timing (no RESET# in the test).

## Broken waveforms (all FAIL in the selftest)

- `lsb_first`: every slot LSB first (wrong bit order) -> texts differ.
- `sync_with_bit15`: SYNC raised with slot 0 bit 15 instead of one bit
  earlier (frame misaligned by one bit) -> texts differ.
- `sync_one_bit`: SYNC as a one-BIT_CLK strobe -> decoder happy, limit 2 fails.
- `gap_between_frames`: 4 idle BIT_CLKs between frames (260 period) ->
  decoder happy, limit 3 fails.
- `change_on_falling_edge`: outputs change on the falling edge -> decoder
  reads the right bits, limit 1 (setup/hold) fails.
- `free_running_bit_clock`: transmitter times bits from its own clock (4
  clocks = 12.5 MHz) and ignores BIT_CLK -> texts differ (and setup/hold).

## Not verifiable here

`peers()` uses `bench.gpio(dev)` with `dev.step(wires) -> (low, high)` as the
template documents; no bench is available in this session to run it. synth()
uses the same `clk_level()` function, so the waveforms agree up to where the
bench starts counting.
