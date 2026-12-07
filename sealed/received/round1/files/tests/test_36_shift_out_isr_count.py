"""OUT ISR sets the ISR count to n rather than adding to the old count.

SPEC: isa.md 3 OUT destinations "`6 ISR` (count becomes n)"
CONFIDENCE: high
EXPECT: IN X,16 gives count16; OUT ISR,4 sets count=4. PUSH IFFULL threshold5 must do nothing (RX level0); then IN 1 raises count5 and the next conditional PUSH succeeds (RX level1). The test does not assume how a narrow OUT zero-extends its result.
"""

PROGRAM = """
in x, 16
pull block
out isr, 4
push iffull noblock
in null, 1
push iffull noblock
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

async def step(bench):
    await bench.write(0x60,0x40)

async def test(bench):
    await load(bench, PROGRAM, shift=2|(5<<4))
    await bench.write(0x49,0xFFFF)
    await bench.write(0x4F,0xB)
    await bench.write(0x60,0x10)
    for _ in range(4): await step(bench)
    before=await bench.read(0x4D)
    for _ in range(2): await step(bench)
    after=await bench.read(0x4D)
    assert ((before>>8)&7,(after>>8)&7)==(0,1),(before,after)
