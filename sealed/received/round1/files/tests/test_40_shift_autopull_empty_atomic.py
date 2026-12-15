"""Autopull with threshold zero waits at the empty OSR and resumes the same OUT.

SPEC: isa.md 2.4 "before an `OUT`, if the OSR count is at least `PULL_THRESH`,
      the OSR is refilled from the TX FIFO in the same instruction. If the FIFO is
      empty, the OUT stalls."; "A threshold field of 0 means 16."
CONFIDENCE: high
EXPECT: Restart OSR count16. First OUT stalls and leaves X unchanged. Host queues 0xABCD; right OUT X,8 -> CD, OUT Y,8 -> AB, then third OUT stalls at PC2.
"""

PROGRAM = """
out x, 8
out y, 8
out null, 1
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
    await load(bench,PROGRAM,shift=2|8)
    await bench.write(0x49,0x5555)
    await bench.start(1)
    await bench.clocks(15)
    s=await bench.read(0x4D); x=await bench.read(0x49)
    assert s&0x81F==0x800 and x==0x5555,(s,x)
    await bench.write(0x4F,0xABCD)
    await bench.clocks(20)
    s=await bench.read(0x4D)
    xy=[await bench.read(a) for a in (0x49,0x4A)]
    assert s&0x81F==0x802 and xy==[0xCD,0xAB],(s,xy)
