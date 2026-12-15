# ir_rc5 on PEMU

**Claimed grade: pass**

Judge's last output line (`python3 stranger/judge.py ir_rc5`, dry-run seed):

    ir_rc5: PASS  (9174167 clocks, decoder ir_rc5)

The real sigrok-cli is not installed in this sandbox, so I could not run the
second judge (`--export` + `pemu.sigrok_cli compare`). Only the stand-in has
said PASS.

## Firmware

`rc5_tx.pasm`, one program on engine 0, **10 instructions**.

- CLKDIV = 1779: one tick is 1780 clocks. A half bit is 25 ticks = 44,500
  clocks, which is exactly the decoder's `halfbit` (int(50e6 * 1.78 ms / 2)).
  A bit is 1.78 ms.
- For each bit: `out x,1`, then `mov pins, ~x [24]` (first half), then
  `mov pins, x [22]` and `jmp y--` (second half). Every half bit is exactly
  25 ticks, and a `nop` pads the last bit too.
- After each frame the line goes back to idle (low), and a firmware loop
  waits 150 ticks (3 bit times) before it pulls the next frame.
- Output pin 8 (uo_out[0]) resets low, which is the idle level, so the host
  does not touch any pin.

## Host

The host only feeds data. For each frame it pushes one 16-bit word with the
14 RC-5 bits (S1=1, S2=1, toggle, 5 address bits, 6 command bits) in bits
15..2, MSB first. The toggle, address and command come from `rng`. The host
computes nothing the protocol needs (RC-5 has no checksum). It then polls
STATUS until the TX FIFO is empty and the engine is stalled at `pull`.

## Decisions (and why)

- **Polarity: active-high** (decoder option). The firmware drives the IR LED
  signal without the carrier (mark = high), so a 1 is low then high. With
  this polarity the idle level is low, which is what the pin is at reset.
  The decoder's default (active-low) is the polarity of an IR *receiver's*
  output. Inverting the program (`mov pins, x` / `mov pins, ~x`, idle high
  set by the host) would give that instead.
- **No 36 kHz carrier.** The decoder reads the demodulated envelope, so I
  send the envelope. (The chip could make a carrier by toggling a pin, but
  the decoder would read every carrier edge as an error.)
- **Annotation class: `command`.** The judge compares only one class. The
  command text depends on the command bits and also on the address (the
  VCR or TV table). The expected text comes from the decoder's own
  `lists.py`. I also checked in a separate run (3 frames, seed 7) that the
  startbit1, startbit2, toggle-bit and address annotations all decode to
  what was sent.
- **Inter-frame gap: 3 bit times**, not RC-5's real 114 ms repeat period.
  The model runs about 30k clocks/s, so a realistic gap would make each
  judge run very long. The decoder only needs the gap to be longer than a
  long edge (more than 1.25 bit) so that it resets.
- **6 frames per run** (about 9.2M clocks, about 5.5 minutes).
- **A frame that ends in a 1** finishes high, and the drop back to idle is
  an extra edge. The decoder takes that edge as a new start bit, then
  rejects the next frame's first edge as too far away ("e"), resets, and
  its level wait (`'h'`) matches at once on the line that is already high.
  So the next frame decodes correctly, and the stand-in confirms it. This
  depends on how libsigrokdecode handles a level condition that is already
  true. In the real sigrok-cli the match comes at most one sample later,
  which is well within tolerance. I believe it holds there too, but I could
  not check it.

## Manual: hard, missing or unclear

- isa.md 2.1 does not give the width of the CLKDIV register directly. The
  register table says "tick every CLKDIV+1 clocks" and registers are 16
  bits, so I took 1779 to be legal, and the model accepted it.
- isa.md section 3 gives the delay field as 0-31 (5 bits with no side-set).
  That forces long timings (half bits of thousands of clocks) into CLKDIV
  rather than into delays. This is clear, but worth knowing before you
  start.
- Section numbering in isa.md is out of order (2.6 comes before 2.4), and
  the register table says the PC is 6 bits while v5 has 9. This is minor and
  did not matter here.
- programming.md: running `python3 -m pemu.asm` from the repository root
  fails. It must be run from `sw/`, as the guide says, which is easy to miss.
