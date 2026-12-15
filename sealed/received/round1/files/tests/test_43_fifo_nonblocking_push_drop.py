"""Nonblocking PUSH into full RX drops the new word, clears ISR and sets overflow.

SPEC: isa.md 3 PUSH / PULL "If the RX FIFO is full it stalls when blocking; otherwise the
  data is dropped and `RX_OVERFLOW` is set. The ISR and its count are cleared."
CONFIDENCE: high
EXPECT: First four pushes deliver X=1,2,3,4. Fifth 5 dropped. RX level4, bit13 set, ISR=0, FIFO still 1,2,3,4 and then empty read 0.
"""

PROGRAM = """
set x, 1
in x, 16
push noblock
set x, 2
in x, 16
push noblock
set x, 3
in x, 16
push noblock
set x, 4
in x, 16
push noblock
set x, 5
in x, 16
push noblock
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
    await bench.start(1)
    await bench.clocks(50)
    s=await bench.read(0x4D); isr=await bench.read(0x4B)
    assert ((s>>8)&7,s&0x2000,isr)==(4,0x2000,0),(s,isr)
    words=await bench.read_burst(0x4F,5)
    assert words==[1,2,3,4,0],words
