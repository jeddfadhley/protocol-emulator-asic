# ir_irmp on PEMU: notes

**Claimed grade: pass**

Judge's last output line:

    ir_irmp: PASS  (3101119 clocks, decoder ir_irmp)

The real sigrok-cli is not installed in this sandbox, so only the stand-in
judge was run. sigrok-cli loads the same libirmp code, so it should give the
same result, but I did not check that.

## What is sent

IRMP works out the protocol by itself, so I chose one: **NEC**, as a
demodulated IR-receiver output. The line is active low and idles high, which
matches the decoder's default `polarity = active-low`. Each frame is:

- a 9 ms leader pulse and a 4.5 ms pause;
- 32 bits, sent LSB first: a 16-bit address, then the command byte, then its
  inverse. Each bit is a 560 µs pulse followed by a 560 µs pause (0) or a
  1690 µs pause (1, sent as 1680 µs);
- a 560 µs stop pulse;
- about 40 ms of idle line before the next frame.

The address and command come from `rng`: 8 frames, each with a random 16-bit
address and a random 8-bit command. The expected text is IRMP's
`Protocol: NEC (2), Address 0x%04x, Command: 0x%04x, Flags: -`. If a frame is
identical to the one before it, IRMP flags it as an auto-repetition, because
it arrives within IRMP's 150 ms window. In that case the expected flag is
`repeat`, which matches what IRMP does.

`stress.py` is a scratch check that the judge does not use. It passes with:
- address 0x87EE, which IRMP would switch to APPLE if the command check
  failed;
- all-zero and all-one values;
- two back-to-back identical frames, which give `repeat`;
- three other random seeds.

## Programs

- `nec_tx.pasm`: **18 instructions** on engine 0. It produces all the
  signalling: the leader, the bit pulses and pauses, the stop bit and the
  gap between frames. A tick is 70 µs (CLKDIV), so the NEC unit is 8 ticks.
  Every path through the bit loop is counted to the exact tick.

## What the host does

The host does three things, all ordinary setup or feeding data:

1. It configures the engine and sets the idle level: PIN_SET, then PIN_OE on
   uio[0].
2. For each frame it pushes two FIFO words: `address` and
   `command | (~command & 0xFF) << 8`. Building the inverted command byte is
   simple byte packing, not a checksum. The firmware could also do it with
   `mov ~`, but packing it on the host kept the firmware simple. If this
   counts as host help, the grade would be "pass with host help (the host
   forms the inverted command byte)". I count it as feeding data.
3. It waits for the frames to finish.

## Decisions I was unsure about

- **Chip clock = 2 MHz (SAMPLERATE = 2e6), not 50 MHz.** The reference model
  runs at about 66k clocks/s. One NEC frame is about 70 ms, which at 50 MHz
  would take about a minute of simulation per frame and give traces with
  tens of millions of samples. The firmware's timing depends only on CLKDIV:
  at 50 MHz the same program would use CLKDIV = 3499 instead of 139, and
  CLKDIV is a 16-bit field. IRMP needs a samplerate that is a multiple of
  20 kHz, and 2 MHz is one. I took the manual's "a tick is CLKDIV+1 clocks"
  to mean the chip clock is the user's choice. A 2 MHz clock on the
  Tiny Tapeout board is plausible.
- **Output pin uio[0]** rather than a uo_out pin. uo_out pins are always
  driven and reset to 0 (active, for IR) unless the reset strap is tied
  high, which would put a false pulse at the start of the trace. uio[0]
  reads high (pulled up, per `resolve`/section 1 "a released pin reads as
  pulled up") until it is driven.

## Manual: what was hard, missing or unclear

- isa.md "Register map", engine block `CLKDIV`: the width is not stated. I
  assumed 16 bits, like the other registers. At 2 MHz I only need 139.
- isa.md 2.4 "Autopull": it does not say whether an explicit `pull block`
  followed by `out` with `PULL_THRESH` 16 behaves as "pull word 0, then the
  17th out autopulls word 1". It does, and this firmware relies on it.
- programming.md says the example programs include `nec_ir.pasm`, but it was
  removed from sw/ for this test (as the task warned). That was not a
  problem.
- Neither document says the bench's simulation speed. It decided the clock
  choice above.
