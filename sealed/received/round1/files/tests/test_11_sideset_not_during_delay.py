"""Side-set must not reassert during delay ticks.

SPEC: isa.md 2.1 "They are not written during delay ticks."
CONFIDENCE: medium (assumes simultaneous divider-zero restart gives aligned first ticks; both engines share the clock and restart pulse)
EXPECT: Engine0 writes high at its first tick with delay 7, next reasserts high 8 ticks later. Engine1 waits two ticks then writes low; high must be restored at tick 8, not tick 3.
"""

PROGRAM = """
.side_set 1
nop side 1 [7]
"""

OTHER = """
nop [1]
set pins, 0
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
    await load(bench,PROGRAM,pinmap=8<<8)
    await load(bench,OTHER,engine=1,pinmap=8<<4,pincfg=1<<4)
    rec=bench.record()
    await bench.clocks(2)
    await bench.start(3)
    await bench.clocks(30)
    edges=rec.edges(8)
    assert len(edges)==3 and [lv for _,lv in edges]==[1,0,1],edges
    assert [t-edges[0][0] for t,_ in edges]==[0,2,8],edges
