# TALLYHOP answerer

**Claimed grade — pass.** Engine 0 runs `answer.pasm`, **369 assembled
instructions** including the two words of each `ljmp`. Engines 1 and 2
are unused. All protocol work runs on the chip.

## Data path

The engine leaves PIN_OUT at zero and changes only the direction of pin
0. It qualifies idle, times the mark and data edges, rejects repeated
classes and decodes each hop. It shifts two bits per digit into ISR and
saves the rolling 16-bit value at the digit's one-based index in packet
RAM. This makes the unknown length manageable. At burst end the last
word contains the ten received check bits, word 3 contains try and tag,
and the low bytes of words 7, 11, ... are the data.

After checking the run count, the engine walks the prefixes through
index count − 5. The MAC multiplies by 37. For C, splitting at ten bits
and replacing each 1024 by 3 leaves at most 1131, so one conditional
subtraction suffices. For R, replacing 256 by 5 twice leaves at most
270 even starting with C = 1020. The largest product plus digit and
one is 37744, which fits in the unsigned low word. I also compared
these reductions with Python remainder for all 1021 seeds × 4 digits.

A mismatch selects NO. A match with try 3 is discarded. Otherwise the
engine sums the bytes, computes R starting at the verified C, and
reuses words 1–10 for the YES digits. It converts these to classes
while sending. NO has its own fixed sequence.

The firmware pushes only accepted records. RX DMA writes a header
(try, tag and length) and one word per byte starting at RAM address 128.
At most 16 successes need at most 128 words. The host waits until
6,000 clocks past the specified duration, reads DMA0's write position,
sets RAM_ADDR once and unpacks the records. That costs one write and
one read plus the record words. There is no host polling, check
calculation or pin access during reception.

## Timing argument

* CLKDIV is zero. Both edges get the same two clocks of input delay.
  TIME arithmetic wraps modulo 65536. The mark measurement gives
  width − 1. Data stamps are taken two ticks after the edge wait,
  and the next addition one tick after the next wait, giving width − 2.
  The next edge wait arms within 53 ticks, before the shortest legal
  80-sample wire run. No host or DMA traffic uses RAM during this loop.
* A timeout of 599 takes 600 failed wait evaluations. The final high
  therefore lasts at least 600 samples before processing. The engine
  reaches the C loop within 700 samples of E. Allow 31 × 30 ticks for
  C, 50 for verification and header, 7 × 18 for the bytes, 20 for R
  setup, 6 × 36 for R and 50 for its four output digits and scheduling.
  This puts the first timing test before E + 2100. These bounds include
  MAC stalls. DMA drains each push well before the next, with no DMA
  transfer needed during transmission.
* RAM[0] holds the complement of the timestamp taken at E + 4. At
  `until_reply` the addition reads elapsed − 5. It tests every four
  clocks until the result is 2464 + p, p in 0..3. The alignment loop
  takes 14 − p clocks. Equal paths to the two direction writes put the
  first falling sample at E + 2500, including the clock from writing
  the direction to the bench observing it. A guard skips a late start.
* YES uses a 700-clock mark. Every data run costs 40 fixed ticks and
  two 30 × (class + 1) loops, including the final release path. NO
  uses 900, 340, 160, 340, 100. The engine requalifies idle after
  release, well inside the 2000-clock minimum gap.

## Checks on the reference model

From the repository root run `python3 -B stranger/duplex-answer/check.py`.
This generates sessions and calls `stranger/kit/run_duplex.py` with
`peer.py` and a trace. The peer drives ASK edges and measures every
response run against the expected nominal width. A second check splits
the recorded LINE trace at high runs of at least 600, decodes hops in
both directions, recomputes C and R, checks total, NO, gaps and the
1000..5000 reply window, and compares the returned records in order.
These are my own checks. I did not run RTL or the judging decoders.

| Session | Input bursts | YES | NO | Silent | Extra clocks per host access |
|---|---:|---:|---:|---:|---:|
| Worked examples together | 3 | 2 | 1 | 0 | 220 |
| 0.975 × durations | 36 | 12 | 24 | 0 | 0 |
| 1.025 × durations | 36 | 12 | 24 | 0 | 220 |
| Random rate per burst | 36 | 12 | 24 | 0 | 220 |
| Inclusive wire limits | 36 | 12 | 24 | 0 | 0 |
| Invalid bursts and recovery | 14 | 7 | 0 | 7 | 0 |
| 16 seven-byte messages, three tries each | 48 | 16 | 32 | 0 | 220 |

All seven sessions passed the runner's host rule and the checks above.
All 202 replies began exactly 2500 samples after E. The 48-request
session took 129 host reads and one write against limits of 2368 and
592. Its successful exchanges included C = 0 and 1020 and R = 0 and
250. The worked examples also passed at normal host speed.

Rate tests used random edge jitter in [−5, 5] and alternating extremes.
The wire-limit sweep separately used marks at ±35 and runs at ±20,
including all short, all long and alternating signs. Gaps included
2000 and 16000. Cases covered 1–7 bytes, totals 0 and 1785, damaged
payload and check digits, C values 1021–1023, successful retries and
three consecutive NOs. Recovery probes included try 3 with valid C,
first class zero, repeated class, an out-of-range run, short and
overlong frames and a non-ASK mark. These probes test silence outside
the normal good/bad-check workload.

## Manual feedback and decisions

* ISA §2.5 gives the width − 1 recipe. Combining it with §2.1 and §3
  (WAIT sources) took care because a shared ending/starting edge needs
  two separate TIME reads and an any-edge wait must arm before the
  next edge. A consecutive-run example with a timeout would help.
* Programming, “Assembler” and ISA §3, “Program memory and pages” were
  clear about the two words of a long jump. The awkward part was
  keeping short branches after SKIP in the right page as the code
  moved. I used the assembler's label offsets and short local branches
  around long jumps. A listing with page offsets would help.
* Programming, “Test bench” lists `dma` but gave me little guidance
  on reading back a wide RX capture. I used ISA §3a and the permitted
  `hostapi.py` for `dma_wide` and read DMA0_ADDR directly. The host
  waits before reading to keep the RAM port uncontended.
* I used TASK's **device** tolerances for reception and **wire**
  tolerances for the trace. Exact halfway ties go to the longer
  class. No valid wire run is tied. I applied the try-3 rule only
  after C matches, since damage can change the try digit. I assumed
  the specified damage is a check failure on otherwise timed runs.
  Arbitrarily short glitches entirely between edge waits can escape
  detection. They are outside the stated asker timing range.
