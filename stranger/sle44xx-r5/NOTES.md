# SLE 4442 reader on Chronium: notes

## Claimed grade: pass

All signalling is done by the firmware: reset + ATR (once), the start condition,
24 command bits LSB first, the stop condition, then 8n+1 outgoing-data clocks for
reads or clocking until the card releases I/O for processing. The host pushes
two words per message (`cmd | addr << 8` and `data`), the message's fields
as given. That is 2 of the 7 allowed writes. It polls STATUS and PC with reads,
which are free. Read lengths (n = 256 - addr for 0x30, 4 for 0x31/0x34) and
the command class are worked out on the chip from the cmd and addr bits.

## Programs

| File | Instructions | Engine |
|---|---|---|
| `sle44xx.pasm` | 55 words (one page; wrap 7..54) | engine 0, CLKDIV 49 (1 tick = 1 us) |

Pins: CLK = pin 9 (side-set), RST = pin 8 (`set pins`, SET_BASE 8),
I/O = pin 0 open drain (PIN_OUT[0] = 0; `out/mov pindirs` with OUT_BASE 0,
OUT_COUNT 1; read through JMP_PIN 0). SHIFT: OUT_RIGHT, AUTOPULL, threshold 16.

Timing used: every CLK pulse is 10 us high and at least 11 us low, so the period
is 21 us (47.6 kHz). I chose not to sit exactly on the 9 us / 20 us limits, in
case the judge compares floating-point times. Reader I/O and RST changes made
while CLK is low land 5-6 us after the fall and at least 5 us before the
rise. Start and stop edges are 5 us after the rise and 5 us before the fall.
Processing mode samples I/O 5 us after each fall, after the card's 2 us
change, and stops clocking as soon as it reads high.

## How I checked the waveform

`check.py` (in this folder) runs the hand-in through `r5common.run`, the same
call and host-word rule as `stranger/kit/run_handin.py`. It also attaches an
SLE 4442 card model that I wrote from TASK.md: the ATR A2 13 10 91, I/O changes
2 us after a falling edge, 255/124/2 processing pulses, and outgoing data for
reads. It records every pin on every clock. Then an independent decoder checks:

- every CLK pulse: high >= 9 us, low >= 9 us, rise to rise >= 20 us;
- RST never changes while CLK is high, and has >= 1 us setup and hold;
- every I/O edge while CLK is low has >= 1 us hold and setup;
- start and stop edges inside CLK high are >= 1 us from both CLK edges;
- exactly one CLK pulse while RST is high, then exactly 32 pulses before the
  first start condition, with the ATR decoded as A2 13 10 91;
- each command decoded from the rising-edge samples (24 bits, LSB first)
  equals the message sent, and a stop follows right after bit 24;
- read commands get exactly 8n+1 pulses. Processing commands get exactly as
  many pulses as the card holds I/O low, and I/O is high at the end;
- the card model's own decode of each command matches;
- at the end, CLK and RST are low and I/O is released.

Runs: random message sets (seeds 1-6, 12 messages each, all seven commands)
and an edge set: 0x30 at addr 0 (2049 pulses), 255 and 254, plus 0x31, 0x34,
0x33, 0x38, 0x39 and 0x3C. All passed with no host-rule problems. The official
runner `run_handin.py` also ran clean on the edge set. It has no card attached,
so I/O stays high there and processing ends at once. Its trace has 2408 CLK
pulses, exactly 33 + 9 x 26 + (2049 + 9 + 33 + 33 + 17). Measured on that
trace: high 500 clocks every pulse, low at least 550, rise to rise at least
1050.

To check the checker, I ran it on mutated copies of a good trace. With one
pulse's high cut to 8 us, it reported "pulse 100 high 400 clocks". With one
command bit flipped, it reported the wrong decode and the wrong pulse
count. With the high cut to exactly 9 us, it accepted the trace, which is
correct.

## What was hard, missing or unclear in the manual

- isa.md section 2.1 / register map (STATUS, PCn): `PCn` is called "the
  engine's 9-bit PC", but the manual does not say whether it is relative to
  ORIGIN. I used origin 0, where both readings are the same.
- programming.md "Instructions" and isa.md section 2.4: the manual does not
  say outright that `out x, n` with OUT_RIGHT gives the low n bits as an
  unshifted value (as PIO does). I assumed it does, and the decoded commands
  confirm it.
- The `bench.send` helper in `sw/pemu/hostapi.py` gives up after 100,000
  STATUS polls (about 300k clocks). A full main-memory read takes about
  2.2M clocks, so I wrote my own poll loop with `bench.run` between reads.
  The manual says nothing about this limit.
- The docs refer to example programs and files that are not present
  (`sw/programs/*.pasm`, timing-table.md). I did not need them.

## Decisions I was unsure of

- Reads are always clocked in full (8n+1 pulses, up to 2049 for 0x30 at addr
  0, about 43 ms). I do not use a break. Many low-address 0x30 reads could
  come near the 100M-clock cap (about 46 worst-case reads), but random
  messages average far less.
- For command classes, the firmware uses only the cmd's low nibble: 0 =
  main read, 1/4 = 4-byte read, 3/8/9/C = processing. That covers the seven
  commands TASK.md allows. Any other cmd would be treated as one of these
  classes.
- The command class is worked out before the start condition, so no extra
  CLK time is spent on it. Processing never breaks, and it clocks until I/O
  reads high, without counting pulses.
- After the 32 ATR pulses, the next start rise is at least 11 us after the
  last fall.
