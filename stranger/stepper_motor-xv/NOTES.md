# STEP/DIR receiver

**Claimed grade: pass.** The assembler reports 9 instructions for
`stepper_motor.pasm`, all on engine 0. The firmware counts signed steps
and frames each move. The host reads completed words and sign-extends
each 16-bit two's-complement value to a Python integer.

## Timing and decisions

Engine 0 runs at 50 MHz. STEP is input 8 (`IN_BASE`) and DIR is input 9
(`JMP_PIN`). There are no pin writes. Both inputs have the same two-clock
synchronizer delay. The first rising edge ends an untimed wait. One clock
later, `skip !pin` selects whether Y stays at -1 or becomes +1. This is
within the 650 ns DIR hold time. I use that direction throughout the move
because DIR can change during the last pulse, before the dwell is evident.
X starts at zero and adds Y once per rise. Even ±1023 fits in signed 16 bits.

The timed rising-edge wait starts 4 clocks after the first observed rise
and 3 after subsequent rises. It sees the intervening low before accepting
another high. Both levels last at least 95 clocks. I chose 5,000 evaluations
(100 µs) because all within-move periods are 200–2,500 clocks and all dwells
are 10,000–50,000 clocks, measured rise to rise. With no new rise, the trap
fires by clock 5,003 relative to the observed rise, autopush follows one
clock later, and the untimed wait resumes by clock 5,007. This also flushes
the last move during the shortest trailing idle.

RX DMA stores up to 16 words starting at RAM address zero, enough for 14
moves. After playback, the DMA address gives the actual number of moves.
For k moves the host reads k + 1 words and writes the RAM address once.
No polling or FIFO service during the signal is needed.

## Checks

Run `python3 stranger/stepper_motor/check.py` from the repository root.
It generates pin changes and expected messages, then invokes
`stranger/kit/run_receive.py` normally and with `--slow 220` for each case.

| Case | Moves | Conditions |
| --- | ---: | --- |
| fast | 14 | 4 µs periods, 1.9 and 2.1 µs highs, both +1023 and -1023 |
| slow | 10 | 50 µs periods, 1.9 and 48.1 µs highs, 1 ms dwells |
| singles | 14 | Consecutive -1 moves with 200 µs dwells and no DIR changes |
| wide | 10 | 48.1 µs highs, 1.9 µs lows within moves, 200 µs dwells |
| mixed | 12 | Seeded ramps, jitter within ±5%, varying widths and dwells |

The cases include 40 and 200 µs initial idle, 200 µs and 1 ms after the
last pulse, and DIR changes 33 clocks before or after a rise (650 ns
rounded up to whole clocks), including changes while STEP is high.
All ten model runs returned exact lists with host rules OK, using 11–15
reads and one write per run. The delayed accesses simulate SPI latency.
I did not run RTL or the hidden judge.

## Manual feedback

- ISA §3, “WAIT sources”, was important for rearming. A rising-edge wait
  must itself see low first. I start it while the previous pulse is high
  so the full low phase is available. ISA §2.2, “Wait timeouts”, resolved
  the off-by-one question. I programmed 4,999 for 5,000 failed evaluations.
- “Host side” in `docs/programming.md` shows register sequences but leaves
  the async bench calls unclear. I used `sw/pemu/hostapi.py` to check the
  engine index for setup, the enable mask for start, and the short-form DMA
  address and count returned by `dma_state`. ISA §3a explains why that
  address advances independently of the host RAM port.
