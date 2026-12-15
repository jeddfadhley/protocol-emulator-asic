"""MOV ISR resets count without clearing the written value.

SPEC: isa.md 3 MOV destinations "`6 ISR` (count = 0)"
CONFIDENCE: high
EXPECT: After IN 16, MOV ISR,Y replaces it with 0x1234 and resets count. PUSH IFFULL (threshold 1) does nothing; IN NULL,1 shifts to 0x2468 then push succeeds.
"""

PROGRAM = """
in x, 16
mov isr, y
push iffull block
in null, 1
push iffull block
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
    await load(bench, PROGRAM, shift=1<<4)
    await bench.write(0x4A,0x1234)
    await bench.start(1)
    await bench.clocks(100)
    s=await bench.read(0x4D)
    got=await bench.read(0x4F)
    assert ((s>>8)&7,got)==(1,0x2468),(s,got)
