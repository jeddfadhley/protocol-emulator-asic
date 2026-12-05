"""A cancelled WAKE cannot release the following WAIT.

SPEC: isa.md 2.5 and 4 "A cancelled instruction completes as a no-op: a cancelled `wake` arms
      nothing, a cancelled `skip` cancels nothing, and a cancelled WAIT (or any other cancelled
      instruction) drops an armed WAKE condition."
CONFIDENCE: high
EXPECT: Reset X=Y, so SKIP cancels WAKE. Flag 0 is clear. WAIT remains stalled at PC 2 and X
        stays zero.
"""


async def test(bench):
    program = bench.assemble("""
        skip x==y
        wake x==y
        wait 1 flag 0
        set x, 9
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.start(1)
    await bench.clocks(12)
    e0_x = await bench.read(0x49)
    assert e0_x == 0x0000, f"e0_x={e0_x:#06x}, expected 0x0000"
    e0_status = (await bench.read(0x4d)) & 0x981f
    assert e0_status == 0x0802, f"e0_status={e0_status:#06x}, expected 0x0802"
