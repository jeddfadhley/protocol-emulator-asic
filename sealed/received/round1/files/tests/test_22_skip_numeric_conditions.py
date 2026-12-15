"""Numeric SKIP conditions and their negations use unsigned comparison and individual bits.

SPEC: isa.md 2.5 Conditions "`skip` and `wake` take a 5-bit condition code: bit 4 negates
      it, bits 3-0 select it."; "X < Y, unsigned (`x>=y` is its negation)"; "X bit 15 is 1 (X is negative, as a signed number)"; "X bit 0 is 1"
CONFIDENCE: high
EXPECT: For X=0x8001,Y=2, conds x<y,x==y,xneg,xodd = F,F,T,T. Each pair sets even flag on false, odd on true, yielding 0xA5. A second run X=Y=2 gives F,T,F,F -> 0x59; third X=1,Y=2 -> T,F,F,T -> 0x96.
"""

PROGRAM = """
skip x<y
set flag, 0
skip x>=y
set flag, 1
skip x==y
set flag, 2
skip x!=y
set flag, 3
skip xneg
set flag, 4
skip !xneg
set flag, 5
skip xodd
set flag, 6
skip !xodd
set flag, 7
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
    results=[]
    for x,y in ((0x8001,2),(2,2),(1,2)):
        await bench.stop()
        await bench.write(0x61,0)
        await bench.write(0x49,x)
        await bench.write(0x4A,y)
        await bench.start(1)
        await bench.clocks(40)
        results.append(await bench.read(0x61))
    assert results==[0xA5,0x59,0x96],results
