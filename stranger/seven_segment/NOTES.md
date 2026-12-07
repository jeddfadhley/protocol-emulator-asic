# seven_segment on PEMU

**Claimed grade: pass**

Judge's last output line (`python3 stranger/judge.py seven_segment`):

    seven_segment: PASS  (2187 clocks, decoder seven_segment)

I also ran it with 30 other rng seeds (the judge's `random.Random` was patched in a
scratch script outside this directory): 30/30 PASS. The second judge could not
be run here: `sigrok-cli` is not installed on this machine (`--export` worked;
`python3 -m pemu.sigrok_cli compare` failed with FileNotFoundError: sigrok-cli).

## Design

- `seg7_hex.pasm` is **62 instructions** (one engine, engine 0, CLKDIV 0).
- Segments A..G sit on pins 7..13 (A = uio[7], B..G = uo_out[0..5]),
  common cathode (1 = lit). `OUT_BASE = 7`, `OUT_COUNT = 7`.
- Each TX FIFO word is one hex digit 0-15. The firmware maps it to segments
  itself: `mov pc, x` into a 16-entry table of 3-word entries
  (`set x, seg[6:5]` / `set y, seg[4:0]` / `jmp show`). It then builds the
  7-bit pattern in the ISR (`in x, 2` then `in y, 5`) and writes all seven pins
  with one `mov pins, isr`, so every change happens on a single clock.
- Between digits it shows "A only" (`set x, 1` / `mov pins, x`). The decoder has
  no glyph for that pattern, so it shows nothing. This keeps two equal digits
  in a row as two changes, and it closes the last digit. The decoder only
  emits a digit when the pins change *away* from it.
- Expected texts are the decoder's names for the hex glyphs: `0-9 A b C d E F`.

## What the host does besides feeding data

- Sets the idle level: `PIN_SET` bit 7, then `PIN_OE` bit 7, so the display
  starts at "A only" (unknown). That way no blank `' '` annotation appears for
  the power-up state. Pin 7 is released at reset, and a released uio pin reads
  high, so A is already 1 at trace sample 0, and B..G (uo pins) reset to 0.
- No checksum or encoding on the host. The digit-to-segment font is in the
  firmware.

## Decisions and doubts

- **Message alphabet.** I chose hex digits (16 glyphs) as the messages, since
  a 7-segment display is mostly used for digits. The decoder knows ~60
  patterns. Showing arbitrary characters would mean the host sending raw
  segment patterns (the firmware would then only be a latch), or a bigger table
  than 64 words allows. With 3-word entries, 16 glyphs plus 14 words of code is
  already 62/64 words.
- **Atomicity.** The decoder emits an annotation on *every* pin change, using the
  previous pins. A pattern written over several clocks would emit stray
  glyphs. I first thought of SET (5 bits) plus side-set (2 bits) in one
  instruction, but side-set is written on every evaluated instruction and has
  no "optional" bit (isa.md 2.1 / section 3). So I built the value in the ISR and
  used a single `mov pins`.
- **DP channel** not used (optional in the decoder).

## Manual notes (hard / unclear)

- isa.md section 1 / `PIN_OE`: the manual says a released pin reads as
  pulled up only *in loopback*. What the outside wire (and so the trace) shows for
  a released uio pin is not stated for normal mode. I read it from
  `sw/pemu/periph.py:resolve` (released = 1) and relied on it for the idle
  pattern.
- isa.md section 3, MOV PC: "takes the low 6 bits of their value". It does not
  say that the value is relative to ORIGIN (PC is described as relative in
  section 2, so I assumed relative, with origin 0 anyway).
- The assembler's `set` takes no label as operand, so the table address is a
  `.define TBL 8`. attempt.py asserts that it matches the `table` label.
- isa.md does not document the assembler syntax (`.define`, `.wrap`, the
  `mov x, x + y` form, `side`). I learned it from `sw/pemu/asm.py` and the
  example programs.
