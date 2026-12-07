# maple_bus on PEMU

**Claimed grade: pass**

Judge's last output line (`python3 stranger/judge.py maple_bus`):

    maple_bus: PASS  (66432 clocks, decoder maple_bus)

The real sigrok-cli is not installed here, so I could not run the second
judge (`--export` + `pemu.sigrok_cli compare`). The trace uses only clean
single-pin edges at least one tick (5 clocks) apart, so I expect the same
result there, but I have not checked it.

## Firmware

`maple_tx.pasm`: **42 instructions**, engine 0, CLKDIV 4. SDCKA = pin 8
(SET_BASE, SET_COUNT 1), SDCKB = pin 9 (OUT_BASE, OUT_COUNT 1).

- It reads the size byte N from the first word (`mov x, osr` / `out y, 8` /
  `mov osr, x`) and loops over 2N+2 words.
- Start pattern: SDCKA low, 4 SDCKB pulses, SDCKA high.
- Each bit pair: SDCKB = bit and SDCKA falls, then SDCKA = bit and SDCKB
  falls. Bits go MSB first.
- **Checksum on chip:** the XOR of all bytes is a CRC with polynomial
  x^8 + 1 (CRCPOLY = 0x0100, init 0, SHIFT.CRC_OUT). Every `out pins, 1` and
  `out x, 1` of a data bit feeds it, and `mov osr, crc` then sends the top
  8 bits.
- End pattern: SDCKB low, SDCKA falls twice, then both lines high.

## Host

The host does only setup and data feeding:
- It loads and configures the engine and sets both lines high (the idle
  level) with PIN_SET before starting.
- It pushes the frame bytes (size, source, destination, command, 4·size
  data bytes), two bytes per word, high byte first.

It computes no checksum, length or encoding.

## Testing beyond the judge

The judge's ANNOTATION is a single class name, but this decoder puts each
field in its own class (size/source/dest/command/data/checksum). I chose
**"data"**. A wrong checksum or length still fails the judge, because those
raise `checksum-error`/`size-error`.

To check the other classes, a local script compared all six of them and the
start/end counts over 40 seeds: all matched exactly, with no error
annotations and no "Frame error" texts (that decoder bug puts frame errors
in the `source` class, which the judge's name filter would not catch). I
also tested a size-255 frame (1,025 bytes) and a size-0 frame: both passed.

## Manual: what was hard or unclear

- isa.md §2.3 (CRC unit) never mentions a plain XOR, and the ISA has no XOR
  instruction. Getting an XOR checksum meant noticing that a CRC with
  polynomial x^8+1 is a byte-wise XOR. A sentence on this would help.
- isa.md §2.3 says `OUT dst, 1` feeds the CRC. I read that as "only
  1-bit OUTs", and used `out y, 8` to read the size without disturbing the
  checksum. The model agreed.
- isa.md §2.5 / programming.md: it is not stated that `out x, 1` leaves
  the bit in X[0] with the upper bits cleared. That is what `skip !xodd`
  relies on. Clarification 9 ("OUT zero-extends") confirms it.
- The decoder, not the manual, defines the byte order. I sent bytes in the
  order the decoder labels them (size first), not real Maple's 32-bit
  little-endian word order.
- Choices I made: N is drawn from 0-8 per frame, 6 frames per run, to keep
  traces short (the firmware handles 0-255). Timing is about 4-5 ticks
  (~0.5 µs) per bit. The decoder only looks at edges, so the exact timing
  does not matter to it.
