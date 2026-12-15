"""Delay 31 at CLKDIV=6 consumes exactly 224 clocks.

SPEC: isa.md 2.1 "With `CLKDIV = N`, a tick happens every
      N+1 clocks."; "So every instruction takes exactly `1 + delay` ticks, plus any stall ticks."
CONFIDENCE: high
EXPECT: SET high with delay 31 lasts (31+1)*7=224 clocks; SET low with delay 0 lasts 7 clocks, with a free wrap.
"""

PROGRAM = """
set pins, 1 [31]
set pins, 0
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
    await load(bench, PROGRAM, clkdiv=6, pinmap=8<<4, pincfg=1<<4)
    rec = bench.record()
    await bench.clocks(2)
    await bench.start(1)
    await bench.clocks(1000)
    edges = rec.edges(8)
    gaps = [(b[0]-a[0], a[1]) for a,b in zip(edges,edges[1:])]
    assert len(gaps)>=4 and all(dt == (224 if level else 7) for dt,level in gaps), edges
