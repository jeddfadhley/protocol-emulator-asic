"""A threshold-crossing IN stalls atomically when RX FIFO is full.

SPEC: isa.md 2.4 "after an `IN` that brings the ISR count to `PUSH_THRESH` or
      more, the ISR is pushed and cleared in the same instruction. If the RX FIFO
      is full, the IN stalls instead."
CONFIDENCE: high
EXPECT: Fill RX with four pushes. IN X,3 -> ISR 5/count3; IN Y,1 would reach threshold4 but cannot push until a slot opens. While stalled ISR must remain 5. Pop one; eventual fifth word is binary 1011 (11).
"""

PROGRAM = """
push block
push block
push block
push block
in x, 3
in y, 1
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
    await load(bench,PROGRAM,shift=4|(4<<4))
    await bench.write(0x49,5)
    await bench.write(0x4A,1)
    await bench.start(1)
    await bench.clocks(30)
    s=await bench.read(0x4D); isr=await bench.read(0x4B)
    assert ((s>>8)&7,s&0x800,isr)==(4,0x800,5),(s,isr)
    first=await bench.read(0x4F)
    await bench.clocks(20)
    words=await bench.read_burst(0x4F,4)
    assert first==0 and words==[0,0,0,11],(first,words)
