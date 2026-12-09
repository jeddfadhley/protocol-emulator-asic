# ir_nec on PEMU

## Claimed grade: pass

Judge's last output line (local, stand-in decoder):

    ir_nec: PASS  (1050507 clocks, decoder ir_nec)

The real sigrok-cli is not installed in this sandbox, so I could not run
the second judge (`pemu.sigrok_cli compare`). `judge.py --export` works and
writes the .sr session and manifest.

## Programs

| file | words | engine |
|------|------:|--------|
| `nec_tx.pasm` | 62 (of 64) | engine 0 |

One tick = T/16 (T = 562.5 us, the NEC unit). Every edge (leader 16T/8T,
bit marks T, spaces T or 3T, stop mark T, a 38 ms idle gap after every
transmission, and the repeat code 16T/4T/T) is timed by the firmware;
every path was counted tick by tick (comments in the source). The 32 bits
are sent LSB first: addr, ~addr, cmd, ~cmd. The firmware makes the two
inverted bytes itself (`mov osr, ~isr`, and `in null, 8` with `in_right`
to shift the saved word right by 8 to reach cmd).

## What the host does

- Sets the IR pin (pin 8, uo_out[0]) to its idle level high (`PIN_SET`),
  loads and configures engine 0 (set_base = 8, set_count = 1, out_right,
  in_right, CLKDIV).
- Pushes one 16-bit word per frame: `addr | cmd << 8` (both from rng).
- For a repeat code (rng decides 0-2 after each frame, the "button held"),
  waits until the engine is idle (PC at the idle `wait`, TX FIFO empty,
  read from STATUS) and sets event flag 0. The firmware waits with
  `wake txdata` + `wait 1 flag 0` and sends a repeat code for the flag.
- No computation for the protocol: the host does not compute the inverted
  bytes.

## Choices and things I was unsure about

- **Chip clock 1 MHz (SAMPLERATE = 1e6).** The Python model runs about
  25k clocks/s, and one NEC frame plus gap is ~106 ms; at 50 MHz that is
  ~5 M clocks (~3.5 min) per frame. So the attempt runs the chip at 1 MHz
  (CLKDIV = 34, unit = 560 clocks, -0.4 %). The firmware is clock
  independent: CLKDIV = clk * 562.5 us / 16 - 1. I checked one frame at
  50 MHz (CLKDIV = 1757) in a scratch run (.tmp/check50.py): addr 0xA5,
  cmd 0x3C decoded as Leader code, Address: 0xA5, Address#: 0x5A,
  Command: 0x3C, Command#: 0xC3, Stop bit, with no warnings.
- **Annotation class.** The judge compares one class. I chose `cmd`
  ("Command: 0xNN"), the button code. As a fuller self-check
  (.tmp/check.py) I compared the whole "fields" row (Leader code, Address,
  Address#, Command, Command#, Repeat code) against what was sent, for
  three other seeds: all equal, no warnings.
- Standard (not extended) NEC: 8-bit address plus its inverse, the
  decoder's default `extended = no`. Polarity active-low (demodulated
  receiver output, no 38 kHz carrier; the decoder's `cd_freq` = 0).
- The idle gap (38.25 ms) is in firmware so frames pushed back to back
  never run together; it is longer than the decoder's 20 ms idle reset, so
  a gap can never be read as a leader or repeat code.
- A repeat request and a frame word arriving in the same wait would send
  the frame and drop the repeat (the wait's own flag condition clears the
  flag). The host avoids it by asking for repeats only when the engine is
  idle and then waiting for the flag to clear.

## Manual notes

- docs/isa.md 2.4: "`SHIFT.IN_RIGHT` shifts right instead (new bits enter
  at bit 15)" — for `in null, n` with n > 1 I assumed the whole ISR shifts
  right by n (word >> n). It does (the fields decode right).
- docs/isa.md 2.5 (`wake`): clear about which condition wins, but how to
  tell afterwards which one ended the wait when the flag was auto-cleared
  is left to the programmer; I test `txdata` and accept the race above.
- docs/programming.md: no mention of how long a host should expect the
  model to take; real-time protocols of ~100 ms frames at 50 MHz are slow
  to simulate, which is why the clock choice above.
- The section order in isa.md jumps (2.3, 2.6, 2.4, 2.5), mildly confusing.
