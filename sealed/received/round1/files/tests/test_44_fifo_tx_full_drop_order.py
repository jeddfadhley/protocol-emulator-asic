"""TX FIFO has depth four, drops fifth host write and sets TX_OVERFLOW.

SPEC: isa.md 4 engine register map "write: push to the TX FIFO (dropped and `TX_OVERFLOW` set when full)."; 2 "TX FIFO    | 4x16"
CONFIDENCE: high
EXPECT: Five writes 0x11..0x55 leave TX level4 with overflow bit14. Four PULL/OUT ISR/PUSH operations return original first four words in order.
"""

PROGRAM = """
pull block
out isr, 16
push block
pull block
out isr, 16
push block
pull block
out isr, 16
push block
pull block
out isr, 16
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
    await bench.write_burst(0x4F,[0x11,0x22,0x33,0x44,0x55])
    s=await bench.read(0x4D)
    assert ((s>>5)&7,s&0x4000)==(4,0x4000),hex(s)
    await bench.start(1)
    await bench.clocks(40)
    words=await bench.read_burst(0x4F,4)
    assert words==[0x11,0x22,0x33,0x44],words
