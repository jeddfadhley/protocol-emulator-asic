# rc_encode on PEMU

**Claimed grade: pass**

Judge's last output line (stand-in decoder):

    rc_encode: PASS  (53759 clocks, decoder rc_encode)

The second judge (real sigrok-cli) could not be run here: `sigrok-cli` is not
installed on this machine (`python3 -m pemu.sigrok_cli compare` fails with
FileNotFoundError). The export step (`judge.py --export`) worked.

## What is sent

- Decoder option `linecoding = xx1527` (EV1527 style: 24 bits, 2 pulses per
  bit). I chose it over the default SC52x2/HX22x2 mode because with
  `remote = none` that mode shows only per-bit annotations split over three
  classes (bit-0/bit-1/bit-f), while xx1527 gives one annotation per frame
  that carries the whole 20-bit address.
- Checked annotation: `code-word-addr`, text `Address 0x%X %X %X` (address
  bytes, low first). Each frame also carries 4 random key bits K0..K3 (shown in
  `code-word-data`); the judge does not check them, but I checked them myself
  over 8 seeds and they decode right too, with no `U` bits.
- 10 frames per run, each a random 20-bit address plus a random 4-bit key from
  `rng`.

## Firmware

`rc_tx.pasm`, one engine (engine 0), **16 instructions**.

- Unit a = 8 ticks; CLKDIV = 4, so a = 40 clocks (0.8 µs at 50 MHz). Bit 0 =
  high a, low 3a; bit 1 = high 3a, low a; sync = high a, low ≈ 32a. Every path
  is exactly 4a per bit (both branches are padded, including the last bit
  before the sync).
- The timing is much faster than a real PT2262/EV1527 (a ≈ 300-500 µs). The
  decoder only uses pulse ratios, so the speed doesn't matter to it, and a fast
  unit keeps the per-clock simulation short. For real-world timing, only
  CLKDIV changes: CLKDIV ≈ 2000 gives a ≈ 320 µs at 50 MHz. CLKDIV is 16
  bits, so this fits easily.
- Data: autopull, `pull_thresh = 12`, `out_right` (LSB first). The bit order
  on the wire is A0..A19, K0..K3.

## What the host does

Only setup and data: it loads and configures the engine and pushes two 12-bit
words per frame (`value & 0xFFF`, `value >> 12`, where `value = addr | key << 20`).
The host computes nothing for the protocol. The line idles low at its reset
value, so the host doesn't write `PIN_SET`.

## Hard, unclear or decided without certainty

- Manual: nothing was missing for this protocol. The programming.md Syntax
  table, the SET destinations in isa.md §3, and §2.4 (autopull,
  `PULL_THRESH`) were enough. One small point: I relied on autopull with a
  threshold of 12 refilling the OSR when the count reaches 12. §2.4 says "at
  least `PULL_THRESH`", which reads clearly enough, and the run confirms it.
- Decided: if the host is late, the TX FIFO underruns during the stall at the
  first `out` of a frame, and the line stays low. That only stretches the
  previous sync low, which is harmless. A mid-frame underrun (between the two
  words) would distort a bit. The host avoids it by queueing both words of a
  frame together (the FIFO holds 2 frames).
- Decoder quirk: the decoder treats the first edge it sees as the start of
  the frame. That edge must not fall on sample 0 (`if not
  self.samplenumber_last`). The trace starts low and the first rising edge
  comes after setup, so this holds.
- Decided: which annotation class to check (see above). Only the address is
  checked by the judge.
