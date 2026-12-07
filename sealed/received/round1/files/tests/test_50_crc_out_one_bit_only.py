"""CRC_OUT feeds the actual shifted-out bit and ignores multi-bit OUT.

SPEC: isa.md 2.3; 2.4 "When
      `SHIFT.CRC_OUT` is set, every completed `OUT dst, 1` feeds its bit."; "`OUT` takes bits from `OSR`, by default from bit 15 (shift left)."
CONFIDENCE: high
EXPECT: OSR=0xD2C0 (1101001011000000); skip first three bits via OUT NULL,3. Then six single-bit OUTs feed bits 1,0,0,1,0,1. CRC-16/CCITT initial FFFF, polynomial1021; apply recurrence for only those six bits.
"""

PROGRAM = """
pull block
out null, 3
out null, 1
out null, 1
out null, 1
out null, 1
out null, 1
out null, 1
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
    await load(bench,PROGRAM,shift=1<<13)
    await bench.write(0x47,0x1021)
    await bench.write(0x48,0xFFFF)
    await bench.write(0x4F,0xD2C0)
    await bench.start(1)
    await bench.clocks(50)
    expected=0xFFFF
    for bit in (1,0,0,1,0,1):
        fb=(expected>>15)^bit
        expected=((expected<<1)^(0x1021 if fb else 0))&0xFFFF
    got=await bench.read(0x48)
    assert got==expected,(hex(got),hex(expected))
