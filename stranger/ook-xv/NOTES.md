# Oregon Scientific v3.0 receiver

**Claimed grade — pass.** One program, `ook.pasm`, assembles to **18 instructions**
on engine 0. The only signal input is pin 8 (`ui_in[0]`). There are no output
or direction writes. The host joins the four ID nibbles and two rolling-code
nibbles, copies channel, flags and data, and drops the checksum. It never
sees edge times, samples or Manchester symbols.

## Framing and timing

I assumed the legal traffic in TASK.md, with an idle start and no noise
pulses, malformed frames or missing preamble bits. I count the 24 high/low
pairs. The last preamble bit and the sync bits form 1,0,1,0,1, so there are
no transitions at those four boundaries. Waiting for high, low, high, low
in sequence lands on the last sync midpoint. This also fixes the half-bit
phase before the first unknown bit.

With CLKDIV 999 each tick is 1,000 clocks (20 microseconds). At every
subsequent midpoint I capture the inverted level one tick later. A falling
edge gives 1 and a rising edge gives 0. With IN_RIGHT the first of four
bits ends up at bit 12. Shifting in 12 zeros puts the nibble in bits 3..0
and triggers a 16-bit autopush.

Let T be a bit in clocks. It ranges from about 47,870 to 49,826. I used
0.05 T for the run skew and 0.02 T for the largest difference of adjacent
edge jitters.

- A boundary edge, if present, is 0.43 to 0.57 T after the midpoint
  (about 20,584 to 28,401 clocks). This also covers the return to idle
  after a final zero.
- The following midpoint is 0.93 to 1.07 T away (about 44,519 to 53,313
  clocks). The two-clock synchronizer delay is common to the edges.
  Rounding and tick sampling keep the latest boundary within 30 ticks,
  and put the next midpoint between 44 and 54 ticks.
- Relative to the completing WAIT at tick 0, the next any-edge WAIT first
  runs at tick 36 after sync, 35 within a nibble or 38 across nibbles.
  For example, MOV at 1, IN at 2 with delay 31 and JMP at 34 get back
  to WAIT at 35. Even the longest path arms before the next midpoint,
  and even the shortest skips any boundary. This re-locks every bit.
- TIMEOUT 40 traps on the 41st unsuccessful evaluation, well after a
  legal midpoint would arrive. At the end of a frame the last nibble
  path arms at 38, traps at 78 and pushes 0xffff at 80. The next clock
  transfers that marker to RAM. The engine wraps and is listening again
  by tick 82, well inside the minimum 250-tick gap.

## Buffer and host limits

RX DMA runs from address 0 with the wide registers. There are at most
6 × (8 header + 12 data + 2 check + 1 marker) = 138 words. The short
DMA window would wrap at 128. No other client uses packet RAM during
reception, so each push drains on the next clock. Only after playback
does the host read the DMA address and fetch exactly the written words.
At most 139 reads and one write fit even the minimum six-message limits
of 280 reads and 70 writes. At 220 clocks per access this takes about
31,000 clocks or less after playback.

## Checks

From the repository root, with bytecode caching disabled to keep the
reference files untouched, I used

```sh
export PYTHONDONTWRITEBYTECODE=1
python3 stranger/ook/generate.py
python3 stranger/kit/run_receive.py ook stranger/ook/example.txt stranger/ook/example.json
python3 stranger/kit/run_receive.py ook stranger/ook/corners.txt stranger/ook/corners.json --slow 220
PYTHONPATH=sw python3 stranger/ook/sweep.py
```

The generator moves falling edges by the specified fraction of a half
bit, then jitters edges individually. It measures the gap from the nominal
end of the final bit and fixes the next first rise there plus the gap.
The corner set uses both rate endpoints crossed with both skew extremes,
with jitter at opposite 1% limits on rises and falls to exaggerate skew.
It also includes the nominal task example and an interior rate with
random jitter. Gaps are 5 and 10 ms. Cases include all-zero and all-one
fields, alternating bits, a wrapped sum, both last-bit values, and data
lengths from 1 to 12.

The normal-speed kit run returned the example exactly, with 19 reads,
one write and all rules satisfied. The six-message kit run with 220 extra
clocks per host access returned the exact list in order. It took 28,785,008
clocks and passed the host rules with 102 of 332 reads and 1 of 83 writes.

The additional sweep passed 1,000 frames. It executes the assembled
program with the reference model's Engine.execute at each engine tick,
assuming immediate FIFO drainage. It compares every push including both
check nibbles and the marker, and checks for pin writes. It covers all
1,000 initial tick phases, all 12 lengths, endpoint combinations with
extreme jitter by polarity or alternating at midpoints, and randomized
interior timings. This is a separate engine test. The kit runs exercise
the whole model including host access and DMA. I did not run RTL.

## Manual feedback and choices

- The hard part was choosing the right edge of the preamble. In
  docs/isa.md §2.6 the Manchester decoder accepts the first edge as a
  midpoint. Here the first rise starts a bit. I used the explicit waits
  above to acquire phase, then the re-lock technique from
  docs/programming.md “Tips”. Section 3 “WAIT sources” clarified the
  essential detail that the first any-edge evaluation records a baseline.
- In docs/programming.md “Host side” the example builds register writes.
  I missed a corresponding async receive example showing how to set up
  wide RX DMA and find its final length. I used docs/isa.md §3a and
  sw/pemu/hostapi.py to choose dma_wide, the wide address register and
  ram_read. In particular dma_state exposes only the short address.
- I treated the task's nibble order as authoritative for arbitrary
  sensor IDs and data. I kept both checksum nibbles through capture
  because there is no explicit length. The timeout marker locates them
  unambiguously and TASK.md permits dropping them without validation.
