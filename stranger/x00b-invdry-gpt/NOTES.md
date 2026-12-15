# TICKTOCK receiver

**Claimed grade — pass.** All edge detection, timing, sequencing, field
assembly and CRC checks run in firmware. LINE is input pin 8. No engine
writes pins. All run at CLKDIV 0.

| Engine | Program | Assembled words | Job |
|---|---|---:|---|
| 0 | `runs.pasm` | 63 | Measure runs, validate START and the TOCK cycle, deliver bits |
| 1 | `frame.pasm` | 38 | Assemble tag, length and bytes, check CRC and idle, push fields |
| 2 | `guard.pasm` | 10 | Detect glitches during engine 0's arithmetic |

Counts are from `len(assemble_file(...))`. Each program fits one page.

## Timing and checks

- The synchronizer adds the same two clocks to both edges. For an edge
  seen at tick a and the next at b, engine 0 adds `~(a+1)` to `b+2`
  modulo 65536, yielding exactly b−a. A wait timeout of 300 stalls
  prevents a very long run from aliasing to a valid width. The wait for
  START has no timeout.
- An unsigned test of `width - lower < window_size` checks both endpoints.
  The sizes are 41 for START, 21 for the short window and 25 for each
  longer window. Engine 0 uses the inactive CRC halves for −68 and −108.
  Two flags select the next TOCK window and reset at each START.
- Engine 0 reaches the next pin wait by clock 18 after each edge.
  Engine 2 waits for the opposite level on clocks 1 through 27 after
  every edge, setting BAD if it arrives. Its successful timeout leaves
  time to branch and wait again by clock 29. This covers even a one-clock
  excursion while engine 0 is processing the previous run.
- Relative to the TICK's falling edge, engine 0 sets READY by clock 15.
  Engine 1 consumes it by 16. For the final bit it sets LAST by 25 and
  waits for the final TOCK's rise by 28, before the minimum width of 30.
  Engine 0 still validates that TOCK. Starting one tick after the rise,
  engine 1 waits for a fall with TIMEOUT 898. A fall through offset 899
  fails. Otherwise the trap clears BUSY at offset 900, and engine 0 can
  already see a new START at that offset.
- Each bit causes exactly one single-bit IN. CRC starts at 0xFF00 with
  polynomial 0x9B00. Feeding R MSB first must leave zero, since each bit
  cancels the next feedback bit of the computed remainder. Engine 1
  splits H into tag and length and uses the length to distinguish data
  from R. Only tag, length and data go to RX DMA.

## Host and assumptions

The wide DMA channel starts at word 0 and holds the entire judging run
of up to 16 × 17 = 272 words. The host waits for playback plus 1000 clocks,
reads FLAGS and the DMA address, then reads those words from packet RAM.
For k valid messages it uses 2 + 2k + total data bytes reads and one write.
It groups the fields by the length word and does not need the supplied
message count. At 220 extra clocks per access there is ample time to read
all 272 words after reception.

TASK.md gives no JSON error value. I return `[]` for the whole capture
if firmware sets BAD or leaves BUSY set, discarding even earlier records.
The bench holds the last sample indefinitely. I count that held level
toward the final idle check. Thus a recording ending partway through a
short final high idle is indistinguishable to this firmware from a
continuing idle. An actual next fall before 900 clocks is rejected.
The runner requires nonempty samples, so I used idle alone for zero frames.

## Checks on the reference model

I wrote `sender.py` from TASK.md, checking the CRC against 0xDA for
`123456789` and 0x46 for 91 A5. The worked frame spans 3520 samples.
To reproduce a run from the repository root, for example,

```sh
(cd stranger/x00b && python3 sender.py min)
python3 stranger/kit/run_receive.py x00b stranger/x00b/SIGNAL.txt stranger/x00b/MSGS.json --slow 220
```

I used seed 171. All valid runs returned the exact list with the host
rules satisfied. The mixed batches each contain all 16 tags and a shuffled
permutation of data lengths 0 through 15.

| Sender cases | Coverage | Host |
|---|---|---|
| example, idle | Worked message after one high sample, idle alone | normal |
| fast, slow | Scale 0.95 and 1.05 with alternating −2/+2 edge jitter | normal, slow 220 respectively |
| random | Random scale, independent ±2-sample jitter and variable gaps | slow 220 |
| min, max, windows | Every run at its lower bound, upper bound or random in-window width, gaps exactly 900 | slow 220 for min, normal for others |
| long | Includes 131073 clocks of idle across multiple TIME wraps | normal |
| empty, full | 16 empty payloads, then a separate batch of 16 maximum payloads alternating all zero and all 0xFF | slow 220 |

The full batch used 274 of 1344 reads and 1 of 336 writes. All 22 cases
in `sender.BAD` returned `[]` after the single FLAGS read, with no writes.
These include one clock outside both ends of all six run windows,
wrong TOCK order including the last TOCK, 899 idle clocks, a one-clock
glitch, extra bits, truncation, a START extended by 65536, and CRC failure
both alone and after a valid frame. I ran the model only. The slow setting
approximates SPI latency.

## Manual feedback

- **Programming, Tips / ISA 2.5, Conditions, skip, wake and add.**
  The elapsed-minus-one example depends on reading TIME at the same
  offset from each edge. Keeping the next timestamp while finishing the
  previous measurement was the hardest scheduling detail. I chose offsets
  +1 and +2 to absorb the complement's minus one.
- **ISA 2.2, Wait timeouts / section 3, Event flags.** The equality rule
  and old-flag visibility were precise. I counted the first stalled
  evaluation as counter zero, and budgeted another tick to enter the
  handler. The 899/900 gap tests check that decision.
- **Programming, Host side / Tips, Bursts at wire speed.** The guide shows
  register writes but I needed `sw/pemu/hostapi.py` for the async helpers.
  ISA 3a explains a consequential detail for this task. The short DMA
  form wraps at 128 words even when its count is larger. I chose
  `dma_wide` and read the wide address register because `dma_state`
  reports only the short form.
- **TASK.md, Host.** I took `info["clocks"]` to include the 2000 lead
  clocks because that is what the supplied runner passes.
