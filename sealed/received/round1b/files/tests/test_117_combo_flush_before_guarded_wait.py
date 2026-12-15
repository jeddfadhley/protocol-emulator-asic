"""A pending TXDATA wake re-evaluates FIFO occupancy after FLUSH.

SPEC: isa.md 2.5, 2.2 and 4 "The armed condition is dropped when the next instruction completes
      or traps, and by restart; a stalled WAIT keeps it." "If that instruction is a WAIT, it also
      completes on any evaluation where the armed condition holds, as if its own condition had
      held (same delay, same side-set)."
CONFIDENCE: high
EXPECT: STEP arms TXDATA while one word exists. FLUSH removes it without running a tick. At the
        next STEP both WAIT and TXDATA are false, TIMEOUT=0 traps to PC 4, STALLED and TIMED_OUT
        set. Handler sets X=9.
"""


async def test(bench):
    program = bench.assemble("""
        wake txdata
        wait 1 flag 0 timeout
        set x, 3
        park: jmp park
        handler: set x, 9
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    await bench.write(0x45, 0x0000)  # E0_TIMEOUT
    await bench.write(0x46, 0x0004)  # E0_TRAP
    await bench.write(0x4f, 0x1234)  # E0_FIFO
    await bench.write(0x60, 0x0040)  # CTRL
    await bench.write(0x60, 0x0100)  # CTRL
    await bench.write(0x60, 0x0040)  # CTRL
    e0_status = (await bench.read(0x4d)) & 0x9fff
    assert e0_status == 0x1804, f"e0_status={e0_status:#06x}, expected 0x1804"
    await bench.write(0x60, 0x0040)  # CTRL
    e0_x = await bench.read(0x49)
    assert e0_x == 0x0009, f"e0_x={e0_x:#06x}, expected 0x0009"
