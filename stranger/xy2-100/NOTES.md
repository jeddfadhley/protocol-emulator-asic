# XY2-100 transmitter on PEMU

**Claimed grade: pass**

Judge's last output line: `xy2-100: PASS  (17854 clocks, decoder xy2-100)`

The real sigrok-cli is not installed here, so I could not run the second
judge. `judge.py --export` writes the session file and manifest without
errors. I also tested 8 other seeds and the edge values 0, 32767, -32768,
-1, 0xAAAA and 0x5555 with the stand-in decoder: all passed.

## Programs

| Program | Instructions |
|---------|--------------|
| `xy2_tx.pasm` (engine 0) | 12 |

## What it sends

- **Frames:** 16-bit position frames, 24 per run. Each frame is type 001, a
  16-bit position (MSB first) and an even parity bit.
- **Annotation:** `position`. The decoder shows each position as a signed
  decimal number.
- **Pins:** DATA = pin 8, CLK = pin 9, SYNC = pin 10.
- **Timing:** each bit is 24 clocks (about 2.08 MHz; XY2-100 nominally uses
  2 MHz).
- **Bit layout:** DATA and SYNC change while CLK is high (in the tick of the
  rising edge), and the decoder samples them on the falling edge. SYNC is
  high for bits 0-18 and low for bit 19.
- **Firmware:** CLK and SYNC come from 2-bit side-set. The firmware sends
  the type bits itself (`set pins`) and makes the parity bit on the chip. It
  uses the CRC unit as a 1-bit CRC (CRCPOLY = 0x8000, CRC_OUT): the
  firmware preloads the CRC with 1 (for the type bit that is 1), and each
  position bit's `out` feeds it. `mov osr, crc` then `out pins, 1` sends
  the parity bit.
- **Between frames:** CLK stays high while the engine waits on `pull`. That
  rising edge is what makes the decoder handle the last parity bit, and the
  decoder ignores a stalled clock.

## What the host does

The host sets up the engine (CRC polynomial, pin map, CLKDIV) and pushes
one 16-bit word per frame. It computes nothing for the protocol. The
outputs are on uo_out, which is always driven, and they idle low after
reset, so the host sets no idle levels.

## Decisions and doubts

- **Frame type:** I chose 16-bit position frames only. The decoder adds an
  annotation named `warning` to every command frame and every 18-bit frame
  ("Careful: ... cannot be identified"). The judge fails on any such
  annotation, so those frame types cannot pass whatever the firmware does.
- **Frames back to back:** frames are not sent as one gapless stream. If
  the host is late, the clock pauses (held high). The decoder counts clock
  edges, not time, so this is safe. A real galvo would expect a continuous
  2 MHz clock, and this firmware keeps that only while the FIFO has data.
- **Status channel:** I did not drive the optional STAT channel. It comes
  from the galvo, not from the controller.

## What was hard or unclear in the manual

- **Side-set bit order (isa.md section 3 and programming.md "Syntax"):**
  neither says which side-set bit goes to which pin. I assumed bit k goes to
  `SIDE_BASE + k`, as for the other pin writes, and the passing trace
  confirms it.
- **Section numbering (isa.md):** 2.6 comes before 2.4, and section 3a
  says "128 words" while v5 has 1,024. Neither mattered here.
- **Parity:** using the CRC unit for parity is not described anywhere, but
  it follows directly from the formula in section 2.3. A width-1 CRC with
  poly 1 gives `CRCPOLY = 0x8000`.
