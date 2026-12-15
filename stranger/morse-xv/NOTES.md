# Morse receiver

**Claimed grade — pass.** One program, `morse.pasm`, assembles to **23
instructions** on engine 0. It only listens on pin 8 (`ui_in[0]`). There are
no pin writes or side-set operations.

## Decisions and data path

TASK.md says 52 distinct payload characters, but enumerates 26 letters,
É, 10 digits and 13 punctuation marks, totaling 50. I followed the explicit
list and excluded the two procedural signals as instructed. The receiver
does not rely on the count, order or uniqueness of the characters. I used
the given codes as written, including U+00C9 and the straight quotes.

Setup loads a constant 128-word binary tree into packet RAM. The root
is 1. The engine shifts a 0 for each dot and a 1 for each dash into ISR,
so even leading dots count. The longest path has six marks. At a letter
boundary, `mac.rd` looks up the finished path and the engine pushes the
Unicode code point. The two procedural signals map to zero and go straight
back to the untimed wait without emitting a character or separator.
A second gap timeout after a character pushes a NUL to end the word.

RX DMA writes these fields from address 128, with room for ten words of
12 characters plus ten terminators. It can drain each PUSH on the next
clock. The MAC read takes two clocks and finishes well before the next
engine tick. The host waits through the signal, reads the DMA address and
collects exactly the written RAM words, converting code points to text and
splitting at the firmware's NULs. This takes one address write and at most
131 reads, below even the limits for ten one-character messages (66 writes
and 264 reads). The host never inspects the key or interprets Morse.

## Timing argument

CLKDIV 99 gives 100 clocks per tick. Applying the speed, weighting and
jitter bounds to each run independently and rounding outwards to engine
ticks gives the following intervals. The synchronizer shifts both edges
equally, and the rounding covers any divider phase.

| Run | Ticks between observed edges |
| --- | --- |
| Dot or internal space | 244–365 |
| Dash or letter space | 787–1028 |
| Word space | 1872–2355 |

If the rising and falling waits finish at ticks R and F, X ends up at
F − R − 2 or F − R − 3, depending on the route into the mark. Modular
subtraction handles TIME rollover. The 600-tick threshold separates dots
from dashes even with this offset. Every falling wait starts within four
ticks of the rising edge.

The first timed wait starts at F + 6 and traps at F + 605 if still low.
An internal space ends before this. For a payload character the engine
pushes at F + 612, then waits again from F + 613 through F + 1212.
A letter space ends during this wait. A word space lasts through the
second trap, the NUL push at F + 1215 and rearming at F + 1217. Longer
idle is harmless. There is no accumulated drift between marks.

## Checks

I transcribed the sender codes separately in `sender.py` and compared
each against the firmware tree. The sender rounds each duration to clocks
after applying weighting then jitter. Its idle begins with 1,000 clocks
in addition to the runner's 2,000-clock lead.

From the repository root, the full model commands are

```sh
d=stranger/morse
python3 "$d/sender.py" fast 1
python3 stranger/kit/run_receive.py morse "$d/fast.txt" "$d/fast.json" --slow 220
python3 "$d/sender.py" slow 2
PEMU_MEMINIT=random:23 python3 stranger/kit/run_receive.py morse "$d/slow.txt" "$d/slow.json"
```

The fast signal uses 21 WPM, +0.1 weighting, −5% jitter and minimum
idle. The slow signal uses 19 WPM, −0.1 weighting, +5% jitter and seven
extra idle units. Each sends all 50 characters once in shuffled words
ranging from 1 to 12 characters, bracketed by the procedural signals.

Both runs returned exactly 10 of 10 messages in order and reported
`rules: OK`. Each used 61 of 388 allowed reads and 1 of 97 allowed writes.
The fast run took 21,932,158 clocks including the 220-clock host padding.
The slow run took 26,950,701 clocks with randomized initial SRAM. I tested
the reference model only. The padded run approximates SPI access time,
and the RTL rerun remains for judging.

`PYTHONPATH=sw python3 stranger/morse/sweep.py` passed 28 additional cases.
This test runs the reference engine at each tick with the given pin level,
steps the MAC for reads and compares every PUSH including terminators.
It omits the physical synchronizer, DMA and host readout. It covered

- all 16 combinations of 19/21 WPM, ±0.1 weighting, ±5% constant jitter
  and 0/7 extra idle units, varying the sampling phase
- ten seeds at 20.35 WPM, −0.062 weighting and independent uniform ±5%
  jitter per run, adding another É and ? to exercise 52 payload characters
- nominal 20 WPM and a separate buffer-size stress case of ten words of
  twelve E's, producing all 130 output entries.

## Manual feedback

- ISA §2.1 says TIME increments every tick, then says a stalled tick
  changes nothing except a list that omits TIME. I took the first statement
  literally because the pulse measurement in Programming, “Tips”, needs
  TIME to keep running during WAIT. The model confirmed this.
- ISA §2.2 specifies the timeout precisely. The tricky part was counting
  the 600th unsuccessful evaluation and the instructions between waits.
  I used TIMEOUT 599 and treated the sticky TIMED_OUT bit as expected.
- Programming, “Host side” and “Tips”, cover register writes and DMA, but
  I needed `sw/pemu/hostapi.py` for the async bench methods. An example of
  using ISA §8.3 RD and §8.4 RDQ for table lookup alongside §3a RX DMA
  would have helped. I chose the wide DMA registers because short DMA
  wraps in the same 128 words used for the table.
