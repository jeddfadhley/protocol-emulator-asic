# timing (sigrok "timing" decoder) on PEMU

**Claimed grade: pass**

Judge's last output line (stand-in decoder, dry-run seed):

    timing: PASS  (1395771 clocks, decoder timing)

I could not run the second judge (real sigrok-cli): `python3 -m pemu.sigrok_cli
compare` fails with `FileNotFoundError: 'sigrok-cli'` because it isn't installed in
this sandbox. The export step (`judge.py --export`) also printed PASS. The
expected texts use the decoder's own `normalize_time` formula, applied to
`samples / 50e6`, so I expect the real sigrok-cli to print the same strings.
I have not checked that.

## What the protocol is

The "timing" decoder has no framing. On each edge of `data` after the first,
it prints the time since the previous edge (`time` annotation, default
format `full`, e.g. `4.900 μs (204.082 kHz)`). A "message" is therefore one
interval between edges. The scenario takes 200 intervals from `rng`,
spread on a log scale over 5..65535 clocks (100 ns to 1.31 ms at 50 MHz).
It returns the decoder's text for each one. The decoder also emits `average`
annotations. They are not the ANNOTATION class, and their name has neither
"warn" nor "error" in it, so they don't affect the verdict.

## Firmware

`edges_tx.pasm`: **10 instructions**, one program on engine 0, CLKDIV 0 (one
tick per clock). For each TX word I, the engine waits so that the next edge
comes exactly I ticks after the previous one, then toggles the pin with
`set pins, 1` / `set pins, 0` (the loop is unrolled into two halves, so no
level register is needed). Each edge costs 5 ticks of loop overhead
(pull, mov, add, the countdown's last tick, set), and `Y = -5` subtracts that
in `mov x, x + y`. So I >= 5 clocks is the shortest interval (100 ns).
Words are 16-bit, so 65535 clocks (1.31 ms) is the longest at CLKDIV 0.
Longer intervals would need a larger CLKDIV, at coarser resolution.

## What the host does

The host only sets things up and feeds data. It loads the program, sets the
config (set_base = pin 8 / uo_out[0], set_count 1, Y = 0xFFFB), writes the
lead-in plus the 200 intervals to the packet RAM, starts TX DMA channel 0, and
enables the engine. It computes nothing that the protocol needs. All edges
come from the firmware, and DMA keeps the FIFO full, so host speed never
affects timing.

## What was hard or unclear

- **isa.md §3a / register map `DMA0`**: my first run used `bench.dma()`,
  which writes the legacy `DMA0` register. That register keeps the channel in
  a 128-word window, and ADDR wraps from 127 to 0. With 201 words, the
  engine replayed words 0.. again after word 127, and results 127+ were wrong.
  The text does say this ("keeps the channel in v4's 128-word window", and
  clarification 18). But §3a opens with "the packet RAM holds 128 words", and
  the 1,024-word v5 size comes in later asides, so this is easy to miss.
  Fix: `dma_wide` (`DMA0_ADDR`/`DMA0_COUNT`).
- The section numbering in isa.md runs 2.1, 2.2, 2.3, 2.6, 2.4, 2.5. This is
  only cosmetic.
- Decision: I treated "the timing protocol's messages" as edge intervals, and
  "the sending side" as the signal source. The decoder has no other notion
  of content.
- Decision: the first edge (0 -> 1, after a 50-clock lead-in) only starts the
  decoder and has no annotation, so it is not in the expected list. The line
  starts low (no reset strap in the model bench). If it started high, the
  first `set pins, 1` would make no edge, and every text would shift by
  one. That would show up as a FAIL, not as a silent error.
