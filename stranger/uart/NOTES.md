# uart on PEMU: notes

**Grade claimed: pass.**

Judge's last output line (`python3 stranger/judge.py uart`):

    uart: PASS  (115426 clocks, decoder uart)

I also ran it with 15 other seeds: all 15 passed. The second judge
(`--export` and then `pemu.sigrok_cli compare`) could not run here because
`sigrok-cli` is not installed in this sandbox (`FileNotFoundError:
'sigrok-cli'`). The export step worked. The trace is a plain 8N1 line with
every edge on a bit boundary, so I expect the real decoder to agree, but I
did not check it.

## Firmware

`uart_tx.pasm`, **6 instructions** (one program, engine 0):

    pull                    ; wait for a byte (line stays high)
    set pins, 0 [6]         ; start bit 7 ticks
    set x, 7                ;  + 1 = 8
    bitloop: out pins, 1    ; data bit 1 tick
    jmp x--, bitloop [6]    ;  + 7 = 8
    set pins, 1 [6]         ; stop bit 7 ticks + 1 (next pull) = 8

- 8N1, LSB first (`SHIFT.OUT_RIGHT`), 8 ticks per bit.
- CLKDIV = 53, so one bit is 432 clocks: 115,741 baud, 0.47 % above the
  nominal 115200. The decoder is set to 115200. Over a 10-bit frame the
  sample point drifts by about 4.5 % of a bit, which is well within tolerance.
- The firmware loads X itself, so it does not depend on a value the host
  presets, unlike the manual's worked example, which needs the host to set X = 7.
- Checked in the trace: every high and low run on TX is an exact multiple
  of 432 clocks.

## What the host does

The host only does setup and feeds data. It loads and configures engine 0:
OUT_BASE = SET_BASE = pin 0 (uio[0]), counts 1, OUT_RIGHT. It sets the
TX pin's idle level high with PIN_SET, and only then turns the driver on
with PIN_OE, as section 1 recommends for a glitch-free enable. Then it starts
the engine and pushes one random byte per TX FIFO word. Finally it polls
STATUS until the FIFO is empty and the engine is stalled on `pull`, and
idles for 3 more bit times so the last stop bit is recorded. It computes
nothing the protocol needs.

Messages: 16 to 32 random bytes (0 to 255) from `rng`. Expected texts:
`"%02X"` of each byte, in the decoder's `tx-data` class (format `hex`).

## Manual notes (hard, missing, unclear)

- programming.md, "Worked example: UART transmitter", says the host
  configures `out_base = set_base = TX pin, set_count = 1`, but it does not
  say that `out_count` must be 1. I used `EngineConfig`'s default of 1,
  which I read from `sw/pemu/host.py`. The table in isa.md shows that
  OUT_COUNT 0 means 16, which only matters for `mov pins`, but this is easy
  to miss.
- The worked example depends on the host presetting X = 7 for the first
  frame. I moved `set x, 7` into the start bit instead, which needs the
  same number of ticks and no host state.
- isa.md, section numbering: 2.6 comes before 2.4 and 2.5, and section 2.2
  is followed by 2.3 and then 2.6. This is cosmetic, but it made the
  document harder to navigate.
- The STATUS layout (TX level at [7:5], STALLED at [11]) is clear in the
  register table. I used it to detect "done sending". A decision I was
  unsure of: STALLED with a TX level of 0 means the engine is waiting on
  `pull`, so the last stop bit has started. I added 3 bit times of idle to
  cover the whole stop bit.
- I chose 115200 baud as a typical rate instead of an exact one (125000
  would be exact with CLKDIV = 49). The 0.47 % error is real-world UART
  practice. The decoder tolerates it.
