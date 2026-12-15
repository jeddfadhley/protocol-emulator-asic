# f12a: ABACUS sender: notes

## Claimed grade: **pass**

The firmware makes all the signalling: the SYNC, CLOSE and GAP runs, every
digit's run length (50 + 25 d clocks), the alternating levels, the count
digit N - 1, splitting each channel value into 8 base-4 digits (MSB first), and
the check value C (the recurrence s = 5s + d + 1, kept mod 2^16 with only the
low 8 bits sent). The host only gives the message: per message it writes
`N` (the list's length) and the N channel values into the packet RAM and
starts DMA channel 0 with them. That is N + 3 host words against the limit of
2N + 4. No host writes go to the pin registers after setup.

## Programs

| file | instructions |
|---|---|
| `abacus_tx.pasm` (engine 0, CLKDIV 0) | 54 words (one page) |

`handin.py`: `setup` loads and configures engine 0 (OUT_BASE 0, OUT_COUNT 1,
CLKDIV 0), sets PIN_OUT = 0 and PIN_OE = 1 (LINE idles low), and starts the
engine. The program starts in its GAP code, so the line is low until the first
message. `send` polls DMA0 by reading it (reads cost no words) until the
previous message has gone into the FIFO. It then writes RAM_ADDR, the N + 1
words and DMA0. The DMA keeps the TX FIFO full at wire speed, so the engine's
`pull` of a channel in the middle of a frame never finds the FIFO empty, even
when every host access goes over SPI.

How the firmware works: one tick is one clock. Each digit run is one pass of a
loop. The pass writes the level, takes `out x, 2`, waits 25(d+1) ticks with
`jmp x--, self [24]`, updates s (`5s` by adding X to itself twice and adding s;
`+d+1` as `~(~x + ~d)`) and toggles the level held in ISR. When the OSR is
empty the code still writes the pin on the same tick. Inside the same 13 ticks
it then loads the next slot (the next channel, or C, or goes to CLOSE), using a
counter in the CRC's H half (N-1..0 channels, -1 check, -2 close; told apart
with `skip !xneg` and `skip !xodd`). Every path is counted to the tick in the
.pasm comments.

## How I checked the waveform

- `check.py` is a strict decoder I wrote from TASK.md alone. It splits the
  run_tx.py trace (bit 0, from the clock where setup() returned to the end) into
  runs and follows the "Receiver procedure (exact)": the windows, run 0 low,
  cut-off frames, the GAP >= 500, the check, and a capture that must not end
  high. It also requires every run to be exactly nominal (SYNC 300, digits
  50/75/100/125, CLOSE 175, GAP >= 600).
- The worked example `[513]` gives exactly the spec's sample list: 300 H, 50 L,
  50 H, 50 L, 50 H, 100 L, 50 H, 50 L, 50 H, 75 L, 50 H, 125 L, 125 H, 50 L,
  175 H, then low. I checked this by eye against TASK.md's "Example", so the
  check digits 0 3 3 0 (C = 60) do not depend on my own check code.
- `mkmsgs.py` makes the test files: a hand set (0, 65535, mixed widths, 1 to 4
  channels), 8 random sets of 8 to 16 messages (values biased to 0/65535), and
  16 messages of 4 x 65535 (the longest frames). All of them decode exactly with
  every run nominal, and run_tx.py reports "host rule: OK" for all.
- Back-to-back frames have GAP = 600 exactly. A frame waits longer in GAP only
  when the host has not supplied the message yet.

## Hard, missing or unclear in the manual; decisions

- Whether pushing `N` (the message's length) counts as "the message's values".
  I decided that it does: it is the length of the JSON list. The firmware itself
  computes the count digit N - 1 and uses N to count the slots.
- isa.md 2.5 shows `mov x, x + src` but does not say whether src may be X
  itself (doubling). The assembler accepted `mov x, x + x`, and the model's
  waveform shows that it doubles. The same goes for using the CRC register as
  plain storage (`mov crc, x`, `mov x, crc`, `mov crc, crc swap` with CRC_IN and
  CRC_OUT off). Section 2.3 implies this but never says it outright.
- There is no "add immediate". I made +1 with the identity ~(~a + ~b) = a + b + 1.
- isa.md 3a / 4: what "words" a burst write costs under the host rule was
  unclear at first. The kit's HostGuard counts each RAM_DATA word, and I
  stayed within the limit counting that way.
- The manual names example programs (`sw/programs/...`) that are not here.
  They were not needed.
