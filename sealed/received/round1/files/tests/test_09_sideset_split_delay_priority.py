"""Three side-set bits leave two delay bits and override overlapping SET.

SPEC: isa.md 3; 2.1 "The top `SIDE_COUNT` bits of [12:8] are the side-set value. The rest are the
      delay (0-31 with no side-set)."; "Within one engine, side-set wins over the instruction's own pin write."
CONFIDENCE: high
EXPECT: Side=7 with delay 3 drives pins8-10 high for four ticks, then side=0 with delay 1 drives them low for two ticks, despite opposing SET writes.
"""

PROGRAM = """
.side_set 3
set pins, 0 side 7 [3]
set pins, 7 side 0 [1]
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
    await load(bench,PROGRAM,pinmap=(8<<4)|(8<<8),pincfg=3<<4)
    rec=bench.record()
    await bench.clocks(2)
    await bench.start(1)
    await bench.clocks(60)
    for pin in (8,9,10):
        edges=rec.edges(pin)
        gaps=[(b[0]-a[0],a[1]) for a,b in zip(edges,edges[1:])]
        assert len(gaps)>=5 and all(dt==(4 if lv else 2) for dt,lv in gaps),(pin,edges)
