# PJDL on PEMU — notes

**Claimed grade: pass**

Judge's last output line (`python3 stranger/judge.py pjdl`):

    pjdl: PASS  (960028 clocks, decoder pjdl)

I also ran it with six other rng seeds by replacing `beacon_for` in a
throwaway script outside this directory. The judge was not changed. All six
gave PASS, with 3-5 frames of 1-12 random bytes each. The second judge (real
sigrok-cli) could not run here: `--export` worked, but
`python3 -m pemu.sigrok_cli compare` failed with
`FileNotFoundError: 'sigrok-cli'`. So the sigrok-cli verdict is still
unchecked.

## Firmware

`pjdl_tx.pasm` has **14 instructions** and runs on one engine (engine 0). It
drives pin 12 (`uo_out[4]`) with `CLKDIV = 199`, so one tick is 4 µs at
50 MHz. PJDL mode 1 then fits exactly: a data bit is 11 ticks (44 µs) and a
pad is 29 ticks (116 µs). The firmware makes every edge:

- a frame initializer of three sync pads, each 116 µs high then 44 µs low
- each byte's sync pad
- eight data bits, LSB first, using `out pins, 1` with `OUT_RIGHT`
- a low level after each byte and between frames, since the line idles low

## What the host does besides feeding data

- It sets the engine up and clears the pin so the line idles low.
- It pushes one word per byte: `(byte << 1) | first_byte_of_frame`. The
  firmware reads bit 0 with `out x, 1` and uses `skip !xodd` to choose one
  sync pad or four (three for INIT, one for the byte).
- Between frames it waits about 800 µs. The decoder only flushes a
  `frame_bytes` annotation after more than 516 µs of low line (byte time
  plus `idle_add_us`).

The host does not compute anything the protocol needs. There is no checksum
at this layer: the CRC belongs to PJON, the layer above.

## Decisions I was unsure about

- **What a frame contains.** The PJDL decoder is link-layer only and does
  not read frame content. So frames are random bytes, not valid PJON
  packets. The expected text is the decoder's `frame_bytes` form,
  `INIT xx yy ...`.
- **The gap between bytes.** After each byte the line goes low for 2 ticks
  (8 µs) before the next pad: one `set pins, 0` and the next `pull`. This
  means the last data bit is never stretched and the line is always low
  while waiting for the host. The decoder explicitly accepts any length of
  low after a data byte ("late start of the next SYNC-PAD"). A
  strict-timing PJDL receiver might want no gap. I left it in so the line
  can never get stuck high between frames.
- **Which mode.** I used mode 1, the decoder's default. Modes 2-4 would only
  change the delay constants and CLKDIV.

## The manual

Nothing was missing for this protocol. Points that took a moment:

- **isa.md §2.1 and §3 JMP conditions.** `jmp y--` leaves Y = 0xFFFF when it
  falls through, so Y has to be reloaded every time (`set y, 0`). The text
  says "decremented either way", so this is correct, but it is easy to miss.
- **isa.md §1 and programming.md "Safe power-up levels".** The idle level of
  pins 8-14 depends on the reset strap. I could not tell from the bench API
  how the model ties `ui_in[7]`, so the host clears the pin explicitly with
  `PIN_CLR`.
- **isa.md section numbering.** Sections are out of order (2.6 comes before
  2.4, and 3a/8 appear with no 5-7), which makes cross-references slower to
  follow.
