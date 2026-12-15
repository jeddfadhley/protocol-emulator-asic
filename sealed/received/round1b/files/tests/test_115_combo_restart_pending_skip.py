"""RESTART wins over STEP and clears an outstanding cancellation before the relocated first instruction.

SPEC: isa.md 4 "When one `CTRL` write asks for several pulses: restart wins over step (no tick
      runs), and a flush empties the FIFOs after the step's own FIFO operations." "**Restart**
      resets PC, the delay counter, ISR, OSR (count 16, empty), the timeout counter, the
      edge-armed bit and recorded level, the armed WAKE condition, a pending SKIP cancel, TIME,
      the clock divider and `STALLED`."
CONFIDENCE: high
EXPECT: STEP of SKIP arms cancellation. PROG selects origin 16. RESTART|STEP leaves TIME zero.
        The next STEP at relative 0 executes SET Y,9 and TIME becomes one.
"""


async def test(bench):
    program = bench.assemble("""
        skip xodd
        set y, 3
        hold: jmp hold
    """)
    await bench.load(0, program.code, origin=0)
    await bench.write(0x41, (program.wrap_top << 10) | (program.wrap_bottom << 4) | 0)
    program = bench.assemble("""
        set y, 9
        hold: jmp 1
    """)
    await bench.load(0, program.code, origin=16)
    await bench.write(0x49, 0x0001)  # E0_X
    await bench.write(0x60, 0x0040)  # CTRL
    await bench.write(0x41, 0x0404)  # E0_PROG
    await bench.write(0x60, 0x0050)  # CTRL
    e0_time = await bench.read(0x4e)
    assert e0_time == 0x0000, f"e0_time={e0_time:#06x}, expected 0x0000"
    await bench.write(0x60, 0x0040)  # CTRL
    e0_y = await bench.read(0x4a)
    assert e0_y == 0x0009, f"e0_y={e0_y:#06x}, expected 0x0009"
    e0_time = await bench.read(0x4e)
    assert e0_time == 0x0001, f"e0_time={e0_time:#06x}, expected 0x0001"
