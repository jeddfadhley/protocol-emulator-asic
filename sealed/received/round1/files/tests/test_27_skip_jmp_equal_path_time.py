"""A skipped JMP and executed JMP take the same ticks to the next instruction.

SPEC: isa.md 2.5 "`skip` + `jmp` is a conditional jump on
      any condition, and both outcomes reach their next instruction after the
      same number of ticks."
CONFIDENCE: high
EXPECT: SET high, SKIP, JMP delay 4, then either target or fall-through SET low: marker gap 1+1+5=7 ticks. Both paths produce distinct X values.
"""

PROGRAM = """
set pins, 1
skip flag 0
jmp target [4]
set pins, 0
set x, 11
halt: jmp halt
target: set pins, 0
set x, 22
jmp halt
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
    await load(bench,PROGRAM,pinmap=8<<4,pincfg=1<<4)
    for flag,expected in ((0,22),(1,11)):
        await bench.stop()
        await bench.write(0x61,flag)
        await bench.write(0x67,256)
        rec=bench.record()
        await bench.clocks(2)
        await bench.start(1)
        await bench.clocks(30)
        rec.stop()
        e=rec.edges(8)
        x=await bench.read(0x49)
        assert len(e)==2 and e[1][0]-e[0][0]==7 and x==expected,(flag,e,x)
