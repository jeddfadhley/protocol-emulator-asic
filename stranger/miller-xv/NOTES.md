# Modified Miller receiver

**Claimed grade — pass.** One program, `miller.pasm`, **33 instructions**
(assembled words 0–32, wrap 1–32, trap 30). Only engine 0 runs. Its input
base is pin 8, which is ui_in[0] per ISA §1. There are no output, direction
or side-set operations. The host reads a DMA cursor and packed words and
formats the valid bits in transmission order. All framing, timing and
decoding run on the chip.

## Checks on the reference model

I wrote `sender.py` to place pauses from the bit values and their cell
numbers. It accumulates fractional periods before rounding to clocks.
From the repository root, one run is

```sh
python3 stranger/miller/sender.py mixed fast
python3 stranger/kit/run_receive.py miller stranger/miller/SIGNAL.txt stranger/miller/MSGS.json --slow 220
```

The columns below give the two sender arguments, host delay, exact
matches in order, and host reads against the limit. All runs reported
`rules: OK` and zero receive-time writes. The delay simulates SPI on the
model. I did not have the RTL runner.

| Suite | Timing | Extra clocks/access | Frames | Reads |
|---|---|---:|---:|---:|
| mixed | fast | 220 | 14/14 | 52/428 |
| mixed | slow | 0 | 14/14 | 55/428 |
| mixed | random | 220 | 14/14 | 53/428 |
| short | fast | 220 | 128/128 | 262/2624 |
| idle | slow | 220 | 20/20 | 46/464 |
| long | mixed | 220 | 5/5 | 393/1664 |
| wrap | fast | 220 | 16/16 | 1254/5184 |

Fast uses 13.567 MHz, 100-clock lows and minimum gaps. Slow uses
13.553 MHz, 150-clock lows and 50,000-clock gaps. Both alternate ±10
clocks of start jitter, with opposite phases. Random draws frequency
and gap per frame, width and jitter per pause (seed 14443). Mixed timing
cycles through fast, slow, random and nominal.

The mixed payloads cover REQA, WUPA, HLTA, anticollision and all seven
split-byte lengths. Short exhausts seven-bit strings and idle spaces
short frames at maximum gaps. Long uses 67 bytes each of 00, FF, 55,
AA or random data with odd parity, giving 603 bits per frame. Wrap
repeats the four constant-byte frames four times, putting 1232 words
through the 1024-word ring.

## Decisions and decoding

I treated the start Z as equivalent to a preceding zero for the first data
decision. TASK.md assigns Y only after a one. I used the specified EOC
even for short frames and kept every payload bit including parity and CRC.
No command, length or parity guesses are needed.

Let T be one bit period. The state is the last pause type. Emit a one
immediately on X. Hold a data-candidate Z until another pause arrives.
A longer interval after X includes a silent Y, which must be a payload
zero if there is another pause in the frame.

| Last pause | Next falling edge | Emit now | New pause |
|---|---|---|---|
| Start Z | T | nothing | Z |
| Start Z | 1.5T | 1 | X |
| Z | T | 0 | Z |
| Z | 1.5T | 01 | X |
| X | T | 1 | X |
| X | 1.5T | 0 | Z |
| X | 2T | 01 | X |

If there is no next pause, the firmware emits no more bits. After a last
one, EOC is Y Y. After a last zero, EOC is Z Y. That final Z confirms the
preceding payload zero but is itself still pending when the wait traps.
The same rule works if the preceding zero was silent.

## Timing margins

CLKDIV is zero. Each falling edge completes a `wait 0 edge 0`. The two
synchronizer clocks cancel in differences. The new wait starts during the
low pulse and observes high before the next fall. The low time is 100–150
clocks and even the shortest fall-to-fall interval exceeds 449 clocks.

The carrier bounds give T between 471.73 and 472.23 clocks. Allow 20 clocks
of relative jitter plus one for sampling. The three interval ranges rounded
outward are 450–494, 686–730 and 922–966 clocks. By counting instruction
paths, `mov x, ~time` executes d = 1 to 14 clocks after the last edge.
The add reads TIME one clock after the new edge. This gives interval minus
d, including across 16-bit TIME wrap (ISA §2.5). The sign tests subtract
590, then another 236 if necessary. Even the latest timestamp leaves the
two longer intervals above their respective thresholds. CRC is simply
storage for -590 with CRC stepping off. OSR holds -236, copied once from
the configured X, which survives restart.

The timed wait traps on stalled evaluation 1201. This is later than any
in-frame edge and early enough to finish both pushes and re-arm well
before the next start, even with the minimum idle gap alone (>4300 clocks).
The sticky TIMED_OUT bit needs no clearing for subsequent waits.

## Packing and host limits

IN shifts left. Autopush writes every eight payload bits. The trap pushes
the low 0–7 remaining bits (an empty word for an exact multiple of eight)
then `0x8000 | bit_count`. The two `jmp y--` instructions count emissions
by decrementing Y from 0x7fff. The host uses the low three count bits for
the tail width and preserves leading zeros. It never examines the pins.

RX DMA runs continuously in the 1024-word packet RAM. The host reads up
to each snapshot of DMA0_ADDR using the independent auto-incrementing
RAM_DATA cursor. It takes a final snapshot at or after the end even if a
previous batch took it across the end. Each frame with its trailing gap
takes under 340,000 clocks (606 periods plus at most 50,000 clocks and
rounding). This bounds the polling window even for extra leading idle.
For N frames there are at most 2N + 1 snapshots at 200,000-clock intervals
plus read time. Each frame adds floor(bits/8) + 2 data reads, so total
reads are at most W + 1. There are zero receive-time writes.

For a conservative speed bound, full-byte writes are over 3000 clocks
apart. Each bit is emitted at a pause in its own or the following cell,
so consecutive octet boundaries are at least seven periods apart before
jitter and processing offsets. Trailer pairs are over 8000 clocks apart
even with seven-bit frames and minimum gaps. Thus fewer than 200 words
arrive in 300,000 clocks. At 223 clocks per read, draining 200 words plus
a cursor read and waiting 200,000 clocks still takes under 300,000 clocks.
Even two such batches fit easily. Host RAM pre-reads can delay DMA one
clock at a time, and the four-word FIFO accommodates the trailer pair.

## Manual feedback

- The subtle point in ISA §3, “WAIT sources”, was that each edge wait has
  to see the opposite level itself. I checked this against §2.2 on clearing
  the edge state. Starting each wait before the rise solves that issue.
- ISA §2.5 gives the complement-and-add formula. The part I had to work
  out was how the different paths back to that timestamp affect the
  measured interval. The margins above let me avoid padding those paths.
- The “Host side” section of programming.md gives register writes but
  little on the async bench used here. I read sw/pemu/hostapi.py for
  setup, start and dma_wide. ISA §3a clarified why I needed the wide
  channel registers for the full ring. A short async example following
  a wrapping RX cursor would have helped.
