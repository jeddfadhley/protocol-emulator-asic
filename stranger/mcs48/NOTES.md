# mcs48 on PEMU

**Claimed grade: pass**

Judge's last output line: `mcs48: PASS  (654 clocks, decoder mcs48)`

I also ran the stand-in judge with 30 other seeds (`seed0`..`seed29`) and all
30 passed. The second judge (real sigrok-cli) could not run in this sandbox:
`python3 -m pemu.sigrok_cli compare` failed with `FileNotFoundError:
'sigrok-cli'`. The export step itself worked.

## Firmware

`mcs48_fetch.pasm`: **6 instructions** (one setup instruction plus a 5-instruction
wrap loop), engine 0, `.side_set 2`.

Pins: D0-D7 = pins 0-7, A8-A11 = pins 8-11, ALE = pin 12 (side bit 0),
/PSEN = pin 13 (side bit 1). Settings: CLKDIV 1, OUT_RIGHT, OUT_COUNT 12.

One fetch cycle, made entirely by the firmware:
1. `pull` with the bus idle (ALE low, /PSEN high).
2. `out pins, 12` with side ALE high: the address goes onto D0-D7/A8-A11 (2 ticks).
3. `pull` with side ALE low: the decoder samples the address on ALE's falling
   edge while the address is still on the bus, and the data word gets fetched.
4. `out pins, 8` with side /PSEN low: the data byte goes onto D0-D7 (3 ticks).
5. `nop` with side /PSEN high: the decoder samples the data on /PSEN's rising edge.

The first instruction, `mov pindirs, ~null`, sets the outputs for pins 0-11
(the uio pins 0-7 start out floating), so the host doesn't have to write
PIN_OE. ALE and /PSEN are always driven by side-set.

## Host

Besides setup, the host only pushes each (12-bit address, data byte) pair from
rng as two FIFO words. It computes nothing. With 24 fetches, the returned
texts are `f"{addr:04X}:{data:02X}"`.

## Manual notes / decisions

- When the engine starts, /PSEN rises from 0 to 1 once, before any ALE. The
  decoder ignores this because it waits for an ALE falling edge first
  (`started`), so I left it in rather than adding a PIN_SET.
- isa.md §3 "Pin writes" / programming.md don't say which side-set value bit
  goes to SIDE_BASE. I read `model.py` (`write_pins(..., side_base, sc, ...)`)
  and found that bit 0 is SIDE_BASE.
- isa.md §2 says `PC` is 6 bits, but the v5 notes make it 9 bits. That doesn't
  matter for a 6-word program.
- I left out the optional A12 channel and used 12-bit addresses (0x000-0xFFF),
  which is the 8048's normal external program space.
- The decoder has no timing requirements, so I chose CLKDIV 1 and short
  pulses for convenience, not to match the real 8048's timing.
