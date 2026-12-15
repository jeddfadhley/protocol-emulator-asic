# EM4100 tag on Chronium: notes

## Claimed grade: **pass**

The host only splits the message's fields into three 16-bit TX FIFO words:
`customer`, `id >> 16`, `id & 0xFFFF` (3 writes per message, limit 9).
`finish()` writes one word, `FLAG_SET` = 1 (flag 0 means "no more messages"), and then only reads
`FLAGS` until the firmware raises flag 1. The firmware makes everything else: the header,
row parities, column parities, the stop bit, Manchester coding and all timing.

## Files and instruction counts

| File | What it is |
|---|---|
| `em4100.pasm` | the firmware, engine 0: **308 instruction words** (one program, pages 0-4, origin 0) |
| `gen_em4100.py` | the generator that writes `em4100.pasm` (the frame is fully unrolled, and every half bit is padded to exactly 32 ticks) |
| `handin.py` | host: setup / send / finish |
| `check_em4100.py` | my checker: it decodes a `run_handin.py` trace and checks it against TASK.md |

## How the firmware works

- `CLKDIV` = 399, so 1 tick = 400 clocks = 8 µs, which is one 125 kHz carrier period. A half bit is
  32 ticks (12,800 clocks) and a bit is 64 ticks (25,600 clocks), both exact. So the grid has no
  rounding and no drift.
- Pin 8 is the only pin: `OUT_BASE` = `SET_BASE` = 8, with counts of 1. A data bit is in X:
  `mov pins, x` gives the first half and `mov pins, ~x` gives the second.
- **Row parity:** for each data bit, `skip !xodd` + `mov y, ~y` toggles Y. Both outcomes take the
  same time. The parity bit is `mov x, y`.
- **Column parity:** the CRC unit, with `CRCPOLY` = 0x1000 and `CRC_OUT` set. Every `out x, 1` (the
  40 data bits only; parity bits go through `mov`) feeds a 4-bit cyclic XOR register in
  `CRC[15:12]`. After 40 bits it holds column 1 to 4 from MSB down. `mov osr, crc` followed by 4×
  `out x, 1` sends them. `mov crc, null` clears it at the start of each frame.
- **Data:** at frame start, `pull` then `out null, 8` keeps the customer byte. Rows 1-2 come from it.
  An explicit `pull` in the row 2 parity bit and another in the row 6 parity bit fetch the two
  `id` halves.
- **Startup:** `set pins, 1` and then 288 ticks (1.125 bit) of high before the idle loop. Every
  frame's first bit cell starts at least one bit after the rise.
- **Idle loop** (line high): it checks flag 0 first and then `txdata`. If the flag is set, it
  still sends any queued message first. When nothing is queued it holds high for one more bit,
  sets the pin low, raises flag 1 and stops in `jmp halt`.
- **Frames:** the host pushes ahead (up to 4 FIFO words, and it polls `STATUS` with free reads for
  space), so frames go back to back. Each gap is about 6 ticks (2,400 clocks) of idle high, as a
  real tag repeating its code.

## How I checked the waveform

I ran `stranger/kit/run_handin.py em4100 MSGS.json --trace` on the reference model, then
`check_em4100.py`. The checker builds the expected 64 bits directly from the TASK.md text (header,
ten rows MSB first plus even parity, column parity, stop bit 0). From those bits it builds the
ideal Manchester edge list: bit 1 = high then low, frame grid from the frame's first edge. Then it
checks:

- the line is low at clock 0 and the first transition is a rise;
- idle before the first cell is at least 25,600 clocks;
- every frame edge has the right level and is within ±200 clocks of its ideal place;
- frames do not overlap;
- after the last frame there is exactly one fall and nothing after it.

Runs (all printed `OK`, worst edge error **0 clocks**, host rule OK):

- 4 messages: `{0x7F, 0x12345678}`, `{0, 0}`, `{0xFF, 0xFFFFFFFF}`, `{0xA5, 0xAAAAAAAA}`;
- 1 message, `{0x01, 0x80000001}`;
- 4 random messages.

As a negative control, decoding the trace of one message set against another reports errors.
Idle before the first frame was 116,800 clocks. The final fall comes 104,800 clocks after the last
stop bit. I could not run on the RTL here; the manual says the model matches it on every clock.

## Hard, missing or unclear in the manual, and what I decided

- **TASK.md, the final fall:** TASK.md says the line goes low "after the last frame's stop bit" but
  not when. I decided to hold it high for one bit time (as an inter-frame gap) and then fall, so the
  fall is clearly separate from the stop bit's own edges.
- **No "wait until the FIFO has n words" condition (isa.md 2.5):** the conditions offer only
  `txdata` (at least one word). A frame starts when the first word is there. The later words are
  needed 17 and 33 bits later, and the host pushes them within a few hundred clocks. If they were
  ever late, the `pull` would stall and break the timing. I judged that impossible with this host.
- **isa.md "2.3 CRC unit":** it says only `OUT dst, 1` feeds the CRC, so I relied on `out null, 8`
  not feeding it. I confirmed this in `sw/pemu/model.py` (`n == 1`).
- **programming.md "Syntax":** the assembler has no macros or repeat, so I wrote a Python generator
  for the unrolled 308-word program.
- **Long programs (isa.md "Program memory and pages"):** the program crosses pages by running on
  from one page into the next, and goes back to `idle` with `ljmp`. `config_writes` sets the 9-bit
  wrap through `TRAP`. The last instruction is an unconditional jump, so wrap never matters.
- **End-of-transmission signalling:** TASK.md allows finish() 4 writes but does not say how.
  I used a host `FLAG_SET` (not a pin register). Flag 0 is tested before `txdata`, so a message
  pushed just before the flag is never dropped.
- **isa.md "Register map", `STATUS`:** the TX level field is 3 bits, so it can show 4 (full).
