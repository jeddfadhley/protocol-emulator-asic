# rgb_led_ws281x on PEMU

**Claimed grade: pass**

Judge's last output line:

    rgb_led_ws281x: PASS  (57501 clocks, decoder rgb_led_ws281x)

I also ran 30 other seeds (by replacing `beacon_for` in a scratch script) and all 30 passed.
I could not run the second judge here: `sigrok-cli` is not installed in this sandbox, so
`python3 -m pemu.sigrok_cli compare` fails with FileNotFoundError. Only the stand-in judge was run.

## Firmware

`ws281x_tx.pasm` is **10 instructions** and runs on engine 0 with CLKDIV = 0, so one tick is 20 ns at 50 MHz.

- One bit takes 60 ticks (1.2 us): 20 ticks high (`set pins, 1`), then 20 ticks of the data bit
  (`out pins, 1`), then 20 ticks low. A 0 is 0.4 us high and 0.8 us low. A 1 is 0.8 us high
  and 0.4 us low. These are the datasheet and Adafruit values quoted in the decoder.
- The last bit of each byte is 4 ticks longer (64 ticks) because of the pull and the flag
  check. The decoder only looks at the high/period ratio (a 1 is 0.625 and a 0 is 0.31), so
  this does not matter.
- After a frame's last byte the firmware holds the line low for 1 + 32 × (Y + 1) ticks. With
  Y = 127 that is 82 us, which is more than the decoder's 50 us RESET. RESET makes the decoder
  decode the frame's final bit.

## Host

The host only packs data and starts things; it does no protocol computation.

- Each byte (GRB wire order) becomes one 16-bit word: the byte is in bits 15..8, and bit 7 is
  an end-of-frame flag.
- The host writes all the words to packet RAM, then starts TX DMA channel 0 once. DMA keeps
  the FIFO fed, so a slow host cannot stall a frame partway through. A stall would be a long
  low inside a bit and would corrupt it.
- It sets Y (the gap length) in the engine config. The line idles low, which is the PIN_OUT
  reset value.

The expected texts are `#rrggbb` (lowercase), one per LED, using the decoder's default
options (wireorder GRB, textorder RGB[W]) and ANNOTATION = "rgb". Each scenario sends 3–6
frames of 1–8 LEDs each, all from rng.

## Manual notes / decisions

- programming.md, "Example programs", lists `ws2812.pasm`, but it has been removed. I based
  my program on `dshot.pasm`, which uses the same high / data / low three-phase scheme.
- isa.md 2.4 does not say clearly whether `out x, 1` replaces all of X or shifts into it.
  Clarification 9 ("OUT zero-extends") settles it: it replaces X. I relied on this for the
  flag test.
- I chose a one-byte-per-word format with an explicit end-of-frame flag rather than packing
  16 bits per word. Frame boundaries then come from the data, not from FIFO-empty timing.
  The cost is half the RAM density, which does not matter here.
- In 3a, the 128-word legacy window and the 1,024-word v5 RAM were a little confusing. I used
  `dma_wide` (DMA0_ADDR/DMA0_COUNT), which works on the whole RAM; a frame here never needs
  more than 144 words anyway.
