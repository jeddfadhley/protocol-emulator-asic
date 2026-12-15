"""MOV OSR resets count; PULL IFEMPTY uses the programmed count threshold.

SPEC: isa.md 3 MOV destinations; 3 PUSH / PULL "`7 OSR` (count = 0)"; "with if-empty, does nothing unless the OSR count is at least
      `PULL_THRESH`."
CONFIDENCE: high
EXPECT: MOV OSR,X sets 0x1234,count0; threshold=4 so first conditional PULL ignored. OUT Y,4 gives 4, then conditional PULL refills 0xABCD,count0. OUT X,4 gives D.
"""

PROGRAM = """
mov osr, x
pull ifempty block
out y, 4
pull ifempty block
out x, 4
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
    await load(bench, PROGRAM, shift=2|(4<<8))
    await bench.write(0x49,0x1234)
    await bench.write(0x4F,0xABCD)
    await bench.start(1)
    await bench.clocks(100)
    xy=[await bench.read(a) for a in (0x49,0x4A)]
    assert xy==[0xD,4],xy
