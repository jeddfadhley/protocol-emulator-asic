# qi on PEMU — notes

**Claimed grade: pass.**

Judge's last output line (`python3 stranger/judge.py qi`, 50 MHz, about 10 minutes):

    qi: PASS  (23255606 clocks, decoder qi)

I could not run the real sigrok-cli judge (`--export` + `pemu.sigrok_cli compare`) here.

## What is where

- `qi_tx.pasm`: the whole transmitter, **54 instructions**, one engine (engine 0).
- `attempt.py`: loads it, feeds the packet bytes, returns the decoder's texts.

## What the firmware does

Differential bi-phase at 2 kbit/s on pin 8 (`uo_out[0]`): every bit starts
with a transition, a 1 adds a mid-bit transition. A packet is 12 preamble
ones, then 11-bit bytes (start 0, 8 data bits LSB first, odd parity, stop 1),
then the XOR checksum byte, then one closing edge (the decoder only accepts
the last stop bit once the next bit's edge arrives), then at least 25 bit
times of silence before the next packet.

All of the following is done on the chip:
- the bit timing (10 ticks per bit; every half bit exactly 5 ticks,
  CLKDIV = clk/20000 − 1 = 2499 at 50 MHz);
- preamble, start/stop bits;
- odd parity (Y toggled with `mov y, ~y` per 1 bit, tested via `mov x, y`/`skip !xodd`);
- the XOR checksum: the CRC unit with CRCPOLY = 0x0100 (x^8 + 1, width 8) is
  a rotate-and-XOR register; fed with every data bit LSB first by
  `CRC_OUT`, it ends up holding the bit-reversed XOR of all bytes, and
  `mov osr, ::crc` gives the checksum ready to shift out LSB first.

The line level is kept in ISR (`mov isr, ~isr` / `mov pins, isr`); the
8-bit loop counter is the OSR count (PULL_THRESH = 8, `jmp !osre`).
Event flag 0 marks "the checksum byte is on the wire".

## What the host does

Only feeds data: one TX FIFO word per packet byte (header and message
bytes, **not** the checksum), bit 8 set on the packet's last byte. It
pushes when the FIFO has room (polling STATUS), and at the end waits for
the engine to return to its idle `pull`. The host also builds the expected
texts. No host help for the protocol (no checksum or parity from the host).

## Test messages

5–7 packets per run, each of a random kind: Signal Strength (0x01), End
Power Transfer (0x02, mostly with a defined reason code), Control Error
(0x03), Received Power (0x04), Charge Status (0x05), Configuration (0x51),
Identification (0x71), a proprietary header, or a random header the
decoder shows as "Unknown"; message length from the header per the Qi
rule; all payload bytes random.

Decided: two header values are never sent, because the pinned decoder
itself raises on them (a decoder bug, not a signal problem):
- 0x06 Power Control Hold-off: `self.putp([...], 'PCH')` passes 2 args to a
  1-argument method → TypeError.
- 0x81 Extended Identification: `'%02x' * 8 % self.packet[1:-1]` formats a
  list, not a tuple → TypeError.
Both are still listed as "known" in attempt.py so that "Unknown" random
headers never hit them.

## Clock

SAMPLERATE = 50 MHz (CLK in attempt.py), CLKDIV = 2499. A run is ~10–20 M
clocks, so the judge takes several minutes in the Python model. During
development I ran the same attempt at a 400 kHz clock (CLKDIV = 19) with a
helper in `.tmp/` on 33 seeds: all passed. The firmware is the same at any
clock; only CLKDIV changes.

## Manual: hard, missing or unclear

- programming.md "Instructions" / isa.md 2.3: it is clear that `OUT dst, 1`
  feeds the CRC with `CRC_OUT`, but not stated whether `OUT` with n > 1 or
  OUT to X (not pins) feeds it. I relied on "every completed OUT dst, 1",
  any destination (confirmed in behaviour).
- isa.md 2.3 describes the CRC only for real CRC polynomials; that a
  poly of x^8 + 1 turns it into an XOR-checksum accumulator is my own use.
- isa.md MOV ops: `::` bit-reverse is over all 16 bits (so the left-justified
  8-bit CRC lands in bits 7:0) — I assumed this, and it worked.
- hostapi `send()` polls STATUS at most 100 000 times (~300 k clocks), which
  is shorter than one Qi byte at 50 MHz, so it times out for slow
  protocols; I wrote my own feed loop. Not a manual issue, but worth a note
  in programming.md "Host side".
- Nothing was missing from the chip for this protocol.
