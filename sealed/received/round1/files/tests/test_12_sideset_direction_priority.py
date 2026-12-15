"""SIDE_PINDIR overrides an instruction direction write.

SPEC: isa.md 1; 3 Pin writes "Open-drain behaviour (I2C) is done by keeping
      `PIN_OUT` at 0 and toggling `PIN_OE`."; "Within one engine, side-set wins over the instruction's own pin write."
CONFIDENCE: high
EXPECT: On released pin0 with PIN_OUT=0, side=1 overrides SET PINDIRS,0 and pulls low; next side=0 overrides SET PINDIRS,1 and releases high.
"""

PROGRAM = """
.side_set 1 pindirs
set pindirs, 0 side 1 [2]
set pindirs, 1 side 0 [2]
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
    await load(bench,PROGRAM,pincfg=1<<4)
    rec=bench.record()
    await bench.clocks(2)
    await bench.start(1)
    await bench.clocks(40)
    edges=rec.edges(0)
    assert len(edges)>=6 and all(b[0]-a[0]==3 for a,b in zip(edges,edges[1:])),edges
