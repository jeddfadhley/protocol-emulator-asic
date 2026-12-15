# MCS-48 external program fetch: notes

## Claimed grade: pass

The firmware makes every edge: the address, ALE, /PSEN, the BUS turnaround and
the memory's byte. The host only pushes the two fields of each message as
they are given: `addr` (1 word) and `data` (1 word). That is 2 writes per
message (the limit is 7). `send()` waits for TX FIFO room by reading STATUS,
which is free. `finish()` makes no writes: it reads STATUS until the TX FIFO
is empty and the engine has stalled on its first `pull` again.

## Programs

| File | Instructions | Engine | Config |
|---|---|---|---|
| `mcs48_fetch.pasm` | 19 (one page, wrap 0..18) | 0 | CLKDIV 0 (1 tick = 20 ns), OUT_BASE 0, OUT_COUNT 14, SIDE_BASE 8, 2 side-set bits (ALE, /PSEN), OUT_RIGHT |

The firmware builds A0-A7 | A8-A11<<10 in the ISR (`out x,8` / `out y,4` /
`in y,4` / `in null,2` / `in x,8`). One `mov pins, isr` then writes pins 0-7
and 10-13. Side-set wins on pins 8 and 9, so the bits for those two pins do
not matter. The firmware pulls both words before any pin moves. A late host
word (slow SPI on the RTL) therefore only stretches the idle time between
cycles. It never stretches a cycle.

The timing of one cycle, in 20 ns clocks with t0 = `mov pins, isr`:

| Event | Clock | What the judge checks | Value I get |
|---|---|---|---|
| A8-A11 out; BUS value set, BUS still released | t0 | | |
| ALE rises; BUS drives A0-A7 | t1 | | |
| ALE falls | t11 | tLL >= 150 | 200 ns |
| | | tAL >= 70 | 200 ns (BUS), 220 ns (A8-A11) |
| BUS released | t16 | tLA >= 50 | 100 ns |
| /PSEN falls (byte loaded in PIN_OUT, BUS still released) | t17 | tLAFC2 >= 60 | 120 ns |
| BUS drives the byte | t21 | tRD2 <= 210 | 80 ns |
| /PSEN rises | t37 | tCC2 >= 350 | 400 ns |
| BUS released (byte held for 3 samples with /PSEN high) | t40 | tDR >= 0 | 3 samples |
| Next ALE rises, back to back | t72 | tCY >= 1360 | 1420 ns |
| | | tCA2 >= 320 | 700 ns |

## How I checked the waveform

- I wrote `check.py`, a decoder built from TASK.md alone. It finds the ALE
  and /PSEN edges (an edge is the first sample at the new level). It latches
  A0-A7 and A8-A11 at ALE falling and reads the byte at the first sample with
  /PSEN high. It checks every limit in TASK.md:
  - tLL, tLAFC2, tCC2, tCA2 and tCY
  - tAL and tLA, as 4 samples before and 3 samples after ALE falls
  - A8-A11 unchanged up to /PSEN rising
  - the byte unchanged from 210 ns after /PSEN falls through the first sample with /PSEN high
  - ALE low until /PSEN rises
  - exactly one /PSEN pulse per fetch
  - the decoded list equal to the messages
- `run_handin.py` with 65 messages (0x7A3/0x2C, all 0s, all 1s, 0x555/0xAA,
  0xAAA/0x55, and 60 random ones): the host rule is OK and the checker
  passes. The table above shows the measured values.
- `slow_host_test.py` delays every host access by 200 clocks, roughly the
  cost of SPI on the RTL. I ran it once without gaps and once with random
  gaps of up to 3000 clocks between messages. All 65 messages decode in
  both runs, and every limit is met. Only the time between cycles grows.
- One message alone: OK.
- I could not run the RTL here. The manual says the model matches the RTL
  on every clock.

## Decisions I am unsure of, and what was hard or missing

- **Reset level of /PSEN.** Until the first host write lands, pins 8-14
  hold the reset-strap level of `ui_in[7]` (isa.md section 1, "reset
  strap"). On the bench that level is low, so in sample 0 /PSEN is low.
  `setup()` writes PIN_OUT first, so /PSEN is high from sample 1. On the
  RTL it stays low for the length of the first SPI write. No falling edge
  is recorded, so this is not a /PSEN pulse. The hand-in cannot avoid it:
  it is set by the board strap, not by firmware.
- **BUS between address and data.** "BUS stops carrying the address" (TASK.md
  step 3): I release the BUS (pulled up, reads 0xFF) 100 ns after ALE falls,
  and drive the byte 80 ns after /PSEN falls. This is what a real 8039 plus
  EPROM does. I release the BUS 3 samples after /PSEN rises. Between
  messages the BUS is released.
- **ALE and the address rise in the same sample.** The A0-A7 output enable
  goes on in the same sample as ALE rises. A8-A11 are set one sample
  earlier. Only setup before ALE falls is specified, and I give 200 ns.
- **uo_out direction.** `mov pindirs` with OUT_COUNT 14 also writes the
  direction bits of pins 8-13. isa.md section 1 says pins 8-14 are always
  driven, and the model's `resolve` confirms it.
- **Manual issues:**
  - programming.md "Assembler": `python3 -m pemu.asm --timing` fails with
    `ModuleNotFoundError: pemu.timing`. I counted ticks by hand and checked
    them in the trace.
  - programming.md: the example programs and timing-table.md are not in
    this copy.
  - isa.md section 3: the delay field is only 3 bits with 2 side-set bits
    (max delay 7). That is implied by "the delay field shrinks to 5 - n
    bits", but it is easy to miss. It is why the long phases are split into
    several `nop [7]`.
  - isa.md does not say plainly that a `mov pindirs` with OUT_COUNT 14 is
    harmless on the always-driven pins 8-13. I read it from the pin table
    and confirmed it in the model.
