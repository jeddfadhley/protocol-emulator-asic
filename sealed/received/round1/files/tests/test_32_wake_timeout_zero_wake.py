"""A true WAKE condition completes a WAIT rather than taking its zero-timeout trap.

SPEC: isa.md 2.5; 2.2 "If that instruction is a WAIT, it also completes on any
      evaluation where the armed condition holds, as if its own condition had
      held (same delay, same side-set)."; "On a stall tick where the
      counter equals `TIMEOUT`, the engine jumps to `TRAP`"
CONFIDENCE: high
EXPECT: Flag1 set and flag0 clear; wake flag1 guards WAIT flag0 timeout=0. X=10 and TIMED_OUT=0 indicate normal completion.
"""

PROGRAM = """
.trap recover
wake flag 1
wait 1 flag 0 timeout [3]
set x, 10
halt: jmp halt
recover: set x, 31
jmp halt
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
    await load(bench,PROGRAM,timeout=0)
    await bench.write(0x61,2)
    await bench.start(1)
    await bench.clocks(30)
    x=await bench.read(0x49); s=await bench.read(0x4D)
    assert (x,s&0x1000)==(10,0),(x,s)
