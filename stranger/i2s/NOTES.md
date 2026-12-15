# i2s on PEMU

**Claimed grade: pass**

Judge's last output line: `i2s: PASS  (8728 clocks, decoder i2s)`

The second judge (real sigrok-cli) could not be run here: `sigrok-cli` is not
installed in this sandbox. `judge.py --export` writes the `.sr` file and the
manifest without errors.

## Firmware

`i2s_tx.pasm`: **12 instructions** (one engine, engine 0).

- SCK = side-set bit 0 (pin 8), WS = side-set bit 1 (pin 9), SD = `out pins, 1`
  (pin 10). Words are 16 bits, MSB first. Philips I2S timing: SD and WS change
  while SCK is low, and WS changes together with the LSB of the previous word,
  one bit before the MSB. WS = 0 means left, 1 means right.
- Left and right words run through two copies of the bit loop, so WS is a
  constant side-set value in each instruction and costs no extra tick.
  One bit is 2 ticks (8 clocks at CLKDIV = 3, so SCK = 6.25 MHz). The MSB gets
  one extra low tick for the `pull`.
- At start, the firmware sends one lead-in clock with WS = 0. That is the WS
  change one bit before the first left MSB. The decoder never reports the first
  WS change, because `ss_block` is None at that point, so the lead-in sends no
  data.
- When the TX FIFO is empty, the engine stalls on `pull` with SCK low, so there
  are no stray edges. The last right word's LSB carries the WS change back to
  0, and the stall at `pull` then makes the falling edge that the decoder
  waits for before it emits.

## Host

The host only loads and configures the engine, sets idle levels (WS high, SCK
and SD low), and pushes 16 rng-generated sample pairs (32 words: L, R, L,
R, ...). The host computes nothing for the protocol.

## Checking

The judge compares one annotation class only, and I chose `left`. A scratch
script (`.tmp/check.py`, not part of the attempt) also checked the `right`
class against the right samples, and checked that no `warnings` annotation
appeared, for rng seeds 0-29. All 30 seeds matched.

## Manual notes, and what I decided when unsure

- isa.md section 3, "Pin writes", and section 2.1 do not say which side-set bit
  goes to which pin. The spec gives "writing n bits at base b sets pin (b+k) to
  bit k", and I assumed side-set follows the same rule: bit 0 goes to
  SIDE_BASE. The model (`write_pins(side_pindir, side_base, sc, value)`) agrees,
  and the test passed.
- With `.side_set 2` the delay field has only 3 bits. That is enough here
  because no delays are used.
- isa.md's section numbers are out of order: 2.6 (line decoding) comes
  between 2.3 and 2.4. This is only a numbering issue.
- The engine-state table in isa.md section 2 still says the PC is 6 bits. The
  v5 text says 9. This did not matter here.
- Protocol choices: 16-bit words, and pairs always start with left. The decoder
  shows the value as `%08x`, so 16-bit samples read as `0000xxxx`.
