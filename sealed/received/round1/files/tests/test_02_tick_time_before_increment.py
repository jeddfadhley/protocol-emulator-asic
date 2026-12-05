"""TIME reads the pre-increment tick counter, including delay ticks.

SPEC: isa.md 2.1 "`TIME` increments on every tick. An instruction that reads `TIME` sees the
      value from before its own tick's increment."
CONFIDENCE: high
EXPECT: After restart, MOV X sees 0; its delay 7 consumes seven more ticks, MOV Y sees 8, and IN TIME sees 9.
"""

PROGRAM = """
mov x, time [7]
mov y, time
in time, 16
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

    await bench.start(1)
    await bench.clocks(100)
    got = [await bench.read(a) for a in (0x49,0x4A,0x4B)]
    assert got == [0,8,9], got
