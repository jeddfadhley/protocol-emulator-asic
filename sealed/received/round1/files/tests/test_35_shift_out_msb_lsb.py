"""Default OUT extracts most significant bits, shifting OSR left.

SPEC: isa.md 2.4 "`OUT` takes bits from `OSR`, by default from bit 15 (shift left)."
CONFIDENCE: high
EXPECT: OSR=0xB36A, OUT X,4 -> B, OUT Y,5 -> 6, remaining OSR = (0xB36A<<9)&0xFFFF = 0xD400.
"""

PROGRAM = """
pull block
out x, 4
out y, 5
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
    await load(bench, PROGRAM)
    await bench.write(0x4F,0xB36A)
    await bench.start(1)
    await bench.clocks(100)
    got=[await bench.read(a) for a in (0x49,0x4A,0x4C)]
    assert got==[0xB,6,0xD400],got
