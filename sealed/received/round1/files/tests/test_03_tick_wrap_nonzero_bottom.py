"""Nonzero WRAP_BOTTOM repeats without an extra tick.

SPEC: isa.md 2.1 "if the instruction does not jump and `PC == WRAP_TOP`, the next PC
      is `WRAP_BOTTOM`. Otherwise it is `PC + 1` (mod 64). Wrapping costs no cycles."
CONFIDENCE: high
EXPECT: Initial NOP runs once; loop high lasts 3 ticks and low lasts 5 ticks; at divider 2 these are 9 and 15 clocks.
"""

PROGRAM = """
nop
.wrap_target
set pins, 1 [2]
set pins, 0 [4]
.wrap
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
    await load(bench, PROGRAM, clkdiv=2, pinmap=8<<4, pincfg=1<<4)
    rec=bench.record()
    await bench.clocks(2)
    await bench.start(1)
    await bench.clocks(150)
    edges=rec.edges(8)
    gaps=[(b[0]-a[0],a[1]) for a,b in zip(edges,edges[1:])]
    assert len(gaps)>=6 and all(dt==(9 if lv else 15) for dt,lv in gaps), edges
