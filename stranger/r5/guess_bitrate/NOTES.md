# Examiner notes: guess_bitrate

## What the decoder is, and what protocol I put under it

sigrok's guess_bitrate has one channel, no options and one annotation class. It
waits for the first edge, then after every edge reports
`int(samplerate / spacing)` whenever the spacing since the previous edge is
shorter than every spacing before it. It is "a protocol" only in the sense
that it reads the bit rate of a serial line; its own description names UART as
the typical use. So the test needs a real serial protocol with a public spec
that fixes a bit rate and a tolerance.

**Chosen:** asynchronous start-stop serial (UART 8N1) at the MIDI 1.0 rate,
**MIDI 1.0 Detailed Specification, document version 4.2 (MMA), section
"Hardware" (MIDI electrical specification)**: "31.25 (+/- 1%) Kbaud,
asynchronous, with a start bit, 8 data bits (D0 to D7), and a stop bit ...
320 microseconds per serial byte", "Current ON is a logical 0". I quote it
from memory (no network). The URL in TASK.md is MMA's current page for the
spec as I remember it and may have moved.

Why MIDI and not 115200 baud:
- Generic UART has no single public spec that fixes a rate and a tolerance.
  MIDI's is one of the most widely deployed UART uses and states both.
- The decoder's texts are exact integers of the measured spacing, so the
  expected texts are only decided by the spec if the nominal bit time is a
  whole number of clocks. 50 MHz / 115200 = 434.03 clocks: a correct
  transmitter could use 434, 435, or (with 8 ticks per bit) 432 clocks, all
  inside any UART tolerance, and each gives different texts. 50 MHz / 31250 =
  exactly 1600 clocks, so "the nominal rate" is a single, firmware-independent waveform.
  I did not choose MIDI to make the task easier or harder. Timing is no harder or
  easier at either rate. I chose it so that the expected texts follow from the
  spec alone.
- Clock: 50 MHz. One frame is 16,000 clocks, far below 40,000,000.

**Tension, decided:** the spec allows +/- 1 % on the rate, and limits() checks
exactly that (no tighter). But the decoder reports the exact rate, so a
transmitter 0.5 % off would meet the spec and still produce different texts.
TASK.md states openly that the judge measures the rate exactly and expects
exactly 31250 baud, i.e. exactly 1600 clocks per bit. The chip clock divides
that exactly, so a careful transmitter always meets it. That requirement
comes from the judge's decoder, not from the spec, and TASK.md says so.

## Pin

The line is on **uio[0]**, not uo_out. The kit's rule puts lines only the chip
drives on uo_out[0..6]. But the decoder takes the first edge in the recording
as its reference. If the line starts low (uo_out's reset value, unless the
`ui_in[7]` reset strap is held, and I cannot see or control the judge's reset),
the edge where setup() raises it, followed by an arbitrary wait before
the first start bit, gives a first text that depends on host timing. A
pulled-up uio pin reads 1 (mark, idle) from clock 0 whatever the reset does. The
spec's idle state is "current off" = logical 1, so a line that is at mark
from power-up is what the spec wants anyway. TASK.md lets the
programmer drive it push-pull or open-drain and warns against a low glitch
at setup (that is one of the broken controls).

## Messages

One message = list of 1..8 raw bytes (0..255); payload = 8 bits per byte.
Ten to fourteen messages; lengths vary 1..8, always at least one 1-byte and one 8-byte message.

The hard part: spacings that end at a start bit contain the idle time before
it, which the spec leaves free and which depends on host and firmware (zero
idle is legal too). The decoder's output must not depend on it. A
character's last high run (trailing ones + stop bit + idle) cannot create a
new shortest spacing if its fixed part (trailing ones + stop) is already at
least the shortest spacing seen. I call this "robust", and messages() asserts it.
Enumerating all 256 bytes: only 0xF0, 0xF8, 0xFC have a robust shortest run of
5, 4, 3 bits; 11 bytes have 2; everything else 1.
So messages() draws a falling **schedule of stages**: top stage 5, 4, 3 or 2 bits,
some intermediate stages (each with probability 0.6), then 2-3 free messages at 1
bit. Each new stage opens with a byte whose shortest run is exactly that stage;
other bytes in the stage have all runs >= the stage. The free messages contain all
extremes 0x00, 0xFF, 0x55, 0xAA, 0x01, 0x80, 0x7F, 0xFE plus random bytes.
expected() runs the decoder's rule on an ideal line with zero idle; the
generator also asserts that a huge idle gives the same texts. I also checked
random idle times (0, 1, up to 40,000 clocks) through the real decoder: same texts.

**Limit of the decoder, noted:** once a 1-bit run has been seen the decoder
prints nothing more, and before that it only checks that no run is shorter
than the stage. Bytes in the free messages are therefore checked only for
timing and framing (limits), not for content. The texts are a short subset
of {6250, 7812, 10416, 15625, 31250}. This is all that the decoder can see. I did not
add a content decoder to limits(), because limits() is for the spec's timing limits.

## limits() (all MIDI 1.0, "Hardware")

1. Line at logical 1 at the first sample (idle = current off).
2. Rate 31.25 kbaud +/- 1 %: every edge inside a character lies k bit times
   after the start edge (k = 1..9) within 1 % of k x 1600 clocks.
3. One stop bit: logical 1 in the middle of cell 9, and the next start edge no
   earlier than 10 x 1600 x 0.99 clocks after the previous one. Also, a rising edge
   while the line is idle is an error.
4. The last stop bit is complete inside the recording.
No limit on idle between characters or messages (the spec sets none).

## Broken controls (each FAILs on all selftest seeds)

- `baud_2pct_fast`: 1568 clocks per bit (31888 baud, +2 %), a wrong divider.
  Texts differ and limits fail.
- `msb_first`: D7 sent first. Every stage-opening byte above 1 bit has D7 = 1,
  so the first run becomes 1 bit and the texts differ.
- `half_stop_bit`: stop bit 800 clocks, characters back to back. Texts and limits fail.
- `setup_glitch`: a 3-clock low pulse at setup (output enabled before its
  level was set). Texts fail (a spurious 16666666) and limits fail.

## Sizes

MAX_CLOCKS 4,000,000: at most 14 x 8 bytes x 16,000 = 1.79 M clocks of frames,
more than 2x margin for setup and host latency. TAIL_CLOCKS 40,000 (2.5 frames):
the decoder closes nothing at the end, but the last stop bit must be in the recording.
Host words: n bytes give n + 4 words, which is enough for one byte per word.

## Unsure about

- Exact section title/URL of the MIDI spec (from memory; the quoted sentences are well known).
- Using uio rather than uo_out for a transmit-only line (reason above).
- Requiring exactly 1600 clocks per bit where the spec allows +/- 1 % (reason above,
  stated openly in TASK.md).
