# DSI receiver

I claim **pass**. `dsi.pasm` assembles to **5 instructions** on engine 0.
It receives one complete byte per frame. The host reads the DMA position
and returns the words already assembled by the engine.

## Timing and framing

Engine input 8 is ui_in[0]. The program only reads the pin. There is no
side-set, output or direction change. CLKDIV = 1999 gives 2,000 clocks per
tick. The first wait observes idle high, then accepts the falling midpoint
of the start zero. That midpoint sets the timing without entering the ISR.

The next edge wait first runs 30 ticks after a midpoint wait completes.

- From start, the wait with delay 28 takes 29 ticks including its
  completion tick, and SET takes one.
- From data, the wait completion, IN and the jump with delay 27 take
  1 + 1 + 28 ticks. This includes the final jump falling through to wrap.

Measure from each midpoint as seen after the fixed two-clock synchronizer.
The wait completes 0 to 1,999 clocks later, depending on tick phase.
So the next wait arms at 60,000 to 61,999 clocks. A boundary transition,
if present, is over by 45,833. The next midpoint cannot arrive before
75,000. The first level seen by `wait any edge 0` is therefore the
first half of the next bit, even if there was no boundary edge.

IN samples 2,000 to 3,999 clocks after the synchronized midpoint, well
inside the second half (at least 37,500 clocks). A rising edge gives 1
and a falling edge gives 0. Every midpoint resets the timing, so the
argument holds independently for every allowed half-bit duration.
X starts at 7 for eight samples. Left shift and autopush at 8 give a
zero-extended byte in wire order and clear the ISR for the next frame.

After bit 0 the line has returned high by the time the falling-edge wait
arms. The long gap gives ample time to see high, even when the last bit
was zero. I assume valid frames as specified. The program does not check
stop duration or recover truncated frames.

## Buffering and host

The four-word FIFO alone would fill. Channel 0 drains it to packet RAM
starting at word 0, with the continuous short DMA setting. No other RAM
user is active during playback, so DMA takes each word the clock after
its push. Nine words fit before the address wraps at 128. The final idle
lets the host wait through `info["clocks"]` and then read the actual
number of received words from the DMA address. The host needs 10 reads
and one write (RAM address), within the limits of 244 and 61. No polling
or SPI access is needed between frames.

## Manual feedback and decisions

- The re-lock tip in *Programming Chronium*, “Tips”, suggested the approach.
  The subtle point was when to start the next wait. ISA §3 “WAIT sources”
  says its first evaluation establishes the baseline. I counted to that
  evaluation using §2.1, including the previous wait's completion tick.
- ISA §2.6 and §4 give the phase increment and rate formula. A useful
  addition would be the lowest nonzero nominal rate. At 50 MHz it is
  about 763 bit/s. DSI at 600 bit/s would require BITINC = 0.7864, so
  I used timed edge waits and left the line decoder off.
- *Programming Chronium*, “Host side”, shows register writes but I needed
  `sw/pemu/hostapi.py` for the async bench methods, especially the order
  of the two values from `dma_state` (address, remaining count).
- I treated 22 to 30 TE as the whole high gap after the data, including
  the stop. The sender rounds gap lengths from 50 MHz / 1200. The
  receiver only needs idle high before the next start, so a longer stop
  would work too.

## Checks

Run from the repository root with bytecode writing disabled.

```sh
export PYTHONDONTWRITEBYTECODE=1
PYTHONPATH=sw python3 -m pemu.asm stranger/dsi/dsi.pasm
PYTHONPATH=sw python3 stranger/dsi/check_ticks.py
for case in fast slow mixed
do
    python3 stranger/dsi/sender.py "$case"
done
python3 stranger/kit/run_receive.py dsi stranger/dsi/fast.txt stranger/dsi/fast.json --slow 220
python3 stranger/kit/run_receive.py dsi stranger/dsi/slow.txt stranger/dsi/slow.json --slow 220
python3 stranger/kit/run_receive.py dsi stranger/dsi/mixed.txt stranger/dsi/mixed.json
```

The supplemental engine test passed all 2,304 frames with no pin writes.
It runs the configured engine one tick at a time and observes pushes
directly. It covers every byte at both half-bit limits and with alternating
40,834 and 42,500 clock halves. For each pattern the synchronized start
edge is one clock before, on, and one clock after a tick.

The full runner uses the generated signals at 50 MHz. Both fixed cases
use 00 FF 55 AA 80 01 FE C8 C8 (hex), covering runs, alternation, bit order,
both final levels and a duplicate. The mixed case uses seed 1200, a fresh
base period per frame, up to 833 clocks variation per half within bounds,
and randomized gaps.

| Case | Half-bit clocks | Gap (TE) | Host delay added | Runner clocks | Exact list |
| --- | --- | --- | --- | --- | --- |
| fast | 37,500 | 22 | 220 | 14,336,653 | 9/9 |
| slow | 45,833 | 30 | 220 | 18,686,596 | 9/9 |
| mixed | randomized | 22–30 | 0 | 16,568,479 | 9/9 |

Each run reported rules OK, 10 reads and 1 write. I tested on the
reference model only. The added host delay simulates SPI latency.
