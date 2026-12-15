"""DIFF overrides other writes to the paired pin, copies direction, and copies the late flag.

SPEC: isa.md 1 Differential pairs; Half-clock timing "The mirrored write replaces any other write by that engine to
      `OUT_BASE + 1` in the same tick."; "the value inverted, the direction the
      same."; "the `DIFF` mirror copies the late flag."
CONFIDENCE: high
EXPECT: OUT_BASE=0, OUT_COUNT=2. MOV PINDIRS with X=1 writes directions 01 but mirror sets both -> OE=3. Late MOV pins X=3 attempts 11 but mirror forces bit1=0 -> OUT=1, LATE=3. Later ordinary SET pins,0 writes 00 but mirror forces 10, clears both late flags.
"""

PROGRAM = """
mov pindirs, x
mov pins, x late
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

async def step(bench, engine=0, loopback=False):
    await bench.write(0x60, (1 << (6 + engine)) | (int(loopback) << 2))

async def test(bench):
    await load(bench,PROGRAM,pincfg=2|(2<<4)|(1<<10))
    await bench.write(0x60,0x10)
    await bench.write(0x49,1)
    await step(bench)
    oe=await bench.read(0x64)
    await bench.write(0x49,3)
    await step(bench)
    a=(await bench.read(0x63),await bench.read(0x6F))
    await step(bench)
    b=(await bench.read(0x63),await bench.read(0x6F))
    assert (oe,a,b)==(3,(1,3),(2,0)),(oe,a,b)
