"""Timeout trap fires on evaluation TIMEOUT+1 and ignores WAIT delay.

SPEC: isa.md 2.2 "The trap therefore fires on
      evaluation number `TIMEOUT + 1`."; "the engine jumps to `TRAP` (relative address) with no
      delay, and sets the sticky `TIMED_OUT` status bit."
CONFIDENCE: high
EXPECT: WAIT first evaluates one tick after marker high. TIMEOUT=3 traps on fourth evaluation; handler SET low on next tick: gap 5 ticks = 15 clocks at divider 2. WAIT delay 19 is ignored.
"""

PROGRAM = """
.trap recover
set pins, 1
wait 1 flag 0 timeout [19]
set x, 31
recover: set pins, 0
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
    await load(bench,PROGRAM,clkdiv=2,pinmap=8<<4,pincfg=1<<4,timeout=3)
    rec=bench.record()
    await bench.clocks(2)
    await bench.start(1)
    await bench.clocks(100)
    e=rec.edges(8)
    assert len(e)==2 and [lv for _,lv in e]==[1,0] and e[1][0]-e[0][0]==15,e
    s=await bench.read(0x4D)
    assert s&0x1000,hex(s)
