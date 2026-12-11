# seven_segment on Chronium — notes

## Claimed grade: **pass**

The host pushes only the message byte, unchanged (1 host write per message;
the limit is 5). The firmware does everything else: it inverts the pattern
for common anode (lit = low), switches all eight lines in one instruction,
and times the show and the blank.

## Programs

| File | Instructions | Engine | Config |
|---|---|---|---|
| `seg7.pasm` | 4 | 0 | CLKDIV 999 (1 tick = 1000 clocks = 20 µs), OUT_BASE 0, OUT_COUNT 8 |

```
pull block              ; wait for a pattern
mov pins, ~osr   [31]   ; 8 lines blank -> ~msg on one clock
nop              [23]   ; show = 32 + 24 = 56 ticks = 56,000 clocks (1.12 ms)
mov pins, ~null  [15]   ; 8 lines -> all high on one clock
                        ; blank = 16 ticks + the pull tick = 17,000 clocks minimum
```

Setup: load and configure engine 0, write PIN_OUT = 0x00FF while the pins are
still released (pulled up), then PIN_OE = 0x00FF one clock later. This follows
isa.md section 1: write the data before you enable the output, so the enable
does not glitch. Then enable and restart the engine. The lines never go low
during setup.
`send()` polls STATUS (reads are free) until the TX FIFO has room, then
pushes the byte. `finish()` polls STATUS until the engine is stalled on its
`pull` (PC 0), with STALLED set and an empty TX FIFO. At that point the last
message has been shown and the lines are blank again. STATUS holds all three
fields in one register, so a single read gives a consistent view.

## How I checked the waveform

I wrote `check.py` (in this folder) from TASK.md alone. It checks the
following on the uio[7:0] trace from `stranger/kit/run_handin.py --trace`:

- the lines start at 0xFF and end at 0xFF;
- every other state equals `~msg`, and it starts from blank and returns to
  blank in a single trace change (so all eight lines move on the same clock
  and no in-between state appears);
- each show lasts 50,000 to 62,500 clocks;
- each blank between messages is at least 12,500 clocks;
- the messages appear in order, each exactly once;
- the run ends well before 99 ms.

Runs:

- 14 messages, including 0x86, 128, 128 (DP alone, twice), 255, 1, 0x7F,
  random values and 0x3F twice. Every show lasted 56,000 clocks and every
  blank 17,000 clocks. The run took 1,024,024 clocks (≈20.5 ms), and the host
  rule was OK.
- 1 message (0x5B). The trace showed 0xA4 = ~0x5B for 56,000 clocks, then
  0xFF.

Both runs passed. I also read the raw traces: the first change is at clock
2020, from 0xFF straight to the pattern, and there is no glitch when OE turns
on.

## What was hard, missing or unclear in the manual

- isa.md §3 "MOV destinations": `mov pins` writes "`OUT_COUNT` bits at
  `OUT_BASE`". It does not say *which* bits of the source are used. I assumed
  the low OUT_COUNT bits, as with OUT, and the model confirmed this.
- isa.md engine-block table: CLKDIV's width is not stated (only "tick every
  CLKDIV+1 clocks"). I used 999 and assumed a 16-bit register; the model
  stores the full value. If the RTL register were narrower than 10 bits, the
  timing would be wrong. The manual says the model matches the RTL on every
  clock, so I relied on that.
- STATUS returns only PC[4:0] plus PC[5] at bit 15. That is fine for this
  program, which is at origin 0 and 4 words long.
- programming.md shows no host-side example of a "finish" or "is the engine
  idle" check. I decided on PC == pull, STALLED set and TX level 0.

## Decisions I was unsure about

- Show time 1.12 ms (56,000 clocks): this sits near the middle of the
  1.000–1.250 ms window, leaving margin on both sides. The blank of 17,000
  clocks (0.34 ms) is above the 0.25 ms minimum.
- The lines idle *driven* high, not released. TASK.md allows either ("driven
  high or released to the pull-up"). Driving them high keeps every switch a
  single PIN_OUT write and never changes OE while a message is shown.
- uo_out[0..6] stay low (the reset value). They are not segment lines, so I
  left them alone.
