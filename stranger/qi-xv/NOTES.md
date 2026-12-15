# Qi receiver

**Claimed grade — pass.** Engine 0 runs `qi.pasm`, **19 instructions**
(19 assembled words including the trap handler). Engines 1 and 2 are unused.
The receiver only reads the signal. ISA §1 maps `ui_in[0]` to logical pin 8,
so both IN_BASE and JMP_PIN are 8. No instruction writes pins or directions.

## Framing decisions

* From idle low, each preamble ONE rises at the boundary and falls at the
  midpoint. The first rise still high at the late sample starts the header.
  This uses the specified idle polarity and works for any allowed preamble
  length. Data can open with either polarity.
* Every data bit starts with a fresh edge wait. The first level chooses
  which instruction samples the second half. A change means ONE. Shifting
  right eight times collects the LSB-first byte in the upper half of ISR.
  Eight more zero bits shift it into the low byte, then PUSH sends it to DMA.
* After bit 7, three edge waits step over parity, stop and the following
  start. At the last byte the third edge is the mandatory closing transition.
  Any release has already happened when the next data wait arms. Silence
  then traps to a PUSH of 0xffff, impossible for a zero-extended byte.
  The trap is intentional, and the sticky TIMED_OUT bit is harmless.
* I used that silence to determine length because the task guarantees
  well-formed packets and a long quiet interval. There is no header whitelist
  or length calculation in the receiver. Parity and checksum are guaranteed
  correct, so the firmware skips parity and delivers the checksum as the
  final byte. The host splits at the firmware delimiters and drops that
  last byte. No error detection or recovery for malformed traffic is claimed.

## Timing argument

At 50 MHz, CLKDIV 499 gives 10 µs per tick. The two input synchronizer
clocks are common to all edges. Relative to a synchronized transition,
a waiting instruction sees it within one tick. Even allowing 10 µs of
relative jitter between two transitions, a midpoint occurs at about
230–271 µs and the next boundary at about 470–531 µs. There is no
accumulation of timing error across bits.

| Action | Ticks from detecting the current boundary |
| --- | ---: |
| Preamble or header start level test | 32 |
| Resume looking for a preamble rise | 34 |
| Arm for bit 0 after a start or closing edge | 34 |
| Data level tests, both branch paths | 1 and 33 |
| Arm for another data bit | 36 |
| Arm for parity after the last data bit | 38 |
| Arm for stop after parity, or next start after stop | 32 |

The first data sample is within 20 µs of the edge. All late samples and
rearming occur between 320 and 390 µs including tick phase. This is after
any midpoint or release and before the next possible cell boundary.
TIMEOUT 40 traps on failed evaluation 41 (ISA §2.2), 400 µs after arming.
In a packet the next boundary arrives well before that. After the closing
edge we arm at tick 34, trap at 74, push at 76 and return to the idle wait
at 77. Even the minimum 2 ms quiet interval leaves over 1 ms to spare.

## Host budget

Wide RX DMA stores at most 10 × (1 header + 27 data + 1 checksum + 1
delimiter) = 300 words in the 1,024-word RAM. With no competing access,
DMA drains a pushed word on the next clock. After playback the host reads
the low ten address bits of DMA0_ADDR for the word count, sets RAM_ADDR
once and reads just those words. For B total header and data bytes and
K packets this costs B + 2K + 1 reads and one write, with W = B + 4K.
Even 302 separate accesses at 223 clocks each take under 68,000 clocks.
Setup uses 34 writes, also well inside the allowance.

## Manual feedback

* The hardest part was scheduling the first evaluation of each wait. ISA
  §3, “WAIT sources”, makes clear that an any-edge wait records the level
  on its first evaluation and cannot catch an edge already visible there.
  Together with §2.1 this let me place the waits in the second half.
* The “Tips” in programming.md suggest the built-in biphase-mark decoder.
  In ISA §2.6 the nominal BITINC here would be 65536 / 25000 ≈ 2.62.
  I was unsure how much rate error that mode can tolerate when rounded
  to 3. I chose explicit edge waits because their margins are easy to bound.
* “Host side” in programming.md shows register writes but lacks an async
  bench example. I checked sw/pemu/hostapi.py for setup, start, dma_wide
  and ram_read. In particular, dma_state reads the short address view.
  ISA §3a and §4 explain why the full address register matters past word 127.

## Checks

I generated absolute transition times from TASK.md in `signals.py`.
I applied jitter independently of the ideal time grid, keeping the specified
gap from the previous actual transition. I emitted the closing edge and
only added a release when the level was high. The fast and slow cases
exercise the two endings. Measured intervals across the generated mixed
signal were 230.4–270.4 µs for half cells, 470.8–530.8 µs for whole cells
and 2–8 ms for silence. The final silence is 2 ms.

Reproduce from the repository root with Python 3.

```sh
python3 stranger/qi/signals.py
python3 stranger/kit/run_receive.py qi stranger/qi/fast.txt stranger/qi/fast.json
python3 stranger/kit/run_receive.py qi stranger/qi/slow.txt stranger/qi/slow.json --slow 220
python3 stranger/kit/run_receive.py qi stranger/qi/mixed.txt stranger/qi/mixed.json --slow 220
PYTHONPATH=sw python3 stranger/qi/sweep.py
```

Full-clock kit runner on the reference model, with exact list comparisons
and the host guard enabled. SPI delays are simulated. I had no RTL run.

| Signal | Period, preamble, jitter | Host delay | Correct | Reads | Writes |
| --- | --- | ---: | ---: | ---: | ---: |
| fast | 480.8 µs, 11, alternating ±5 µs | 0 | 1/1 | 5 | 1 |
| slow | 520.8 µs, 25, alternating ∓5 µs | 220 | 1/1 | 6 | 1 |
| mixed | both extremes, task example at 500 µs, seven randomized packets | 220 | 10/10 | 48 | 1 |

The runner reported rules OK on all three. The mixed run took 17,790,320
clocks including setup and the runner tail. Its limits were 332 reads and
83 writes.

For extra coverage, `sweep.py` samples the generated wire every 500 clocks
and sets CLKDIV to zero **in that test only** so one model clock represents
one engine tick. The synchronizer then adds a fixed shift, and DMA still
has hundreds of clocks between bytes. This checks the receiver logic
with a shorter simulation. The kit runs above use the real divider.

* All 256 header values passed with data lengths from 1 through 27,
  preambles covering 11 through 25, both period endpoints and intermediate
  periods, and zero, alternating extreme and random jitter.
* Ten packets of header 0xff with constant payload patterns 00, ff, 55,
  aa and 80 (hex) passed at the fast limit and minimum gap. All 300 DMA
  words were used without RX overflow.
* All 500 possible first-edge phases relative to the engine tick passed
  at each period endpoint with alternating extreme jitter and an 11-bit
  preamble. These were individual packets with header 0x00 at the fast
  end and 0x20 at the slow end.
