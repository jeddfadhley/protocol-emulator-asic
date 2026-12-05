"""CRC_IN advances the left-justified LFSR only for completed one-bit IN instructions.

SPEC: isa.md 2.3 "When `SHIFT.CRC_IN` is set, every completed `IN src, 1` feeds its bit."; "CRC = (CRC << 1) ^ (fb ? CRCPOLY : 0)"
CONFIDENCE: high
EXPECT: CRC-7 polynomial 0x1200, initial 0xA600. Feed bits 1,0,1,1,0,0,1,0,1; intervening IN X,4 must not feed CRC. Compute each step with the exact specified recurrence and 16-bit masking.
"""

PROGRAM = """
in x, 1
in x, 4
in null, 1
in x, 4
in x, 1
in x, 4
in x, 1
in x, 4
in null, 1
in x, 4
in null, 1
in x, 4
in x, 1
in x, 4
in null, 1
in x, 4
in x, 1
in x, 4
halt: jmp halt
"""

async def load(bench, source, *, engine=0, origin=0, clkdiv=0, pinmap=0, pincfg=0, shift=0, timeout=None):
    p = bench.assemble(source)
    base = 0x40 + 16 * engine
    await bench.load(engine, p.code, origin=origin)
    await bench.write(base + 0, clkdiv)
    await bench.write(base + 1, (origin // 4) | (p.wrap_bottom << 4) | (p.wrap_top << 10))
    await bench.write(base + 2, pinmap)
    await bench.write(base + 3, pincfg | (p.side_count << 7) | (int(p.side_pindir) << 9))
    await bench.write(base + 4, shift)
    if timeout is not None:
        await bench.write(base + 5, timeout)
        await bench.write(base + 6, p.trap)

async def test(bench):
    await load(bench,PROGRAM,shift=1<<12)
    await bench.write(0x47,0x1200)
    await bench.write(0x48,0xA600)
    await bench.write(0x49,1)
    await bench.start(1)
    await bench.clocks(60)
    expected=0xA600
    for bit in (1,0,1,1,0,0,1,0,1):
        fb=(expected>>15)^bit
        expected=((expected<<1)^(0x1200 if fb else 0))&0xFFFF
    got=await bench.read(0x48)
    assert got==expected,(hex(got),hex(expected))
