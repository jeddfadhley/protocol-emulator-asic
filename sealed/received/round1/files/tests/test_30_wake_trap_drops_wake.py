"""Timeout drops the armed WAKE condition before entering the handler.

SPEC: isa.md 2.5 "The
      armed condition is dropped when the next instruction completes or traps,
      and by restart"
CONFIDENCE: high
EXPECT: First WAIT times out with flag1 clear. Handler WAIT flag0 is stalled. Setting flag1 subsequently must not release it; PC remains at handler (2), STALLED set.
"""

PROGRAM = """
.trap handler
wake flag 1
wait 1 flag 0 timeout
handler: wait 1 flag 0
set x, 3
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
    await load(bench,PROGRAM,timeout=0)
    await bench.start(1)
    await bench.clocks(15)
    await bench.write(0x6C,2)
    await bench.clocks(15)
    s=await bench.read(0x4D)
    x=await bench.read(0x49)
    assert (s&0x181F,x)==(0x1802,0),(hex(s),x)
