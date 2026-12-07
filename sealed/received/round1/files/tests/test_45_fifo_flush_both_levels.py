"""FLUSH empties both FIFOs, including when engine is disabled.

SPEC: isa.md 4 register map "**Flush** empties both FIFOs of an engine."
CONFIDENCE: high
EXPECT: Preload TX 3 words; step one PUSH to create one RX word. Status levels3 and1. FLUSH0 bit8 with EN=0 empties both; RX read returns0.
"""

PROGRAM = """
push block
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
    await load(bench,PROGRAM)
    await bench.write(0x60,0x10)
    await bench.write_burst(0x4F,[1,2,3])
    await step(bench)
    s=await bench.read(0x4D)
    assert ((s>>5)&7,(s>>8)&7)==(3,1),hex(s)
    await bench.write(0x60,0x100)
    s=await bench.read(0x4D); v=await bench.read(0x4F)
    assert (s&0x7E0,v)==(0,0),(s,v)
