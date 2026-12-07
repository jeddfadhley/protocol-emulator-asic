"""A normal input transition is delayed by the two-flop synchronizer.

SPEC: isa.md 1; API.md 5 "Inputs pass through a 2-flop synchronizer, so engines see a pin change two
      clocks after it happens."
CONFIDENCE: low (synchronizer update vs engine sampling convention is not explicitly fixed)
EXPECT: Callback drives input8 low in second half of clock t, captures at t+1, second flop updates t+2, WAIT sees synchronized low on t+3 (pre-edge register sampling), SET marker executes t+4. Alternative literal reading could complete WAIT at t+2 and mark at t+3.
"""

PROGRAM = """
wait 0 gpio 8
set pins, 1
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
    await load(bench,PROGRAM,pinmap=9<<4,pincfg=1<<4)
    await bench.start(1)
    await bench.clocks(10)
    rec=bench.record()
    change=bench.now+5
    h=bench.on_clock(lambda t,pins: 0xFEFF if t>=change else 0xFFFF)
    await bench.clocks(20)
    h.remove()
    edges=rec.edges(9)
    assert edges==[(change+4,1)],(change,edges)
