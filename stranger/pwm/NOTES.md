# pwm on PEMU

**Claimed grade: pass**

Judge's last output line: `pwm: PASS  (90453 clocks, decoder pwm)`

The second judge (real sigrok-cli) could not be run here because `sigrok-cli`
is not installed in this sandbox. `--export` worked, but `pemu.sigrok_cli compare`
failed with FileNotFoundError. The decoder's arithmetic is plain Python
(`'%f%%' % (duty/period*100)`), so I expect sigrok-cli to give the same texts,
but I have not checked it.

I also ran the judge with five other seeds (beacons `a` to `e`). All passed.

## Firmware

`pwm_tx.pasm`: **8 instructions**, engine 0, CLKDIV 0, one SET pin (pin 8, `uo_out[0]`).

```
pull; mov x, osr; pull; mov y, osr     ; next period's counts
set pins, 1; hi: jmp x--, hi           ; high = X + 2 ticks
set pins, 0; lo: jmp y--, lo           ; low  = Y + 6 ticks (includes the 4 loads)
```

Each message is one PWM period. rng draws a high time of 2-1999 clocks and a
low time of 6-1999 clocks, and the attempt expects the decoder's duty-cycle text
for each period, in order (annotation class `duty-cycle`). 40 periods per run.

## What the host does besides feeding data

- It turns each time into a loop count (high−2, low−6). These are fixed timing
  offsets of the firmware, not protocol content.
- It puts the counts in packet RAM and starts DMA channel 0. With DMA the TX FIFO
  never runs dry, so a `pull` never stalls and stretches a low phase. Low phases
  can be as short as 6 clocks, which is faster than host polling could keep up.
- It clears the pin first, so the line idles low.
- It sends one extra (10, 10) period at the end. The decoder only reports a
  period when it sees the *next* rising edge, so this extra period supplies the
  rising edge that closes the last real one. The extra period never completes,
  so nothing is reported for it. After it, the engine stalls on `pull` with the
  line low.

## Unclear or hard in the manual

Nothing blocked me. Small points:
- isa.md §2.1 / §4: the section numbers run out of order (2.6 comes before 2.4),
  which makes the document a little harder to navigate.
- isa.md §3a says DMA channel 2 is set up "through `DMA0_ADDR`/`DMA0_COUNT` with
  `BANK.ENG`". I used channel 0 with `dma_wide` from hostapi.py, so this didn't
  matter here.
- isa.md §2.1: a stall on `pull` lengthens the current low phase. The manual says
  so (stall ticks), but a PWM writer has to think of it, which is why I used DMA.
- I decided the counts may be computed by the host as fixed offsets (−2, −6).
  This is ordinary loop-count encoding, so I don't count it as "host help".
