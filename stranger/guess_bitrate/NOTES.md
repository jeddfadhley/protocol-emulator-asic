# guess_bitrate on PEMU

**Claimed grade: pass**

Judge's last output line (`python3 stranger/judge.py guess_bitrate`):

    guess_bitrate: PASS  (326201 clocks, decoder guess_bitrate)

Also passed with 6 other seeds (beacons a-f) and with a forced set of bit
times including the shortest ones (4, 5, 6, 7 clocks: 12.5 MHz down). The
second judge (real sigrok-cli) could not be run here: `sigrok-cli` is not
installed in this sandbox. `--export` works and writes the session file;
`pemu.sigrok_cli compare` failed only because the binary is missing.

## What is sent

The decoder has no frames or data. It shows `int(samplerate / b)` every time
the distance b between two edges is smaller than every earlier one. So a
"message" here is a burst at one bit rate. Each of 8 messages is 1-3 NRZ
frames (start bit 1, 8 rng data bits LSB first, stop bit 0; the line idles
low) at a bit time T clocks. The T values are 8 distinct rng values in
4..2999, sent in decreasing order so that each message can lower the minimum.
The expected texts are the running minima of the edge distances of the
waveform those frames describe. This is exactly the decoder's own rule, so
some messages give 0, 1 or 2 texts depending on their data. For example,
when the shortest run in the frame is 2 bits, the decoder shows T/2's rate
first.

## Firmware

`nrz_frames.pasm`: **7 instructions**, engine 0, CLKDIV 0, pin 8 (uo_out[0]).
Per frame it pulls a word giving Y = T - 4, then the frame word, and sends
PULL_THRESH = 10 bits, each exactly T ticks: `out pins,1` + `mov x,y` +
(Y+1)x `jmp x--` + `jmp !osre`. The frame's last bit lasts T + 3 ticks
(pull, mov, pull of the next frame).

## What the host does besides feeding data

- It turns the bit time into the loop count T - 4. This is the
  bit-time constant, the same kind of setup as choosing CLKDIV in the UART
  example. Firmware makes every edge.
- It places the frame bits as `1 | byte << 1` (start/stop framing) in the
  word. This is data formatting, not a protocol computation.
- It writes all words to packet RAM and starts DMA channel 0 before
  enabling the engine. The TX FIFO then never runs empty, so the T + 3
  inter-frame timing holds. If the FIFO did run empty, the stall would only
  lengthen an idle run, but the expected list assumes exact timing.

## Decisions and unclear points

- **Idle level.** The trace starts with the pin low (PIN_OUT reset 0, no
  reset strap on the bench). If the host raised the line to a UART-style high
  idle, that rise would be the decoder's first edge. The distance from it to
  the first start bit depends on host timing, and the decoder would show it
  as a bogus first bitrate. So I used an idle-low line (inverted framing).
  The first edge is then the first start bit, made by the firmware.
- **`!osre` with PULL_THRESH = 10 and no autopull.** isa.md §3 (JMP
  conditions) and §2.4 imply that the threshold also sets when `jmp !osre`
  falls through after a plain blocking `pull`. That is how 10 bits per frame
  are counted without a counter register. This worked as I read it.
- **Pull and the thresholds** (isa.md §3 PUSH/PULL). It was clear that a
  blocking `pull` without `ifempty` ignores PULL_THRESH. The manual's
  sections are out of order (2.6 comes before 2.4), which made it slower to
  read but did not cause any problem.
- Limit: T ≥ 4 clocks (12.5 Mbit/s at 50 MHz) and ≤ 65539. The legacy DMA
  window limits one run to 128 words (64 frames); this attempt uses at most
  48.
