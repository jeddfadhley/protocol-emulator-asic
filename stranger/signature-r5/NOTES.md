# Signature analysis stimulus: notes

## Claimed grade: pass

The firmware makes every edge. The host only passes the fields: per message it
sends N, then the data bytes two to a 16-bit word (first byte in the high half).
That is 1 + ceil(N/16) words, against a limit of ceil(N/8) + 4. The host does no
bit work: no counting, no framing, no timing.

## Programs

- `sig.pasm`: 13 instructions on engine 0, CLKDIV 0, `.side_set 1`.
- `handin.py`: host. `check.py` and `genmsgs.py` are my test tools; the judge does not use them.

Pins: START is pin 8 and STOP is pin 9, both through SET (SET_BASE 8, SET_COUNT 2).
CLOCK is pin 10, through side-set. DATA is pin 11, through OUT (OUT_COUNT 1,
MSB first, autopull at 16).

Each message gives one window, in this order:
1. A blocking `pull` of N, with all four pins low. The firmware puts N - 1 in X.
2. A preamble rising edge with START = 0 and STOP = 0. This makes sure START is
   seen low at the edge before the window opens, and STOP is low before the
   window closes, whatever came earlier.
3. START goes high while CLOCK is low. Then N loops of: DATA = next bit (CLOCK
   low, 10 clocks), CLOCK rises (high, 10 clocks), START goes low one or more
   clocks after the rise. The first rise opens the window and takes bit 0.
4. STOP goes high while CLOCK is low, then CLOCK rises. This is the closing edge.
   STOP goes low after it, then CLOCK and DATA go low. All four pins are low until
   the next message.

CLOCK runs at 200 ns per period (5 MHz), 10 clocks high and 10 low. The phase
right after a stall or a pull can be longer than that. START, STOP and DATA only
change during the low phase, at least 5 clocks before a rise, or 1 or more
clocks after a rise. They never change on the clock where CLOCK rises. About
11,000 bits take about 220k clocks, well under 20M.

## How I checked the waveform

I wrote `check.py` from TASK.md alone. It reads the `--trace` output of
`run_handin.py` and does the following:
- decodes windows by the START/STOP rising-edge rules;
- checks that every high and low pulse of CLOCK is at least 3 clocks (60 ns),
  and that rise-to-rise is at least 5 clocks;
- checks that START and STOP never change on a clock where CLOCK rises, and that
  DATA never does inside a window;
- checks that all four pins are low at clock 0 and at the end;
- compares each window's bits with the message and prints the HP signature.

`genmsgs.py` builds a test set: the TASK.md example (10 bits, A5 40), N = 1, 2,
15, 16, 17, two windows of 4096 bits, and 15 random sizes. That is 23 messages
and 10,744 bits. Result: 23 windows, every bit correct, no timing problems, host
rule OK. I also read the raw trace around the first and the last window by eye.

## Hard, missing or unclear, and what I decided

- **The first window (TASK.md).** The spec says a window opens when START was
  low "at the previous rising CLOCK edge". It does not say what happens when
  there is no earlier edge. I decided to send a preamble edge (START and STOP
  both low) before every window. TASK.md also says the pins are "low again
  between windows". I read the preamble edge as the start of the next window,
  not as activity between windows. The pins are fully low while the firmware
  waits for the next message.
- **The reset strap (isa.md section 1).** Pins 8-14 start at the level of
  `ui_in[7]` during reset. The hand-in can't control that. The bench drives it
  low, so the pins start low. `setup()` also writes PIN_CLR for pins 8-11.
- **Pulse widths.** A 50 ns minimum is 2.5 clocks, so I round up to 3. I used
  10 clocks for margin. I did not need `late` half-clock edges.
- **Side-set while stalled (isa.md 2.1).** Side-set is driven on stalled ticks
  as well. Every instruction that can stall (`pull`, and `out` when it autopulls)
  carries `side 0`, so CLOCK holds low through a stall. A stall only makes a low
  pulse longer, and TASK.md allows that (static operation). This matters on the
  RTL, where SPI host writes are slow.
- **OSR leftover bits.** For N not a multiple of 16, the unused bits stay in the
  OSR. The next message's explicit `pull` replaces them. Autopull fetches exactly
  ceil(N/16) words, the same number the host pushes, so the FIFO stays aligned.
- **The signature polynomial.** I wrote the register as a Fibonacci LFSR with
  taps 7, 9, 12, 16, using the HP character set "0123456789ACFHPU". It is only
  used for display. The pass/fail check compares raw bits, so a mistake in my
  signature convention would not hide an error.
