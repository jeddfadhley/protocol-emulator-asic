"""Disabled-engine RESTART resets the execution state and preserves scratch registers, CRC, configuration, and DMA.

SPEC: isa.md 4 register map "**Restart** resets PC, the delay counter, ISR, OSR (count 16, empty), the
      timeout counter, the edge-armed bit and recorded level, the armed WAKE
      condition, a pending SKIP cancel, TIME and the clock divider. It does not affect the DMA channels. It keeps X, Y,
      CRC and the configuration."
CONFIDENCE: high
EXPECT: Step MOV ISR,X, MOV OSR,Y, then SKIP !flag0 arms cancel. Restart while disabled with RX DMA waiting (COUNT=3, DIR=1); expect PC/TIME/ISR=0, X=0x1234,Y=0xABCD,CRC=0xBEEF,SHIFT=2, DMA unchanged. Step after restart executes first MOV normally, demonstrating cancel cleared.
"""

PROGRAM = """
mov isr, x
mov osr, y
skip !flag 0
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
    await load(bench,PROGRAM,shift=2)
    await bench.write(0x60,0x10)
    await bench.write(0x49,0x1234)
    await bench.write(0x4A,0xABCD)
    await bench.write(0x48,0xBEEF)
    await bench.write(0x6A,0x8000|(3<<7)|17)
    for _ in range(3): await step(bench)
    await bench.write(0x60,0x10)
    vals=[await bench.read(a) for a in (0x4D,0x4E,0x4B,0x49,0x4A,0x48,0x44,0x6A)]
    vals[0]&=0x801F
    assert vals==[0,0,0,0x1234,0xABCD,0xBEEF,2,0x8191],vals
    await step(bench)
    got=(await bench.read(0x4B),await bench.read(0x4E))
    assert got==(0x1234,1),got
