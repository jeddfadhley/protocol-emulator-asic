"""Restart discards an armed WAKE before a WAIT at the new origin.

SPEC: isa.md 2.5 and 4 "The armed condition is dropped when the next instruction completes or
      traps, and by restart; a stalled WAIT keeps it."
CONFIDENCE: high
EXPECT: Arm X==Y while disabled using STEP, relocate origin and restart. First post-restart STEP
        sees flag 1 clear and remains stalled at PC 0 although X==Y is still true.
"""


async def test(bench):
    program = bench.assemble("""
        wake x==y
        wait 1 flag 0
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    program = bench.assemble("""
        wait 1 flag 1
        set x, 9
        park: jmp 2
    """)
    await bench.load(0, program.code, origin=16)
    await bench.write(0x60, 0x0040)  # CTRL
    await bench.write(0x41, 0x0804)  # E0_PROG
    await bench.write(0x60, 0x0010)  # CTRL
    await bench.write(0x60, 0x0040)  # CTRL
    e0_status = (await bench.read(0x4d)) & 0x981f
    assert e0_status == 0x0800, f"e0_status={e0_status:#06x}, expected 0x0800"
    e0_x = await bench.read(0x49)
    assert e0_x == 0x0000, f"e0_x={e0_x:#06x}, expected 0x0000"
    e0_time = await bench.read(0x4e)
    assert e0_time == 0x0001, f"e0_time={e0_time:#06x}, expected 0x0001"
