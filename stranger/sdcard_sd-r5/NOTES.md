# sdcard_sd hand-in notes

## Claimed grade: pass

The host only pushes the message's fields: three TX-FIFO words per message:
`cmd`, `arg[31:16]`, `arg[15:0]` (3 writes, limit 9). `finish()` writes nothing:
it only reads STATUS/FLAGS. The firmware does everything else: CLK, the start
and transmission bits, the CRC7 (from the CRC unit, CRCPOLY 0x1200), the end bit,
releasing CMD, the response window and the trailing cycles.

## Programs

- `sd_cmd_host.pasm`: **40 instructions**, engine 0, CLKDIV 67, side-set 1 (CLK, pin 8),
  OUT/SET base pin 0 (CMD), autopull at 16, CRC_OUT.

How it works: every instruction takes exactly one tick (68 clocks), and the side-set
value alternates 0/1 on every path through the program. That makes CLK a square wave
with a period of 136 clocks (2.72 us, 367.6 kHz). CMD is written only by side-0
instructions, so it changes in the clock where CLK falls and stays still for
68 clocks on each side of every rising edge.
- Power-up: 495 CLK cycles with CMD released (high), about 1.35 ms, before the
  first command can start.
- Idle: CLK keeps running and `skip txdata` polls for a command.
- Token: the CRC is preloaded with 0x1200, which is the CRC7 state after the bits "0","1"
  (computed on chip as `9 << 9` in the ISR). The start bit is sent by enabling OE with the
  data bit already 0. The transmission bit comes from `set pins, 1`. The 6 index
  bits and 32 argument bits come from `out pins, 1`, which feeds the CRC. Then
  `mov osr, crc` sends the 7 CRC bits, and `set pins, 1` sends the end bit.
- After the end bit, CMD is released at the next falling edge. CLK then runs for
  another 248 cycles, which covers N_CR ≤ 64, a 136-bit R2, N_RC ≥ 8 and some
  margin. The firmware then sets flag 0 (finish() waits for that flag and an empty
  TX FIFO) and goes back to idle. Each message takes about 300 CLK cycles
  (about 41k chip clocks).

## How I checked the waveform

- `check_sd.py`: runs handin.py through `r5common.run` (the same host-word rule as
  the judge) on ModelBench with my own SD card model on pin 0.
  - The card model samples CMD on rising CLK and checks the start, transmission and
    end bits and the CRC7. It answers only where TASK.md says it does, with the
    right length (R2 136 bits, others 48). N_CR is random in 2..64 (exactly 5 for
    CMD2), and the card changes CMD 1–2 clocks after a falling edge.
  - The decoder then reads the recording at every rising edge and checks:
    - each token bit for bit against an independently computed token;
    - the CLK period is at least 125 clocks;
    - CMD never changes in a clock where CLK rises;
    - at least 74 high cycles and at least 50,000 clocks before the first start bit;
    - N_CR is within 2..64;
    - N_RC/N_CC is at least 8;
    - at least 8 trailing cycles.
  - Seeds 1–5 with 15 random messages each (cmds 0, 2, 3, 7, 8, 9, 10, including
    wrong RCA and bad CMD8 patterns, so there is no answer for those) all pass.
- I checked my CRC7 function against the well-known tokens: CMD0 → 0x95,
  CMD8(0x1AA) → 0x87, CMD55 → 0x65, CMD17 → 0x55.
- `check_trace.py` checks a `run_handin.py --trace` file (that runner has no card).
  The official runner's trace for CMD0 and CMD8(0x1AA) passes.

## Hard, missing or unclear in the manual, and what I decided

- isa.md 2.4 "Autopull" says the refill happens "before an OUT". I relied on that
  meaning only an OUT triggers it, with no background refill as on RP2040 PIO. That
  is why the program empties the OSR (`out null, 9`) after the CRC bits so the next
  command's first OUT pulls. The model confirms this behaviour.
- isa.md 2.3: it does not say outright whether `OUT n>1` feeds the CRC. The text
  says "every completed `OUT dst, 1`", so I used `out null, 10`/`out null, 9` on the
  assumption that they do not feed it. The model confirms the CRC is correct.
- programming.md names `sd_cmd.pasm`, which is not present. I wrote everything
  from isa.md.
- Decision: I wait a fixed 248 cycles after each command instead of detecting
  the response. This is simple and robust to random N_CR and to responses that
  never come. The cost is speed: the next command starts up to about 200 cycles
  later than it would have to.
- Decision: the host drives CMD push-pull during the 48-bit token and releases it
  at the falling edge right after the end bit's rising edge. That is before the
  card's earliest start bit (N_CR ≥ 2).
- Decision: CLK runs all the time, including while idle. Pauses would be allowed,
  but a free-running clock makes the power-up cycles and N_RC simple.
- On the RTL, the SPI host is slower. If a FIFO word arrived late, the autopull
  would stall with CLK held at its current level and CMD steady. That is a pause,
  which TASK.md allows. With the 4-word FIFO and about 1000 clocks before the
  second word is needed, I don't expect it to happen.
