"""A guarded WAIT clears its own true flag and drops its still-true wake condition.

SPEC: isa.md 2.5 "The wait's own condition is checked first, so a flag it waits for is still
      cleared when it is the reason." "The armed condition is dropped when the next instruction
      completes or traps, and by restart; a stalled WAIT keeps it."
CONFIDENCE: high
EXPECT: Flags 3 and 4 both start set. WAIT for flag 4 clears only bit 4 despite WAKE flag 3. The
        next WAIT for flag 5 has no guard, traps at TIMEOUT zero, and sets X=9 through the
        handler. FLAGS remains 8.
"""


async def test(bench):
    program = bench.assemble("""
        wake flag 3
        wait 1 flag 4
        wait 1 flag 5 timeout
        set x, 3
        park: jmp park
        handler: set x, 9
        jmp park
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x61, 0x0018)  # FLAGS
    await bench.write(0x45, 0x0000)  # E0_TIMEOUT
    await bench.write(0x46, 0x0005)  # E0_TRAP
    await bench.start(1)
    await bench.clocks(12)
    flags = await bench.read(0x61)
    assert flags == 0x0008, f"flags={flags:#06x}, expected 0x0008"
    e0_x = await bench.read(0x49)
    assert e0_x == 0x0009, f"e0_x={e0_x:#06x}, expected 0x0009"
    e0_status = (await bench.read(0x4d)) & 0x981f
    assert e0_status == 0x1004, f"e0_status={e0_status:#06x}, expected 0x1004"
