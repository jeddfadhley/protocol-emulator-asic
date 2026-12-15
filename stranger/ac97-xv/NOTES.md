# AC'97 output-frame receiver

**Claimed grade — pass.** `ac97.pasm` uses **5 instructions** on engine 0,
with wrap from PC 4 to PC 2. Engines 1 and 2 are unused. The receiver
only listens.

## How the timing works

All times below refer to the synchronized inputs. The same two-clock delay
applies to all three wires (ISA §1, Input synchronizer). CLKDIV is zero.

1. SYNC leads the first tag by one bit. Wait for SYNC high and then for
   BIT_CLK low to consume that lead bit. From SYNC rising to the next
   BIT_CLK rise there are at least 10 + 32.56 = 42.56 ns. Even if SYNC
   first appears in the very sample that sees BIT_CLK fall, the following
   tick still sees low. The loop starts in time for tag bit 15.
2. Wait for high, wait for low, then shift in one bit. If the fall is at
   tick F, the IN executes at F+1 and the next high wait starts at F+2.
   Consecutive falls are separated by at least 65.12 ns, hence at least
   three sampled ticks. At F+2 the next high is either in progress or
   still to come. Neither a one-tick high nor a one-tick low loses a bit.
3. A raw data read at F+1 could see the next bit. Instead, configure the
   NRZ line decoder on SDATA_OUT to sample on every change. Either edge
   resets the phase to zero and the same tick's 0x8000 increment crosses
   the 0x4000 sample point. Between changes the level stays the same.
   Thus the registered RX_BIT on pin 12 at F+1 gives the exact data from
   F, including when the data change and fall first appear together.

The ISR assembles MSB-first words with autopush every 16 bits. The first
word is the tag. Each following group of five words packs four slots.
Because the frames are contiguous and exactly 16 words long, one initial
SYNC suffices. I rely on the promised valid, gapless frames and do not
attempt recovery from a missing clock or malformed frame.

RX DMA stores up to 256 words from address zero using the full address
and count registers. Only engine 0 uses RAM during capture. A push every
48 ticks or more leaves ample time for DMA. At most 16 trailing clocks
can add one unused word for a shorter burst. The host reads exactly the
requested number of frames after playback, masks the tag and joins and
splits the packed slot words. It preserves slots 1 and 2 even when their
valid bits are clear. For N frames there are 16N reads and one write
during receive, within the limits even using just the 14 tag payload bits
to lower-bound W by 6N.

## Checks

Run from the repository root with the supplied reference model and runner.

```sh
PYTHONPATH=sw python3 -B -m pemu.asm stranger/ac97/ac97.pasm
python3 -B stranger/ac97/check.py
PEMU_MEMINIT=random:37 python3 -B stranger/ac97/check.py --slow 220
```

`check.py` creates the signal and expected messages, then invokes
`stranger/kit/run_receive.py` for each case. It rounds continuous event
times up to the next 20 ns sample. I interpreted 750 ps peak-to-peak
jitter as rising-edge displacement up to ±375 ps about a fixed period
schedule, choosing falls within both phase limits. For duty extremes I
used the shortest and longest allowed high time for each actual period.

All 19 cases passed at each host speed, with 271 of 271 frames correct
in order each time and the runner reporting all host rules satisfied.
The slow run also randomized initial SRAM contents. The sparse ten-frame
case used 160 of 344 allowed reads and one of 86 allowed writes. These
are reference-model results. I did not run the RTL or the hidden test.

The cases include the task example, all burst sizes 10–16,
primary and secondary reads and writes,
all codec IDs, zero, single and full validity masks, GPIO, all-zero,
all-one, alternating and random sample data. Timing cases include
−100, 0 and +100 ppm, both duty limits, half duty, alternating and random
duty, launch at the rise, 10 ns before the fall and intermediate delays,
4–64 lead cycles and 1–16 trailing cycles. The generated traces include
1, 2 and 3 tick high and low phases and 3, 4 and 5 tick fall spacings.
In case 17 SYNC rises as BIT_CLK falls at sample 26, followed by
a rise at 28 and the first tag fall at 29.

## Manual feedback and decisions

- The hardest point was the one-tick delay between WAIT and IN. The
  programming guide's Tips on line decoding focus on recovered clocks.
  ISA §2.6 (Clock recovery and Timing) gives the ingredients for using
  RX_BIT alone as a delayed input. An example of this use with an external
  clock would help. I checked the NRZ phase update order in
  `sw/pemu/model.py` and tested the resulting sampling rule above.
- The programming guide's Tips mention words 0–127 for the short DMA
  setup. ISA §3a (Short form) clarified that the address also wraps at
  128. I used the long form because a full burst needs twice that space.
- I used `info["clocks"]` as supplied by the kit, which includes the 2,000
  idle clocks. Eight extra ticks allow for input and DMA latency.
