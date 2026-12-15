# SDQ receiver

**Claimed grade — pass.** `sdq.pasm` assembles to **11 instructions** on
engine 0 (PC 0 through 10, trap at 3). The host reads FIFO levels, splits
the word stream at firmware end markers and takes the upper byte of each
data word. It performs no signal decoding.

## Timing and framing

All times below count 50 MHz clocks. I used input index 8 for both
`IN_BASE` and `JMP_PIN` because ISA §1 maps it to `ui_in[0]`. No instruction
drives pins. Both edges incur the same two-clock input synchronizer delay.
I measure from the synchronized edges and allow 0–7 clocks to the next
engine tick (`CLKDIV = 7`).

* While seeking a break, a low starts a timed wait for high one tick
  later. With `TIMEOUT = 72`, the 73rd failed evaluation traps. This is
  584 clocks after the engine sees the low. The handler tests the pin at
  592–599 clocks from the falling edge. A data low ends by 448, while a
  break lasts at least 650. The handler thus sees low for a break and
  waits for its rising edge. Recovery lasts 125–250 clocks, ample time
  to arm the first data wait.
* Every data wait completes on low. Its delay of 25 puts `in pins, 1`
  26 ticks later, 208–215 clocks from the fall. A one has risen by 140
  and a zero stays low for at least 285. Shifting right inserts bits at
  bit 15. After eight samples the first is at bit 8 and the last at bit
  15. Autopush sends 0xXX00 and clears the ISR, even for consecutive
  bytes of all ones.
* After sampling, the engine waits for high. Let H be when that wait
  completes, measured from this bit's falling edge. H is 216–455 clocks.
  The next low wait starts at H + 16. For a long low this is at most 23
  clocks after the rise, within even the shortest high (92 clocks).
  For a short low it starts by clock 239, before the earliest next
  falling edge at 460.
* The low wait traps at H + 592, well after the latest next data edge
  at 560. The handler sees high at H + 600 and pushes 0xffff at H + 616.
  It is seeking another break by clock 1079, before the earliest next
  break at 460 + 750 = 1210. This uses the guaranteed idle gap to end
  every message, including the last one. I assumed the line stays high
  after playback, as specified by the idle level and implemented by the
  kit. The final cell can end before the marker is pushed.

## Host limits

The host waits 4096 clocks between batches, reads STATUS once and pops
exactly that snapshot's RX count. The FIFO holds four words. Even allowing
250 clocks per access, from one status snapshot through the end of the
next batch's pops takes at most 4096 + 10 × 250 = 6596 clocks. This
includes the rest of the first status read, two sets of up to four pops
and the next status read. All older words have been drained by the start
of that next batch. At most two bytes and two markers can arrive in such
a window. Byte pushes are at least 8 × 460 − 7 = 3673 clocks apart.
Successive final-bit falls are at least 5205 clocks apart, with marker
offsets of 832–1071. Thus the engine can keep sampling without FIFO stalls.

For B bytes and M messages there are B + M pops and zero receive writes.
Allowing 3000 clocks of initial idle in addition to the kit's 2000,
the final marker arrives within 5000 + 4480 B + 4050 M + 620 clocks.
There is at most one status read per 4096 clocks plus one final poll,
well within 4(B + 4M) + 64 reads. The task gives no separate bound for
extra idle **before** the first break. I treated it like inter-message idle
for this estimate. The spare 64 reads allow over 250,000 more idle clocks.
Polling stops at the requested number of end markers, regardless of tail
length.

## Manual feedback and decisions

The tricky part was sharing one trap vector between two opposite waits.
ISA §§2.1–2.2 gave the exact evaluation count and confirmed that the
25-tick delay only applies on success. I used the still-stable pin level
to distinguish the two causes. The sticky TIMED_OUT bit is expected.

The “Host side” section of `docs/programming.md` shows register writes
and a synchronous model loop. I missed an async example of checking
RX level and popping a batch while an engine runs. I used
`sw/pemu/hostapi.py` for the bench calls and ISA §4 for STATUS bits
10–8 and FIFO read semantics. No extra protocol assumptions about byte
contents, acknowledgments or checksums were needed.

## Checks

I ran all four generated streams through `stranger/kit/run_receive.py`
on the reference model, both normally and with `--slow 220`. All 115
messages (692 bytes) matched exactly in order at each speed. Every run
reported rules OK and zero receive writes. I did not run RTL.

| Suite | Messages | Normal reads | Slow reads | Read limit |
| --- | ---: | ---: | ---: | ---: |
| example | 1 | 10 | 10 | 96 |
| corners | 18 | 222 | 211 | 736 |
| short | 64 | 210 | 200 | 1344 |
| jitter | 32 | 1105 | 1048 | 2688 |

* `example` sends the task's byte list at 508 clocks per cell, ending
  playback immediately after the last cell.
* `corners` crosses 460 and 560 clock cells with both ends of both
  low-width ranges (rounded to whole clocks) and short and long settings
  for break, recovery and idle. It includes 32-byte runs of 0x00 and 0xff.
  The tested endpoints span 55–140 clocks for ones, 285–448 for zeros,
  650–800 for breaks, 125–250 for recovery and 750–3000 for idle.
* `short` repeats each of eight single-byte payloads through every tick
  phase at minimum cell, break, recovery and idle times.
* `jitter` uses a fixed seed, every length from 1 to 32 and every byte
  value. It moves each edge independently by up to five clocks (0.1 µs).
  Measured within-message falling-edge spacings ran from 461 to 559 clocks.

To reproduce from the repository root, run the following for each suite.

```sh
export PYTHONDONTWRITEBYTECODE=1
d=stranger/sdq
python3 "$d/generate.py" corners
python3 stranger/kit/run_receive.py sdq "$d/signal.txt" "$d/msgs.json"
python3 stranger/kit/run_receive.py sdq "$d/signal.txt" "$d/msgs.json" --slow 220
```
