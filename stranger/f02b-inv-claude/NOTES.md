# f02b RATIOSTROBE: sender notes

## Claimed grade: **pass**

The host pushes only the message's values: the word count n, then the n
words (n + 1 FIFO writes per message; the limit is ceil(12n/8) + 4). The
firmware does everything else: H = n - 1, the octal digit split, CHECK
(rotl5/XOR from seed 0x5A3), STB toggling and slot timing, DAT pulse
position and width, framing (D = 4n + 5 slots) and the inter-frame gap.
`finish()` only reads (STATUS, PC0) until the engine is back at its idle
`pull`; it writes nothing.

## Programs

| File | Size |
|---|---|
| `ratiostrobe.pasm` (engine 0) | 74 instruction words (71 source instructions; 3 of them are `ljmp`, 2 words each). Spans pages 0-1 at origin 0. |

## How it works

- CLKDIV 1, so one tick = 2 clocks; every target time is even (600, 60,
  40, 2000) and so is exact. STB is the 1-bit side-set (pin 0), DAT is
  `set pins` (SET_BASE 1, pin 1). Pins 0-1 are set to outputs at 0 in
  `setup()`.
- A slot is 300 ticks: lead of 29 ticks, then 8 units of 30 ticks counted
  by X = 7..0. In each unit `skip x!=y` + `set pins, 1` raises DAT one tick
  after the unit starts only when X == Y = 7 - digit; DAT falls 20 ticks
  later unconditionally. So the DAT rise is exactly at 60 (k + 1) samples
  after the STB edge, width exactly 40, and every slot takes the same time
  whatever the digit. Odd slots (STB low) and even slots (STB high) are two
  copies of the code; a 4-digit value is odd, even, odd, even, looped by
  `jmp !osre` (PULL_THRESH = 12). The H slot is entered into the even copy.
- Digits come from the OSR holding the inverted value (`out y, 3` gives
  7 - d directly).
- CHECK uses the CRC unit as a 12-bit rotator: CRCPOLY = 0x0010 with the
  value left-justified (c << 4), so each `out null, 1` (CRC_OUT) is
  c = rotl1(c) XOR bit. Feeding 5 zeros + the 12 bits of a word gives
  rotl5(c) XOR w. For H (0..7) only 2 zeros + 3 bits are fed (12 rotations
  are the identity). The seed 0x5A30 lives in the CRC's high half `H`
  (`CRC_X`, written once in `setup()`) and is copied to `V` at every frame
  start with two `mov crc, crc swap`. CHECK digits are `mov osr, ~crc`.
- Word count lives in ISR (0xFFFF once CHECK is loaded). The word fetch and
  its 17 CRC feeds fit in the 60 dead ticks between an even slot's last
  unit and the next odd slot's first unit.
- Before a frame starts, the firmware waits for word 1 to be queued
  (`wake txdata` + `wait 1 flag 7`), so a slow host cannot stall slot 0.
  After e_D it idles about 2057 ticks (about 4114 samples) before it looks
  at the FIFO again. Adding the setup before the next e_0, every gap I
  measured was 4166 samples, against the spec's minimum of 2000.

## How I checked the waveform

- `decode.py`: my own strict decoder written from TASK.md only (all 8 error
  rules: idle levels at first/last sample, width 31..49, T 530..670, exactly
  one rise per slot ending inside it, the ratiometric digit rule with integer
  arithmetic, rises outside frames, gap >= 2000, CHECK, cut-off frames). It
  was checked against corrupted copies of a good trace: a moved pulse gives
  error 7 (CHECK), a 50-sample pulse gives error 2, a missing last STB edge
  gives error 8.
- `check.py`: runs `stranger/kit/run_tx.py f02b ... --trace` (the judge's
  runner and host-word rule) on the TASK.md example, an edge set ([0],
  [4095], 8x0, 8x4095, alternating, 1 to 3 words) and 12 random tests of 8
  to 16 messages of 1 to 8 words. All decode exactly, with no errors and
  the host rule OK. Measured: every T = 600, every width = 40, every digit
  offset 10d - (k+1)T = 0, gaps 4166.
- The example `[100, 4000]` gives STB edges at 0, 600, ... 7800 and DAT
  rises at 120, 660, 1320, 2100, 2700, 3480, 4020, 4500, 4860, 5760, 6060,
  7080, 7380, the same as the table in TASK.md.
- `slowhost.py`: the same with every host access slowed to 220 and to 600
  clocks (to stand in for SPI on the RTL), including 16 messages of 8 x
  4095: all pass, timing unchanged.

## Manual: what was hard, missing or unclear

- isa.md section 3 / programming.md "Syntax": with `.side_set 1` the delay
  field is only 4 bits (max 15), which with 600-sample slots forces a
  slower CLKDIV or more padding instructions. Stated, but easy to miss.
- isa.md 2.3 says only `OUT dst, 1` / `IN src, 1` feed the CRC; I relied on
  `out null, 1` feeding the bit it shifts out (confirmed in the model,
  `sw/pemu/model.py`, OUT). It is not said explicitly that `out null` (a
  discard) counts; I read "every completed `OUT dst, 1`" as including it.
- isa.md 2.3: `mov crc, crc swap` with `SHIFT.CRC32` = 0 - the text says H
  "holds" in 16-bit mode, so I used H as a constant store; this is implied
  rather than stated as an intended use.
- There is no XOR instruction; the manual does not suggest how to do
  arbitrary XOR/rotate. The CRC-as-rotator trick (poly = 1 at the bottom of
  a left-justified 12-bit register) was my own derivation from the CRC
  step formula in 2.3.
- "Program memory and pages": the program needed 74 words, so it crosses
  from page 0 into page 1; the assembler rejects a plain `jmp` across a page
  (good), and I used `ljmp` (one extra tick, counted).

## Decisions I was unsure about

- The host pushes n (the word count), not H = n - 1; the firmware
  subtracts 1. I consider n part of "the message's values" (its length).
  The firmware needs it before slot 0.
- Words are pushed as they are (masked to 12 bits on the host, which does
  not change any valid word). Word fetches during a frame rely on the host
  keeping the 4-deep TX FIFO fed (one word is needed every 2400 clocks);
  `bench.send()` polls STATUS (reads, not counted) and pushes as soon as
  there is room, which was ample even at 600 clocks per host access.
- Every DAT rise is placed exactly on the nominal position; no use is made
  of the tolerance.
