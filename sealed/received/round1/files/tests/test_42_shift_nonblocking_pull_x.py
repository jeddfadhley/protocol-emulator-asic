"""Nonblocking PULL from empty TX uses X and clears the OSR count.

SPEC: isa.md 3 PUSH / PULL "If the TX FIFO is empty it stalls when blocking; otherwise
      `OSR = X`. The OSR count is cleared."
CONFIDENCE: high
EXPECT: With X=0xCAFE, empty PULL NOBLOCK loads OSR and resets count. Subsequent PULL IFEMPTY BLOCK with default threshold16 does nothing, OUT Y,16 returns CAFE.
"""

PROGRAM = """
pull noblock
pull ifempty block
out y, 16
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
    await bench.write(0x49,0xCAFE)
    await bench.start(1)
    await bench.clocks(100)
    y=await bench.read(0x4A)
    assert y==0xCAFE,hex(y)
