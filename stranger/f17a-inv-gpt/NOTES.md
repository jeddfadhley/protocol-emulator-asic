# SEESAW receiver

**Claimed grade — pass.** All three engines run at one tick per clock. The host
marks the end of playback, reads status and collects the DMA words. It splits
the payload bytes at firmware-supplied end markers. It never examines the
signal, checks a byte or uses the expected message count to find a boundary.

| Engine | File | Assembled 16-bit instructions | Job |
| --- | --- | ---: | --- |
| 0 | `measure.pasm` | 86 | Time edges, validate runs, classify pairs and recognize headers |
| 1 | `frame.pasm` | 63 | Assemble bytes, enforce length, verify CHECK and emit records |
| 2 | `guard.pasm` | 10 | Detect short pulses during engine 0's arithmetic |

Counts are `len(assemble_file(path))`, including both words of every `ljmp`.
Only pin 8 is sampled. All three engines leave outputs and directions alone.

## Timing and arithmetic

* Engine 2 immediately follows each transition with an opposite-level wait.
  A change on ticks 1 through 38 latches error flag 4. Otherwise the wait
  traps, and tick 39 selects the wait for the next transition. Engine 0
  independently checks the expected level on tick 39. Thus even a pulse
  that comes and goes during the arithmetic is an error.
* Engine 0's timed waits evaluate on ticks 40 through 999. TIMEOUT is 959
  because the first evaluation counts as zero. The trap's first instruction
  can see a new header at tick 1000. Flag 5 records a HIGH in progress.
  A timeout with that flag set is invalid, including if the line never falls.
* The complemented TIME reading at edge + 1 and the addition at the next
  edge + 2 yield exactly the width, modulo 65536. Each measured width fits.
  Equal synchronizer delays cancel. A gap can last indefinitely.
* Put the smaller width S in X and the bigger B in Y. Flag 0 records H >= L.
  The windows are reciprocal, so one set of tests works in either order.
  When 2S < B require 4B <= 15S and 12S <= 5B. Otherwise require
  3B <= 5S and 16S <= 15B and set flag 1. All products fit in 16 bits.
  The MSB is flag 0. The LSB is flag 0 XOR flag 1.
* Both sort paths meet on tick 13, both product paths on tick 34.
  The pair strobe (flag 2) is on tick 37. The free wrap returns to the LOW
  test on tick 39. The receiver also uses flag 2 for headers, tagged with
  flag 3. The shortest legal cell takes 83 clocks (40 + 43). The byte
  engine takes under 45 clocks even when it emits a previous byte.
* Engine 1 counts four pairs with the OSR shift count and allows 17 bytes
  including CHECK. A subsequent cell makes the pending byte payload.
  Polynomial 0x0100 with CRC_OUT rotates the top byte left one position
  and XORs the input bit into that byte's LSB. Feeding a zero followed by
  eight MSB-first data bits gives exactly rotl8(c) XOR d. The seven-bit
  discard before these nine steps doesn't clock the CRC. The last byte
  stays pending for comparison and never goes to the host.
* A new header ends the previous frame. Silence also ends it after the
  frame wait times out. The 3201 evaluations exceed even a 999-clock
  header plus two 999-clock runs and the strobe overhead. Timeout cannot
  split a valid message. Only a complete, checked message gets 0xFFFF.
  Any error invalidates the entire result, including preceding messages.
* Wide RX DMA writes one word per payload byte and one marker per message.
  The largest judging capture needs 272 of the 1024 words. The receive
  budget used is payload bytes + messages + 2 reads and three writes.
  No host RAM access competes with reception.

## Decisions and limits

The host interface specifies lists for valid captures and gives no JSON
error representation. I return `[]` for an invalid capture. The chip retains
the error indication in flag 4 or an unfinished HIGH in flag 5. Idle alone
also returns `[]`. I used the integer receiver limits, even where the sender
promises extra margin, such as 1000 versus 1250 clocks for a gap.

The playback device holds the last level forever. To let firmware distinguish
a truncated last LOW, the host sends flag 6 at the capture boundary. I used
the kit's definition of `info["clocks"]`, which already includes the lead.
The host times a zero-mask flag write and budgets the same number of clocks
for the marker write. I allowed one clock for bench drive and two for the
input synchronizer. Engine 1 timestamps the fourth pair at falling edge + 49,
then uses the spare CRC half as the constant -951 to compare the elapsed
time against the 1000-sample minimum. A long idle has already closed the
frame before TIME could wrap.

I verified the exact final boundary on the model. I could not test the RTL
here. A physical SPI write can take effect before the bench call returns, so
the marker may be early by the trailing clocks of that transaction. The
sender's 1250-clock minimum leaves 250 clocks of margin, more than the
specified approximate whole SPI access. The precise 999/1000 cutoff on
actual SPI remains unverified.

## Checks

From the repository root, generate a case and run it as follows.

```sh
python3 stranger/f17a/generate.py mixed
python3 stranger/kit/run_receive.py f17a stranger/f17a/signal.txt stranger/f17a/messages.json --slow 220
PYTHONPATH=sw:stranger/kit python3 stranger/f17a/check_errors.py
```

I used the supplied runner on these generated captures. Each returned the
exact list in order with the host rules satisfied.

| Generator mode | Coverage | Messages | Host |
| --- | --- | ---: | --- |
| example | Both task examples, 100 clocks/unit | 2 | normal and slow 220 |
| fast | 50 clocks/unit and minimum sender gaps | 8 | normal and slow 220 |
| slow | 200 clocks/unit | 8 | slow 220 |
| mixed | Lengths 1 through 16, per-cell 50–200 including endpoints, shared edge jitter up to ±2 plus rounding, gaps drawn from 1250–6200 | 16 | slow 220 seed 17 and normal seed 553 |
| all | Every byte value in 16 full messages, 50 clocks/unit | 16 | slow 220 |
| limits | All eight ratio equalities, 40 and 999 run limits, 83-clock cells and 1000-clock gaps | 4 | normal and slow 220 |

The largest slow-host run used 274 reads and three writes. The separate
51-case check uses the same kit playback and host guard. It covers idle,
initial HIGH, glitches, run limits, just outside each ratio window, bad
counts, bad CHECK, a good message followed by a bad one, capture cuts
(including a 999-clock tail with slow writes), a 67000-clock gap, and
headers arriving one tick before, on and one tick after the idle timeout.

## Manual feedback

* **ISA 2.1, 2.2 and 3, WAIT sources.** The tick and timeout rules were
  precise. The hard part was combining them to cover every sample. A short
  worked trace showing a wait starting late in a run, its last successful
  tick and the first handler tick would have helped.
* **Programming, Tips, Measure time.** The width-minus-one idiom depends on
  reading TIME at the same offset from both edges. I used different offsets
  to cancel that one and checked the result at inclusive ratio limits.
* **Programming, Assembler, Syntax and ISA 2.1, Next PC.** I was unsure if
  the assembler allowed `.wrap_target` after `.wrap` in source order, across
  pages. The PC rule suggested it should work. Assembly and model runs
  confirmed it.
* **Programming, Host side and ISA 4.** The register map describes SPI
  commit timing. The async bench's playback phase and the difference
  between a bus commit and the return of a write call took more work.
  I used `sw/pemu/bench.py`, `hostapi.py` and the kit glue for those details.
