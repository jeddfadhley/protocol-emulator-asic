"""RX DMA ring count 255 does not decrement and its address wraps.

SPEC: isa.md 3a "A `COUNT` of 255 never
      decrements: the channel runs forever as a ring buffer, and the host follows
      `ADDR`"; "increments `ADDR` (mod 128)"
CONFIDENCE: high
EXPECT: Four distinct engine pushes fill addresses126,127,0,1 via RX DMA0. Address advances to2 and count remains255, DIR stays1; RX FIFO empties.
"""

PROGRAM = """
set x, 7
in x, 16
push block
set x, 12
in x, 16
push block
set x, 19
in x, 16
push block
set x, 28
in x, 16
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

async def test(bench):
    await load(bench,PROGRAM)
    await bench.write(0x6A,0x8000|(255<<7)|126)
    await bench.start(1)
    await bench.clocks(80)
    s=await bench.read(0x4D); d=await bench.read(0x6A)
    await bench.write(0x68,126)
    got=await bench.read_burst(0x69,4)
    assert (s&0x700,d,got)==(0,0xFF82,[7,12,19,28]),(s,hex(d),got)
