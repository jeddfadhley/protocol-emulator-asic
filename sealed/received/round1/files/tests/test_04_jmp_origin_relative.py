"""Relocated jump targets are relative to ORIGIN.

SPEC: isa.md 2.1 "Otherwise the instruction at `(ORIGIN + PC) mod 64` in the engine's own
      instruction memory executes."
CONFIDENCE: high
EXPECT: Program loaded at physical address 44; relative jump to 3 executes physical 47, skips poison instructions and sets X=23.
"""

PROGRAM = """
jmp target
set x, 1
set x, 2
target: set x, 23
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
    await load(bench, PROGRAM, origin=44)

    await bench.start(1)
    await bench.clocks(100)
    got=await bench.read(0x49)
    assert got==23, got
