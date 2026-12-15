# RC-6 mode 0 receiver

**Claimed grade — pass.** `rc6.pasm` assembles to **22 instructions** on
engine 0 (one page). The other engines are unused. The firmware recognizes
the leader, follows the start and mode bits, decodes the double-width
toggle, and assembles the address and command MSB first. It pushes
`(address << 8) | command` followed by the toggle. The host collects those
pairs and uses only field shifts and masks. Repeats stay separate.

## Why the timing works

The input is engine pin 8 (`ui_in[0]`). There are no pin writes. A tick
is 1,000 chip clocks or 20 us. The two-clock input synchronizer delays
all edges equally. Detection on a tick adds less than 20 us of uncertainty.

I used the inclusive 431–458 us range for t, up to 86 us of mark stretch
and a conservative 15 us of jitter per edge, allowing for clock rounding.
For edges k units apart the elapsed time lies between 431k − 116 and
458k + 116 us. Only one stretch difference enters the interval, since
the sender shifts mark ends and preserves the underlying time grid.

* The leader check at tick 90 (1,800–1,820 us from the falling edge)
  is after the longest 3t mark and before the shortest 6t mark. The
  timed wait for its end begins at tick 91. Even the longest leader has
  less than 1,050 us left then. A 100-tick timeout also suffices for
  the 2t space and all subsequent waits.
* From the start bit midpoint at 9t, the known mode midpoints are falling
  edges at 11t, 13t and 15t. We resume waiting 32 ticks after each
  midpoint. That puts the wait at 640–660 us, after a possible 1t
  boundary (at most 574 us) and before the next 2t midpoint (at least
  746 us). The same delay skips a possible edge at 16t before the
  toggle midpoint at 18t.
* From the toggle midpoint, arm at tick 55 (1,100–1,120 us). A boundary
  at 20t is at most 1,032 us away. The first address midpoint at 21t
  is at least 1,177 us away. The data loop then uses 32 ticks again.
* Each payload midpoint changes the input. One tick later, high means 1
  and low means 0. Even including tick alignment, this sample is within
  40 us of the transition, well inside the shortest half (315 us).
  Reacquiring every midpoint prevents drift over the 52t frame.

I assumed valid mode 0 transmissions as specified. The timeout discards
an unfinished frame before either word is pushed. The program does not
attempt general noise rejection or validate other RC-6 modes.

## Host timing

RX DMA drains the FIFO into a 1,024-word ring. The host reads the DMA
write position and consumes only words already written. For fewer than
512 frames it waits until the end plus 50,000 clocks and takes one
snapshot. This covers the case where the recording ends just after a
final 1's rising edge. The last push occurs 34 ticks after midpoint
detection, followed by one DMA clock.

For longer streams, the host checks every 500 million clocks until the
remaining words fit. Even a fast frame plus the minimum gap takes over
1.4 million clocks, so fewer than 720 words can arrive between checks,
including the time to read a batch at about 220 clocks per access. A
snapshot can split a pair, so the host joins words in stream order after
collection. At most 1,023 words remain for the final read, well within
the two-million-clock grace period. For n frames receive uses 2n data
reads plus one read per snapshot, and no writes. The initial idle has
no specified upper bound. For streams of 512 or more frames I assume it
doesn't last so many 10-second polling intervals that it exhausts the
remaining 26n + 64 status reads.

## Checks

Run these from the repository root. The sender builds 52 envelope units,
merges equal levels, moves rising edges by the stretch, and jitters the
physical edges. It measures the interframe gap from the last rising edge.

```sh
d=stranger/ir_rc6
python3 "$d/sender.py" example
python3 stranger/kit/run_receive.py ir_rc6 "$d/SIGNAL.txt" "$d/MSGS.json"
python3 "$d/sender.py" corners
python3 stranger/kit/run_receive.py ir_rc6 "$d/SIGNAL.txt" "$d/MSGS.json" --slow 220
PYTHONPATH="$PWD/sw" python3 "$d/sweep.py"
```

* Full-clock model, nominal example (toggle 1, address 4, command 12).
  Exact match, 3 reads, 0 writes, rules OK.
* Full-clock model with `--slow 220` returned all six frames in order,
  13 reads of 232 allowed, 0 writes of 58 allowed, rules OK.
  The corner sequence includes a held-key repeat, zeros, ones,
  alternating bits, both possible final bits, both toggles, 431 and
  458 us units, 0 and 3 periods of stretch, alternating ±0.5-period
  jitter in both directions, and 7 and 14 ms gaps. It ends one clock
  after the last rising edge.
* `sweep.py` passed 1,024 frames using the model's Engine.execute at
  tick resolution. It crosses three time bases, four stretch values,
  both toggles, eight byte pairs and four jitter patterns, then adds
  256 frames with varying timing covering each byte value in both
  fields. Divider phase varies. A separate replay of those 2,048 FIFO
  words through the model DMA and host passed across two RAM wraps,
  with the first snapshot splitting a pair. This replay skips idle
  clocks. The kit runs above exercise the full bench. I did not run RTL.

## Manual feedback and decisions

* In programming.md, **Tips**, the advice to re-lock on every edge
  was helpful. The hard part was choosing when to start observing.
  ISA section 3, **WAIT sources**, made clear that the first evaluation
  of `wait any edge` records a baseline. I counted from the completing
  wait tick through the delayed jump using section 2.1. A worked
  receiver loop showing both the arming tick and the sample tick would
  make this easier.
* ISA section 2.6 describes a Manchester decoder with one phase increment.
  I used explicit waits to handle the trailer's two different adjacent
  midpoint spacings without changing the decoder rate during reception.
* Programming.md, **Host side**, shows configuration writes and TX.
  I needed sw/pemu/hostapi.py for the async bench calls, particularly
  `dma_wide`. ISA sections 3a and 4 explain which RAM pointers advance,
  and why the wide DMA registers are needed for all 1,024 words.
