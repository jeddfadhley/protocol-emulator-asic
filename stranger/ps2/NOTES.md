# PS/2 (device-to-host frames) on PEMU

**Claimed grade: pass**

Judge's last output line (`python3 stranger/judge.py ps2`):

    ps2: PASS  (738033 clocks, decoder ps2)

The second judge (real sigrok-cli) could not be run here: `sigrok-cli` is not
installed in this sandbox (the `pemu.sigrok_cli compare` step fails with
FileNotFoundError). Only the stand-in judge's verdict was checked.

## Programs

| File | Instructions |
|------|-------------:|
| `ps2_dev_tx.pasm` | 13 words (one page, wrap 0..12, side_set 1) |

Engine 0. CLK = pin 8 (`uo_out[0]`, side-set), DATA = pin 9 (`uo_out[1]`,
OUT and SET). CLKDIV = 999, so one tick is 20 us. One bit is 4 ticks (80 us,
12.5 kHz, inside PS/2's 10-16.7 kHz range): CLK rises, DATA changes 20 us
later, CLK falls 20 us after that, and CLK stays low for 40 us. Each frame is
start (0), 8 data bits LSB first, odd parity, and stop (1). The firmware ends
with CLK rising at the next `pull`, and the decoder needs that rising edge
to close the frame.

**Parity is computed on the chip.** The CRC unit runs as a 1-bit LFSR
(`CRCPOLY = 0x8000`, `SHIFT.CRC_OUT`), so each `out pins, 1` XORs its bit
into CRC[15]. Every frame the program preloads CRC from X (`0x8000`, set once
by the host config). After the 8 data bits, CRC[15] = 1 XOR (XOR of the data
bits), which is the odd parity bit. `mov osr, ::crc` moves CRC[15] to OSR[0],
and `out pins, 1` (LSB first) sends it.

## What the host does

The host loads and configures the engine (`out_right`, X = 0x8000, CRC
polynomial and CRC_OUT) and sets both lines idle high with `PIN_SET`. It then
starts the engine, pushes the random bytes into the TX FIFO, and waits. It
computes nothing for the protocol. The texts it expects are `Data: %02x` for
each byte, which is the first text of the decoder's `word` annotation.

## Decisions and doubts

- **Push-pull, not open-drain.** Real PS/2 is open-collector with pull-ups. I
  drove the always-driven `uo_out` pins instead, because the decoder only sees
  levels and no host is pulling the lines here. An open-drain version would
  keep PIN_OUT at 0 on uio pins and use `.side_set 1 pindirs` plus
  `set pindirs`. It needs external pull-ups, and I did not check whether the
  bench models them.
- **Direction.** "Sending side" is read as the device (keyboard/mouse)
  sending to the host. That is the direction the decoder samples ("assume the
  device is the transmitter", falling-edge sampling). Host-to-device
  transfers, where the host samples on the rising edge, are not decoded by
  this decoder, so they were not attempted.
- **Timing.** A realistic 12.5 kHz bit clock makes the trace long (about
  0.74 M clocks for 16 bytes, about 30 s to judge). The decoder ignores
  timing, so a faster clock would also pass. I kept the real PS/2 rate.

## Hard, missing or unclear in the manual

- isa.md 2.3 (CRC unit) does not say that a 1-bit polynomial gives a parity
  generator. It follows from the LFSR formula, but parity is a common need.
  A sentence such as "`CRCPOLY = 0x8000`: CRC[15] is the running XOR" would
  help.
- isa.md "MOV destinations and ops": a MOV takes only one op, so you cannot
  invert and bit-reverse together (`~::`). That is why the preload is
  `0x8000` (odd parity comes out directly) rather than an inversion at the
  end. The manual is clear about this; it is just a limit to plan around.
- `mov crc, x` (MOV destination CRC, op 0) is allowed by the tables but has
  no example. I relied on the destination table in isa.md section 3.
- programming.md lists `ps2_host.pasm` (removed here). Nothing in the manual
  describes the PS/2 device side, but the generic sections were enough.
