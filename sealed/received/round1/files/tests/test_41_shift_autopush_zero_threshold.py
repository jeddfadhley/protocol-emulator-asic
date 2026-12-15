"""Autopush threshold zero means 16, not zero.

SPEC: isa.md 2.4 "A threshold field of 0 means 16."
CONFIDENCE: high
EXPECT: Two IN instructions 15 bits then 1 bit from X=0x5555 -> (0x5555<<1)|1=0xAAAB. Exactly one RX word is produced.
"""

PROGRAM = """
in x, 15
in x, 1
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
    await load(bench, PROGRAM, shift=4)
    await bench.write(0x49,0x5555)
    await bench.start(1)
    await bench.clocks(100)
    s=await bench.read(0x4D)
    v=await bench.read(0x4F)
    assert ((s>>8)&7,v)==(1,0xAAAB),(s,v)
