"""Late MOV changes the pad on the falling edge, and a normal value write clears the late flag.

SPEC: isa.md 1 Half-clock timing "the pads change half a clock
      later, on the falling clock edge."; "Any other
      value write, by an engine or the host, clears that."
CONFIDENCE: high
EXPECT: MOV high late at first evaluated tick; next instruction WAIT flag0 stalls. First observed edge at t+0.5, PIN_OUT=256, PIN_LATE=256. Host PIN_CLR drives low at an integer clock and clears PIN_LATE.
"""

PROGRAM = """
mov pins, x late
wait 1 flag 0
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
    await load(bench,PROGRAM,pinmap=8,pincfg=1)
    await bench.write(0x49,1)
    rec=bench.record(half=True)
    await bench.clocks(2)
    await bench.start(1)
    await bench.clocks(20)
    assert (await bench.read(0x63),await bench.read(0x6F))==(256,256),rec.edges(8)
    await bench.write(0x67,256)
    await bench.clocks(10)
    e=rec.edges(8)
    late=await bench.read(0x6F)
    assert len(e)==2 and [lv for _,lv in e]==[1,0] and e[0][0]%1==0.5 and e[1][0]%1==0 and late==0,(e,late)
