# EV1527 receiver

Claimed grade: **pass**. Engine 0 runs `rc_encode.pasm`, **8 instructions**
(one page, wrap 0..7). No other engines or DMA. The host reads FIFO status
and collects pairs of words. Its only payload operations are shifts, masks
and joining the address pieces.

## Decisions and timing

- ISA §1 maps ui_in[0] to input 8. IN_BASE is 8. There are no output,
  direction or side-set instructions. The dedicated output at index 8 is a
  different pad.
- I used the task's framing literally. The first high starts C0. After 24
  bits the next high is sync. The program consumes it and waits for low
  before finishing the word. A held key produces a new pair every time.
  This assumes a valid stream from the beginning. There is no noise
  rejection or recovery from lost pulses.
- Each rise starts an independent sample delay. A zero's longest high is
  1.05 × 400 + 1 = 421 µs. A one's shortest is 2.95 × 300 − 1 = 884 µs.
  The 1 µs allows opposite jitter on the two edges. Thus a fixed delay
  works even when T changes between words.
- CLKDIV 999 gives 1,000 clocks (20 µs) per tick. On the synchronized
  input, WAIT sees a rise 0..999 clocks late. Its [31] puts IN exactly
  32 ticks later, so it samples 32,000..32,999 clocks (640..659.98 µs)
  after the rise. The two synchronizer clocks apply equally to both edges.
  The initial SET and first WAIT take just over 2,000 clocks from start,
  within the 2,000-clock lead plus at least 1,000 clocks of idle.
- For zero, WAIT low completes one tick after IN and the next WAIT high
  runs two ticks later, within 720 µs of the rise. The earliest next rise
  is 1,199 µs. For one, WAIT low sees the falling edge within one tick and
  the next WAIT high runs within 60 µs of the fall. Even the shortest low
  is 0.95 × 300 − 1 = 284 µs. The same minimum covers detection of short
  highs. After sync falls the second push takes at most 40 µs and the
  receiver is ready within 80 µs. Sync low is at least 9,284 µs.
- X starts at 23 because JMP tests the old value before decrementing.
  Right shifting and autopushing at 16 puts C0..C15 in bits 0..15 of the
  first FIFO word. Eight more bits followed by eight zero bits put C16..C19
  in bits 0..3 and D0..D3 in bits 4..7 of the second.

## Host bounds

I poll once per million clocks and once at the end if needed. Only complete
pairs are removed. Consecutive sync falls are separated by at least
(31 − 0.05 + 96 + 0.95) × 300 − 1 = 38,369 µs. Even allowing a tick of
quantization, the interval between completed pairs exceeds 1.9 million
clocks. A status read and up to four pops at 223 clocks each add at most
1,115 clocks per poll. The four-entry FIFO therefore has room for a pair
that just missed a poll and the beginning of the next word.

For N messages the signal takes at most 2,760,000 clocks per word including
4 ms extra idle, plus initial idle and lead. This costs at most 3N + 1
status reads and 2N pops, well inside 28N + 64. No receive writes.
The host uses the playback duration, leaving the entire final sync low for
the firmware to finish. Even a last poll at the deadline of the signal
uses only a small fraction of the 2,000,000-clock grace period.

## Manual feedback

- The Host side section of docs/programming.md describes register writes
  but leaves out the async bench interface. I used sw/pemu/hostapi.py for
  setup, start (engine mask), status and pop (engine index), and
  stranger/kit/rxcommon.py to confirm that info["clocks"] includes the lead.
- The Instructions table in docs/programming.md doesn't state when a
  delayed WAIT starts counting its delay. ISA §2.1 makes it clear that
  only completion loads the delay. That distinction determines the
  sample instant here.
- For bit order I combined ISA §2.4 with §3, Sources, and §4, Register map.
  A short LSB-first receive example showing a partially filled final word
  and its FIFO layout would have helped.

## Checks

From the repository root, with bytecode caching disabled to keep the
read-only directories untouched, I generated two input streams and used
the supplied cycle model runner.

```sh
export PYTHONDONTWRITEBYTECODE=1
d=stranger/rc_encode
python3 "$d/generate.py"
python3 stranger/kit/run_receive.py rc_encode "$d/corners.txt" "$d/corners.json" --slow 220
python3 stranger/kit/run_receive.py rc_encode "$d/repeat.txt" "$d/repeat.json"
```

- `corners` starts after 20 µs, then sends all zeros at T = 400 µs with
  maximally widened highs, all ones at 300 µs with maximally narrowed
  highs, then the task example at nominal 350 µs. The extreme pulses
  include opposite ±0.5 µs jitter on rising and falling edges. No extra
  idle. Slow host passed 3/3 in order, 13/148 reads, 0/37 writes, rules OK.
- `repeat` starts after 1 ms. It repeats a mixed word at T = 300 µs
  without extra idle, switching from widened to narrowed highs. It
  includes a 4 ms gap, a word at 400 µs, an intermediate gap and a word
  at 337.46 µs with independently randomized stretch and edge jitter.
  Normal host passed 4/4 in order, 17/176 reads, 0/44 writes, rules OK.
- Separately I checked the timing arithmetic for all 1,000 divider phases
  crossed with both bit values, both T limits, both stretch limits and
  both jitter limits for each of rise, fall and next rise (64,000 cases).
  Rounding the synchronized fall up to the next engine tick, I checked
  rise detection before fall, IN on the correct side of fall, and readiness
  before the next rise including the sync path. The smallest sample margin
  was 10,950 clocks (219 µs). This was an arithmetic check. The two streams
  above were the actual model runs. I did not run RTL.
