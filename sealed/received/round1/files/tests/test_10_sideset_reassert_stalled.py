"""Side-set is reasserted on every stalled WAIT evaluation.

SPEC: isa.md 2.1 "**Side-set** pins are written on every tick on which the instruction is
      evaluated, including stalled ticks. They are not written during delay ticks."
CONFIDENCE: high
EXPECT: With WAIT flag 0 false (flag reset=0, waiting for 1), side=1 repeatedly drives pin8; a host clear must be overwritten by a later evaluation.
"""

PROGRAM = """
.side_set 1
wait 1 flag 0 side 1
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
    await bench.start(1)
    await bench.clocks(8)
    await bench.write(0x67,1<<8)
    await bench.clocks(8)
    assert bench.pins&(1<<8), hex(bench.pins)
    s=await bench.read(0x4D)
    assert s&0x800,hex(s)
