# Change Portrait receiver

**Claimed grade — pass** for the specified judging workload of 8–16
messages within tolerance. The host signals capture end, waits for success
or error, reads a count and collects one RAM word per message. Bits 3..0
are earlier and bits 7..4 are later. The firmware does all decoding and
checks. I tested the reference model, including slow accesses. I could
not run the RTL here.

| Engine | Program | Assembled words | Of which padding |
| --- | --- | ---: | ---: |
| 0 | portrait.pasm | 243 | 27 |
| 1 | rate.pasm | 215 | 65 |
| 2 | guard.pasm | 36 | 0 |

Each count includes both words of every long jump. All engines run at
CLKDIV 0. The only data input is pin 8. No engine writes any pins.

## How it works

1. Engine 0 waits for alternating levels. After a wait succeeds on tick
   t, it saves the complement of TIME on t+2. At the next edge u it adds
   TIME on u+1 and then adds 2. This gives u-t modulo 65536. Engine 2
   tests every sample in the first 16 ticks after each edge with a
   zero-timeout wait. It catches even a one-clock pulse while engine 0
   is recording a run. Both edge waits are back in place before tick 17.
2. Engine 1 watches for lows lasting over 3000 clocks. Its LONG flag lets
   engine 0 store 2048 for such a gap even after any number of timer
   wraps. 2048 exceeds the largest required idle of 2036. This keeps the
   rise wait armed continuously through the watchdog timeout. High runs
   time out in engine 0. A 32-half message has at most 30 runs including
   its idle, since the first three highs merge. The recorder allows 256
   high/low pairs, enough for 16 bursts. Runs start at RAM word 32.
3. After capture, engine 0 annotates each run in place with the count of
   halves, using 3 for the start and splitting singles from doubles at
   144 ticks. It tentatively treats a low of 512 or more as a gap. The
   timing pass rejects all ambiguous widths, including 512..999, so
   this gives the same acceptance as splitting at 1000. At a Manchester
   midpoint the new level is the decoded bit. A double run can only
   start at a midpoint. The last two raw halves form a synthetic zero,
   allowing a merged first low. A leading sentinel preserves the length
   and leading zeros. Parity including stop must be odd.
4. Engine 0 walks A and O from their high bits, rejects 10 and consumes a
   direction bit only for 01. It shifts the two answers into the low ends
   of the same registers. After parity, stop must be 1 and exhaust the
   shift count. It saves each result in RAM 0..15, pushes the count and
   hands the MAC to engine 1. No results are released to the caller yet.
5. Engine 1 visits every pair of edges within each burst. It maintains
   rational lower and upper bounds on ticks per half (100r) in RAM 16..19,
   initially 98/1 and 102/1. For a span of h halves and d clocks it takes
   the maximum lower bound with (d−4)/h and the minimum upper bound with
   (d+4)/h. This also enforces the individual run windows for h = 1, 2
   and 3. Each idle g contributes an upper bound (g+4)/20. The same
   bounds persist across bursts. Signed MAC cross-products decide every
   comparison, including the final inclusive intersection test. Even
   before timing validation, a structurally accepted burst has at most
   29 in-burst runs of at most 511 ticks, so the sums fit signed 16 bits
   and the product differences fit signed 32 bits.

There are at most 16 × 435 edge pairs. Even allowing 120 clocks per pair
and 300 more per stored run for decoding and loop overhead leaves room
in the 1.2 million clocks allotted for polling. The host takes at most
60 status reads plus the count and one word per message, and two writes
including the RAM pointer.

## Checks

I wrote `sender.py` from TASK.md. Its jittered edges are integers inside
the ±2 interval around a common scaled timeline per burst. It defaults to
one initial idle sample and gaps of ceil(2000r) − 4. I checked all 20 edge
times of the example against the published list.

From the repository root, one slow corner run is reproducible with

```sh
python3 stranger/g02/sender.py stranger/g02/check --rate 1.02 --jitter minus
python3 stranger/kit/run_receive.py g02 stranger/g02/check.txt stranger/g02/check.json --slow 220
```

- The runner returned all 256 snapshot pairs correctly, in 16 batches
  of 16. For block b = 0..15 I used `--block b --seed b --jitter random
  --extra 1300` with r = 0.98 + 0.0025 × (b mod 8). All host checks passed.
- Three further 16-message runs with `--slow 220`, r = 0.98, 1.02 and
  1.0073, alternating extreme jitter (`minus`) and minimum gaps each
  returned 16/16 with 29 reads and two writes. A stress run of 16 copies
  of (15, 0), 28 edges each, at 1.02 with opposite jitter (`plus`) and
  minimum gaps passed with 39/384 reads and 2/96 writes in 657675 clocks
  including setup and runner tail.
- `PYTHONPATH=sw:stranger/kit python3 stranger/g02/check_errors.py`
  passed. This uses the kit glue and checks both the return list and
  error flag. It covers idle alone, bad start and missing initial idle,
  illegal Manchester and map pairs, parity, length, stop, a missing
  fall, single-tick glitches, incompatible edge constraints, two
  conflicting burst rates, exact and one-tick-short gaps, the watchdog
  boundary and gaps exceeding 65536 ticks.

## Manual and interface decisions

- ISA §§2.1, 2.2 and 2.5 were useful for the exact timestamp offsets,
  first-evaluation traps and WAKE lifetime. The hardest part was avoiding
  a missed rise while switching from a timed wait to an indefinite wait.
  A separate watchdog solved that. ISA §3, “Program memory and pages”,
  and the programming guide's “Assembler” made the page rules clear.
  An alignment directive would save hand padding and recounting jumps.
- TASK.md says the signal follows a 2000-clock lead. The actual kit's
  `rxcommon.run` already includes that lead in `info["clocks"]`. Playback
  presents a sample to the model one clock after advancing the device,
  followed by the two input clocks of ISA §1. I used that timing and
  scheduled a flag as the exclusive end marker. The first level is held
  throughout setup, so a missing initial idle is visible at startup.
- The programming guide's “Test bench” lists total access lengths.
  ISA §4 gives the SPI commit point in bits, but the exact number of
  trailing bench clocks after the write is unclear. For model accesses
  (read two clocks longer than write), the marker lands exactly, even
  with common pre-delay. For equal-length SPI calls I allow the minimum
  23 periods before the 24th rising edge. With a 204-clock call this can
  extend the measured final idle by up to 19 clocks. It preserves valid
  captures but could accept a slightly short **final** idle on RTL.
  Intermediate gaps use pin edges only. I also simulated 204-clock model
  calls with writes at offsets 184, 194 and 203 and a minimum final gap
  at r = 1.02. All three returned the example correctly.
- “Errors” asks for an error, while “Host” and the runner require a list.
  I chose sticky flag 7 for error and return an empty list, discarding
  even earlier valid messages. Idle alone returns an empty list with
  flag 7 clear. A physical one-bit input cannot represent a nonbinary
  sample. The kit refuses a zero-length playback, so the idle-only test
  uses a nonempty low signal. Storage is sized for the stated judging
  limit of 16 messages.
