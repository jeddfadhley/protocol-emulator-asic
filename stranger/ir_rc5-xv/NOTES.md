# Extended RC-5 receiver

**Claimed grade — pass.** Engine 0 runs `rc5.pasm`, 15 instructions (one
page, wrap 0–14). It only listens on logical pin 8, which is `ui_in[0]`.
The host reads one packed word per frame and masks out toggle (bit 12),
address (11–7) and command (6–0). It returns duplicates in arrival order.

## Timing and fields

The first falling edge is the midpoint of S1. After every midpoint the
program waits 31 ticks before evaluating the next edge wait. With CLKDIV
1999 a tick is 40 µs. The first evaluation records the level, so the next
transition must be the next midpoint. The timing bounds that make this work
are as follows.

- An optional boundary is at most 1,162 µs after the midpoint.
- Consecutive midpoints are at least 1,325 µs apart. Each midpoint moves
  between −5 and +6 carrier periods relative to its grid position (falling
  edges move by zero). The worst pair is two zeros with a late rise then
  an early rise, giving 1,600 × (64 − 6 − 5) / 64 µs. The 1,450 µs minimum
  for a single uninterrupted two-half run would miss this case.
- A synchronized edge takes less than one tick to be noticed. Rearming
  occurs 1,240 to under 1,280 µs after that edge. This clears both limits
  even allowing for clock rounding. The synchronizer delays all edges
  equally. Each wait starts timing afresh, so errors cannot accumulate.
- MOV samples one tick after detection, within 80 µs of the edge and well
  inside the minimum 650 µs run. The post-edge level is the inverse of
  the sent bit. For S2 this is already C6, so Y saves it for insertion
  after A0. The other bits are inverted on chip and shifted in MSB first.

Autopush clears the ISR every 13 bits. The final wait loop wraps back to
a falling-edge wait, after even a late final burst end. I assumed complete
frames and idle gaps as specified. There is no recovery for truncated
frames or noise. Short-form RX DMA keeps the four-word FIFO drained. Its
next address counts captured words starting at zero, since seven frames
cannot wrap the 128-word buffer. An extra 10,000 clocks after playback
covers edge detection, two further ticks to push and the DMA write.

## Verification

Both seven-frame runs returned the exact list in order and reported
`rules: OK`. Each used 8 of 232 permitted reads and 1 of 58 permitted
writes during receive.

| Signal | Host | Correct | Total model clocks |
| --- | --- | ---: | ---: |
| corners | normal | 7/7 | 35,838,836 |
| mixed | 220 extra clocks per access | 7/7 | 34,888,732 |

Run from the repository root with the supplied model and kit.

```sh
d=stranger/ir_rc5
python3 -B "$d/sender.py"
python3 -B stranger/kit/run_receive.py ir_rc5 "$d/corners.txt" "$d/corners.json"
python3 -B stranger/kit/run_receive.py ir_rc5 "$d/mixed.txt" "$d/mixed.json" --slow 220
PYTHONPATH=sw python3 -B "$d/sweep.py"
```

The sender starts the two signals at 10 ms and 0.2 ms respectively. I
interpreted the 64-bit repetition interval using the preceding frame's
period, since that transmitter sets the time to its next start. The
generator constructs high/low halves, merges adjacent equal levels and
moves only rising edges. It rounds edge times to the nearest core clock.
The cases span 1.600–1.956 ms, including nominal timing, independent
fractional offsets, both distortion limits and alternating extremes. They
include held keys, both final bit values and commands 0, 63, 64 and 127.

The separate engine sweep passed 12,192 cases. It checked all 8,192
payloads with timing varied across them and tested both the shortest
midpoint spacing and latest boundary at all 2,000 tick phases. It checked
the exact pushed word, absence of pin writes and return to the armed
start wait. This test advances the model one engine tick at a time with
shortened idle gaps and takes pushes directly. The kit runs exercise the
whole clocked model and host. I had no RTL run here.

## Manual feedback

- In **Programming Chronium → Tips**, the advice to re-lock on each edge
  was useful. **ISA §3, WAIT sources** resolved the key ambiguity for me.
  The first evaluation of `wait any edge` sets a baseline, so I had to
  count from the completing tick of the preceding wait to that first
  evaluation. A small worked example including a delayed branch would
  help. My initial loop took two extra ticks across A0 to C5 and missed
  the early rise in a fast all-zero payload. I reproduced the miss and
  made every path take 31 ticks.
- **ISA §2.6, Receive line decoding** describes a 16-bit phase increment
  per core clock. Even the smallest nonzero increment gives a period of
  only 65,536 clocks, shorter than RC-5's 80,000–97,800. I chose timed
  waits instead. An explicit minimum bit rate would make this easier to
  spot.
- **Programming Chronium → Host side** shows register writes. I used
  **ISA §3a, Packet RAM and DMA** for the transfer semantics and read
  `sw/pemu/hostapi.py` for the async bench methods, especially the return
  order of `dma_state`. A short async RX example would help here.
