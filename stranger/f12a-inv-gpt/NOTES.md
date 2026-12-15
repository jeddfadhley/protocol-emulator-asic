# ABACUS transmitter

**Claimed grade — pass.** Engine 0 runs `abacus.pasm`, 40 instructions
(assembled words 0 through 39). The other engines are unused.

The host supplies the list length N and the unmodified channel words, then
sets a ready flag. This takes N + 2 writes against a limit of 2N + 4. It
waits for one RX completion token before supplying another message. The
host does no line coding, timing, framing arithmetic or check calculation.

## Firmware

The engine pulls N before waiting on the flag, so all four TX FIFO entries
are available for channels. The flag means the entire payload is present.
Until completion, an empty TX FIFO at the end of a slot therefore means
that slot was the last. Even a slow host can only extend idle time.

The first digit is N − 1, so the check after that digit is N. For each
channel pair taken MSB first, Y accumulates 1 + digit + old ISR. Shifting
two zero bits into ISR and adding it to Y gives 1 + digit + 5 × old ISR.
Keeping 16 bits at each step preserves the result modulo 256. After the
last channel the engine discards the upper byte and sends the low byte in
four pairs. Loopback lets `mov pins, ~pins` toggle the driven LINE latch.

With CLKDIV zero, a tick is one sample. A decrement jump with delay 24
executes d + 1 times for an initial d. Each digit adds 25 fixed ticks to
that loop, giving 50 + 25d samples. For channel data the fixed part is
19 ticks through the ISR write and 6 more on all three paths (within a
slot, next slot, first check digit). The count uses 24 + 1 fixed ticks
and the check uses 23 + 1 + 1. SYNC, CLOSE and the minimum GAP take
12, 7 and 24 groups of 25 ticks respectively. The completion push comes
after the minimum GAP.

## Waveform checks

I ran these commands from the repository root. The last two numbers for
`check.py` are the setup return clock and total clocks printed by the runner.

```sh
python3 -B stranger/kit/run_tx.py f12a stranger/f12a/cases.json --trace stranger/f12a/trace.txt
python3 -B stranger/f12a/check.py stranger/f12a/cases.json stranger/f12a/trace.txt 55 152219
PYTHONPATH=sw python3 -B stranger/f12a/stress.py
```

- The runner reported 152,219 clocks and accepted every host write count.
  The 16 messages include all channel counts, zeros, maxima, isolated bits,
  repeated frames and both task examples.
- `check.py` reconstructs bit 0 from setup return through the final sample,
  groups equal samples into runs, checks idle and consumes the whole capture.
  It requires exactly 300 for SYNC, 50/75/100/125 for digits, 175 for CLOSE
  and at least 600 for each GAP. It derives N from the first digit, rebuilds
  the channels and independently checks the recurrence modulo 256. All 16
  messages matched in order. The shortest gap was 616 samples and the last
  was 100,607. For [513] the check was 60 and CLOSE ended 1,350 clocks
  after SYNC rose.
- `stress.py` repeated the 16 messages with model host accesses stretched
  to 220 clocks each. The shortest gap was 1,955 samples. It also tested
  256 seeded messages covering every possible check byte on the normal
  model. All passed, with no sticky engine errors. The slow test models
  host latency only. I did not run RTL or the judging decoders.

## Manual feedback and decisions

- **Programming Chronium, Host side** shows register writes to a dedicated
  output. For uio[0] I used **ISA §1, Pins** to clear the latch before
  enabling its driver. I used the bench API sources for the higher-level
  helpers. A short example in Host side showing a whole message crossing
  the four-word FIFO boundary would have helped.
- The hardest timing detail was making slot boundaries cost the same as
  other pairs. **ISA §2.5, Conditions, skip, wake and add** specifies that
  a cancelled jump still costs its ticks. **§3, JMP conditions** says a
  decrement happens even on fall-through. Both rules were important.
- **ISA §2.4, FIFOs and shift registers** gives the empty threshold and
  count saturation. I inferred that each two-bit OUT advances the OSR
  count by two even with autopull off, including OUT to NULL. Spelling
  out that increment alongside the IN count rule would help. The traced
  eight-pair slots and four-pair checks support this reading.
- **TASK.md, Framing** has one extra leading zero in the worked channel
  digits for [513]. I used eight digits `00020001` from the shift formula.
  The stated intermediate checks, final check and **Example** waveform
  all agree with that choice.
