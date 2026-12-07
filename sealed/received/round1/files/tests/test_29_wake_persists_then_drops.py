"""WAKE persists on stalled WAIT and is dropped on completion.

SPEC: isa.md 2.5 "The
      armed condition is dropped when the next instruction completes or traps,
      and by restart; a stalled WAIT keeps it."
CONFIDENCE: high
EXPECT: WAKE flag1, WAIT flag0, then second WAIT flag0. After flag1 set, first WAIT completes and second stalls despite flag1 remaining high. X=5, Y=0.
"""

PROGRAM = """
wake flag 1
wait 1 flag 0
set x, 5
wait 1 flag 0
set y, 7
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
    await load(bench,PROGRAM)
    await bench.start(1)
    await bench.clocks(30)
    before=await bench.read(0x49)
    assert before==0,before
    await bench.write(0x6C,2)
    await bench.clocks(30)
    got=(await bench.read(0x49),await bench.read(0x4A),await bench.read(0x4D)&0x81F)
    assert got==(5,0,0x803),got
