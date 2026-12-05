"""A cancelled flag WAIT preserves a set flag and cannot trap.

SPEC: isa.md 2.5 and 4 "A cancelled instruction completes as a no-op: a cancelled `wake` arms
      nothing, a cancelled `skip` cancels nothing, and a cancelled WAIT (or any other cancelled
      instruction) drops an armed WAKE condition."
CONFIDENCE: high
EXPECT: Flag 2 would clear on successful WAIT. Cancellation retains FLAGS=4 and execution reaches
        X=9 with TIMED_OUT clear.
"""


async def test(bench):
    program = bench.assemble("""
        skip x==y
        wait 1 flag 2 timeout
        set x, 9
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x61, 0x0004)  # FLAGS
    await bench.write(0x45, 0x0000)  # E0_TIMEOUT
    await bench.start(1)
    await bench.clocks(12)
    e0_x = await bench.read(0x49)
    assert e0_x == 0x0009, f"e0_x={e0_x:#06x}, expected 0x0009"
    flags = await bench.read(0x61)
    assert flags == 0x0004, f"flags={flags:#06x}, expected 0x0004"
    e0_status = (await bench.read(0x4d)) & 0x981f
    assert e0_status == 0x0003, f"e0_status={e0_status:#06x}, expected 0x0003"
