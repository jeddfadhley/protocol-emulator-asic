# TDM8 receive

**Claimed grade — pass.** The host waits for capture, checks the remaining DMA
count, joins pairs of 16-bit words high half first, and groups eight slots per
frame. It does no timing recovery, bit selection or sync search.

| Program | Engine | Assembled instructions | Purpose |
| --- | --- | ---: | --- |
| `sync.pasm` | 1 | 5 | Find the first BCLK rise with FS high and signal engine 0 |
| `data.pasm` | 0 | 4 | Shift one bit per subsequent BCLK rise and push every 16 bits |

Both run at CLKDIV 0. Neither writes pins. I use the specified continuous
12-frame burst. After the first sync edge, every 256 bits make a frame,
including the bit coincident with the next sync. No later sync detection is
needed. A missing bit clock mid-burst would break that assumption.

## Why sampling works

The hard part was that a plain `wait 1 gpio 8` followed by `in pins, 1`
would read raw data one clock too late at some phases. All times here refer
to the synchronized inputs, which have the same two-clock latency (ISA §1).

I use the two NRZ line decoders as one-clock delays on FS and data. Each
accepts both edges. On a change, its phase starts at zero and steps by
0x4000, crossing the target 0x20 × 256 on that very tick. The registered
RX_BIT on logical pin 12 therefore shows the new value to the engine one
tick later. On unchanged input, holding or resampling gives the same result.
The long low idle establishes the initial level. RX_CLK and LOCKED are
irrelevant here. The external BCLK determines every capture instant.

Let t be the first high sample of a BCLK pulse. Even at +100 ppm, two
successive rises are separated by at least 81.37 ns minus 1 ns of relative
jitter, over four chip clocks. Each high and low lasts over one chip clock,
and the high lasts under three. Thus sampled rises are 4 or 5 clocks apart
and the high lasts 1 to 3 samples.

* While searching, engine 1 tests delayed FS at t+1. On a miss it waits
  for low starting at t+2. Low is visible by t+3, so the next high wait
  starts by t+4. The data loop uses the same timing with an IN at t+1.
* On a hit it sets flag 0 at t+2. Engine 0 sees the flag at t+3 (ISA §3,
  Event flags) and starts waiting for high at t+4. The sync pulse's BCLK
  high is already over and the first payload rise cannot be earlier.
  This also works when FS and BCLK first become visible together.

Left shifting with autopush gives two words per slot. Wide RX DMA stores
192 words at addresses 0 through 191. I chose the wide registers because
the short form wraps at 128 (ISA §3a). There are at least 64 clocks between
pushes and no other RAM user during capture. Up to eight trailing clocks
only shift a partial word. The host waits an extra 16 clocks for pin, engine
and DMA latency before checking completion.

## Manual feedback and decisions

* ISA §2.6, Clock recovery and Timing, gives the pieces of the delay trick.
  I was unsure whether NRZ rephases before incrementing on the edge itself.
  The explicit ordering example is for Manchester. I checked `Line.step`
  in `sw/pemu/model.py` for NRZ and then tested the extreme phases. An NRZ
  timing example showing the edge, phase step and first visible RX_BIT
  would help with externally clocked data.
* The Host side section of `docs/programming.md` shows register writes.
  I used `sw/pemu/hostapi.py` for the async bench methods, especially
  `dma_wide` and `ram_read`. The kit includes the 2,000-clock lead in
  `info["clocks"]`, so I wait that duration once.
* For the sender I treated jitter as an independent offset from each ideal
  rising edge. I measured high time and the change deadline from that
  jittered rise using the signal's fixed period. For zero lead-in I set FS
  during the initial low as if there had been a preceding cycle. The
  receiver only depends on the FS value at the sampled rise.

## Checks

Run `python3 -B stranger/tdm_audio/check.py` from the repository root.
The script generates pin changes in nanoseconds, samples all pins on the
same 20 ns grid and calls `stranger/kit/run_receive.py`. Each burst includes
the task example, zero and all-ones frames, alternating patterns, boundary
values and seeded random slots. The last payload bit is high before idle.

All 32 reference-model runs returned exactly 12 of 12 frames in order,
with the runner reporting rules OK. Each used 193 reads of 1,792 allowed
and 1 write of 448 allowed during receive.

* 12 runs covered the specified fast and slow corners (+100 and −100 ppm,
  35% and 65% high, immediate change and 0.8 T, sync widths 1 and 128,
  lead 0 and 63, tail 0 and 8). Each used normal and `--slow 220` host
  timing at three phase/jitter combinations — 0 ns without jitter, 9.9 ns
  with uniform ±0.5 ns jitter, and 19.9 ns with alternating ±0.5 ns.
* 16 seeded draws varied frequency, duty, delay (capped at 0.8 T), width,
  lead, tail and phase over the task ranges with random jitter. Host timing
  alternated between normal and slowed.
* 4 more runs used nominal frequency, no lead-in, one-bit sync and both
  host speeds. One phase put FS assertion and BCLK rise in the same chip
  sample. Another gave just one high sample before BCLK and FS fell.

This samples the timing space. The timing argument above covers intermediate
phases. I used the runner's slow-host approximation and had no RTL run.
