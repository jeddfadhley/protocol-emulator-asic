# QUINTRUN receiver

**Claimed grade — pass.** The three engines find the edges, time and classify
runs, correct every block, assemble the values and check framing. The host
loads fixed coefficients and small arithmetic tables during setup. During
reception it collects firmware status and reads the finished length/byte
words in order. It uses each length to put that many bytes into a JSON list.

| Engine | File | Assembled 16-bit words | Job |
| --- | --- | ---: | --- |
| 0 | `runs.pasm` | 76 | START, symbols, gap and block boundaries |
| 1 | `blocks.pasm` | 98 | GF(5) correction, conversion, range checks and length countdown |
| 2 | `guard.pasm` | 84 | Initial idle and minimum run length |

Counts are `len(pemu.assemble_file(...))`, including both words of every
`ljmp`. All engines use CLKDIV 0. LINE is pin 8. No program writes pins.

## Timing and framing

Engine 0 measures START against 220 and 280. For each symbol it captures
`~TIME` 24 clocks after the leading edge and adds TIME one clock after
the trailing edge. This gives n−24 even across a 16-bit wrap. Every path
for a valid digit pushes it at clock 17 and captures the next timestamp
at 24. Comparisons split at 85, then 55 or 145, then 115 where needed.
Equality at those splits is an error. The upper bound is 174.

The hard part was the first evaluation of `wait any edge` (ISA §3, WAIT
sources). It records a baseline. It must run by clock 25 to catch clock 26.
An early glitch could escape the whole measurement. Engine 2 therefore
tests the level every clock from 1 through 25 after each change and waits
for the opposite level from clock 26. Unrolling avoids loop overhead.
The first high can be arbitrarily short within the capture because setup
and the lead are idle.

ISA §2.2 counts stalled evaluations from zero. With TIMEOUT 264 the
symbol wait traps on clock 289. A gap requires both a complete row and
engine 1's end-of-message flag. Engine 0 checks high at 299 and can see
the next falling edge at 300. An intervening low ending by 299 would
trip engine 2. Waiting for START has no time limit.

## Block processing and capacity

DMA0 puts six digits and two padding words per row in a 128-word ring.
It drains each push on the following clock. Engine 0 sets flag 0 on the clock of
the last transfer. The padding prevents a row from straddling the wrap.

Engine 1 takes the dot product with (33,65,97,129,1,32). This packs the
two unreduced sums into one word, A in the low five bits and B above it.
Their maxima are 20 and 44. Firmware reduces both modulo 5, multiplies
by the inverse when needed and repairs the indicated digit in RAM,
including either check digit. A second dot product with (125,25,5,1)
produces the value. The CRC halves serve as a row pointer and a remaining
byte count with CRC stepping disabled.

A block can arrive every 156 clocks. The good path from the flag wait
through the return fits within 93 instruction words, each visited at most
once. Even charging the full busy times in ISA §8.3 adds at most 42 clocks
(two BIAS, two RUN, five RD, one MUL and one WR). Allowing eight DMA0
transfers and one DMA1 transfer gives 144 clocks. The host leaves RAM
alone during decoding.

DMA1 stores one word per header and byte at address 512 onward. The
judged maximum is 272 words. For k frames of b total bytes the host uses
b + k + 4 reads and one write. The largest run used 276 reads and one
write against limits of 1344 and 336.

## Decisions and manual feedback

- The programming guide's Tips describe pulse timing and continuous DMA
  separately. Combining them took care. ISA §3a distinguishes the short
  DMA register's 128-word ring from the wide register's 1024-word wrap.
  I used short form for rows and wide form for results. An example of an
  RX producer and MAC consumer synchronizing through a flag would help.
- ISA §2.1 and §3 explain the constant delay on a taken or untaken jump.
  The easily missed detail for the guard was that word 63 falls through
  to 64 but a jump at 63 still targets page zero. I used separate local
  error paths to keep one sample per clock.
- TASK specifies no JSON error representation. Flag 7 latches a firmware
  error. I return `[null]` for an invalid capture to distinguish it from
  idle `[]`. The receiver stops accepting results after an error.
- The programming guide's Host side and ISA §4 describe SPI but leave
  capture-end alignment to the bench. I used the kit's `info["clocks"]`,
  which already includes the lead. The runner holds the last level forever.
  To avoid counting that extension as part of a short final gap, I measure
  a FLAGS read in the lead and finish another at the end of playback.
  In ModelBench the snapshot precedes the end by two clocks, and playback
  plus synchronization delays observation by three. Engine 0 clears the
  pending marker at gap clock 294, five before the check at 299. A later
  read collects late errors. I verified the 299/300 final boundary on
  both model speeds. Real SPI samples earlier in its transaction, so the
  exact cutoff for a truncated final idle on RTL is unverified. The sender
  guarantees at least 1000 final high clocks, leaving margin for SPI.

## Checks

I wrote `sender.py` from TASK.md and ran the kit on the reference model.
The example [167] worked at both host speeds. With `--slow 220` and seed
11 each of the following five cases returned all 16 messages in order
with the host rules satisfied.

- `fast` and `slow` used 0.97 and 1.03 scaling with alternating ±2-clock
  edge offsets, all 256 byte values, and a cycle of clean blocks and all
  24 single-symbol substitutions.
- `random` used a common random scale, independent jitter, lengths 1..16,
  variable gaps and a 67,179-clock high. I also ran seed 43 at normal
  host speed.
- `min` and `max` used the exact lower and upper window endpoints,
  including START, 300-clock gaps and long sequences of zero bytes.
  These deliberately go beyond sender jitter to test receiver thresholds.

`checks.py` passed 120 focused signal cases including idle, cutoffs,
bad lengths, out-of-range values, glitches and every single change to
the example header and payload. A separate 903-case sweep passed for
every width from 1 through 301 applied in turn to START, the first symbol
of a zero byte, and an inter-frame gap. The expected byte was zero for
every accepted symbol since a single substitution must correct.

In isolation I tested engine 1 with all
15,625 possible received rows. I generated all 625 codewords and their
24 one-symbol neighbours each, checked unique coverage, read back all
six corrected digits and checked byte delivery or the range error.
I did not run RTL.

To reproduce from the repository root, change the sender mode as desired.

```sh
export PYTHONDONTWRITEBYTECODE=1
python3 stranger/f13a/sender.py fast 11
python3 stranger/kit/run_receive.py f13a stranger/f13a/signal.txt stranger/f13a/msgs.json --slow 220
PYTHONPATH=sw:stranger/kit python3 stranger/f13a/checks.py
PYTHONPATH=sw:stranger/kit python3 stranger/f13a/checks.py sweep
PYTHONPATH=sw:stranger/kit python3 stranger/f13a/checks.py blocks
```
