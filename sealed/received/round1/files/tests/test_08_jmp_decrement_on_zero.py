"""JMP X-- and Y-- decrement even when their branch is not taken.

SPEC: isa.md 3 JMP conditions "X != 0 (X is decremented either way)"; "Y != 0 (Y is decremented either way)"
CONFIDENCE: high
EXPECT: Starting X=Y=0, both conditions are false but both counters wrap to 0xFFFF; poison branch is never reached.
"""

PROGRAM = """
jmp x--, bad
jmp y--, bad
halt: jmp halt
bad: set x, 1
set y, 1
jmp halt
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

    await bench.start(1)
    await bench.clocks(100)
    xy=[await bench.read(a) for a in (0x49,0x4A)]
    assert xy==[65535,65535],xy
