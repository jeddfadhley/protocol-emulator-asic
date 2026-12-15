# SWIM receiver

**Claimed grade — pass.** `swim.pasm` assembles to **33 instructions** on
engine 0. The other engines are unused. The program only reads the signal.
It uses pin 8 (`ui_in[0]`), `CLKDIV=0`, left-shifting IN and explicit PUSH.

## Decisions and timing

I assumed one valid session as specified in TASK.md. The program consumes
ten low runs through their rising edges (initial low, eight entry pulses,
target sync). Counting runs handles the full entry length without a timer.
The sync frame establishes the start of traffic. Its exact length isn't
needed because each bit supplies a fresh falling edge.

For each payload bit, `wait 0 edge 0 [31]` completes at the synchronized
fall. The NOP with delay 31 executes 32 clocks later and IN samples at +64.
Both instructions that observe the pin see the same two-clock input delay.

- At 50 MHz the extreme sender frequencies are 7.6 × 0.99 and 8.4 × 1.01 MHz.
  Allowing two chip clocks of width error (one for relative jitter, one for
  sampling), a two-clock SWIM pulse lasts between 9 and 16 chip clocks.
  A twenty-clock low lasts over 115 chip clocks. Thus a high sample at +64
  means 1 and a low sample means 0.
- The next fall is over 127 clocks from the current fall. The next edge
  wait starts by +66, even after the final data bit. It can start while
  the line is low and will see the intervening high, including the short
  high tail of a zero. Extra high time only extends the wait.
- Start, parity and ACK each consume one falling edge. I assumed valid
  parity and positive ACKs and skipped these fields without validation.
  Either sender uses the same bit encoding. The program does not attempt
  to resynchronize after a malformed frame.

The firmware shifts three command bits or eight byte bits MSB first and
pushes one word per frame. SRST goes directly back to command reception.
Otherwise the first byte supplies N. Y counts down N + 3 further frames
(up to 258) before the next command. The host names the command, joins the
three address bytes in big-endian order and collects N data bytes.

## Host traffic

RX DMA uses the wide 1024-word ring. Every 256,000 idle host clocks and
at the end, the host snapshots the DMA write pointer and reads up to that
position through the auto-incrementing RAM port. At most one word arrives
per frame, over 750 clocks apart even for six-bit commands. Even budgeting
1024 reads and another snapshot at 223 clocks each, successive snapshots
are less than 485,000 clocks apart. The host catches the producer before
it can lap the reader. DMA normally removes a pushed word the following
clock and can wait one extra clock for a RAM pre-read.

Each command uses four fewer RAM reads than its contribution to W. The
few pointer reads fit in the extra 64 reads. There are no receive-time
writes. TASK.md calls `info["clocks"]` the signal length, while the kit
includes the 2000-clock lead. I add 2048 clocks to cover either convention
and the final input and DMA latency.

## Checks

I used the supplied model runner and my own sender in `generate.py`.
The default seed is 47. For example, from the repository root run

```sh
python3 stranger/swim/generate.py fast
python3 stranger/kit/run_receive.py swim stranger/swim/signal.txt stranger/swim/messages.json --slow 220
```

The 12 messages include adjacent resets, single-byte transfers, a 255-byte
ROTF, addresses 0 and 0xFFFFFF, all 256 byte values and both directions of
ACK. The sender generates XOR parity, jitters individual edges and rounds
each edge to the 20 ns grid. Fast and slow use opposite ±10 ns offsets
for falling and rising edges. They cover the two ends of entry duration,
sync delay, ACK delay and both gap ranges. Nominal and random vary host
frequency per command, gaps per frame and jitter per edge.

| Generator | Target MHz | Host frequency | Gaps | Runner |
| --- | ---: | --- | --- | --- |
| fast | 8.4 | +1% | minimum | normal and slow 220 |
| slow | 7.6 | −1% | maximum | slow 220 |
| nominal | 8.0 | random | random | normal |
| random | 8.334784 | random | random | slow 220 |

All five runs matched exactly, 12/12 in order, rules OK, 377 reads of
1748 allowed and 0 writes of 437 allowed.

I also ran `fast --stress` with `--slow 220`. This deliberately longer
session (2,566,948 clocks) sent 1584 frame words to force the DMA ring
to wrap. It matched 12/12 exactly, rules OK, 1595 reads of 6592 allowed
and 0 writes of 1648 allowed. All checks used the model. I did not run RTL.

## Manual feedback

- In docs/isa.md §3, “WAIT sources”, the crucial detail was seeing high
  *during* the falling-edge wait. I checked that consecutive falling-edge
  waits can skip parity and ACK even if the second starts during the
  first low. A timing example with consecutive same-polarity waits would
  make that easier to see.
- In docs/programming.md, “Host side” shows register writes, and “Tips”
  describes continuous capture. I needed sw/pemu/hostapi.py to find the
  async bench calls and docs/isa.md §3a to distinguish the two DMA address
  windows. I chose `dma_wide` and read `DMA0_ADDR` directly because
  `dma_state` exposes only seven address bits. A short example draining
  the wide ring across wrap would help.
