"""IN uses low source bits and inserts at the selected end of the ISR.

SPEC: isa.md 2.4; 3 Sources "`IN` shifts bits into `ISR`, by default MSB-first (shift left, new bits at
      bit 0). `SHIFT.IN_RIGHT` shifts right instead (new bits enter at bit 15)."; "`IN` uses the low n bits."
CONFIDENCE: high
EXPECT: IN RIGHT: X=0xA5D3 low nibble 3 inserted into top nibble -> 0x3000; Y=0xBEEF low nibble F inserted next -> 0xF300.
"""

PROGRAM = """
in x, 4
in y, 4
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
    await load(bench, PROGRAM, shift=1)
    await bench.write(0x49,0xA5D3)
    await bench.write(0x4A,0xBEEF)
    await bench.start(1)
    await bench.clocks(100)
    got=await bench.read(0x4B)
    assert got==0xF300,hex(got)
