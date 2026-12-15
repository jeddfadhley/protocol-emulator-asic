# st7735 on PEMU

**Claimed grade: pass**

Judge's last output line: `st7735: PASS  (6792 clocks, decoder st7735)`

Only the stand-in judge was run. `sigrok-cli` is not installed in this sandbox
(`python3 -m pemu.sigrok_cli compare` fails with FileNotFoundError), so the
second judge, the real sigrok-cli, has not been run here.

## Programs

| Program | Instructions |
|---------|-------------:|
| `st7735_tx.pasm` | 6 |

One engine (engine 0), CLKDIV 1, SPI clock 12.5 MHz at 50 MHz (2 ticks per
CLK period, 18 ticks = 36 clocks per byte). Pins: CS# = 8, CLK = 9, MOSI = 10,
D/C = 11 (uo_out[0..3], always driven). Side-set (2 bits) drives CS# and CLK.
`out pins, 2` (out_count 2) sets D/C and the byte's MSB in one instruction;
the remaining 7 bits go out with `out pins, 1`. CS# is pulled low for each
byte and released between bytes.

## What the host does besides feeding data

- Sets CS# idle high with `PIN_SET` before starting the engine, as the
  example does.
- Packs each byte as `(dc << 15) | (byte << 7)`: this tells the firmware
  whether the byte is a command or a parameter. It is a framing step, not a
  computation the protocol needs.
- Sends one trailing NOP command (0x00) at the end. The decoder emits a
  command's "description" only when the next command byte arrives, so this
  flushes the last real command. The NOP's own description is never emitted,
  so it is not in the expected list.

## Test content

14 commands from rng. Each is equally likely to come from the ST7735 command
set or to be any byte from 0 to 255. Each has 0 to 6 random parameter bytes,
except command #7, which has 126 to 131 to exercise the decoder's 128-byte
"..." truncation. The checked class is `description`: known commands show
"NAME: text", and unknown ones show "Unknown command: XX. Data: ...". The
expected texts reproduce the ST7735 command names and descriptions inside
attempt.py, which does not read decoder/. I also ran 40 other seeds through
the same decode path (`.tmp/seeds.py`), and all 40 passed.

## Hard, missing or unclear in the manual

- isa.md §2.4/§3 ("OUT destinations", "Pin writes") do not say plainly which
  OSR bit becomes value bit 0 for a multi-bit `out` when shifting left. I
  assumed PIO-like behaviour, where the first bit out (OSR bit 15) is the
  value's MSB and so goes to the highest pin. The model (`data = src >> (16 - n)`)
  confirms this, so OSR bit 15 ends up on out_base+1 (D/C).
- The order of side-set bits (side value bit k → pin side_base + k) follows
  from "Pin writes" (n bits at base b, bit k → pin b+k), but the side-set
  section does not state it outright.
- Choosing the annotation class was my own decision. "description" carries
  the whole message, but the decoder emits it one command late, which is why
  the trailing NOP is there. "command"/"data" would not need it.
