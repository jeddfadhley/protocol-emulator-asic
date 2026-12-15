"""TIMEOUT=0 traps on the first false evaluation, not on a true WAIT.

SPEC: isa.md 2.2 "On a stall tick where the
      counter equals `TIMEOUT`, the engine jumps to `TRAP` (relative address) with no
      delay, and sets the sticky `TIMED_OUT` status bit."
CONFIDENCE: high
EXPECT: First WAIT flag0 is true and clears it; second WAIT flag0 is false and traps immediately; handler MOV X,TIME sees 2.
"""

PROGRAM = """
.trap recover
wait 1 flag 0 timeout
wait 1 flag 0 timeout
set x, 31
recover: mov x, time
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
    await load(bench,PROGRAM,timeout=0)
    await bench.write(0x61,1)
    await bench.start(1)
    await bench.clocks(10)
    x=await bench.read(0x49)
    s=await bench.read(0x4D)
    assert x==2 and s&0x1000,(x,hex(s))
