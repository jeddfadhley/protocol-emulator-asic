# DSI on PEMU

**Claimed grade: pass.**
Last judge line: `dsi: PASS  (10449909 clocks, decoder dsi)`.
sigrok-cli is not installed in this sandbox, so I could only run the
stand-in judge. I could not run the second judge (real sigrok-cli).

## Firmware
- `dsi_tx.pasm`: **11 instructions**, engine 0. Each TX word sends its byte
  ([15:8]) as one DSI frame:
  - the start bit (a falling edge at its middle)
  - 8 Manchester bits, MSB first, with 1 = low then high
  - the line held high for the stop condition, then an idle gap of 8 Te.
- Timing: CLKDIV = 2603, so a tick is 2604 clocks and one half bit (16 ticks)
  is 41664 clocks = 833.3 us. The decoder's half bit is 41667 samples at
  50 MHz (1666.7 us per bit). Every path takes exactly 16 ticks per half bit.

## What the host does
The host only sets things up and feeds data:
- It sets the pin high (PIN_SET) as the idle level.
- It waits 5 Te before starting the engine.
- It pushes one byte per word. After the first 4 words, it runs one frame
  time before each push, because `send`'s 100k polls are too short for
  ~1 ms frames and it would time out.

The host computes nothing for the protocol.

## Decisions, and why
- **Polarity `active-low`, line idles high.** The decoder detects a stop as
  two consecutive halves at the line's idle level. Its IDLE state treats
  *any* edge as a start. If the idle level is not the stop level, returning
  to idle after a stop starts a bogus frame that never ends. So the idle
  level must equal the decoder's stop level. With active-low that level is
  high, and that is also the decoder's initial `old_dsi`, so there is no
  glitch at sample 0. This is also the DALI-style convention (bus idles
  high, 1 = low then high).
- **The annotation class is `raw`.** It gives `Startbit: 0` and
  `Data: XX` for each frame. I chose it over `level` because `level`
  (`Level: %d%%` of byte/2.55) loses information: two bytes can give the same
  percentage. The start bit reads as 0 because of how the decoder works: it
  reports the level of the start bit's second half (low).
- **Only 8-bit frames (9 bits with the start bit).** The decoder emits
  data/level only for 9-bit frames. A 17-bit frame gets only its start-bit
  annotation and no data, so I don't send 17-bit frames.
- **Idle at the start.** At reset the pin is low until the host's PIN_SET.
  The decoder sees that as a short frame lasting ~2.5 Te, and a real frame
  starting inside that window was swallowed (my first run lost frame 1).
  The host now idles 5 Te before starting the engine.

## Hard, missing or unclear in the manual
- Nothing in docs/isa.md blocked this. The Manchester timing is plain tick
  counting (section 2.1).
- `HostApi.send` polls a fixed 100k times for FIFO space. That is not in
  docs/programming.md ("Host side"). With slow protocols (~1 ms frames) it
  raises "TX FIFO never drained", and I only found the cause in
  `sw/pemu/hostapi.py`.
- A run takes ~3 minutes on the model: 8 frames, ~10.4 M clocks.
