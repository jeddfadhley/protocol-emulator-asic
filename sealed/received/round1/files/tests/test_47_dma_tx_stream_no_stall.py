"""TX DMA sustains one word every 16 clocks, without stalls, across RAM wrap.

SPEC: isa.md 3a "A TX DMA keeps up to 4 words queued, so an engine can stream one word per
      16 clocks or slower without ever stalling."; "Each transfer moves one word,
      increments `ADDR` (mod 128) and decrements `COUNT`."
CONFIDENCE: high
EXPECT: Six words alternating bit0=1,0 loaded from address126. PULL delay14 then OUT pins,1 (right) gives one visible edge each 16 clocks; after six, DMA address=4,count=0 and FIFO empty. Seventh PULL stalls.
"""

PROGRAM = """
pull block [14]
out pins, 1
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
    await load(bench,PROGRAM,pinmap=8,shift=2)
    await bench.write(0x68,126)
    await bench.write_burst(0x69,[0xA001,0xB000,0xC001,0xD000,0xE001,0xF000])
    await bench.write(0x6A,(6<<7)|126)
    await bench.clocks(8)
    rec=bench.record()
    await bench.clocks(2)
    await bench.start(1)
    await bench.clocks(140)
    e=rec.edges(8)
    s=await bench.read(0x4D); dma=await bench.read(0x6A)
    assert len(e)==6 and [v for _,v in e]==[1,0,1,0,1,0] and [b[0]-a[0] for a,b in zip(e,e[1:])]==[16]*5,e
    assert (dma,s&0x8E0)==(4,0x800),(dma,s)
