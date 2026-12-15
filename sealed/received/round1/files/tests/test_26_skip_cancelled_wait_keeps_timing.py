"""A cancelled WAIT cannot stall or trap but keeps delay and side-set.

SPEC: isa.md 2.5 "it does nothing (no jump, no register, pin,
      FIFO or flag change, and a cancelled WAIT does not wait), but it still
      takes its `1 + delay` ticks and still drives its side-set."
CONFIDENCE: high
EXPECT: Flag0 is clear, SKIP !flag0 cancels WAIT 1 flag0 timeout. Its side high lasts 1+6=7 ticks, then low; timeout=0 must not trap.
"""

PROGRAM = """
.side_set 1
.trap recover
skip !flag 0 side 0
wait 1 flag 0 timeout side 1 [6]
set x, 12 side 0
halt: jmp halt side 0
recover: set x, 31 side 0
jmp halt side 0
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
    await load(bench,PROGRAM,pinmap=8<<8,timeout=0)
    rec=bench.record()
    await bench.clocks(2)
    await bench.start(1)
    await bench.clocks(40)
    e=rec.edges(8)
    s=await bench.read(0x4D)
    x=await bench.read(0x49)
    assert len(e)==2 and [lv for _,lv in e]==[1,0] and e[1][0]-e[0][0]==7 and not(s&0x1000) and x==12,(e,s,x)
