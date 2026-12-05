"""FLAG_CLR follows an engine SET and a successful flag WAIT on one edge.

SPEC: isa.md 3, Event flags "The changes then apply: engine 0 first, then engine 1, then a host
      write to `FLAGS`, `FLAG_SET` or `FLAG_CLR` on top (a WAIT whose auto-clear loses to the
      host still completes)."
CONFIDENCE: high
EXPECT: At t flags start at 24 hex. E0 sets bit 3 and E1 clears bit 2, giving 28 hex. Host
        FLAG_CLR with 0x28 gives 0x00. E1 must continue to SET X,7. GPIO11 goes low after edge
        t-4, is captured at t-3 and satisfies the gate WAIT at t-1. The next instruction executes
        at t.
"""


async def test(bench):
    program = bench.assemble("""
        wait 0 gpio 11
        set flag, 3
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    program = bench.assemble("""
        wait 0 gpio 11
        wait 1 flag 2
        set x, 7
        hold: jmp hold
    """)
    await bench.load(1, program.code, origin=0)
    await bench.write(0x51, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x61, 0x0024)  # FLAGS
    await bench.start(3)
    await bench.clocks(12)
    # A drive at t-4 is captured at t-3, so the gate WAIT completes at t-1.
    t = bench.now + 512
    drive = bench.on_clock(lambda clock, pins: 0xf7ff if clock >= t - 4 else 0xffff)
    await bench.write_at(t + 0, 0x6d, 0x0028)  # FLAG_CLR
    await bench.clocks(5)
    flags = await bench.read(0x61)
    assert flags == 0x0000, f"flags={flags:#06x}, expected 0x0000"
    e1_x = await bench.read(0x59)
    assert e1_x == 0x0007, f"e1_x={e1_x:#06x}, expected 0x0007"
    drive.remove()
